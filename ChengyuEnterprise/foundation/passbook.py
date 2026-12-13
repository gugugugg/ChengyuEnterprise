"""会员积分簿。

每笔入账保留独立到期日、来源交易与撤销记录。积分抵扣和预占形成
按来源分摊的明细，柜台退货后可据原付款号退回对应积分。
"""

from __future__ import annotations

import calendar
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta

from .abi import RegisterError
from .member import grade, member_offer
from .returns import refund_amount


def months_later(start: str, months: int) -> str:
    current = date.fromisoformat(start)
    offset = current.month - 1 + months
    years, month = divmod(offset, 12)
    year = current.year + years
    day = min(calendar.monthrange(year, month + 1)[1], current.day)
    return date(year, month + 1, day).isoformat()


@dataclass
class Parcel:
    owner: str
    ref: str
    reason: str
    issued: str
    amount: int
    valid_from: str
    expires: str
    store: str = ""
    source: str = ""
    reserved: int = 0
    spent: int = 0
    reversed: int = 0
    transferred: int = 0
    adjustment: int = 0

    @property
    def balance(self):
        return self.amount + self.adjustment - self.spent - self.reversed - self.transferred

    @property
    def available(self):
        return self.balance - self.reserved

    def live(self, as_of: str):
        return self.valid_from <= as_of and (not self.expires or as_of <= self.expires)

    def state(self, as_of: str):
        if self.valid_from > as_of:
            return "pending"
        if self.expires and self.expires < as_of:
            return "expired"
        if not self.balance:
            return "empty"
        if self.available == 0:
            return "reserved"
        return "available"

    def describe(self, as_of: str):
        return {
            "owner": self.owner,
            "ref": self.ref,
            "reason": self.reason,
            "issued": self.issued,
            "valid_from": self.valid_from,
            "expires": self.expires,
            "store": self.store,
            "source": self.source,
            "amount": self.amount,
            "balance": self.balance,
            "spent": self.spent,
            "reserved": self.reserved,
            "reversed": self.reversed,
            "transferred": self.transferred,
            "adjustment": self.adjustment,
            "available": self.available if self.live(as_of) else 0,
            "state": self.state(as_of),
        }


@dataclass
class Member:
    number: str
    tier: int
    joined: str
    home: str = ""
    points: list[Parcel] = field(default_factory=list)
    debt: int = 0
    status: str = "active"
    successor: str = ""

    def source_order(self, as_of: str):
        return sorted(
            (row for row in self.points if row.live(as_of) and row.available > 0),
            key=lambda row: (row.expires, row.issued, row.ref),
        )

    def available(self, as_of: str) -> int:
        if self.status != "active":
            return 0
        return sum(row.available for row in self.source_order(as_of))

    def credit(self, parcel: Parcel):
        if self.debt:
            applied = min(parcel.amount, self.debt)
            parcel.adjustment -= applied
            self.debt -= applied
        self.points.append(parcel)

    def totals(self, as_of: str) -> dict:
        counters = Counter()
        for row in self.points:
            if row.issued > as_of:
                continue
            counters["issued"] += row.amount
            counters["held"] += row.reserved
            counters["spent"] += row.spent
            counters["reversed"] += row.reversed
            counters["transferred"] += row.transferred
            if row.live(as_of):
                counters["active"] += row.balance
            elif row.expires and row.expires < as_of:
                counters["expired"] += row.balance
            else:
                counters["pending"] += row.balance

        expiry = Counter()
        for row in self.source_order(as_of):
            if row.expires:
                expiry[row.expires] += row.available
        return {
            "number": self.number,
            "status": self.status,
            "successor": self.successor,
            "tier": self.tier,
            "label": self.home,
            "debt": self.debt,
            "issued": counters["issued"],
            "reserved": counters["held"],
            "available": self.available(as_of),
            "balance": counters["active"],
            "spent": counters["spent"],
            "expired": counters["expired"],
            "pending": counters["pending"],
            "reversed": counters["reversed"],
            "transferred": counters["transferred"],
            "expiry": dict(sorted(expiry.items())),
        }


@dataclass
class Segment:
    parcel: Parcel
    amount: int
    returned: int = 0

    def data(self):
        return {
            "source": self.parcel.ref,
            "amount": self.amount,
            "expires": self.parcel.expires,
            "returned": self.returned,
        }


