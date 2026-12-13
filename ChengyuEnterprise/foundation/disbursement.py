"""供应商和联营柜应付款。核销次序由柜台库统一决定。"""

from __future__ import annotations

from collections import Counter, defaultdict
import ctypes as ct
from dataclasses import asdict, dataclass, field
from datetime import date
from enum import IntFlag
from typing import Iterable

from .abi import Amount, Record, RegisterError, Status, check, entry
from .periods import BankDays
from .sales_cube import nearest

Id = ct.c_int64
Small = ct.c_int32
Index = ct.c_size_t

KINDS = ("all", "goods", "retention", "cost", "service")
RESPONSE = ("posted", "unmatched", "partial", "held", "returned", "not_approved", "cancelled", "future")


class Mode(IntFlag):
    EARLY = 1
    COMPLETE = 2
    RETENTION = 4
    APPROVED = 8


class _Order(Record):
    _fields_ = [
        ("id", Id), ("party", Id), ("store", Id),
        ("currency", Small), ("kind", Small), ("issued", Small),
        ("due", Small), ("release", Small), ("stopped", Small),
        ("amount", Amount), ("carried", Amount), ("frozen", Amount),
    ]


class _Payment(Record):
    _fields_ = [
        ("party", Id), ("store", Id), ("intended", Id),
        ("currency", Small), ("kind", Small), ("value_day", Small), ("flags", Small),
        ("reverse", Index), ("gross", Amount),
    ]


class _Balance(Record):
    _fields_ = [
        ("paid", Amount), ("remaining", Amount), ("available", Amount),
        ("restricted", Amount), ("returned", Amount),
        ("closed", Small), ("delay", Small), ("ready", Small), ("touched", Small),
    ]


class _Remittance(Record):
    _fields_ = [
        ("processed", Amount), ("unused", Amount), ("returned", Amount),
        ("state", Small), ("assignments", Small),
    ]


class _Allocation(Record):
    _fields_ = [
        ("payment", Index), ("line", Index), ("origin", Index),
        ("assigned", Amount), ("left", Amount), ("reversed", Amount),
        ("cleared", Small), ("early", Small),
    ]


def _stamp(value: str):
    return date.fromisoformat(value).toordinal() if value else 0


def _display(ordinal: int):
    return date.fromordinal(ordinal).isoformat() if ordinal else ""


class Identifiers:
    def __init__(self):
        self.tables = defaultdict(dict)
        self.confirmations = {}

    def add(self, group: str, text: str):
        entries = self.tables[group]
        return entries.setdefault(text, len(entries) + 1) if text else 0

    def record(self, ref: str, index: int):
        if ref in self.confirmations:
            raise RegisterError(9, f"付款流水 {ref} 已登记")
        self.confirmations[ref] = index


@dataclass(frozen=True)
class Order:
    ref: str
    seller: str
    issued: str
    due: str
    amount: int
    store: str = ""
    currency: str = "CNY"
    kind: str = "goods"
    release: str = ""
    stopped: bool = False
    carried: int = 0
    frozen: int = 0
    counter: str = ""
    contract: str = ""
    account: str = ""
    source: str = ""
    memo: str = ""
    tags: list[str] = field(default_factory=list)

    def native(self, codes: Identifiers):
        return _Order(
            codes.add("document", self.ref), codes.add("seller", self.seller), codes.add("store", self.store),
            codes.add("currency", self.currency), KINDS.index(self.kind),
            _stamp(self.issued), _stamp(self.due), _stamp(self.release), self.stopped,
            self.amount, self.carried, self.frozen,
        )

    def result(self, value: _Balance, as_of: str):
        if not value.remaining:
            stage = "settled"
        elif self.stopped:
            stage = "stopped"
        elif self.release and self.release > as_of:
            stage = "pledged"
        elif self.due > as_of:
            stage = "future"
        elif value.available:
            stage = "available"
        else:
            stage = "disputed"
        return {
            **asdict(self), **value.as_dict(),
            "ready": bool(value.ready), "touched": bool(value.touched),
            "closed": _display(value.closed), "maturity": max(self.due, self.release),
            "stage": stage, "overdue": value.available if value.delay else 0,
        }


