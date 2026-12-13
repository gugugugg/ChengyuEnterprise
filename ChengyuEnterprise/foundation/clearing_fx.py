"""跨店往来、币种折算及中心清算建议。"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Iterable

from .abi import RegisterError
from .forex import Market, convert, fee_quote, money
from .freight import Remainder, share_amount


@dataclass(frozen=True)
class Office:
    code: str
    currency: str
    account: str
    name: str = ""
    region: str = ""
    treasury: str = ""
    bank: str = ""

    @property
    def group(self):
        return self.treasury or self.code


@dataclass(frozen=True)
class Agreement:
    code: str
    settlement: str
    fee_bp: int = 0
    minimum: int = 0
    maximum: int = 0
    fixed: int = 0
    due_days: int = 0
    source: str = "issue"
    allow_offset: bool = True
    debit_account: str = ""
    credit_account: str = ""
    region: str = ""
    processing: str = "net"
    memo: str = ""

    def fees(self, total: int):
        details = fee_quote(
            total, self.settlement, self.settlement, "1", "1",
            fee_bp=self.fee_bp, minimum=self.minimum, maximum=self.maximum, fixed=self.fixed,
        )
        return details["fee"]


@dataclass(frozen=True)
class Transfer:
    ref: str
    origin: str
    destination: str
    contract: str
    at: str
    amount: int
    currency: str
    kind: str = "stock"
    delivery: str = ""
    due: str = ""
    original: str = ""
    note: str = ""
    confirmed: bool = True


@dataclass
class OpenLine:
    order: Transfer
    source: Office
    target: Office
    terms: Agreement
    when: str
    due: str
    base: int
    settle: int
    gross_local: int
    net_local: int
    source_rate: str
    target_rate: str
    matched: int = 0
    offsets: list[dict] = field(default_factory=list)

    @property
    def balance(self):
        return self.settle - self.matched

    def link(self, other: "OpenLine", value: int):
        self.matched += value
        self.offsets.append({
            "opposite": other.order.ref, "amount": value,
            "currency": self.terms.settlement,
        })

    def row(self):
        return {
            "ref": self.order.ref, "origin": self.source.code, "destination": self.target.code,
            "contract": self.terms.code, "issued": self.order.at, "rate_at": self.when,
            "due": self.due, "kind": self.order.kind,
            "given": self.order.amount, "currency": self.order.currency,
            "base": self.base, "source_rate": self.source_rate, "target_rate": self.target_rate,
            "settlement": self.terms.settlement, "gross": self.settle, "offset": self.matched,
            "remaining": self.balance, "matched": self.offsets,
            "origin_amount": self.gross_local, "destination_amount": self.net_local,
        }


class Settlement:
    def __init__(
        self, offices: list[dict], contracts: list[dict], quotes: list[dict],
        as_of: str, holidays: list[str],
    ):
        self.offices = {record["code"]: Office(**record) for record in offices}
        self.terms = {record["code"]: Agreement(**record) for record in contracts}
        self.market = Market.from_rows(quotes)
        self.as_of = as_of
        self.holidays = set(holidays)
        self.rows = []
        self.pending = []
        self.links = []
        self.instructions = []

    def translate(self, value: int, source: str, target: str, at: str, region: str):
        pair = self.market.pair(source, target, at, region)
        return convert(value, source, target, pair["source_rate"], pair["target_rate"])

    def due(self, order: Transfer, agreement: Agreement):
        if order.due:
            scheduled = date.fromisoformat(order.due[:10])
        else:
            day = date.fromisoformat((order.delivery or order.at)[:10])
            scheduled = day + timedelta(days=agreement.due_days)
        while scheduled.weekday() >= 5 or scheduled.isoformat() in self.holidays:
            scheduled += timedelta(days=1)
        return scheduled.isoformat()

    def add(self, instruction: Transfer):
        order = instruction
        if order.at > self.as_of:
            return
        if not order.confirmed or order.delivery > self.as_of:
            self.pending.append({"ref": order.ref, "reason": "pending_delivery"})
            return
        source = self.offices[order.origin]
        target = self.offices[order.destination]
        terms = self.terms[order.contract]
        stamp = {
            "issue": order.at, "delivery": order.delivery or order.at, "period": self.as_of,
        }[terms.source]
        due = self.due(order, terms)
        pair = self.market.pair(order.currency, terms.settlement, stamp, terms.region)
        base = convert(order.amount, order.currency, "CNY", pair["source_rate"], "1")
        settled = convert(base, "CNY", terms.settlement, "1", pair["target_rate"])
        sending = self.translate(order.amount, order.currency, source.currency, stamp, source.region)
        receiving = self.translate(order.amount, order.currency, target.currency, stamp, target.region)
        self.rows.append(OpenLine(
            order, source, target, terms, stamp, due, base, settled, sending, receiving,
            pair["source_rate"], pair["target_rate"],
        ))

    def offset(self):
        pairs = defaultdict(lambda: ([], []))
        for line in self.rows:
            if not line.terms.allow_offset or line.terms.processing != "net":
                continue
            left, right = sorted((line.source.group, line.target.group))
            key = left, right, line.terms.settlement
            index = 0 if left == line.source.group else 1
            pairs[key][index].append(line)

        def by_due(item: OpenLine):
            return item.due, item.order.at, item.order.ref

        for key, (debit, credit) in pairs.items():
            debit.sort(key=by_due)
            credit.sort(key=by_due)
            current = 0
            for asset in debit:
                while current < len(credit) and asset.balance > 0:
                    liability = credit[current]
                    if liability.balance <= 0:
                        current += 1
                        continue
                    value = min(asset.balance, liability.balance)
                    asset.link(liability, value)
                    liability.link(asset, value)
                    self.links.append({
                        "left": asset.order.ref, "right": liability.order.ref,
                        "currency": key[2], "amount": value,
                        "debit": key[0], "credit": key[1],
                    })

    def batches(self):
        grouped = defaultdict(list)
        for item in self.rows:
            if item.balance <= 0:
                continue
            key = (
                item.source.code, item.target.code, item.terms.code, item.due,
                item.order.ref if item.terms.processing == "gross" else "",
            )
            grouped[key].append(item)
        for serial, (group, items) in enumerate(sorted(grouped.items()), 1):
            left, right, code, due, _ = group
            agreement = self.terms[code]
            charges = sum(item.balance for item in items)
            fee = agreement.fees(charges)
            fees = share_amount(fee, [item.balance for item in items], Remainder.FRACTIONS)
            payer = self.offices[right]
            payee = self.offices[left]
            ref = f"{self.as_of[:10].replace('-', '')}/{serial:04d}"
            instruction = {
                "ref": ref, "payer": payer.code, "payee": payee.code,
                "from_account": agreement.debit_account or payer.account,
                "to_account": agreement.credit_account or payee.account,
                "contract": agreement.code, "currency": agreement.settlement,
                "amount": charges, "fee": fee, "outbound": charges + fee,
                "due": due, "ready": due <= self.as_of[:10],
                "lines": [
                    {"ref": item.order.ref, "amount": item.balance, "fee": share}
                    for item, share in zip(items, fees)
                ],
            }
            self.instructions.append(instruction)

    def exposure(self):
        units = defaultdict(Counter)
        for item in self.instructions:
            payer = item["payer"], item["currency"]
            payee = item["payee"], item["currency"]
            units[payer]["scheduled"] += item["amount"]
            units[payer]["fees"] += item["fee"]
            units[payee]["expected"] += item["amount"]
            if item["ready"]:
                units[payer]["pay_now"] += item["outbound"]
                units[payee]["collect_now"] += item["amount"]
        rows = []
        for (store, code), totals in sorted(units.items()):
            office = self.offices[store]
            net = totals["expected"] - totals["scheduled"] - totals["fees"]
            due = totals["collect_now"] - totals["pay_now"]
            rows.append({
                "store": store, "currency": code, **totals,
                "net": net, "due": due, "local": office.currency,
                "projected": self.translate(net, code, office.currency, self.as_of, office.region),
                "current": self.translate(due, code, office.currency, self.as_of, office.region),
            })
        return rows

    def report(self):
        return {
            "as_of": self.as_of,
            "items": [item.row() for item in self.rows],
            "offsets": self.links,
            "instructions": self.instructions,
            "exposure": self.exposure(),
            "pending": self.pending,
        }


def clearing_round(
    offices: list[dict], contracts: list[dict], quotes: list[dict],
    transfers: list[dict], as_of: str, holidays: list[str] | None = None,
):
    center = Settlement(offices, contracts, quotes, as_of, holidays or [])
    for row in transfers:
        center.add(Transfer(**row))
    center.offset()
    center.batches()
    return center.report()


@dataclass(frozen=True)
class SettlementLine:
    ref: str
    direction: str
    at: str
    currency: str
    amount: int
    account: str
    memo: str = ""
    instruction: str = ""
    fee: int = 0


class StatementMatch:
    def __init__(self, orders: list[dict]):
        self.orders = {row["ref"]: row for row in orders}
        self.posted = defaultdict(Counter)
        self.matches = []
        self.review = []

    def search(self, entry: SettlementLine):
        outward = entry.direction == "debit"
        link = "from_account" if outward else "to_account"
        candidates = []
        for order in self.orders.values():
            if order["currency"] != entry.currency or order[link] != entry.account:
                continue
            if entry.instruction and order["ref"] != entry.instruction:
                continue
            due = order["amount"] - self.posted[order["ref"]][entry.direction]
            if due <= 0:
                continue
            confidence = (
                int(order["ref"] != entry.instruction),
                int(entry.amount != due),
                abs((date.fromisoformat(entry.at[:10]) - date.fromisoformat(order["due"])).days),
                abs(entry.amount - due),
            )
            candidates.append((confidence, order["ref"], due))
        return sorted(candidates)

    def accept(self, line: SettlementLine):
        options = self.search(line)
        if not options:
            self.review.append({"ref": line.ref, "reason": "no_candidate"})
            return
        score, label, due = options[0]
        if len(options) > 1 and score == options[1][0]:
            self.review.append({
                "ref": line.ref, "reason": "multiple",
                "candidates": [ref for rank, ref, value in options if rank == score],
            })
            return
        if line.amount > due:
            self.review.append({
                "ref": line.ref, "reason": "overpaid", "instruction": label,
                "remaining": due, "amount": line.amount,
            })
            return
        ledger = self.posted[label]
        ledger[line.direction] += line.amount
        ledger["fee"] += line.fee
        self.matches.append({
            "ref": line.ref, "instruction": label, "account": line.account,
            "amount": line.amount, "currency": line.currency,
            "outstanding": due - line.amount, "direction": line.direction,
        })

    def summary(self):
        rows = []
        for key, instruction in sorted(self.orders.items()):
            funds = self.posted[key]
            payable = instruction["amount"] - funds["debit"]
            receivable = instruction["amount"] - funds["credit"]
            fee = instruction["fee"] - funds["fee"]
            rows.append({
                "ref": key, "currency": instruction["currency"],
                "amount": instruction["amount"], "sent": funds["debit"],
                "received": funds["credit"], "in_transit": funds["debit"] - funds["credit"],
                "payable": payable, "receivable": receivable, "fee_outstanding": fee,
                "closed": not (payable or receivable or fee),
            })
        return {"matches": self.matches, "instructions": rows, "pending": self.review}


def clearing_statement(round: dict, entries: list[dict]):
    subject = StatementMatch(round["instructions"])
    for item in sorted(entries, key=lambda row: row["at"]):
        subject.accept(SettlementLine(**item))
    return subject.summary()


def issue_calendar(round: dict, holidays: list[str] | None = None, delay_days: int = 1):
    """按银行回单实际到账时差估计双方可用资金日历。"""
    off = set(holidays or ())
    clearing = defaultdict(Counter)
    for action in round["instructions"]:
        date_in = date.fromisoformat(action["due"]) + timedelta(days=delay_days)
        while date_in.weekday() >= 5 or date_in.isoformat() in off:
            date_in += timedelta(days=1)
        paying = action["payer"], action["currency"], action["due"]
        receiving = action["payee"], action["currency"], date_in.isoformat()
        clearing[paying]["outgoing"] += action["outbound"]
        clearing[paying]["fees"] += action["fee"]
        clearing[receiving]["incoming"] += action["amount"]
    return [
        {
            "store": branch, "currency": code, "day": day,
            "in": values["incoming"], "out": values["outgoing"],
            "net": values["incoming"] - values["outgoing"], "fee": values["fees"],
        }
        for (branch, code, day), values in sorted(clearing.items())
    ]