@dataclass
class Redemption:
    ref: str
    owner: str
    stamp: str
    parts: list[Segment]
    status: str
    confirmed_at: str = ""
    cancelled_at: str = ""

    @property
    def total(self):
        return sum(part.amount for part in self.parts)

    @property
    def returned(self):
        return sum(part.returned for part in self.parts)

    def describe(self):
        return {
            "ref": self.ref,
            "owner": self.owner,
            "at": self.stamp,
            "status": self.status,
            "amount": self.total,
            "returned": self.returned,
            "confirmed": self.confirmed_at,
            "cancelled": self.cancelled_at,
            "parts": [part.data() for part in self.parts],
        }


class PointsDesk:
    def __init__(self):
        self.members: dict[str, Member] = {}
        self.credits: dict[str, Parcel] = {}
        self.redemptions: dict[str, Redemption] = {}
        self.events = []
        self.cancelled_orders = Counter()

    def activity(self, member: Member, at: str, ref: str, kind: str, change: int, other: str = ""):
        self.events.append({
            "at": at,
            "member": member.number,
            "ref": ref,
            "kind": kind,
            "change": change,
            "available": member.available(at),
            "other": other,
        })

    def join(self, number: str, tier: int, at: str, home: str = "", welcome: bool = True):
        if number in self.members:
            raise RegisterError(9, "会籍号已存在")
        member = Member(number, tier, at, home)
        self.members[number] = member
        award = grade(tier)["welcome"]
        if welcome and award:
            self.credit(number, at, "JOIN-" + number, award, reason="welcome", store=home)
        return member.totals(at)

    def holder(self, number: str) -> Member:
        account = self.members[number]
        while account.successor:
            account = self.members[account.successor]
        return account

    def credit(
        self,
        number: str,
        at: str,
        ref: str,
        amount: int,
        reason: str = "manual",
        store: str = "",
        source: str = "",
        valid_from: str = "",
        expires: str | None = None,
    ) -> Parcel:
        if ref in self.credits:
            return self.credits[ref]
        member = self.holder(number)
        if amount <= 0:
            raise RegisterError(1, "积分入账数量需大于零")
        if expires is None:
            limit = grade(member.tier)["months"]
            expires = months_later(at, limit) if limit else ""
        entry = Parcel(
            member.number, ref, reason, at, amount, valid_from or at, expires,
            store=store, source=source,
        )
        member.credit(entry)
        self.credits[ref] = entry
        self.activity(member, at, ref, reason, amount, source)
        return entry

    def earn(
        self,
        number: str,
        at: str,
        ref: str,
        net: int,
        store: str = "",
        earn_unit: int = 100,
        multiplier_bp: int = 10000,
        delay: int = 0,
    ):
        member = self.holder(number)
        rules = grade(member.tier)
        base = member_offer(gross=net, earn_unit=earn_unit)["earned"]
        value = base * rules["earn_bp"] * multiplier_bp // 100000000
        if value <= 0:
            return 0
        effective = date.fromisoformat(at) + timedelta(days=delay)
        self.credit(
            number, at, ref, value, "sale", store=store,
            source=ref, valid_from=effective.isoformat(),
        )
        return value

    def reserve(self, number: str, at: str, ref: str, amount: int):
        member = self.holder(number)
        if ref in self.redemptions:
            return self.redemptions[ref]
        if amount <= 0 or amount > member.available(at):
            raise RegisterError(5, "可用积分不足")
        parts = []
        remaining = amount
        for item in member.source_order(at):
            draw = min(remaining, item.available)
            item.reserved += draw
            parts.append(Segment(item, draw))
            remaining -= draw
            if not remaining:
                break
        redemption = Redemption(ref, member.number, at, parts, "reserved")
        self.redemptions[ref] = redemption
        self.activity(member, at, ref, "reserve", -amount)
        return redemption

    def confirm(self, ref: str, at: str):
        redemption = self.redemptions[ref]
        if redemption.status != "reserved":
            raise RegisterError(6, "该预占单已经处理")
        for part in redemption.parts:
            part.parcel.reserved -= part.amount
            part.parcel.spent += part.amount
        redemption.status = "spent"
        redemption.confirmed_at = at
        self.activity(self.holder(redemption.owner), at, ref, "redeem", 0)

    def debit(self, number: str, at: str, ref: str, amount: int):
        self.reserve(number, at, ref, amount)
        self.confirm(ref, at)

    def cancel(self, ref: str, at: str):
        redemption = self.redemptions[ref]
        if redemption.status != "reserved":
            raise RegisterError(6, "该预占单已经处理")
        for part in redemption.parts:
            part.parcel.reserved -= part.amount
        redemption.status = "cancelled"
        redemption.cancelled_at = at
        self.activity(self.holder(redemption.owner), at, ref, "released", redemption.total)

    def refund(self, ref: str, original: str, at: str, amount: int):
        redemption = self.redemptions[original]
        if redemption.status != "spent" or amount > redemption.total - redemption.returned:
            raise RegisterError(7, "本次积分返还与原抵扣明细不符")
        remaining = amount
        for part in reversed(redemption.parts):
            back = min(remaining, part.amount - part.returned)
            part.returned += back
            part.parcel.spent -= back
            remaining -= back
            if not remaining:
                break
        self.activity(self.holder(redemption.owner), at, ref, "refund", amount, original)

    def recall(self, ref: str, original: str, at: str, returned: int, paid: int):
        row = self.credits[original]
        member = self.holder(row.owner)
        processed = self.cancelled_orders[original]
        amount = refund_amount(row.amount, paid, processed, returned)
        self.cancelled_orders[original] += returned
        ordered = [row] + [p for p in member.source_order(at) if p is not row]
        remaining = amount
        for lot in ordered:
            available = lot.available
            applied = min(available, remaining)
            lot.reversed += applied
            remaining -= applied
            if remaining == 0:
                break
        member.debt += remaining
        self.activity(member, at, ref, "recall", -amount, original)

    def transfer(self, source: str, target: str, ref: str, at: str, amount: int):
        original = self.holder(source)
        receiver = self.holder(target)
        if original is receiver or amount <= 0 or amount > original.available(at):
            raise RegisterError(7, "转赠双方或余额不符")
        remaining = amount
        for index, entry in enumerate(original.source_order(at)):
            value = min(remaining, entry.available)
            entry.transferred += value
            self.credit(
                target, at, f"{ref}/{index + 1}", value, "transfer_in", store=entry.store,
                source=source, expires=entry.expires,
            )
            remaining -= value
            if remaining == 0:
                break
        self.activity(original, at, ref, "transfer_out", -amount, target)

    def merge(self, source: str, target: str, at: str, ref: str):
        old = self.holder(source)
        survivor = self.holder(target)
        if old is survivor:
            raise RegisterError(9, "两个会籍已经归并")
        beginning = old.available(at)
        for parcel in old.points:
            parcel.owner = survivor.number
            survivor.points.append(parcel)
        survivor.debt += old.debt
        old.debt = 0
        old.points.clear()
        old.successor = survivor.number
        old.status = "merged"
        self.activity(old, at, ref, "merged", -beginning, target)
        self.activity(survivor, at, ref, "combined", beginning, source)

    def set_status(self, number: str, status: str, at: str, ref: str):
        member = self.holder(number)
        member.status = status
        self.activity(member, at, ref, status, 0)

    def apply(self, action: str, **attributes):
        operations = {
            "join": self.join,
            "status": self.set_status,
            "merge": self.merge,
            "credit": self.credit,
            "earn": self.earn,
            "reserve": self.reserve,
            "confirm": self.confirm,
            "debit": self.debit,
            "cancel": self.cancel,
            "refund": self.refund,
            "recall": self.recall,
            "transfer": self.transfer,
        }
        return operations[action](**attributes)

    def summary(self, as_of: str, window_days: int = 30):
        expiry = date.fromisoformat(as_of) + timedelta(days=window_days)
        warnings = defaultdict(Counter)
        for member in self.members.values():
            for lot in member.source_order(as_of):
                if lot.expires and lot.expires <= expiry.isoformat():
                    warnings[member.number][lot.expires] += lot.available
        return {
            "as_of": as_of,
            "members": [item.totals(as_of) for item in self.members.values()],
            "lots": [lot.describe(as_of) for lot in self.credits.values()],
            "orders": [row.describe() for row in self.redemptions.values()],
            "events": self.events,
            "notices": [
                {"member": owner, "expiry": when, "amount": count}
                for owner, table in warnings.items()
                for when, count in sorted(table.items())
            ],
        }


def passbooks(actions: list[dict], as_of: str, window_days: int = 30) -> dict:
    register = PointsDesk()
    for event in actions:
        if event["at"] <= as_of:
            register.apply(**event)
    return register.summary(as_of, window_days)
