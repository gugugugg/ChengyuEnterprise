"""商品部活动工作表。

货架价与会员价先逐行确认。组合促销保留每次活动使用的原行号，
供营业结束后的供应商分摊、退货复算和赠品补寄共用。
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime
from itertools import groupby
from typing import Iterable

from .abi import RegisterError
from .bridge import price_line
from .campaign_xml import read_book
from .freight import Remainder, share_amount
from .member import member_offer


@dataclass(frozen=True)
class Shopper:
    store: str
    at: str
    member: str = ""
    tier: int = 0
    channel: str = "store"
    birthday: str = ""
    segment: str = ""
    point_balance: int = 0
    point_value: int = 1
    earn_unit: int = 100
    coupons: tuple[str, ...] = ()

    @property
    def moment(self):
        return datetime.fromisoformat(self.at)

    @property
    def day(self):
        return self.moment.date().isoformat()

    @property
    def month(self):
        return self.moment.month

    def birthday_in_month(self):
        return bool(self.birthday and date.fromisoformat(self.birthday).month == self.month)


@dataclass(frozen=True)
class Item:
    sku: str
    price: int
    qty_milli: int = 1000
    category: str = ""
    brand: str = ""
    supplier: str = ""
    group: str = ""
    tax_bp: int = 0
    member_bp: int = -1
    full_price: bool = True
    points: bool = True
    name: str = ""
    ticket: str = ""


@dataclass(frozen=True)
class Activity:
    code: str
    name: str
    kind: str
    active: bool = True
    starts: str = ""
    ends: str = ""
    opening: str = "00:00"
    closing: str = "00:00"
    period: str = "always"
    tier: int = 0
    max_tier: int = 0
    member_only: bool = False
    coupon: bool = False
    priority: int = 0
    stackable: bool = True
    exclusive: bool = False
    group: str = ""
    full_order: bool = False
    threshold: int = 0
    min_qty: int = 0
    rate_bp: int = 0
    amount: int = 0
    cap: int = 0
    every: int = 0
    bonus: int = 0
    gift: str = ""
    gift_qty: int = 0
    points: int = 0
    budget: int = 0
    max_uses: int = 0
    limit: int = 0
    scope: dict = field(default_factory=dict)
    notes: tuple[str, ...] = ()
    subsidy_bp: int = 0

    def _fits(self, field_name: str, value: str):
        accepted = self.scope.get(field_name)
        rejected = self.scope.get("except_" + field_name)
        if rejected and value in rejected:
            return False
        if accepted and value not in accepted:
            return False
        return True

    def applies_to(self, item: Item):
        if self.kind == "full_price" and not item.full_price:
            return False
        return (
            self._fits("sku", item.sku) and
            self._fits("brands", item.brand) and
            self._fits("categories", item.category) and
            self._fits("suppliers", item.supplier) and
            self._fits("groups", item.group)
        )

    def visit(self, shopper: Shopper):
        if not self.active:
            return "paused"
        if self.starts and self.starts > shopper.day:
            return "not_started"
        if self.ends and self.ends < shopper.day:
            return "expired"
        if self.opening != self.closing:
            stamp = shopper.moment.strftime("%H:%M")
            if self.opening < self.closing:
                if stamp < self.opening or stamp >= self.closing:
                    return "closed"
            elif self.closing <= stamp < self.opening:
                return "closed"
        if not self._fits("stores", shopper.store):
            return "store"
        if not self._fits("channels", shopper.channel):
            return "channel"
        if not self._fits("segments", shopper.segment):
            return "segment"
        if not self._fits("weekdays", str(shopper.moment.weekday())):
            return "weekday"
        if self.member_only and not shopper.member:
            return "member"
        if self.tier > shopper.tier or (self.max_tier and self.max_tier < shopper.tier):
            return "tier"
        if self.period == "birthday" and not shopper.birthday_in_month():
            return "birthday"
        if self.coupon and self.code not in shopper.coupons:
            return "coupon"
        return ""


@dataclass
class TicketLine:
    number: int
    item: Item
    gross: int
    member: int
    net: int
    adjustments: list[dict] = field(default_factory=list)
    points_used: int = 0
    exclusive: bool = False
    cashback: int = 0

    @classmethod
    def open(cls, number: int, item: Item, shopper: Shopper):
        item_price = price_line(item.price, item.qty_milli, tax_bp=item.tax_bp)
        tier = shopper.tier if shopper.member else 0
        quote = member_offer(item_price["gross"], tier=tier, member_bp=item.member_bp)
        return cls(
            number=number,
            item=item,
            gross=quote["gross"],
            member=quote["member_discount"],
            net=quote["net"],
        )

    def redeem(self, promotion: Activity, value: int, subsidy: int):
        self.net -= value
        self.adjustments.append({
            "activity": promotion.code,
            "amount": value,
            "subsidy": subsidy,
            "supplier": self.item.supplier,
        })
        if not promotion.stackable:
            self.exclusive = True

    def details(self):
        saving = sum(change["amount"] for change in self.adjustments)
        divisor = self.item.tax_bp + 10000
        vat = (self.net * self.item.tax_bp + divisor // 2) // divisor
        return {
            "line": self.number,
            "sku": self.item.sku,
            "name": self.item.name,
            "qty_milli": self.item.qty_milli,
            "gross": self.gross,
            "tier_saving": self.member,
            "campaigns": self.adjustments,
            "campaign_saving": saving,
            "points_amount": self.points_used,
            "net": self.net,
            "tax": vat,
            "ex_tax": self.net - vat,
        }


@dataclass(frozen=True)
class Benefit:
    rule: Activity
    included: list[TicketLine]
    eligible: int
    quantity: int
    repeats: int
    reduction: int
    gifts: int
    points: int
    reason: str = ""
    selected: dict[int, int] | None = None

    def row(self):
        return {
            "code": self.rule.code,
            "name": self.rule.name,
            "kind": self.rule.kind,
            "eligible": self.eligible,
            "quantity": self.quantity,
            "repeats": self.repeats,
            "discount": self.reduction,
            "gifts": self.gifts,
            "points": self.points,
            "reason": self.reason,
            "lines": [line.number for line in self.included],
        }

    @property
    def rank(self):
        return (
            -self.rule.priority,
            -self.reduction,
            -self.points,
            -self.gifts,
            self.rule.code,
        )


class CampaignRack:
    def __init__(self, activities: Iterable[Activity]):
        self.offers = list(activities)
        self.spend = Counter()
        self.uses = Counter()
        self.owners = Counter()

    def status(self, promotion: Activity, shopper: Shopper):
        if promotion.max_uses and self.uses[promotion.code] >= promotion.max_uses:
            return "capacity"
        if promotion.budget and self.spend[promotion.code] >= promotion.budget:
            return "budget"
        if promotion.limit and shopper.member:
            if self.owners[shopper.member, promotion.code] >= promotion.limit:
                return "user_limit"
        return ""

    def apply(self, benefit: Benefit, shopper: Shopper):
        code = benefit.rule.code
        self.spend[code] += benefit.reduction
        self.uses[code] += 1
        if shopper.member:
            self.owners[shopper.member, code] += 1

    @staticmethod
    def _split_free_item(rule: Activity, selected: list[TicketLine]) -> tuple[dict, int]:
        if rule.every < 1 or rule.bonus < 1:
            return {}, 0
        singles = [
            (position, position.item.qty_milli // 1000)
            for position in selected
        ]
        units = sum(quantity for _, quantity in singles)
        bundles = units // (rule.every + rule.bonus)
        due = bundles * rule.bonus
        rebate = {}
        for line, available in sorted(singles, key=lambda pair: (pair[0].item.price, pair[0].number)):
            if not due:
                break
            take = min(available, due)
            if take:
                rebate[line.number] = min(line.item.price * take, line.net)
                due -= take
        return rebate, bundles

    def evaluate(self, shopper: Shopper, lines: list[TicketLine], rule: Activity) -> Benefit:
        eligible = []
        for line in lines:
            if line.exclusive or not line.net:
                continue
            if not rule.stackable and line.adjustments:
                continue
            if rule.applies_to(line.item):
                eligible.append(line)

        amount = sum(row.net for row in eligible)
        quantity = sum(row.item.qty_milli for row in eligible)
        reason = rule.visit(shopper) or self.status(rule, shopper)
        if not reason:
            if not eligible:
                reason = "no_items"
            elif quantity < rule.min_qty:
                reason = "quantity"
            elif amount < rule.threshold:
                reason = "minimum"

        if reason:
            return Benefit(rule, eligible, amount, quantity, 0, 0, 0, 0, reason)
        repeats = 1
        selected = None
        reduction = 0
        if rule.kind == "repeat":
            repeats = amount // rule.threshold if rule.threshold else 1
            reduction = repeats * rule.amount
        elif rule.kind == "lowest":
            selected, repeats = self._split_free_item(rule, eligible)
            reduction = sum(selected.values())
        elif rule.kind in {"minus", "rate", "full_price"}:
            quote = member_offer(
                gross=amount,
                threshold=rule.threshold,
                rate_bp=rule.rate_bp,
                fixed=rule.amount,
                cap=rule.cap,
                member_bp=0,
            )
            reduction = quote["campaign_discount"]
        elif rule.kind == "combo":
            group_qty = rule.every * 1000
            repeats = quantity // group_qty if group_qty else 0
            if repeats:
                list_amount = (amount * repeats * group_qty) // quantity
                reduction = max(0, list_amount - rule.amount * repeats)
        elif rule.kind == "gift":
            if rule.every:
                repeats = quantity // (rule.every * 1000)
        elif rule.kind != "points":
            raise RegisterError(3, f"促销台未登记活动类型 {rule.kind}")

        if rule.budget:
            reduction = min(reduction, rule.budget - self.spend[rule.code])
        if rule.cap:
            reduction = min(reduction, rule.cap)
        reduction = min(reduction, amount)
        gifts = repeats * rule.gift_qty
        points = repeats * rule.points
        if not (reduction or gifts or points):
            reason = "no_award"
        return Benefit(rule, eligible, amount, quantity, repeats, reduction, gifts, points, reason, selected)

    def budget(self):
        return [
            {
                "code": offer.code,
                "uses": self.uses[offer.code],
                "spent": self.spend[offer.code],
                "available": offer.budget - self.spend[offer.code] if offer.budget else None,
            }
            for offer in self.offers
        ]


class Sale:
    def __init__(self, shopper: Shopper, lines: list[Item], rack: CampaignRack):
        self.customer = shopper
        self.rack = rack
        self.items = [TicketLine.open(i, line, shopper) for i, line in enumerate(lines, 1)]
        self.applied = []
        self.skipped = []
        self.groups = set()
        self.gifts = Counter()
        self.gift_points = 0
        self.points = 0
        self.earned = 0

    def eligible(self, offer: Activity):
        if offer.group and offer.group in self.groups:
            return "conflict"
        if offer.exclusive and self.applied:
            return "exclusive"
        if any(row.rule.exclusive for row in self.applied):
            return "exclusive"
        return ""

    def _post(self, candidate: Benefit):
        promotion = candidate.rule
        lines = candidate.included
        if promotion.full_order:
            lines = [row for row in self.items if not row.exclusive and row.net]
        basis = [row.net for row in lines]
        if candidate.selected:
            basis = [candidate.selected.get(row.number, 0) for row in lines]
        if candidate.reduction:
            amounts = share_amount(candidate.reduction, basis, Remainder.FRACTIONS)
        else:
            amounts = [0 for row in lines]
        subsidy = (candidate.reduction * promotion.subsidy_bp + 5000) // 10000
        paid_by_supplier = share_amount(subsidy, amounts, Remainder.FRACTIONS)
        for value, supplier, line in zip(amounts, paid_by_supplier, lines):
            if value or not candidate.reduction:
                line.redeem(promotion, value, supplier)
        if promotion.group:
            self.groups.add(promotion.group)
        if candidate.gifts:
            self.gifts[promotion.gift] += candidate.gifts
        self.gift_points += candidate.points
        self.applied.append(candidate)

    def offers(self):
        remaining = list(self.rack.offers)
        while remaining:
            attempts = []
            for rule in remaining:
                conflict = self.eligible(rule)
                if conflict:
                    self.skipped.append({"code": rule.code, "reason": conflict})
                    continue
                candidate = self.rack.evaluate(self.customer, self.items, rule)
                if candidate.reason:
                    self.skipped.append(candidate.row())
                else:
                    attempts.append(candidate)
            if not attempts:
                break
            attempts.sort(key=lambda item: item.rank)
            self._post(attempts[0])
            remaining = [item.rule for item in attempts[1:]]

    def burn(self, requested: int):
        eligible = [row for row in self.items if row.item.points]
        volume = [row.net for row in eligible]
        amount = sum(volume)
        customer = self.customer
        if customer.member:
            award = member_offer(
                amount,
                points=min(requested, customer.point_balance),
                point_value=customer.point_value,
                earn_unit=customer.earn_unit,
            )
            self.earned = award["earned"]
            self.points = award["points_used"]
            applied = share_amount(award["points_amount"], volume, Remainder.FRACTIONS)
            for line, discount in zip(eligible, applied):
                line.net -= discount
                line.points_used += discount

    def finish(self, commit: bool = False):
        if commit:
            for hit in self.applied:
                self.rack.apply(hit, self.customer)
        totals = Counter()
        supplied = Counter()
        detail = []
        for item in self.items:
            row = item.details()
            detail.append(row)
            for key in ("gross", "tier_saving", "campaign_saving", "points_amount", "net", "tax", "ex_tax"):
                totals[key] += row[key]
            for entry in item.adjustments:
                if entry["subsidy"]:
                    supplied[entry["supplier"]] += entry["subsidy"]
        return {
            **totals,
            "points_used": self.points,
            "earned": self.earned + self.gift_points,
            "bonus_points": self.gift_points,
            "gifts": dict(self.gifts),
            "subsidies": dict(supplied),
            "lines": detail,
            "applied": [hit.row() for hit in self.applied],
            "skipped": self.skipped,
        }


def offers_session(
    receipts: list[dict],
    offers: list[dict] | None = None,
    workbook: str | None = None,
):
    events = read_book(workbook)["offers"] if workbook else offers or []
    rack = CampaignRack(Activity(**event) for event in events)
    results = []
    for document in receipts:
        shopper = Shopper(**document["shopper"])
        lines = [Item(**row) for row in document["lines"]]
        sale = Sale(shopper, lines, rack)
        sale.offers()
        sale.burn(document.get("points", 0))
        results.append({"ref": document["ref"], **sale.finish(document.get("commit", True))})
    return {"receipts": results, "budget": rack.budget()}