@dataclass(frozen=True)
class Remittance:
    ref: str
    seller: str
    at: str
    amount: int
    currency: str = "CNY"
    store: str = ""
    kind: str = "all"
    target: str = ""
    reverse: str = ""
    early: bool = False
    whole: bool = False
    reserves: bool = False
    approved: bool = True
    account: str = ""
    bank: str = ""
    channel: str = "bank"
    memo: str = ""

    @property
    def flags(self):
        options = Mode(0)
        if self.early:
            options |= Mode.EARLY
        if self.whole:
            options |= Mode.COMPLETE
        if self.reserves or self.kind == "retention":
            options |= Mode.RETENTION
        if self.approved:
            options |= Mode.APPROVED
        return int(options)

    def native(self, codes: Identifiers):
        target = codes.add("document", self.target)
        prior = codes.confirmations.get(self.reverse, 0)
        if self.reverse and not prior:
            target = -1
        return _Payment(
            codes.add("seller", self.seller), codes.add("store", self.store), target,
            codes.add("currency", self.currency), KINDS.index(self.kind),
            _stamp(self.at), self.flags, prior, self.amount,
        )

    def result(self, value: _Remittance):
        net = value.processed - value.returned
        return {
            **asdict(self), **value.as_dict(),
            "state": RESPONSE[value.state],
            "posted": -value.processed if self.reverse else value.processed,
            "effective": 0 if self.reverse else net,
        }


class PaymentBook:
    def __init__(self, claims: Iterable[Order], settlements: Iterable[Remittance], as_of: str):
        self.orders = list(claims)
        self.payments = list(settlements)
        self.as_of = as_of
        self.assignments = []
        self.movements = []
        self.accounts = []
        self.unused = []

    def submit(self):
        codes = Identifiers()
        for index, note in enumerate(self.payments, 1):
            codes.record(note.ref, index)
        claims = (_Order * len(self.orders))(*(row.native(codes) for row in self.orders))
        posted = (_Payment * len(self.payments))(*(note.native(codes) for note in self.payments))
        apply = entry(
            "cy_apply_payments", Status, Small, ct.POINTER(_Order), Index, ct.POINTER(_Payment), Index,
            ct.POINTER(_Balance), ct.POINTER(_Remittance), ct.POINTER(_Allocation), Index, ct.POINTER(Index),
        )
        balances = (_Balance * len(claims))()
        received = (_Remittance * len(posted))()
        batch = (_stamp(self.as_of), claims, len(claims), posted, len(posted), balances, received)
        total = Index()
        check(apply(*batch, None, 0, ct.byref(total)))
        applied = (_Allocation * total.value)()
        if total.value:
            check(apply(*batch, applied, len(applied), ct.byref(total)))
        self.accounts = [entry.result(row, self.as_of) for entry, row in zip(self.orders, balances)]
        self.movements = [entry.result(row) for entry, row in zip(self.payments, received)]
        for allocation in applied:
            payment = self.payments[allocation.payment]
            account = self.orders[allocation.line]
            self.assignments.append({
                "order": account.ref, "seller": account.seller, "store": account.store,
                "kind": account.kind, "counter": account.counter, "currency": account.currency,
                "payment": payment.ref, "date": _display(allocation.cleared),
                "applied": allocation.assigned, "outstanding": allocation.left,
                "earlier": bool(allocation.early), "returned": allocation.reversed,
                "original": self.payments[allocation.origin - 1].ref if allocation.origin else "",
            })
        for row in self.movements:
            if row["unused"] and row["state"] != "future":
                self.unused.append({
                    "payment": row["ref"], "seller": row["seller"], "currency": row["currency"],
                    "at": row["at"], "amount": row["unused"], "state": row["state"],
                })

    def summarize(self):
        positions = defaultdict(Counter)
        paid = defaultdict(Counter)
        references = Counter()
        for row in self.accounts:
            scope = (row["seller"], row["currency"])
            position = positions[scope]
            for key in ("amount", "carried", "paid", "remaining", "restricted", "available", "overdue"):
                position[key] += row[key]
            if row["kind"] == "retention":
                position["in_reserve"] += row["remaining"]
            position["documents"] += 1
            position["outstanding"] += int(bool(row["remaining"]))
            position["frozen"] += row["frozen"]
            references[row["stage"]] += 1
        for transaction in self.movements:
            if transaction["state"] == "future":
                continue
            currency = transaction["currency"]
            merchant = transaction["seller"]
            position = positions[merchant, currency]
            position["transfers"] += transaction["posted"]
            position["unassigned"] += transaction["unused"]
            group = paid[transaction["at"], currency]
            group["payments"] += 1
            group["sent"] += transaction["processed"] if not transaction["reverse"] else 0
            group["returned"] += transaction["processed"] if transaction["reverse"] else 0
            group["applied"] += transaction["posted"]
        sellers = []
        for (seller, currency), values in sorted(positions.items()):
            check_amount = values["amount"] - values["carried"] - values["transfers"]
            sellers.append({
                "seller": seller, "currency": currency, **values,
                "expected": check_amount, "difference": values["remaining"] - check_amount,
            })
        return {
            "as_of": self.as_of, "items": self.accounts, "payments": self.movements,
            "assignments": self.assignments, "unassigned": self.unused,
            "sellers": sellers, "status": dict(references),
            "by_day": [
                {"day": day, "currency": currency, **values}
                for (day, currency), values in sorted(paid.items())
            ],
        }


