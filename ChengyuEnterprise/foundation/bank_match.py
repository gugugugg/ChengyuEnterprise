"""收款渠道的流水核对、批结及到账台账。"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from itertools import groupby
from typing import Iterable

from .abi import RegisterError
from .periods import BankDays, trading_day


def _amount(value: int, rate: int) -> int:
    share = (abs(value) * rate + 5000) // 10000
    return share if value >= 0 else -share


@dataclass(frozen=True)
class Payment:
    ref: str
    store: str
    channel: str
    stamp: str
    gross: int
    trace: str = ""
    terminal: str = ""
    merchant: str = ""
    currency: str = "CNY"
    batch: str = ""
    original: str = ""
    operation: str = "sale"
    exempt: bool = False

    @property
    def amount(self):
        if self.operation in ("refund", "chargeback", "void"):
            return -self.gross
        return self.gross

    @property
    def when(self):
        return datetime.fromisoformat(self.stamp)

    @property
    def party(self):
        return self.channel, self.merchant or self.store, self.currency

    def receipt(self):
        return {
            "ref": self.ref,
            "trace": self.trace,
            "merchant": self.merchant,
            "store": self.store,
            "terminal": self.terminal,
            "stamp": self.stamp,
            "operation": self.operation,
            "gross": self.amount,
            "channel": self.channel,
        }


@dataclass(frozen=True)
class BankLine:
    serial: str
    day: str
    channel: str
    merchant: str
    gross: int
    posted: int
    currency: str = "CNY"
    trace: str = ""
    reference: str = ""
    fee: int | None = None
    batch: str = ""
    terminal: str = ""

    @property
    def party(self):
        return self.channel, self.merchant, self.currency

    @property
    def service(self):
        return self.gross - self.posted if self.fee is None else self.fee

    def summary(self):
        return {
            "serial": self.serial,
            "day": self.day,
            "channel": self.channel,
            "merchant": self.merchant,
            "reference": self.reference,
            "gross": self.gross,
            "posted": self.posted,
            "fee": self.service,
        }


@dataclass(frozen=True)
class ServiceTerms:
    rate_bp: int = 0
    minimum: int = 0
    cap: int = 0
    fixed: int = 0
    refund_fees: bool = True
    bank_days: bool = True
    delay: int = 1
    opening: str = "00:00"
    net_batch: bool = False
    reserve_bp: int = 0
    release_days: int = 0

    def fee(self, amount: int, refund: bool = False):
        if refund and not self.refund_fees:
            return 0
        result = _amount(abs(amount), self.rate_bp) + self.fixed
        if result:
            result = max(result, self.minimum)
        if self.cap:
            result = min(result, self.cap)
        return -result if amount < 0 else result

    def payment(self, row: Payment) -> int:
        if row.exempt or row.operation == "void":
            return 0
        return self.fee(row.amount, row.operation in ("refund", "chargeback"))

    def settlement(self, rows: list[Payment]):
        if self.net_batch:
            net = sum(item.amount for item in rows if not item.exempt and item.operation != "void")
            return self.fee(net, net < 0)
        return sum(self.payment(row) for row in rows)


@dataclass(frozen=True)
class Statement:
    batch: str
    day: str
    due: str
    release_day: str
    rows: list[Payment]
    gross: int
    fee: int
    reserve: int

    @property
    def party(self):
        return self.rows[0].party

    @property
    def transfer(self):
        return self.gross - self.fee - self.reserve

    def describe(self):
        channel, merchant, currency = self.party
        return {
            "batch": self.batch,
            "day": self.day,
            "due": self.due,
            "release_day": self.release_day,
            "channel": channel,
            "merchant": merchant,
            "currency": currency,
            "count": len(self.rows),
            "transactions": [row.ref for row in self.rows],
            "gross": self.gross,
            "fee": self.fee,
            "reserve": self.reserve,
            "transfer": self.transfer,
        }


class Clearing:
    def __init__(self, terms: dict[str, ServiceTerms], bank: BankDays):
        self.terms = terms
        self.bank = bank

    def statement(self, rows: list[Payment], day: str, batch: str) -> Statement:
        agreement = self.terms[rows[0].channel]
        due = self.bank.settle(day, agreement.delay, agreement.bank_days)
        release_day = self.bank.settle(due, agreement.release_days, False)
        collected = sum(item.amount for item in rows)
        fee = agreement.settlement(rows)
        held = _amount(max(0, collected - fee), agreement.reserve_bp)
        return Statement(batch, day, due, release_day, rows, collected, fee, held)

    def batches(self, documents: Iterable[Payment]):
        grouped = defaultdict(list)
        for row in documents:
            agreement = self.terms[row.channel]
            day = trading_day(row.stamp, agreement.opening)
            grouped[(row.party, row.batch, day)].append(row)
        return [
            self.statement(entries, day, batch)
            for (_, batch, day), entries in sorted(grouped.items())
        ]

    def due_register(self, batches: list[Statement]) -> list[dict]:
        register = defaultdict(Counter)
        for batch in batches:
            channel, merchant, currency = batch.party
            key = (batch.due, channel, merchant, currency)
            register[key]["paid"] += batch.transfer
            register[key]["gross"] += batch.gross
            register[key]["fees"] += batch.fee
            register[key]["held"] += batch.reserve
            if batch.reserve:
                release = (batch.release_day, channel, merchant, currency)
                register[release]["paid"] += batch.reserve
                register[release]["released"] += batch.reserve

        return [
            {
                "due": day,
                "channel": channel,
                "merchant": merchant,
                "currency": currency,
                "gross": row["gross"],
                "fees": row["fees"],
                "held": row["held"],
                "released": row["released"],
                "paid": row["paid"],
            }
            for (day, channel, merchant, currency), row in sorted(register.items())
        ]


class Reconciliation:
    def __init__(
        self,
        clearing: Clearing,
        payments: list[Payment],
        statement: list[BankLine],
        tolerance: int = 0,
        day_slack: int = 3,
    ):
        self.clearing = clearing
        self.payments = payments
        self.banks = statement
        self.tolerance = tolerance
        self.day_slack = day_slack
        self.unpaired = set(range(len(self.payments)))
        self.waiting = set(range(len(self.banks)))
        self.matched = []
        self.many = []

    def _available(self, line: BankLine):
        for index in sorted(self.unpaired):
            payment = self.payments[index]
            if payment.party != line.party:
                continue
            if line.terminal and line.terminal != payment.terminal:
                continue
            yield index, payment

    def _accept(self, line_no: int, positions: list[int], match: str):
        line = self.banks[line_no]
        payments = [self.payments[i] for i in positions]
        agreement = self.clearing.terms[line.channel]
        expected = sum(item.amount for item in payments)
        charges = agreement.settlement(payments)
        gross_delta = line.gross - expected
        fee_delta = line.service - charges
        transfer_delta = line.posted - (expected - charges)
        accepted = all(
            abs(delta) <= self.tolerance
            for delta in (gross_delta, fee_delta, transfer_delta)
        )
        self.matched.append({
            "serial": line.serial,
            "channel": line.channel,
            "currency": line.currency,
            "references": [payment.ref for payment in payments],
            "gross": expected,
            "fee": charges,
            "net": expected - charges,
            "bank_gross": line.gross,
            "bank_fee": line.service,
            "bank_net": line.posted,
            "gross_difference": gross_delta,
            "fee_difference": fee_delta,
            "transfer_difference": transfer_delta,
            "status": "settled" if accepted else "check",
            "matched_by": match,
        })
        self.unpaired.difference_update(positions)
        self.waiting.remove(line_no)

    def _single(self, bank_index: int, positions: list[int], source: str):
        if len(positions) == 1:
            self._accept(bank_index, positions, source)
        elif positions:
            bank = self.banks[bank_index]
            exact = [i for i in positions if self.payments[i].amount == bank.gross]
            if len(exact) == 1:
                self._accept(bank_index, exact, source + "_amount")
            else:
                self.many.append({
                    "serial": bank.serial,
                    "references": [self.payments[i].ref for i in positions],
                    "type": source,
                })

    def by_reference(self):
        for index in sorted(self.waiting):
            line = self.banks[index]
            if not line.reference:
                continue
            positions = [
                i for i, row in self._available(line)
                if row.ref == line.reference
            ]
            self._single(index, positions, "reference")

    def by_trace(self):
        for index in sorted(self.waiting):
            line = self.banks[index]
            if not line.trace:
                continue
            positions = [
                i for i, row in self._available(line)
                if row.trace == line.trace
            ]
            self._single(index, positions, "trace")

    def by_batch(self):
        for index in sorted(self.waiting):
            line = self.banks[index]
            if not line.batch:
                continue
            positions = [
                i for i, row in self._available(line)
                if row.batch == line.batch
            ]
            if positions:
                self._accept(index, positions, "batch")

    def by_due_amount(self):
        for index in sorted(self.waiting):
            line = self.banks[index]
            if line.trace or line.batch or line.reference:
                continue
            agreement = self.clearing.terms[line.channel]
            bank_date = date.fromisoformat(line.day)
            positions = []
            for i, payment in self._available(line):
                if line.gross != payment.amount:
                    continue
                business_day = trading_day(payment.stamp, agreement.opening)
                due = self.clearing.bank.settle(business_day, agreement.delay, agreement.bank_days)
                difference = abs((bank_date - date.fromisoformat(due)).days)
                if difference <= self.day_slack:
                    positions.append(i)
            self._single(index, positions, "due_amount")

    def reconcile(self) -> dict:
        self.by_reference()
        self.by_trace()
        self.by_batch()
        self.by_due_amount()
        grouped = defaultdict(Counter)
        for row in self.matched:
            counter = grouped[row["currency"]]
            counter[row["status"]] += 1
            counter["gross"] += row["gross"]
            counter["net"] += row["net"]
            counter["transferred"] += row["bank_net"]
            counter["difference"] += row["transfer_difference"]
        return {
            "matched": self.matched,
            "unpaid": [self.payments[i].receipt() for i in sorted(self.unpaired)],
            "unidentified": [self.banks[i].summary() for i in sorted(self.waiting)],
            "ambiguous": self.many,
            "currencies": {currency: dict(row) for currency, row in grouped.items()},
        }


def bank_clear(
    payments: list[dict],
    terms: dict[str, dict],
    statement: list[dict] | None = None,
    calendar: dict | None = None,
    tolerance: int = 0,
    day_slack: int = 3,
) -> dict:
    transactions = [Payment(**item) for item in payments]
    outlets = {key: ServiceTerms(**row) for key, row in terms.items()}
    clearing = Clearing(outlets, BankDays(**(calendar or {})))
    batches = clearing.batches(transactions)
    payment_register = {
        "batches": [batch.describe() for batch in batches],
        "due": clearing.due_register(batches),
    }
    if statement is not None:
        matcher = Reconciliation(
            clearing, transactions, [BankLine(**row) for row in statement], tolerance, day_slack
        )
        payment_register["reconciliation"] = matcher.reconcile()
    return payment_register
