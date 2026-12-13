"""服务中心退换、跨店转送、原路退还和处理单管理。"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from enum import Enum

from .abi import RegisterError
from .periods import BankDays
from .returns import credit_note, refund_amount, route


class Handling(str, Enum):
    UNUSED = "unopened"
    RESALE = "resalable"
    DAMAGED = "damaged"
    FAILED = "fault"
    SPOILT = "spoilt"
    SHIPPING = "wrong_delivery"


@dataclass(frozen=True)
class ReturnPolicy:
    ordinary_days: int = 7
    fault_days: int = 30
    exchange_days: int = 15
    delivery_basis: bool = True
    allow_opened: bool = False
    allow_other_store: bool = False
    inspect_fault: bool = False
    no_reason: bool = True
    package_required: bool = False
    serial_required: bool = False
    deduction_bp: int = 0
    freight_threshold: int = 0
    freight_charge: int = 0
    restock_location: str = "service"
    repair_location: str = "inspection"

    def window(self, reason: Handling, exchange: bool):
        if reason in (Handling.FAILED, Handling.SHIPPING, Handling.SPOILT):
            return self.fault_days
        return self.exchange_days if exchange else self.ordinary_days

    def refund_cost(self, original: int, reason: Handling) -> int:
        if self.deduction_bp and reason in (Handling.RESALE, Handling.DAMAGED):
            return (original * self.deduction_bp + 5000) // 10000
        return 0


@dataclass(frozen=True)
class SaleLine:
    sku: str
    line: int
    qty_milli: int
    gross: int
    group: str = "general"
    name: str = ""
    discount: int = 0
    voucher: int = 0
    tax: int = 0
    deposit: int = 0
    points: int = 0
    returned_milli: int = 0
    gift_of: int = 0
    serials: tuple[str, ...] = ()
    delivered: str = ""

    @property
    def price_paid(self) -> int:
        return self.gross - self.discount - self.voucher

    def original(self, prior: int):
        return {
            "line": self.line,
            "sku": self.sku,
            "qty_milli": self.qty_milli,
            "gross": self.gross,
            "discount": self.discount,
            "voucher": self.voucher,
            "tax": self.tax,
            "deposit": self.deposit,
            "points": self.points,
            "returned_milli": prior,
        }


@dataclass(frozen=True)
class PaymentPart:
    ref: str
    method: str
    amount: int
    change: int = 0
    refunded: int = 0
    held: int = 0
    delay: int = 0
    bank_days: bool = False
    sequence: int = 0

    def as_payment(self, credited: int, default_sequence: int) -> dict:
        return {
            "ref": self.ref,
            "method": self.method,
            "amount": self.amount,
            "change": self.change,
            "refunded": self.refunded + credited,
            "held": self.held,
            "sequence": self.sequence or default_sequence,
        }


@dataclass(frozen=True)
class Ticket:
    ref: str
    store: str
    sold: str
    lines: dict[int, SaleLine]
    payments: dict[str, PaymentPart]
    member: str = ""
    delivery_paid: int = 0
    original_freight: int = 0
    free_over: int = 0
    delivered: str = ""
    currency: str = "CNY"

    @classmethod
    def from_document(cls, raw):
        parts = dict(raw)
        parts["lines"] = {row["line"]: SaleLine(**row) for row in raw["lines"]}
        parts["payments"] = {row["ref"]: PaymentPart(**row) for row in raw["payments"]}
        return cls(**parts)

    @property
    def paid_goods(self) -> int:
        return sum(line.price_paid for line in self.lines.values())


@dataclass(frozen=True)
class RequestItem:
    line: int
    qty_milli: int
    reason: str = "unopened"
    packaging: int | None = None
    serials: tuple[str, ...] = ()
    exchange_for: str = ""
    replacement: int = 0
    replacement_tax: int = 0
    inspection: str = ""
    condition: str = ""
    approved_by: str = ""

    @property
    def issue(self):
        return Handling(self.reason)

    @property
    def pack_units(self):
        return self.qty_milli if self.packaging is None else self.packaging

    @property
    def exchange(self):
        return bool(self.exchange_for)


class CaseBook:
    def __init__(
        self, ticket: Ticket, terms: dict[str, ReturnPolicy], calendar: BankDays,
        strategy: str = "original_proportion",
    ):
        self.ticket = ticket
        self.rules = terms
        self.calendar = calendar
        self.strategy = strategy
        self.returned = Counter({number: row.returned_milli for number, row in ticket.lines.items()})
        self.delivered = Counter()
        self.serials = set()
        self.tenders = Counter()
        self.transfers = []
        self.movements = []
        self.file = {}
        self.fee_recovered = 0
        self.fee_released = 0
        self.credits = 0

    def terms(self, line: SaleLine):
        if line.group in self.rules:
            return self.rules[line.group]
        return self.rules.get("general", ReturnPolicy())

    def assess(self, customer: RequestItem, at: str, store: str):
        if customer.line not in self.ticket.lines:
            return {"line": customer.line, "decision": "unknown_line"}
        product = self.ticket.lines[customer.line]
        terms = self.terms(product)
        prior = self.returned[customer.line]
        remaining = product.qty_milli - prior
        delivery = product.delivered or self.ticket.delivered
        origin = delivery if terms.delivery_basis and delivery else self.ticket.sold
        purchase = date.fromisoformat(origin)
        submitted = date.fromisoformat(at)
        window = terms.window(customer.issue, customer.exchange)
        deadline = purchase + timedelta(days=window)

        decision = "approved"
        if customer.qty_milli <= 0 or customer.qty_milli > remaining:
            decision = "quantity"
        elif submitted < purchase:
            decision = "not_received"
        elif submitted > deadline and not customer.approved_by:
            decision = "outside_period"
        elif store != self.ticket.store and not terms.allow_other_store:
            decision = "store"
        elif customer.issue == Handling.UNUSED and not terms.no_reason and not customer.exchange:
            decision = "reason"
        elif customer.issue in (Handling.RESALE, Handling.DAMAGED) and not terms.allow_opened:
            decision = "opened"
        elif terms.package_required and customer.pack_units < customer.qty_milli:
            decision = "packaging"
        elif terms.serial_required and not self._serial_check(product, customer):
            decision = "serial"
        elif customer.issue == Handling.FAILED and terms.inspect_fault:
            if customer.inspection != "passed":
                decision = "review"
        line = {
            "line": customer.line,
            "sku": product.sku,
            "decision": decision,
            "deadline": deadline.isoformat(),
            "available": remaining,
            "reason": customer.reason,
        }
        if decision == "approved":
            gross = refund_amount(product.price_paid, product.qty_milli, prior, customer.qty_milli)
            line["deduction"] = terms.refund_cost(gross, customer.issue)
        return line

    def _serial_check(self, product: SaleLine, customer: RequestItem):
        ids = set(customer.serials)
        if len(ids) * 1000 != customer.qty_milli:
            return False
        if not ids.issubset(product.serials):
            return False
        return not ids.intersection(self.serials)

    def available_payments(self):
        return [
            part.as_payment(self.tenders[reference], index)
            for index, (reference, part) in enumerate(self.ticket.payments.items(), 1)
        ]

    def _gifts(self, parts: list[RequestItem]):
        counts = Counter(self.returned)
        for line in parts:
            counts[line.line] += line.qty_milli
        due = []
        for item in self.ticket.lines.values():
            if not item.gift_of:
                continue
            principal = self.ticket.lines[item.gift_of]
            if counts[item.gift_of] == principal.qty_milli and counts[item.line] < item.qty_milli:
                due.append({
                    "line": item.line,
                    "sku": item.sku,
                    "quantity": item.qty_milli - counts[item.line],
                })
        return due

    def _freight(self, parts: list[RequestItem], net: int):
        ticket = self.ticket
        remaining = ticket.paid_goods - self.credits - net
        supplier_issue = any(
            part.issue in (Handling.FAILED, Handling.SHIPPING, Handling.SPOILT) for part in parts
        )
        if remaining == 0 and supplier_issue:
            return self.fee_released - ticket.delivery_paid
        if (
            not supplier_issue and ticket.free_over and not ticket.delivery_paid and
            remaining < ticket.free_over and ticket.paid_goods >= ticket.free_over
        ):
            return max(0, ticket.original_freight - self.fee_recovered)
        return 0

    def _quote(self, requests: list[RequestItem], assessments: list[dict]):
        goods = [
            item.original(self.returned[item.line])
            for item in self.ticket.lines.values()
        ]
        parts = [
            {
                "line": request.line,
                "qty_milli": request.qty_milli,
                "packaging": request.pack_units,
                "deduction": review["deduction"],
            }
            for request, review in zip(requests, assessments)
        ]
        from .returns import reverse_items

        note = reverse_items(goods, parts)
        freight = self._freight(requests, note["net"])
        replace_value = sum(request.replacement for request in requests if request.exchange)
        replace_tax = sum(request.replacement_tax for request in requests if request.exchange)
        due = note["payable"] - freight - replace_value
        note.update({
            "replacements": replace_value,
            "replacement_tax": replace_tax,
            "freight": freight,
            "return_cash": max(0, due),
            "additional": max(0, -due),
        })
        note["destinations"] = route(max(0, due), self.available_payments(), self.strategy)
        return note

    def _issue(self, reference: str, at: str, store: str, note: dict, requests: list[RequestItem]):
        self.credits += note["net"]
        self.fee_recovered += max(0, note["freight"])
        self.fee_released += max(0, -note["freight"])
        for request in requests:
            self.returned[request.line] += request.qty_milli
            self.serials.update(request.serials)
            product = self.ticket.lines[request.line]
            rules = self.terms(product)
            restock = request.issue in (Handling.UNUSED, Handling.RESALE, Handling.SHIPPING)
            location = rules.restock_location if restock else rules.repair_location
            self.movements.append({
                "ref": reference,
                "ticket": self.ticket.ref,
                "line": request.line,
                "store": store,
                "sku": product.sku,
                "qty_milli": request.qty_milli,
                "location": location,
                "condition": request.reason,
                "serials": list(request.serials),
            })
            if request.exchange:
                self.movements.append({
                    "ref": reference,
                    "ticket": self.ticket.ref,
                    "line": request.line,
                    "store": store,
                    "sku": request.exchange_for,
                    "qty_milli": -request.qty_milli,
                    "location": "shelf",
                    "condition": "replacement",
                    "serials": [],
                })
        for component in note["destinations"]:
            if not component["transfer"]:
                continue
            payment = self.ticket.payments[component["ref"]]
            self.tenders[payment.ref] += component["transfer"]
            self.transfers.append({
                "ref": reference,
                "store": store,
                "merchant": self.ticket.store,
                "channel": payment.method,
                "trace": payment.ref,
                "amount": component["transfer"],
                "due": self.calendar.settle(at, payment.delay, payment.bank_days),
                "currency": self.ticket.currency,
            })

    def handle(self, ref: str, store: str, at: str, entries: list[dict], submit: bool = True):
        if ref in self.file:
            return self.file[ref]
        requests = [RequestItem(**item) for item in entries]
        decisions = [self.assess(request, at, store) for request in requests]
        result = {"ref": ref, "store": store, "at": at, "items": decisions}
        if any(row["decision"] != "approved" for row in decisions):
            result["status"] = "review"
            return result

        missing = self._gifts(requests)
        if missing:
            return {**result, "status": "retrieve_gifts", "missing": missing}
        quote = self._quote(requests, decisions)
        result["credit"] = quote
        if submit:
            self._issue(ref, at, store, quote, requests)
            result["status"] = "accepted"
            self.file[ref] = result
        else:
            result["status"] = "preview"
        return result

    def summary(self):
        quantities = [
            {
                "line": row.line,
                "sku": row.sku,
                "sold": row.qty_milli,
                "returned": self.returned[row.line],
                "balance": row.qty_milli - self.returned[row.line],
            }
            for row in self.ticket.lines.values()
        ]
        other_stores = Counter()
        for transfer in self.transfers:
            if transfer["store"] != transfer["merchant"]:
                other_stores[transfer["store"]] += transfer["amount"]
        return {
            "order": self.ticket.ref,
            "movements": self.movements,
            "transfers": self.transfers,
            "returned": quantities,
            "remaining_tenders": self.available_payments(),
            "cross_store": dict(other_stores),
            "reversed_goods": self.credits,
            "retained_freight": self.fee_recovered,
            "returned_freight": self.fee_released,
        }


def aftercare(
    ticket: dict,
    claims: list[dict],
    policies: dict[str, dict] | None = None,
    calendar: dict | None = None,
    strategy: str = "original_proportion",
) -> dict:
    sale = Ticket.from_document(ticket)
    terms = {key: ReturnPolicy(**value) for key, value in (policies or {}).items()}
    desk = CaseBook(sale, terms, BankDays(**(calendar or {})), strategy)
    files = [desk.handle(**claim) for claim in claims]
    return {"claims": files, **desk.summary()}