def apply_payments(orders: list[dict], payments: list[dict], as_of: str):
    """按资金实际入账日期依次核销，允许一笔付款覆盖多张应付单或按原回单退汇。"""
    present = [row for row in orders if row["issued"] <= as_of]
    ledger = PaymentBook(
        (Order(**row) for row in present), (Remittance(**item) for item in payments), as_of,
    )
    ledger.submit()
    return ledger.summarize()


def vendor_aging(
    statement: dict, by: str = "seller", ends: list[int] | None = None, include_frozen: bool = False,
):
    bands = ends or [7, 15, 30, 60, 90]
    totals = defaultdict(Counter)
    items = []
    for row in statement["items"]:
        if not row["remaining"]:
            continue
        amount = row["remaining"] if include_frozen else row["available"]
        waiting = row["remaining"] - amount
        name = row[by]
        values = totals[name, row["currency"]]
        values["balance"] += row["remaining"]
        values["pending"] += waiting
        values["mature"] += amount
        age = row["delay"]
        if not amount:
            bucket = "pending"
        elif not age:
            bucket = "current"
        else:
            category = next((stop for stop in bands if age <= stop), 0)
            bucket = "up_to_" + str(category) if category else "after_" + str(bands[-1])
        if amount:
            values[bucket] += amount
        items.append({
            "ref": row["ref"], by: name, "currency": row["currency"],
            "age": age, "band": bucket, "maturity": row["maturity"],
            "amount": amount, "pending": waiting, "balance": row["remaining"],
        })
    return {
        "as_of": statement["as_of"], "by": by, "bands": bands, "items": items,
        "groups": [{by: key, "currency": currency, **value} for (key, currency), value in sorted(totals.items())],
    }


@dataclass(frozen=True)
class Channel:
    bank: str
    currency: str
    account: str
    available: int
    fixed: int = 0
    fee_bp: int = 0
    minimum: int = 0
    maximum: int = 0
    reserve: int = 0
    min_pay: int = 1
    max_pay: int = 0
    stores: list[str] = field(default_factory=list)
    sellers: list[str] = field(default_factory=list)
    delay: int = 0
    urgent: bool = False
    limit: int = 0

    def serves(self, item: dict):
        if item["currency"] != self.currency:
            return False
        if self.stores and item["store"] not in self.stores:
            return False
        if self.sellers and item["seller"] not in self.sellers:
            return False
        return True

    def fee(self, amount: int):
        if not amount:
            return 0
        charged = self.fixed + nearest(amount * self.fee_bp, 10000)
        if self.maximum:
            charged = min(charged, self.maximum)
        return max(self.minimum, charged)


