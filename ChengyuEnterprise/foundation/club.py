"""会籍续期、跨店消费与家庭账户等级计划。"""

from __future__ import annotations

import calendar
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Iterable

from .abi import RegisterError
from .member import grade
from .passbook import months_later


@dataclass(frozen=True)
class Requirement:
    tier: int
    spending: int = 0
    orders: int = 0
    visits: int = 0
    distinct_stores: int = 0
    months: int = 0
    renewal_bp: int = 10000
    membership_days: int = 0
    categories: int = 0
    points_gift: int = 0

    def assess(self, record: Score, current: int) -> dict:
        target = self.spending
        if current >= self.tier:
            target = (target * self.renewal_bp + 9999) // 10000
        remaining = {
            "spending": target - record.net,
            "orders": self.orders - record.orders,
            "visits": self.visits - len(record.days),
            "distinct_stores": self.distinct_stores - len(record.stores),
            "months": self.months - len(record.months),
            "membership_days": self.membership_days - record.membership_days,
            "categories": self.categories - len(record.categories),
        }
        unmet = {key: value for key, value in remaining.items() if value > 0}
        return {"tier": self.tier, "achieved": not unmet, "missing": unmet}


@dataclass(frozen=True)
class Profile:
    number: str
    joined: str
    home: str
    tier: int = 1
    household: str = ""
    birthday: str = ""
    expiry: str = ""
    protected_until: str = ""
    status: str = "active"
    sponsor: str = ""
    current_points: int = 0
    region: str = ""

    def anniversary(self, as_of: str) -> str:
        stamp = date.fromisoformat(as_of)
        start = date.fromisoformat(self.joined)
        day = min(start.day, calendar.monthrange(stamp.year, start.month)[1])
        day_this_year = date(stamp.year, start.month, day)
        if day_this_year <= stamp:
            return day_this_year.isoformat()
        day = min(start.day, calendar.monthrange(stamp.year - 1, start.month)[1])
        return date(stamp.year - 1, start.month, day).isoformat()

    def birthday_for(self, year: int) -> date | None:
        if not self.birthday:
            return None
        day = date.fromisoformat(self.birthday)
        chosen = min(day.day, calendar.monthrange(year, day.month)[1])
        return date(year, day.month, chosen)


@dataclass(frozen=True)
class Purchase:
    ref: str
    number: str
    day: str
    store: str
    amount: int
    refunded: int = 0
    status: str = "settled"
    excluded: int = 0
    categories: tuple[str, ...] = ()
    channel: str = "store"
    guest: str = ""
    rate_bp: int = 10000

    @property
    def sales(self):
        return max(0, self.amount - self.refunded - self.excluded)

    @property
    def eligible(self):
        return self.sales > 0 and self.status in ("settled", "partial", "completed")

    @property
    def weighted(self):
        return (self.sales * self.rate_bp + 5000) // 10000


@dataclass
class Score:
    first: str
    last: str
    membership_days: int
    net: int = 0
    unadjusted: int = 0
    orders: int = 0
    days: set[str] = field(default_factory=set)
    stores: set[str] = field(default_factory=set)
    months: set[str] = field(default_factory=set)
    categories: set[str] = field(default_factory=set)
    channels: Counter = field(default_factory=Counter)
    contribution: Counter = field(default_factory=Counter)

    def include(self, payment: Purchase):
        if not payment.eligible or payment.day < self.first or payment.day > self.last:
            return False
        self.orders += 1
        self.net += payment.weighted
        self.unadjusted += payment.sales
        self.days.add(payment.day)
        self.stores.add(payment.store)
        self.months.add(payment.day[:7])
        self.categories.update(payment.categories)
        self.channels[payment.channel] += payment.sales
        self.contribution[payment.number] += payment.weighted
        return True

    def summary(self):
        return {
            "from": self.first,
            "to": self.last,
            "membership_days": self.membership_days,
            "sales": self.unadjusted,
            "spending": self.net,
            "orders": self.orders,
            "visits": len(self.days),
            "stores": sorted(self.stores),
            "months": sorted(self.months),
            "categories": sorted(self.categories),
            "channels": dict(self.channels),
            "contributors": dict(self.contribution),
        }


