"""到货验收台。

采购单按行累计实纳，待检商品进入独立暂存位。验收的每个动作按
供应商送货单号归档，费用表只读取已收货的明细。
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Iterable

from .abi import RegisterError
from .bridge import price_line


def _quantity(text: int, factor: int, base: int = 10000) -> int:
    return (text * factor + base // 2) // base


@dataclass(frozen=True)
class Specification:
    sku: str
    unit: str
    package: int = 1000
    tare_grams: int = 0
    min_life_days: int = 0
    min_life_bp: int = 0
    floor_tenths: int | None = None
    ceiling_tenths: int | None = None
    require_batch: bool = False
    require_certificate: bool = False
    sample_bp: int = 0
    permitted_bad_bp: int = 0

    def remaining(self, lot: Delivery, at: date) -> int | None:
        if not lot.expires:
            return None
        return (date.fromisoformat(lot.expires) - at).days

    def shelf_life(self, lot: Delivery, at: date) -> int:
        if not self.min_life_bp or not lot.produced or not lot.expires:
            return self.min_life_days
        first = date.fromisoformat(lot.produced)
        last = date.fromisoformat(lot.expires)
        life = (last - first).days + 1
        minimum = (life * self.min_life_bp + 9999) // 10000
        return max(minimum, self.min_life_days)

    def net(self, delivery: Delivery) -> int:
        if delivery.gross_grams is not None:
            weight = delivery.gross_grams - self.tare_grams * delivery.containers
            if self.unit == "kg":
                return weight
            if self.unit == "jin":
                return 2 * weight
            if self.unit == "gram":
                return weight * 1000
            raise RegisterError(3, f"{self.sku} 未按重量采购")
        if delivery.cases is not None:
            return delivery.cases * self.package + delivery.loose
        if delivery.quantity is not None:
            return delivery.quantity
        raise RegisterError(1, f"{self.sku} 需要数量、整箱数或毛重")

    def check_temperature(self, delivery: Delivery) -> str | None:
        if self.floor_tenths is None and self.ceiling_tenths is None:
            return None
        if not delivery.readings:
            return "temperature_missing"
        low = min(delivery.readings)
        high = max(delivery.readings)
        if self.floor_tenths is not None and low < self.floor_tenths:
            return "below_limit"
        if self.ceiling_tenths is not None and high > self.ceiling_tenths:
            return "above_limit"
        return None

    def check_sampling(self, delivery: Delivery) -> str | None:
        quantity = self.net(delivery)
        packs = (quantity + self.package - 1) // self.package
        required = (packs * self.sample_bp + 9999) // 10000
        if delivery.inspected < required:
            return "short_sample"
        if delivery.defects * 10000 > delivery.inspected * self.permitted_bad_bp:
            return "sample_failed"
        return None

    def inspect(self, lot: Delivery, at: date) -> list[str]:
        concerns = []
        if self.require_batch and not lot.batch:
            concerns.append("batch_missing")
        if self.require_certificate and not lot.certificate:
            concerns.append("certificate_missing")
        if lot.produced and date.fromisoformat(lot.produced) > at:
            concerns.append("future_production")
        available = self.remaining(lot, at)
        if available is not None:
            if available < 0:
                concerns.append("expired")
            elif available < self.shelf_life(lot, at):
                concerns.append("short_life")
        elif self.min_life_days or self.min_life_bp:
            concerns.append("expiry_missing")
        for check in (self.check_temperature, self.check_sampling):
            issue = check(lot)
            if issue:
                concerns.append(issue)
        return concerns


@dataclass(frozen=True)
class Purchase:
    ref: str
    sku: str
    ordered: int
    unit_cost: int
    expected: str | None = None
    over_bp: int = 0
    under_bp: int = 0
    tax_bp: int = 0
    rebate_bp: int = 0
    received: int = 0
    held: int = 0
    cancelled: int = 0

    @property
    def highest(self):
        return self.ordered + _quantity(self.ordered, self.over_bp) - self.cancelled

    @property
    def lowest(self):
        return self.ordered - _quantity(self.ordered, self.under_bp) - self.cancelled

    def late_days(self, at: date) -> int:
        if not self.expected:
            return 0
        return max(0, (at - date.fromisoformat(self.expected)).days)

    def price(self, quantity: int) -> dict:
        return price_line(self.unit_cost, quantity, self.rebate_bp, self.tax_bp)


@dataclass(frozen=True)
class Delivery:
    purchase: str
    batch: str = ""
    quantity: int | None = None
    cases: int | None = None
    loose: int = 0
    gross_grams: int | None = None
    containers: int = 0
    damaged: int = 0
    produced: str | None = None
    expires: str | None = None
    certificate: str | None = None
    readings: tuple[int, ...] = ()
    inspected: int = 0
    defects: int = 0


@dataclass
class Position:
    purchase: Purchase
    accepted: int = field(init=False)
    held: int = field(init=False)
    refused: int = 0
    damaged: int = 0
    closed_short: int = 0
    completed: bool = False

    def __post_init__(self):
        self.accepted = self.purchase.received
        self.held = self.purchase.held

    @property
    def limit(self) -> int:
        if self.completed:
            return 0
        return max(0, self.purchase.highest - self.accepted - self.held)

    @property
    def expected(self) -> int:
        return max(
            0, self.purchase.ordered - self.purchase.cancelled -
            self.accepted - self.held - self.closed_short
        )

    def status(self) -> str:
        if self.held:
            return "inspection"
        if self.completed or self.accepted >= self.purchase.ordered - self.purchase.cancelled:
            return "received"
        if self.accepted:
            return "partial"
        return "ordered"

    def finalize(self) -> int:
        if self.held:
            raise RegisterError(4, "仍有明细等待验收")
        if self.accepted < self.purchase.lowest:
            raise RegisterError(4, "实收数未达到采购允许的短交下限")
        self.closed_short += self.expected
        self.completed = True
        return self.closed_short

    def describe(self) -> dict:
        return {
            "ref": self.purchase.ref,
            "sku": self.purchase.sku,
            "ordered": self.purchase.ordered,
            "accepted": self.accepted,
            "held": self.held,
            "refused": self.refused,
            "damaged": self.damaged,
            "remaining": self.expected,
            "closed_short": self.closed_short,
            "status": self.status(),
            "landed_goods": self.purchase.price(self.accepted)["net"],
        }


@dataclass
class Quarantine:
    reference: str
    ticket: str
    line: Delivery
    reasons: list[str]
    pending: int
    accepted: int = 0
    returned: int = 0

    def release(self, quantity: int, accept: bool) -> None:
        if quantity < 1 or quantity > self.pending:
            raise RegisterError(1, "处理数量超出待检余额")
        self.pending -= quantity
        if accept:
            self.accepted += quantity
        else:
            self.returned += quantity

    def describe(self) -> dict:
        return {
            "ref": self.reference,
            "ticket": self.ticket,
            "purchase": self.line.purchase,
            "batch": self.line.batch,
            "reasons": self.reasons,
            "pending": self.pending,
            "accepted": self.accepted,
            "returned": self.returned,
        }


class Dock:
    def __init__(self, specifications: Iterable[Specification], orders: Iterable[Purchase]):
        self.items = {item.sku: item for item in specifications}
        self.positions = {order.ref: Position(order) for order in orders}
        self.documents = {}
        self.holds: dict[str, Quarantine] = {}
        self.receipts = []
        self.claims = []
        self.reviews = []

    def _receive(self, ticket: str, at: date, delivery: Delivery, quantity: int, review: str = ""):
        position = self.positions[delivery.purchase]
        purchase = position.purchase
        position.accepted += quantity
        receipt = {
            "ticket": ticket,
            "at": at.isoformat(),
            "purchase": purchase.ref,
            "sku": purchase.sku,
            "batch": delivery.batch,
            "qty_milli": quantity,
            "late_days": purchase.late_days(at),
            "expires": delivery.expires,
            "certificate": delivery.certificate,
            "inspection": review,
            **purchase.price(quantity),
        }
        self.receipts.append(receipt)

    def _claim(self, ticket: str, delivery: Delivery, quantity: int, reason: str):
        position = self.positions[delivery.purchase]
        purchase = position.purchase
        position.refused += quantity
        self.claims.append({
            "ticket": ticket,
            "purchase": delivery.purchase,
            "batch": delivery.batch,
            "sku": purchase.sku,
            "qty_milli": quantity,
            "reason": reason,
            "amount": purchase.price(quantity)["net"],
        })

    def _post_line(self, ticket: str, index: int, at: date, delivery: Delivery) -> dict:
        position = self.positions[delivery.purchase]
        spec = self.items[position.purchase.sku]
        total = spec.net(delivery)
        if total <= 0 or delivery.damaged < 0 or delivery.damaged > total:
            raise RegisterError(1, "到货数、损坏数和包装换算不符")
        good = total - delivery.damaged
        allowed = min(position.limit, good)
        excess = good - allowed
        if delivery.damaged:
            position.damaged += delivery.damaged
            self._claim(ticket, delivery, delivery.damaged, "damage")
        if excess:
            self._claim(ticket, delivery, excess, "over_delivery")

        reasons = spec.inspect(delivery, at)
        held = 0
        accepted = 0
        if allowed and "expired" in reasons:
            self._claim(ticket, delivery, allowed, "expired")
        elif allowed and reasons:
            ref = f"{ticket}/{index}"
            self.holds[ref] = Quarantine(ref, ticket, delivery, reasons, allowed)
            position.held += allowed
            held = allowed
        elif allowed:
            self._receive(ticket, at, delivery, allowed)
            accepted = allowed
        return {
            "line": index,
            "sku": spec.sku,
            "purchase": delivery.purchase,
            "batch": delivery.batch,
            "delivered": total,
            "accepted": accepted,
            "damaged": delivery.damaged,
            "over": excess,
            "held": held,
            "refused": total - accepted - held,
            "notices": reasons,
        }

    def unload(self, ticket: str, at: str, lines: list[dict], supplier: str = "") -> dict:
        if ticket in self.documents:
            return self.documents[ticket]
        moment = date.fromisoformat(at)
        detail = [
            self._post_line(ticket, i, moment, Delivery(**payload))
            for i, payload in enumerate(lines, 1)
        ]
        sheet = {
            "ticket": ticket,
            "supplier": supplier,
            "at": at,
            "lines": detail,
            "received": sum(item["accepted"] for item in detail),
            "pending": sum(item["held"] for item in detail),
            "rejected": sum(item["refused"] for item in detail),
        }
        self.documents[ticket] = sheet
        return sheet

    def review(self, ref: str, at: str, accept: bool, inspector: str, quantity: int | None = None):
        hold = self.holds[ref]
        transfer = hold.pending if quantity is None else quantity
        moment = date.fromisoformat(at)
        hold.release(transfer, accept)
        position = self.positions[hold.line.purchase]
        position.held -= transfer
        if accept:
            self._receive(hold.ticket, moment, hold.line, transfer, ref)
        else:
            self._claim(hold.ticket, hold.line, transfer, "inspection")
        self.reviews.append({
            "ref": ref,
            "at": at,
            "inspector": inspector,
            "accepted": accept,
            "quantity": transfer,
            "remaining": hold.pending,
        })

    def finish(self, refs: list[str]):
        for ref in refs:
            self.positions[ref].finalize()

    def summary(self) -> dict:
        quantities = Counter()
        accepted_by_batch = defaultdict(Counter)
        for item in self.receipts:
            quantities[item["sku"]] += item["qty_milli"]
            accepted_by_batch[item["sku"]][item["batch"]] += item["qty_milli"]
        return {
            "orders": [position.describe() for position in self.positions.values()],
            "delivery_notes": list(self.documents.values()),
            "quarantine": [hold.describe() for hold in self.holds.values()],
            "reviews": self.reviews,
            "receipts": self.receipts,
            "claims": self.claims,
            "received_milli": dict(quantities),
            "by_batch": {sku: dict(lots) for sku, lots in accepted_by_batch.items()},
            "approved_amount": sum(item["net"] for item in self.receipts),
            "tax": sum(item["tax"] for item in self.receipts),
            "pending_claims": sum(item["amount"] for item in self.claims),
        }


def receive_goods(
    items: list[dict],
    orders: list[dict],
    deliveries: list[dict],
    reviews: list[dict] | None = None,
    finish: list[str] | None = None,
) -> dict:
    dock = Dock((Specification(**item) for item in items), (Purchase(**row) for row in orders))
    for delivery in deliveries:
        dock.unload(**delivery)
    for decision in reviews or ():
        dock.review(**decision)
    dock.finish(finish or [])
    return dock.summary()
