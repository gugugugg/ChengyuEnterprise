"""门店应收应付的外币分户账、往来核销和期末重估。"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Iterable

from .abi import RegisterError
from .forex import Market, convert, money
from .freight import Remainder, share_amount


@dataclass(frozen=True)
class Side:
    code: str
    normal: str
    factor: int


RECEIVABLE = Side("customer", "debit", 1)
PAYABLE = Side("supplier", "credit", -1)


@dataclass(frozen=True)
class Counterparty:
    id: str
    name: str
    store: str
    kind: str
    currency: str
    region: str = ""
    control: str = ""
    terms: int = 30
    classification: str = ""
    local_limit: int = 0
    netting: str = ""

    @property
    def side(self):
        return {"customer": RECEIVABLE, "supplier": PAYABLE}[self.kind]

    @property
    def account(self):
        if self.control:
            return self.control
        return "1122" if self.side == RECEIVABLE else "2202"


@dataclass
class Claim:
    ref: str
    partner: Counterparty
    at: str
    due: str
    nominal: int
    basis: int
    base: str
    rate: dict
    document: str = ""
    memo: str = ""
    paid: int = 0
    retired: int = 0
    realized: int = 0
    deltas: list[dict] = field(default_factory=list)

    @property
    def currency(self):
        return self.partner.currency

    @property
    def open(self):
        return self.nominal - self.paid

    @property
    def carrying(self):
        return self.basis - self.retired

    def days_late(self, at: str):
        proposed = date.fromisoformat(at[:10])
        due = date.fromisoformat(self.due[:10])
        return max(0, (proposed - due).days)

    def release(self, receipt: str, at: str, amount: int, value: int):
        if amount > self.open or amount <= 0:
            raise RegisterError(7, f"{self.ref} 未核销金额不足")
        issued = (self.basis * amount + self.nominal // 2) // self.nominal
        gain = (value - issued) * self.partner.side.factor
        self.paid += amount
        self.retired += issued
        self.realized += gain
        delta = {
            "receipt": receipt,
            "at": at,
            "ref": self.ref,
            "partner": self.partner.id,
            "currency": self.currency,
            "nominal": amount, "base": value,
            "retired": issued, "realized": gain,
            "remaining": self.open, "carrying": self.carrying,
        }
        self.deltas.append(delta)
        return delta

    def value_at(self, book: Market, at: str):
        pair = book.pair(self.currency, self.base, at, self.partner.region)
        current = convert(
            self.open, self.currency, self.base, pair["source_rate"], pair["target_rate"],
        )
        unrealized = (current - self.carrying) * self.partner.side.factor
        return {
            "value": current, "unrealized": unrealized,
            "source_rate": pair["source_rate"], "target_rate": pair["target_rate"],
            "closing_rate": pair["given"]["ref"],
        }

    def statement(self, book: Market, at: str):
        return {
            "ref": self.ref, "document": self.document, "partner": self.partner.id,
            "name": self.partner.name, "store": self.partner.store,
            "kind": self.partner.kind, "issued": self.at, "due": self.due,
            "currency": self.currency, "base": self.base,
            "nominal": self.nominal, "original": self.basis,
            "paid": self.paid, "retired": self.retired,
            "open": self.open, "carrying": self.carrying,
            "days": self.days_late(at) if self.open else 0,
            "realized": self.realized,
            "original_rate": self.rate["given"]["ref"],
            "state": "settled" if self.open == 0 else "partial" if self.paid else "open",
            "applications": self.deltas, **self.value_at(book, at),
        }


@dataclass(frozen=True)
class Payment:
    ref: str
    partner: str
    at: str
    amount: int
    currency: str = ""
    paid_amount: int | None = None
    actual_base: int | None = None
    fee: int = 0
    account: str = "1002"
    references: tuple[str, ...] = ()
    allocation: tuple[dict, ...] = ()
    note: str = ""


class Entries:
    def __init__(self, base: str):
        self.base = base
        self.rows = []
        self.totals = defaultdict(Counter)

    def line(
        self, at: str, ref: str, store: str, account: str, amount: int, reason: str,
        partner: str = "", original: str = "",
    ):
        if not amount:
            return
        debit = max(0, amount)
        credit = max(0, -amount)
        self.rows.append({
            "at": at, "ref": ref, "store": store,
            "account": account, "partner": partner,
            "currency": self.base, "debit": debit, "credit": credit,
            "reason": reason, "original": original,
        })
        group = self.totals[store, account]
        group["debit"] += debit
        group["credit"] += credit
        group["balance"] += amount

    def open(self, invoice: Claim, counter: str):
        party = invoice.partner
        local = invoice.basis * party.side.factor
        self.line(invoice.at, invoice.ref, party.store, party.account, local, "open", party.id)
        self.line(invoice.at, invoice.ref, party.store, counter, -local, "offset", party.id)

    def payment(self, party: Counterparty, item: Payment, settlements: list[dict], paid: int):
        multiplier = party.side.factor
        retired = sum(row["retired"] for row in settlements)
        realized = sum(row["realized"] for row in settlements)
        self.line(
            item.at, item.ref, party.store, party.account,
            -retired * multiplier, "collection", party.id,
        )
        self.line(
            item.at, item.ref, party.store, item.account,
            paid * multiplier - item.fee, "bank", party.id,
        )
        self.line(item.at, item.ref, party.store, "6603-F", item.fee, "commission", party.id)
        self.line(item.at, item.ref, party.store, "6603-R", -realized, "realized", party.id)

    def mark(self, at: str, invoice: Claim, gain: int, reverse_at: str = ""):
        party = invoice.partner
        ref = f"R/{at[:10]}/{invoice.ref}"
        self.line(at, ref, party.store, party.account, gain, "revalue", party.id, invoice.ref)
        self.line(at, ref, party.store, "6603-U", -gain, "unrealized", party.id, invoice.ref)
        if reverse_at:
            self.line(
                reverse_at, ref + "-R", party.store, party.account,
                -gain, "reopen", party.id, invoice.ref,
            )
            self.line(
                reverse_at, ref + "-R", party.store, "6603-U",
                gain, "reverse", party.id, invoice.ref,
            )

    def summary(self):
        per_document = defaultdict(Counter)
        for row in self.rows:
            totals = per_document[row["store"], row["ref"]]
            totals["debit"] += row["debit"]
            totals["credit"] += row["credit"]
        pending = []
        for (store, ref), numbers in per_document.items():
            if numbers["debit"] != numbers["credit"]:
                pending.append({"store": store, "ref": ref, **numbers})
        return {
            "entries": self.rows,
            "accounts": [
                {"store": store, "account": code, **values}
                for (store, code), values in sorted(self.totals.items())
            ],
            "out_of_balance": pending,
        }


class CurrencyBook:
    def __init__(self, base: str, quotes: list[dict], partners: list[dict]):
        self.base = base
        self.market = Market.from_rows(quotes)
        self.partners = {row["id"]: Counterparty(**row) for row in partners}
        self.claims = {}
        self.payments = []
        self.notices = []
        self.entries = Entries(base)
        self.statements = []

    def issue(
        self, ref: str, partner: str, at: str, amount: int,
        due: str = "", actual_base: int | None = None,
        document: str = "", memo: str = "", counter: str = "",
    ):
        person = self.partners[partner]
        if ref in self.claims:
            raise RegisterError(9, "外币往来凭证号重复")
        if amount <= 0:
            raise RegisterError(1, "往来原币记账金额必须大于零")
        pair = self.market.pair(person.currency, self.base, at, person.region)
        nominal = amount
        basis = actual_base
        if basis is None:
            basis = convert(
                amount, person.currency, self.base, pair["source_rate"], pair["target_rate"],
            )
        if not due:
            delayed = date.fromisoformat(at[:10]) + timedelta(days=person.terms)
            due = delayed.isoformat()
        source = Claim(ref, person, at, due, nominal, basis, self.base, pair, document, memo)
        self.claims[ref] = source
        offset = counter or ("6001" if person.side == RECEIVABLE else "1405")
        self.entries.open(source, offset)
        if person.local_limit:
            balance = sum(row.carrying for row in self.claims.values() if row.partner.id == partner)
            if balance > person.local_limit:
                self.notices.append({
                    "at": at, "partner": partner, "ref": ref, "reason": "limit",
                    "balance": balance, "limit": person.local_limit,
                })
        return source

    def _select(self, item: Payment):
        party = self.partners[item.partner]
        if item.allocation:
            portions = []
            for line in item.allocation:
                entry = self.claims[line["ref"]]
                if entry.partner != party:
                    raise RegisterError(7, "往来凭证与付款抬头不一致")
                portions.append((entry, line["amount"]))
            if sum(piece for claim, piece in portions) != item.amount:
                raise RegisterError(7, "指定核销分录与总金额不符")
            return portions
        if item.references:
            candidates = [self.claims[label] for label in item.references]
        else:
            candidates = sorted(
                (invoice for invoice in self.claims.values() if invoice.partner == party and invoice.open),
                key=lambda invoice: (invoice.due, invoice.at, invoice.ref),
            )
        left = item.amount
        uses = []
        for invoice in candidates:
            if invoice.partner != party or not invoice.open:
                continue
            if not left:
                break
            portion = min(left, invoice.open)
            uses.append((invoice, portion))
            left -= portion
        if left:
            raise RegisterError(7, f"未核销 {money(left, party.currency)}，请检查付款登记")
        return uses

    def settle(self, **source):
        item = Payment(**source)
        party = self.partners[item.partner]
        uses = self._select(item)
        tender = item.currency or party.currency
        paid = item.paid_amount if item.paid_amount is not None else item.amount
        pair = self.market.pair(tender, self.base, item.at, party.region)
        base = item.actual_base
        if base is None:
            base = convert(paid, tender, self.base, pair["source_rate"], pair["target_rate"])
        shares = share_amount(base, [amount for invoice, amount in uses], Remainder.FRACTIONS)
        settlements = [
            invoice.release(item.ref, item.at, units, actual)
            for (invoice, units), actual in zip(uses, shares)
        ]
        self.payments.append({
            "ref": item.ref, "at": item.at, "partner": item.partner,
            "currency": tender, "paid": paid, "base": base, "fee": item.fee,
            "realized": sum(record["realized"] for record in settlements),
            "applied": settlements,
        })
        self.entries.payment(party, item, settlements, base)
        return settlements

    def close(self, at: str, reopen: str = ""):
        result = self.balances(at)
        for row in result["items"]:
            if row["open"] and row["unrealized"]:
                invoice = self.claims[row["ref"]]
                self.entries.mark(at, invoice, row["unrealized"], reopen)
        self.statements.append({"at": at, "reopen": reopen, **result})
        return result

    def balances(self, at: str):
        items = [claim.statement(self.market, at) for claim in self.claims.values()]
        parties = defaultdict(Counter)
        regions = defaultdict(Counter)
        for row in items:
            partner = parties[row["partner"]]
            group = regions[row["store"], row["currency"], row["kind"]]
            for counter in (partner, group):
                for field in ("nominal", "open", "original", "carrying", "realized", "value", "unrealized"):
                    counter[field] += row[field]
                if row["days"]:
                    counter["overdue"] += row["open"]
                if row["open"]:
                    counter["outstanding"] += 1
        return {
            "items": items,
            "partners": [
                {"partner": key, "currency": self.partners[key].currency, **values}
                for key, values in sorted(parties.items())
            ],
            "summary": [
                {"store": store, "currency": currency, "kind": kind, **amounts}
                for (store, currency, kind), amounts in sorted(regions.items())
            ],
        }

    def act(self, action: str, **fields):
        handlers = {"issue": self.issue, "settle": self.settle, "period": self.close}
        return handlers[action](**fields)

    def report(self, at: str):
        return {
            "base": self.base,
            "at": at,
            **self.balances(at),
            "payments": self.payments,
            "notices": self.notices,
            "periods": self.statements,
            "journal": self.entries.summary(),
        }


def revalue(
    quotes: list[dict], partners: list[dict], events: list[dict], as_of: str,
    base: str = "CNY",
):
    ledger = CurrencyBook(base, quotes, partners)
    for event in events:
        if event["at"] <= as_of:
            ledger.act(**event)
    return ledger.report(as_of)


def aging_report(
    statement: dict, breaks: list[int] | None = None, group: str = "partner",
):
    edges = sorted(breaks or [0, 30, 60, 90])
    data = defaultdict(Counter)
    details = []
    for invoice in statement["items"]:
        if not invoice["open"]:
            continue
        days = invoice["days"]
        names = ["未逾期"]
        for left, right in zip(edges, edges[1:]):
            names.append(f"{left + 1}~{right}")
        names.append(f"{edges[-1] + 1}+")
        number = next((index for index, edge in enumerate(edges) if days <= edge), len(edges))
        bucket = names[number]
        key = invoice[group], invoice["kind"], invoice["currency"]
        row = data[key]
        row[bucket] += invoice["open"]
        row["balance"] += invoice["open"]
        row["base"] += invoice["value"]
        row["exposure"] += invoice["unrealized"]
        details.append({
            "ref": invoice["ref"], "partner": invoice["partner"],
            "days": days, "band": bucket, "amount": invoice["open"],
        })
    return {
        "lines": details,
        "groups": [
            {"group": name, "kind": kind, "currency": currency, **row}
            for (name, kind, currency), row in sorted(data.items())
        ],
    }


def cash_due(
    statement: dict, days: int, starting: str = "", holidays: list[str] | None = None,
):
    start = date.fromisoformat((starting or statement["at"])[:10])
    stop = start + timedelta(days=days)
    holidays = set(holidays or ())
    records = []
    daily = defaultdict(Counter)
    for item in statement["items"]:
        if item["open"] == 0:
            continue
        due = date.fromisoformat(item["due"][:10])
        scheduled = max(start, due)
        while scheduled.weekday() >= 5 or scheduled.isoformat() in holidays:
            scheduled += timedelta(days=1)
        if scheduled >= stop:
            continue
        sign = 1 if item["kind"] == "customer" else -1
        amount = item["open"] * sign
        base = item["value"] * sign
        key = scheduled.isoformat(), item["currency"]
        daily[key]["incoming"] += max(0, amount)
        daily[key]["outgoing"] += -min(0, amount)
        daily[key]["net"] += amount
        daily[key]["base"] += base
        records.append({
            "at": scheduled.isoformat(), "ref": item["ref"], "partner": item["partner"],
            "currency": item["currency"], "amount": amount, "base": base,
        })
    return {
        "from": start.isoformat(), "until": stop.isoformat(),
        "items": sorted(records, key=lambda row: (row["at"], row["currency"])),
        "daily": [{"day": day, "currency": code, **numbers} for (day, code), numbers in sorted(daily.items())],
    }