@dataclass(frozen=True)
class GradePolicy:
    cycle: str = "rolling"
    months: int = 12
    group: bool = False
    immediate: bool = True
    demote_one: bool = True
    base: int = 1
    validity: int = 12
    grace: int = 0

    def window(self, customer: Profile, day: str):
        if self.cycle == "calendar":
            boundary = day[:4] + "-01-01"
        elif self.cycle == "anniversary":
            boundary = customer.anniversary(day)
        elif self.cycle == "rolling":
            since = date.fromisoformat(months_later(day, -self.months)) + timedelta(days=1)
            boundary = since.isoformat()
        else:
            raise RegisterError(3, "未登记的会籍周期")
        return max(boundary, customer.joined)

    def reserve(self, customer: Profile, as_of: str, qualified: int):
        current = customer.tier
        if customer.status != "active":
            return current, "not_active"
        if qualified > current and self.immediate:
            return qualified, "upgrade"
        if customer.protected_until and customer.protected_until >= as_of:
            return current, "protected"
        if customer.expiry:
            expiry = date.fromisoformat(customer.expiry)
            until = expiry + timedelta(days=self.grace)
            if as_of < until.isoformat():
                return current, "not_due"
        if qualified < current and self.demote_one:
            return max(current - 1, qualified), "lower"
        if qualified == current:
            return current, "keep"
        return qualified, "upgrade" if qualified > current else "lower"


class Club:
    def __init__(
        self,
        customers: Iterable[Profile],
        activities: Iterable[Purchase],
        rules: Iterable[Requirement],
        policy: GradePolicy,
    ):
        self.members = {person.number: person for person in customers}
        self.policy = policy
        self.rules = sorted(rules, key=lambda rule: rule.tier)
        self.households = defaultdict(list)
        self.history = defaultdict(list)
        for person in self.members.values():
            if person.household:
                self.households[person.household].append(person.number)
        for event in activities:
            self.history[event.number].append(event)

    def participants(self, person: Profile):
        if person.household and self.policy.group:
            return self.households[person.household]
        return [person.number]

    def activity(self, customer: Profile, as_of: str):
        since = self.policy.window(customer, as_of)
        duration = date.fromisoformat(as_of) - date.fromisoformat(customer.joined)
        score = Score(since, as_of, duration.days)
        for number in self.participants(customer):
            for row in self.history[number]:
                score.include(row)
        return score

    def evaluate(self, customer: Profile, as_of: str):
        score = self.activity(customer, as_of)
        observed = []
        highest = self.policy.base
        gifts = {}
        for rule in self.rules:
            condition = rule.assess(score, customer.tier)
            observed.append(condition)
            if condition["achieved"] and rule.tier >= highest:
                highest = rule.tier
                gifts[highest] = rule.points_gift
        offered, reason = self.policy.reserve(customer, as_of, highest)
        schedule = grade(offered)
        bonus = gifts.get(offered, 0) if reason == "upgrade" else 0
        retained = min(schedule["carry_cap"], customer.current_points)
        expiry = customer.expiry
        if reason in ("upgrade", "lower", "keep"):
            expiry = months_later(as_of, self.policy.validity)
        return {
            "number": customer.number,
            "home": customer.home,
            "status": customer.status,
            "score": score.summary(),
            "requirements": observed,
            "current": customer.tier,
            "qualified": highest,
            "next": offered,
            "decision": reason,
            "bonus": bonus,
            "old_expiry": customer.expiry,
            "new_expiry": expiry,
            "carry": retained,
            "excess": customer.current_points - retained,
            "rate_bp": schedule["rate"],
        }

    def roster(self, as_of: str):
        rows = []
        transition = Counter()
        decisions = Counter()
        bonused = Counter()
        for customer in self.members.values():
            if customer.joined > as_of:
                continue
            result = self.evaluate(customer, as_of)
            rows.append(result)
            transition[(result["current"], result["next"])] += 1
            decisions[result["decision"]] += 1
            bonused[customer.home] += result["bonus"]
        return {
            "as_of": as_of,
            "members": rows,
            "decisions": dict(decisions),
            "transitions": [
                {"previous": key[0], "next": key[1], "count": value}
                for key, value in sorted(transition.items())
            ],
            "bonuses": dict(bonused),
        }


