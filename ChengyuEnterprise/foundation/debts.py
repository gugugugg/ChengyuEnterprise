"""单位挂账、收款核销与账龄通知。"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta

from .abi import RegisterError
from .periods import BankDays


@dataclass(frozen=True)
class Terms:
    days: int = 30
    monthly_day: int | None = None
    months: int = 1
    bank_days: bool = False
    grace: int = 0
    discount_days: int = 0
    discount_bp: int = 0
    limit: int = 0
    late_bp: int = 0
    annual_days: int = 365

    def due(self, issued: str, calendar: BankDays):
        if self.monthly_day is not None:
            return calendar.by_month(issued, self.months, self.monthly_day)
        return calendar.settle(issued, self.days, self.bank_days)


@dataclass
class OpenItem:
    ref: str
    customer: str
    issued: str
    amount: int
    currency: str = "CNY"
    store: str = ""
    invoice: str = ""
    due: str = ""
    disputed: int = 0
    paid: int = 0
    rebate: int = 0
    waived: int = 0

    @property
    def balance(self) -> int:
        return self.amount - self.paid - self.rebate - self.waived

    @property
    def payable(self) -> int:
        return max(0, self.balance - self.disputed)

    @property
    def key(self):
        return self.customer, self.currency

    def early_payment(self, as_of: str, terms: Terms) -> int:
        if self.balance != self.amount or self.disputed or terms.discount_bp == 0:
            return 0
        interval = (date.fromisoformat(as_of) - date.fromisoformat(self.issued)).days
        if interval > terms.discount_days:
            return 0
        return (self.amount * terms.discount_bp + 5000) // 10000

    def age(self, as_of: str, terms: Terms) -> int:
        since = date.fromisoformat(as_of) - date.fromisoformat(self.due)
        return max(0, since.days - terms.grace)

    def interest(self, as_of: str, terms: Terms):
        outstanding = self.payable
        overdue = self.age(as_of, terms)
        numer = outstanding * terms.late_bp * overdue
        denom = terms.annual_days * 10000
        return (numer + denom // 2) // denom

    def report(self, as_of: str, terms: Terms):
        return {
            "ref": self.ref,
            "store": self.store,
            "invoice": self.invoice,
            "customer": self.customer,
            "currency": self.currency,
            "issued": self.issued,
            "due": self.due,
            "original": self.amount,
            "paid": self.paid,
            "rebate": self.rebate,
            "waived": self.waived,
            "disputed": self.disputed,
            "balance": self.balance,
            "payable": self.payable,
            "days_late": self.age(as_of, terms),
            "interest": self.interest(as_of, terms),
        }


@dataclass(frozen=True)
class Remittance:
    number: str
    customer: str
    posted: str
    amount: int
    currency: str = "CNY"
    allocation: tuple[str, ...] = ()
    spend_credit: bool = False

    @property
    def key(self):
        return self.customer, self.currency


class Receivables:
    def __init__(self, customers: dict[str, Terms], calendar: BankDays):
        self.calendar = calendar
        self.customers = customers
        self.items = {}
        self.applications = []
        self.unapplied = Counter()
        self.adjustments = []

    def register(self, item: OpenItem):
        terms = self.customers[item.customer]
        if not item.due:
            item.due = terms.due(item.issued, self.calendar)
        if item.ref in self.items:
            raise RegisterError(9, "重复的挂账凭证")
        self.items[item.ref] = item

    def _eligible(self, remittance: Remittance):
        if remittance.allocation:
            selection = [self.items[ref] for ref in remittance.allocation]
        else:
            selection = sorted(self.items.values(), key=lambda row: (row.due, row.issued, row.ref))
        return [
            item for item in selection
            if item.key == remittance.key and item.issued <= remittance.posted and item.payable
        ]

    def collect(self, remittance: Remittance):
        amount = remittance.amount
        target = remittance.key
        terms = self.customers[remittance.customer]
        advance = 0
        if remittance.spend_credit:
            advance = self.unapplied[target]
            amount += advance
            self.unapplied[target] = 0
        lines = []
        for item in self._eligible(remittance):
            if not amount:
                break
            rebate = item.early_payment(remittance.posted, terms)
            if amount < item.payable - rebate:
                rebate = 0
            transferred = min(amount, item.payable - rebate)
            amount -= transferred
            item.paid += transferred
            item.rebate += rebate
            lines.append({
                "ref": item.ref,
                "payment": transferred,
                "rebate": rebate,
                "remaining": item.balance,
            })
        self.unapplied[target] += amount
        self.applications.append({
            "number": remittance.number,
            "posted": remittance.posted,
            "customer": remittance.customer,
            "currency": remittance.currency,
            "amount": remittance.amount,
            "advance": advance,
            "credited": amount,
            "applied": lines,
        })

    def amend(self, ref: str, amount: int, posted: str, reason: str, kind: str):
        item = self.items[ref]
        if kind == "dispute":
            if amount > item.payable:
                raise RegisterError(7, "争议金额超出可核销余额")
            item.disputed += amount
        elif kind == "resolve":
            if amount > item.disputed:
                raise RegisterError(7, "解除金额超出争议额")
            item.disputed -= amount
        elif kind == "waive":
            if amount > item.payable:
                raise RegisterError(7, "核销金额超出可核销余额")
            item.waived += amount
        else:
            raise RegisterError(3, "未知往来调整类别")
        self.adjustments.append({
            "posted": posted,
            "ref": ref,
            "kind": kind,
            "reason": reason,
            "amount": amount,
            "balance": item.balance,
        })

    def ageing(self, as_of: str, cutoffs: list[int]):
        details = []
        accounts = defaultdict(Counter)
        for item in sorted(self.items.values(), key=lambda t: (t.key, t.due, t.ref)):
            if item.issued > as_of:
                continue
            terms = self.customers[item.customer]
            record = item.report(as_of, terms)
            days = record["days_late"]
            if days == 0:
                bucket = "current"
            else:
                lower = 1
                bucket = f"over_{cutoffs[-1]}"
                for threshold in cutoffs:
                    if days <= threshold:
                        bucket = f"{lower}_{threshold}"
                        break
                    lower = threshold + 1
            record["bucket"] = bucket
            details.append(record)
            summary = accounts[item.key]
            summary["balance"] += item.balance
            summary["disputed"] += item.disputed
            summary["interest"] += record["interest"]
            summary[bucket] += item.payable
            if days > 0:
                summary["overdue"] += item.payable
        for key, amount in self.unapplied.items():
            accounts[key]["advance"] += amount

        summaries = []
        for (customer, currency), data in sorted(accounts.items()):
            terms = self.customers[customer]
            exposure = data["balance"] - data["advance"]
            headroom = max(0, terms.limit - exposure) if terms.limit else None
            summaries.append({
                "customer": customer,
                "currency": currency,
                **dict(data),
                "exposure": exposure,
                "limit": terms.limit,
                "headroom": headroom,
            })
        return {"items": details, "balances": summaries}


def collect_terms(
    customers: dict[str, dict],
    invoices: list[dict],
    events: list[dict],
    as_of: str,
    calendar: dict | None = None,
    cutoffs: list[int] | None = None,
):
    credit = {customer: Terms(**terms) for customer, terms in customers.items()}
    book = Receivables(credit, BankDays(**(calendar or {})))
    for line in invoices:
        book.register(OpenItem(**line))
    for event in sorted(events, key=lambda each: each["posted"]):
        if event["posted"] > as_of:
            continue
        if "kind" in event:
            book.amend(**event)
        else:
            book.collect(Remittance(**event))
    return {
        "receipts": book.applications,
        "adjustments": book.adjustments,
        **book.ageing(as_of, cutoffs or [30, 60, 90, 180]),
    }