class Teller:
    def __init__(self, channel: Channel, posted: str, calendar: BankDays):
        self.terms = channel
        self.arrival = calendar.settle(posted, channel.delay, True)
        self.balance = channel.available
        self.pending = []
        self.fees = 0
        self.paid = 0

    def upper(self, request: int):
        if self.terms.limit and len(self.pending) >= self.terms.limit:
            return 0
        room = max(0, self.balance - self.terms.reserve)
        if self.terms.max_pay:
            request = min(request, self.terms.max_pay)
        lower, upper = 0, min(request, room)
        while lower < upper:
            test = (lower + upper + 1) // 2
            required = test + self.terms.fee(test)
            if required <= room:
                lower = test
            else:
                upper = test - 1
        return lower if lower >= self.terms.min_pay else 0

    def offer(self, item: dict, remaining: int, partial: bool):
        if not self.terms.serves(item):
            return None
        amount = self.upper(remaining)
        if not amount or amount < remaining and not partial:
            return None
        fee = self.terms.fee(amount)
        return {
            "bank": self.terms.bank, "account": self.terms.account, "amount": amount,
            "arrival": self.arrival, "fee": fee, "cost": amount + fee,
            "urgent": self.terms.urgent,
        }

    def register(self, ref: str, item: dict, proposal: dict):
        self.balance -= proposal["cost"]
        self.paid += proposal["amount"]
        self.fees += proposal["fee"]
        transfer = {
            **proposal, "ref": ref, "order": item["ref"], "seller": item["seller"],
            "currency": item["currency"], "recipient": item["account"],
            "store": item["store"], "contract": item["contract"],
        }
        self.pending.append(transfer)
        return transfer

    def close(self):
        return {
            "bank": self.terms.bank, "currency": self.terms.currency, "account": self.terms.account,
            "starting": self.terms.available, "reserve": self.terms.reserve, "payment": self.paid,
            "fees": self.fees, "remaining": self.balance, "count": len(self.pending),
        }


def propose_transfers(
    statement: dict, channels: list[dict], reference: str, partial: bool = True,
    remitting: str = "", calendar: dict | None = None, urgent_days: int = 30,
):
    """按账龄和账户余额试排付款。手续费从付款账户另扣，单张回单只指向一项应付。"""
    day = remitting or statement["as_of"]
    hours = BankDays(**calendar or {})
    tellers = [Teller(Channel(**row), day, hours) for row in channels]
    pending = []
    vouchers = []
    for row in sorted(statement["items"], key=lambda row: (row["maturity"], row["issued"], row["ref"])):
        left = row["available"]
        start = left
        while left:
            offers = []
            for index, cashier in enumerate(tellers):
                quote = cashier.offer(row, left, partial)
                if quote is None:
                    continue
                late = row["delay"] >= urgent_days
                priority = int(late and not quote["urgent"])
                first = quote["arrival"] if late else quote["fee"]
                second = quote["fee"] if late else quote["arrival"]
                score = priority, -quote["amount"], first, second, index
                offers.append((score, cashier, quote))
            if not offers:
                break
            _, desk, quote = min(offers, key=lambda option: option[0])
            ref = f"{reference}-{len(vouchers) + 1:04d}"
            vouchers.append(desk.register(ref, row, quote))
            left -= quote["amount"]
        if left:
            pending.append({
                "ref": row["ref"], "seller": row["seller"], "currency": row["currency"],
                "available": start, "requested": start - left, "deferred": left,
            })
    summary = defaultdict(Counter)
    for row in vouchers:
        summary[row["currency"]].update(
            amount=row["amount"], fee=row["fee"], outgoing=row["cost"], slips=1,
        )
    return {
        "day": day, "reference": reference, "vouchers": vouchers,
        "tellers": [desk.close() for desk in tellers], "pending": pending,
        "totals": [{"currency": key, **values} for key, values in summary.items()],
    }