def club_review(
    members: list[dict], activities: list[dict], requirements: list[dict], as_of: str,
    policy: dict | None = None,
) -> dict:
    desk = Club(
        (Profile(**row) for row in members),
        (Purchase(**entry) for entry in activities),
        (Requirement(**rule) for rule in requirements),
        GradePolicy(**(policy or {})),
    )
    return desk.roster(as_of)


def birthday_window(
    members: list[dict],
    start: str,
    days: int,
    previously_issued: list[dict] | None = None,
    minimum_tier: int = 1,
    valid_days: int = 7,
):
    issued = {(row["number"], row["year"]) for row in previously_issued or ()}
    beginning = date.fromisoformat(start)
    through = beginning + timedelta(days=days - 1)
    queue = []
    skipped = Counter()
    for raw in members:
        profile = Profile(**raw)
        if profile.status != "active" or profile.tier < minimum_tier:
            skipped["ineligible"] += 1
            continue
        if not profile.birthday:
            skipped["no_birthday"] += 1
            continue
        for year in range(beginning.year, through.year + 1):
            equivalent = profile.birthday_for(year)
            if not beginning <= equivalent <= through:
                continue
            if (profile.number, year) in issued:
                skipped["existing"] += 1
                continue
            if profile.joined > equivalent.isoformat():
                skipped["not_yet"] += 1
                continue
            last = equivalent + timedelta(days=valid_days - 1)
            queue.append({
                "number": profile.number,
                "home": profile.home,
                "tier": profile.tier,
                "year": year,
                "day": equivalent.isoformat(),
                "until": last.isoformat(),
            })
    queue.sort(key=lambda row: (row["day"], row["home"], row["number"]))
    return {"queue": queue, "skipped": dict(skipped)}


def members_by_spend(
    members: list[dict], activities: list[dict], as_of: str,
    recency_days: list[int], frequency: list[int], monetary: list[int],
    active_days: int = 365,
):
    observation = date.fromisoformat(as_of)
    since = (observation - timedelta(days=active_days - 1)).isoformat()
    by_member = defaultdict(list)
    for entry in activities:
        ticket = Purchase(**entry)
        if ticket.eligible and since <= ticket.day <= as_of:
            by_member[ticket.number].append(ticket)

    customer_rows = []
    summaries = Counter()
    for member in members:
        profile = Profile(**member)
        transactions = by_member[profile.number]
        if profile.joined > as_of or profile.status != "active":
            continue
        if not transactions:
            label = "new" if profile.joined >= since else "dormant"
            row = {"number": profile.number, "home": profile.home, "segment": label}
        else:
            last = max(order.day for order in transactions)
            stale = (observation - date.fromisoformat(last)).days
            orders = len(transactions)
            value = sum(order.sales for order in transactions)
            r = 1 + sum(stale <= threshold for threshold in recency_days)
            f = 1 + sum(orders >= threshold for threshold in frequency)
            m = 1 + sum(value >= threshold for threshold in monetary)
            label = f"R{r}F{f}M{m}"
            row = {
                "number": profile.number,
                "home": profile.home,
                "segment": label,
                "last": last,
                "days": stale,
                "visits": orders,
                "net": value,
                "average": value // orders,
            }
        summaries[label] += 1
        customer_rows.append(row)
    return {"as_of": as_of, "members": customer_rows, "counts": dict(summaries)}
