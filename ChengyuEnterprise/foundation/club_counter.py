"""会员服务日结、赠品领用与活动经费核销。"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Iterable

from .abi import RegisterError
from .campaign_xml import read_book
from .campaigns import Activity, CampaignRack, Item, Sale, Shopper
from .coupons import CouponDesk, Series
from .freight import Remainder, share_amount
from .passbook import PointsDesk
from .returns import refund_amount


@dataclass
class GiftIssue:
    id: str
    store: str
    sku: str
    day: str
    receipt: str
    member: str
    quantity: int
    issued: int = 0
    returned: int = 0
    cancelled: int = 0

    @property
    def pending(self):
        return self.quantity - self.issued - self.cancelled

    @property
    def active(self):
        return self.issued - self.returned

    def state(self):
        if self.pending:
            return "awaiting" if not self.issued else "partial"
        if self.active:
            return "issued"
        return "cancelled"

    def row(self):
        return {
            "id": self.id,
            "store": self.store,
            "sku": self.sku,
            "day": self.day,
            "receipt": self.receipt,
            "member": self.member,
            "quantity": self.quantity,
            "issued": self.issued,
            "returned": self.returned,
            "cancelled": self.cancelled,
            "pending": self.pending,
            "state": self.state(),
        }


class GiftStore:
    def __init__(self, initial: dict[str, dict[str, int]]):
        self.stock = defaultdict(Counter)
        for store, balances in initial.items():
            self.stock[store].update(balances)
        self.issues = {}
        self.transfers = []

    def append(self, ticket: str, store: str, day: str, member: str, gifts: dict):
        refs = []
        for index, (sku, count) in enumerate(gifts.items(), 1):
            if not sku or not count:
                continue
            ref = f"{ticket}-G{index}"
            self.issues[ref] = GiftIssue(ref, store, sku, day, ticket, member, count)
            refs.append(ref)
        return refs

    def deliver(self, ref: str, at: str, store: str | None = None, quantity: int | None = None):
        issue = self.issues[ref]
        source = store or issue.store
        requested = issue.pending if quantity is None else quantity
        value = min(requested, self.stock[source][issue.sku], issue.pending)
        if value < 1:
            return 0
        self.stock[source][issue.sku] -= value
        issue.issued += value
        self.transfers.append({
            "ref": ref,
            "kind": "issue",
            "at": at,
            "store": source,
            "origin": issue.store,
            "sku": issue.sku,
            "qty": -value,
        })
        return value

    def cancel(self, ref: str, at: str, store: str | None = None, quantity: int | None = None):
        issue = self.issues[ref]
        target = store or issue.store
        amount = issue.active + issue.pending if quantity is None else quantity
        if amount > issue.active + issue.pending:
            raise RegisterError(7, "撤销赠品数量超过尚未冲回数")
        not_issued = min(issue.pending, amount)
        issue.cancelled += not_issued
        balance = amount - not_issued
        if balance:
            issue.returned += balance
            self.stock[target][issue.sku] += balance
            self.transfers.append({
                "ref": ref,
                "kind": "recover",
                "at": at,
                "store": target,
                "origin": issue.store,
                "sku": issue.sku,
                "qty": balance,
            })
        return balance

    def receive(self, at: str, store: str, sku: str, quantity: int, ref: str):
        self.stock[store][sku] += quantity
        self.transfers.append({
            "ref": ref,
            "kind": "inbound",
            "at": at,
            "store": store,
            "origin": store,
            "sku": sku,
            "qty": quantity,
        })

    def summary(self):
        waiting = defaultdict(Counter)
        for row in self.issues.values():
            if row.pending:
                waiting[row.store][row.sku] += row.pending
        return {
            "requests": [item.row() for item in self.issues.values()],
            "stock": {shop: dict(items) for shop, items in self.stock.items()},
            "pending": {shop: dict(items) for shop, items in waiting.items()},
            "journal": self.transfers,
        }


@dataclass
class Charge:
    ref: str
    member: str
    at: str
    store: str
    sales: dict
    coupons: list[dict]
    gifts: list[str]
    paid: int
    earned: int
    returned: int = 0
    credited: dict = field(default_factory=Counter)

    def receipt(self):
        return {
            "ref": self.ref,
            "member": self.member,
            "at": self.at,
            "store": self.store,
            "sales": self.sales,
            "coupons": self.coupons,
            "gift_orders": self.gifts,
            "paid": self.paid,
            "earned": self.earned,
            "returned": self.returned,
            "credited": dict(self.credited),
        }


class ClubCounter:
    def __init__(self, offers: list[Activity], series: list[Series], gift_stock: dict):
        self.rack = CampaignRack(offers)
        self.points = PointsDesk()
        self.coupons = CouponDesk(series)
        self.gifts = GiftStore(gift_stock)
        self.receipts = {}
        self.reversals = []

    def sale(
        self, ref: str, member: str, store: str, at: str, lines: list[dict],
        channel: str = "store", coupon: str = "", points: int = 0,
        birthday: str = "", segment: str = "", issue_gifts: bool = True,
        point_value: int = 1, earn_unit: int = 100,
    ):
        if ref in self.receipts:
            raise RegisterError(9, "已有相同销售凭证")
        owner = self.points.holder(member)
        day = at[:10]
        if owner.status != "active":
            raise RegisterError(6, "会籍当前不可参与消费")
        customer = Shopper(
            store, at, owner.number, owner.tier, channel, birthday, segment,
            owner.available(day), point_value, earn_unit,
        )
        articles = [Item(**row) for row in lines]
        calc = Sale(customer, articles, self.rack)
        calc.offers()
        benefits = []
        if coupon:
            amounts = [
                {"sku": line.item.sku, "amount": line.net, "category": line.item.category}
                for line in calc.items
            ]
            credit = self.coupons.redeem(coupon, ref, day, store, member, amounts, channel)
            benefits.append(credit)
            if credit["eligible"]:
                selected = [row for row in calc.items if row.item.sku in credit["skus"]]
                split = share_amount(
                    credit["discount"], [line.net for line in selected], Remainder.FRACTIONS
                )
                applied = Activity(code=coupon, name=credit["title"], kind="coupon")
                for row, amount in zip(selected, split):
                    row.redeem(applied, amount, 0)

        calc.burn(points)
        result = calc.finish(commit=True)
        if result["points_used"]:
            self.points.debit(owner.number, day, ref, result["points_used"])
        accrued = self.points.earn(owner.number, day, ref, result["net"], store, earn_unit)
        if result["bonus_points"]:
            self.points.credit(
                owner.number, day, ref + "-P", result["bonus_points"],
                reason="promotion", store=store, source=ref,
            )
        gifts = self.gifts.append(ref, store, day, owner.number, result["gifts"])
        if issue_gifts:
            for gift_ref in gifts:
                self.gifts.deliver(gift_ref, day)
        voucher = Charge(
            ref, member, day, store, result, benefits, gifts,
            result["net"], accrued + result["bonus_points"],
        )
        self.receipts[ref] = voucher
        return voucher

    def reverse(self, ref: str, original: str, at: str, lines: list[dict], store: str = ""):
        charge = self.receipts[original]
        credit = 0
        points_value = 0
        detail = []
        for item in lines:
            line = item["line"]
            original_item = next(row for row in charge.sales["lines"] if row["line"] == line)
            qty = item["qty_milli"]
            prior = charge.credited[line]
            sold = original_item["qty_milli"]
            amount = refund_amount(original_item["net"], sold, prior, qty)
            rebate = refund_amount(original_item["points_amount"], sold, prior, qty)
            charge.credited[line] += qty
            credit += amount
            points_value += rebate
            detail.append({
                "line": line,
                "qty_milli": qty,
                "refund": amount,
                "points_amount": rebate,
            })

        charge.returned += credit
        if charge.paid and original in self.points.credits:
            self.points.recall(ref, original, at, credit, charge.paid)
        if charge.sales["points_amount"]:
            used = charge.sales["points_used"]
            entire = charge.sales["points_amount"]
            return_units = (points_value * used + entire // 2) // entire
            if return_units:
                self.points.refund(ref, original, at, return_units)

        completed = all(
            charge.credited[line["line"]] >= line["qty_milli"] for line in charge.sales["lines"]
        )
        if completed:
            for gift_ref in charge.gifts:
                self.gifts.cancel(gift_ref, at, store=store)
            for coupon in charge.coupons:
                if coupon["eligible"]:
                    self.coupons.refund(coupon["code"], original, at, coupon["amount"])
            if charge.sales["bonus_points"]:
                self.points.recall(ref + "-P", original + "-P", at, 1, 1)
        self.reversals.append({
            "ref": ref,
            "original": original,
            "refund": credit,
            "at": at,
            "store": store or charge.store,
            "points_amount": points_value,
            "lines": detail,
            "completed": completed,
        })

    def act(self, activity: str, **body):
        if activity == "account":
            return self.points.apply(**body)
        if activity == "coupon":
            return self.coupons.act(**body)
        actions = {
            "sale": self.sale,
            "refund": self.reverse,
            "receive_gifts": self.gifts.receive,
            "deliver_gifts": self.gifts.deliver,
            "recall_gifts": self.gifts.cancel,
        }
        return actions[activity](**body)

    def summary(self, as_of: str):
        return {
            "receipts": [charge.receipt() for charge in self.receipts.values()],
            "returns": self.reversals,
            "points": self.points.summary(as_of),
            "offers": self.rack.budget(),
            "coupons": self.coupons.report(as_of),
            "gifts": self.gifts.summary(),
        }


def club_shift(
    as_of: str, actions: list[dict], series: list[dict] | None = None,
    offers: list[dict] | None = None, workbook: str | None = None,
    gift_stock: dict | None = None,
) -> dict:
    supplies = [Series(**row) for row in series or ()]
    source = read_book(workbook)["offers"] if workbook else offers or []
    activities = [Activity(**line) for line in source]
    desk = ClubCounter(activities, supplies, gift_stock or {})
    for event in actions:
        if event["at"][:10] <= as_of:
            desk.act(**event)
    return desk.summary(as_of)


def reconcile_club(
    shifts: list[dict], gift_costs: dict[str, int] | None = None
) -> dict:
    funded = defaultdict(Counter)
    regular = defaultdict(Counter)
    claims = defaultdict(Counter)
    coupon_totals = defaultdict(Counter)
    gift_expenses = defaultdict(Counter)
    source = {}
    adjustments = []
    gift_values = gift_costs or {}
    for shift in shifts:
        for receipt in shift["receipts"]:
            code = receipt["ref"]
            store = receipt["store"]
            sales = receipt["sales"]
            source[code] = receipt
            regular[store]["gross"] += sales["gross"]
            regular[store]["member_benefit"] += sales["tier_saving"]
            regular[store]["discounts"] += sales["campaign_saving"]
            regular[store]["points"] += sales["points_amount"]
            regular[store]["net"] += sales["net"]
            for line in sales["lines"]:
                for entry in line["campaigns"]:
                    key = (entry["activity"], store)
                    funded[key]["off"] += entry["amount"]
                    funded[key]["claim"] += entry["subsidy"]
                    if entry["supplier"]:
                        claims[entry["supplier"]][store] += entry["subsidy"]
        for return_sale in shift["returns"]:
            origin = source.get(return_sale["original"])
            if not origin:
                adjustments.append({"ref": return_sale["ref"], "reason": "order_outside"})
                continue
            store = origin["store"]
            regular[store]["refunds"] += return_sale["refund"]
            for position in return_sale["lines"]:
                row = next(line for line in origin["sales"]["lines"] if line["line"] == position["line"])
                for entry in row["campaigns"]:
                    value = refund_amount(entry["subsidy"], row["qty_milli"], 0, position["qty_milli"])
                    if entry["supplier"]:
                        claims[entry["supplier"]][store] -= value
                    funded[(entry["activity"], store)]["reversed"] += value
        for entry in shift["coupons"]["settlement"]:
            key = (entry["sponsor"], entry["store"])
            coupon_totals[key]["saving"] += entry["discount"]
            coupon_totals[key]["sponsored"] += entry["funded"]
        for movement in shift["gifts"]["journal"]:
            if movement["kind"] != "inbound":
                gift_expenses[movement["store"]][movement["sku"]] -= movement["qty"]

    gifts = []
    for store, costs in sorted(gift_expenses.items()):
        for sku, qty in sorted(costs.items()):
            amount = gift_values.get(sku)
            gifts.append({
                "store": store, "sku": sku, "qty": qty,
                "cost": qty * amount if amount is not None else None,
            })
    return {
        "stores": {store: dict(row) for store, row in regular.items()},
        "by_offer": [
            {"code": code, "store": store, **values}
            for (code, store), values in sorted(funded.items())
        ],
        "suppliers": {name: dict(share) for name, share in claims.items()},
        "coupons": [
            {"sponsor": sponsor, "store": store, **values}
            for (sponsor, store), values in sorted(coupon_totals.items())
        ],
        "gift_costs": gifts,
        "exceptions": adjustments,
    }
