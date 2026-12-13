"""会员券批次、领用和冲销。"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from .abi import RegisterError
from .member import member_offer


@dataclass(frozen=True)
class Series:
    code: str
    title: str
    starts: str
    ends: str
    threshold: int = 0
    amount: int = 0
    rate_bp: int = 0
    cap: int = 0
    issue_limit: int = 0
    member_limit: int = 1
    household_limit: int = 0
    copies: int = 1
    stores: tuple[str, ...] = ()
    categories: tuple[str, ...] = ()
    channels: tuple[str, ...] = ()
    issuer: str = ""
    sponsor: str = ""
    funding_bp: int = 0
    valid_days: int = 0
    delay: int = 0
    fixed_end: str = ""
    min_tier: int = 0
    allow_transfer: bool = False
    allow_reissue: bool = False
    refund_policy: str = "full"
    reusable_days: int = 0
    stack: bool = False
    print_key: str = ""

    def permitted(self, at: str, store: str, tier: int):
        if at < self.starts or at > self.ends:
            return "outside_period"
        if self.issuer and self.issuer != store:
            return "issuer_only"
        if self.min_tier and self.min_tier > tier:
            return "tier"
        return ""

    def dates(self, at: str) -> tuple[str, str]:
        start = date.fromisoformat(at) + timedelta(days=self.delay)
        expires = self.fixed_end or self.ends
        if self.valid_days:
            active_until = start + timedelta(days=self.valid_days - 1)
            expires = min(expires, active_until.isoformat())
        return start.isoformat(), expires


@dataclass
class Coupon:
    code: str
    issue: Series
    owner: str
    issued: str
    store: str
    household: str
    begins: str
    end: str
    status: str = "issued"
    order: str = ""
    held_by: str = ""
    redeemed: str = ""
    saving: int = 0
    reissued_for: str = ""

    def active(self, at: str):
        if self.status != "issued":
            return self.status
        if at < self.begins:
            return "pending"
        if at > self.end:
            return "expired"
        return "available"

    def quote(
        self, at: str, store: str, member: str, channel: str, lines: list[dict], order: str = ""
    ) -> dict:
        state = self.active(at)
        if state == "reserved" and self.held_by == order:
            state = "available"
        issue = self.issue
        applied_lines = [
            row for row in lines
            if not issue.categories or row.get("category") in issue.categories
        ]
        total = sum(item["amount"] for item in applied_lines)
        if state != "available":
            reason = state
        elif member != self.owner:
            reason = "owner"
        elif issue.stores and store not in issue.stores:
            reason = "store"
        elif issue.channels and channel not in issue.channels:
            reason = "channel"
        elif total < issue.threshold:
            reason = "minimum"
        else:
            reason = ""
        result = member_offer(
            total, threshold=issue.threshold, rate_bp=issue.rate_bp,
            fixed=issue.amount, cap=issue.cap,
        )
        return {
            "code": self.code,
            "offer": issue.code,
            "title": issue.title,
            "eligible": not reason,
            "reason": reason,
            "amount": total,
            "discount": result["campaign_discount"] if not reason else 0,
            "remaining": max(0, issue.threshold - total),
            "skus": [item["sku"] for item in applied_lines],
        }

    def snapshot(self, at: str):
        return {
            "code": self.code,
            "batch": self.issue.code,
            "owner": self.owner,
            "household": self.household,
            "issued": self.issued,
            "store": self.store,
            "begins": self.begins,
            "expires": self.end,
            "state": self.active(at),
            "order": self.order,
            "held": self.held_by,
            "redeemed": self.redeemed,
            "saving": self.saving,
            "reissued_for": self.reissued_for,
        }


class CouponDesk:
    def __init__(self, batches: list[Series]):
        self.batches = {item.code: item for item in batches}
        self.coupons = {}
        self.distributed = Counter()
        self.by_member = Counter()
        self.by_household = Counter()
        self.redemptions = []
        self.reversed = Counter()
        self.histories = []

    def _serial(self, batch: Series):
        prefix = batch.print_key or batch.code
        number = self.distributed[batch.code] + 1
        return f"{prefix}-{number:06}"

    def apply_limit(self, batch: Series, member: str, household: str) -> str:
        key = batch.code
        if batch.issue_limit and self.distributed[key] >= batch.issue_limit:
            return "sold_out"
        if batch.member_limit and self.by_member[key, member] >= batch.member_limit:
            return "personal_limit"
        if household and batch.household_limit and self.by_household[key, household] >= batch.household_limit:
            return "household_limit"
        return ""

    def issue(
        self,
        batch: str,
        at: str,
        store: str,
        member: str,
        tier: int = 0,
        household: str = "",
        serial: str = "",
    ):
        series = self.batches[batch]
        reason = series.permitted(at, store, tier) or self.apply_limit(series, member, household)
        if reason:
            return {"issued": [], "reason": reason}
        examples = []
        for index in range(series.copies):
            code = serial or self._serial(series)
            if serial and series.copies > 1:
                code = f"{serial}/{index + 1}"
            if code in self.coupons:
                raise RegisterError(9, "发券号码已使用")
            start, end = series.dates(at)
            new = Coupon(code, series, member, at, store, household, start, end)
            self.coupons[code] = new
            self.distributed[batch] += 1
            self.by_member[batch, member] += 1
            if household:
                self.by_household[batch, household] += 1
            examples.append(new.snapshot(at))
        return {"issued": examples, "reason": ""}

    def transfer(self, code: str, owner: str, recipient: str, at: str, household: str = ""):
        coupon = self.coupons[code]
        if coupon.active(at) != "available" or coupon.owner != owner or not coupon.issue.allow_transfer:
            return {"code": code, "decision": "declined"}
        coupon.owner = recipient
        coupon.household = household
        return {"code": code, "decision": "transferred", "owner": recipient}

    def list_offers(self, member: str, at: str, store: str, lines: list[dict], channel: str = "store"):
        offers = []
        for item in self.coupons.values():
            if item.owner == member:
                quote = item.quote(at, store, member, channel, lines)
                offers.append({**quote, "expiry": item.end})
        offers.sort(key=lambda row: (not row["eligible"], -row["discount"], row["expiry"], row["code"]))
        return {"offers": offers}

    def reserve(
        self, code: str, order: str, at: str, store: str, member: str,
        lines: list[dict], channel: str = "store",
    ):
        coupon = self.coupons[code]
        result = coupon.quote(at, store, member, channel, lines, order)
        if not result["eligible"]:
            return result
        coupon.status = "reserved"
        coupon.held_by = order
        return result

    def release(self, code: str, order: str, at: str):
        coupon = self.coupons[code]
        if coupon.status != "reserved" or order != coupon.held_by:
            return {"code": code, "decision": "not_reserved"}
        coupon.held_by = ""
        coupon.status = "issued"
        return coupon.snapshot(at)

    def redeem(
        self, code: str, order: str, at: str, store: str, member: str,
        lines: list[dict], channel: str = "store",
    ):
        coupon = self.coupons[code]
        quote = coupon.quote(at, store, member, channel, lines, order)
        if not quote["eligible"]:
            return quote
        coupon.status = "redeemed"
        coupon.order = order
        coupon.held_by = ""
        coupon.redeemed = at
        coupon.saving = quote["discount"]
        amount = sum(item["amount"] for item in lines)
        share = (coupon.saving * coupon.issue.funding_bp + 5000) // 10000
        redemption = {
            "code": code,
            "batch": coupon.issue.code,
            "order": order,
            "store": store,
            "member": member,
            "at": at,
            "amount": amount,
            "discount": coupon.saving,
            "sponsor": coupon.issue.sponsor,
            "funded": share,
            "net": amount - coupon.saving,
        }
        self.redemptions.append(redemption)
        return {**quote, **redemption}

    def refund(self, code: str, order: str, at: str, returned: int, new_code: str = ""):
        original = self.coupons[code]
        if original.order != order or original.status != "redeemed":
            return {"decision": "no_redemption"}
        charge = next(row for row in self.redemptions if row["code"] == code)
        terms = original.issue
        self.reversed[code] += returned
        balance = charge["amount"] - self.reversed[code]
        return_coupon = terms.refund_policy == "always" or (
            terms.refund_policy == "full" and balance == 0
        )
        if not return_coupon:
            return {"decision": "no_coupon", "balance": balance}
        if original.end < at and not terms.allow_reissue:
            return {"decision": "expired"}
        expiry = original.end
        if terms.reusable_days:
            expiry = (date.fromisoformat(at) + timedelta(days=terms.reusable_days - 1)).isoformat()
        serial = new_code or code + "R"
        if serial in self.coupons:
            return {"decision": "already_returned"}
        restored = Coupon(
            serial, terms, original.owner, at, original.store, original.household,
            at, expiry, reissued_for=code,
        )
        self.coupons[serial] = restored
        original.status = "refunded"
        return {"decision": "reissued", "remaining": balance, "coupon": restored.snapshot(at)}

    def act(self, action: str, **options):
        route = {
            "issue": self.issue,
            "offers": self.list_offers,
            "transfer": self.transfer,
            "reserve": self.reserve,
            "release": self.release,
            "redeem": self.redeem,
            "refund": self.refund,
        }
        result = route[action](**options)
        self.histories.append({"action": action, "at": options["at"], **result})

    def report(self, as_of: str):
        counters = defaultdict(Counter)
        summary = defaultdict(Counter)
        views = []
        for coupon in self.coupons.values():
            item = coupon.snapshot(as_of)
            views.append(item)
            counters[item["batch"]][item["state"]] += 1
        for row in self.redemptions:
            code = row["code"]
            if self.coupons[code].status == "refunded":
                continue
            key = (row["sponsor"], row["store"])
            summary[key]["amount"] += row["amount"]
            summary[key]["discount"] += row["discount"]
            summary[key]["funded"] += row["funded"]
            summary[key]["orders"] += 1
        return {
            "coupons": views,
            "movements": self.histories,
            "redemptions": self.redemptions,
            "batch_status": {key: dict(row) for key, row in counters.items()},
            "settlement": [
                {"sponsor": sponsor, "store": store, **row}
                for (sponsor, store), row in sorted(summary.items())
            ],
        }


def coupon_book(batches: list[dict], actions: list[dict], as_of: str) -> dict:
    desk = CouponDesk([Series(**row) for row in batches])
    for event in actions:
        if event["at"] <= as_of:
            desk.act(**event)
    return desk.report(as_of)
