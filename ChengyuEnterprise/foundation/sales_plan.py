"""门店月计划分解、进度推算和同店对照。"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, time, timedelta
from typing import Iterable

from .sales_cube import Selection, nearest, ratio, sales_table
from .summary import compare


def dates(start: str, end: str):
    day = date.fromisoformat(start)
    last = date.fromisoformat(end)
    while day <= last:
        yield day
        day += timedelta(days=1)


def _minute(text: str):
    parsed = time.fromisoformat(text)
    return parsed.hour * 60 + parsed.minute


def _periods(start: str, end: str):
    return [day.isoformat() for day in dates(start, end)]


def _median(items: Iterable[int]):
    values = sorted(items)
    if not values:
        return None
    center = len(values) // 2
    if len(values) % 2:
        return values[center]
    return nearest(values[center - 1] + values[center], 2)


@dataclass(frozen=True)
class CalendarRule:
    store: str
    opens: str = "09:00"
    closes: str = "21:00"
    weekdays: list[int] = field(default_factory=lambda: [1, 2, 3, 4, 5, 6, 7])
    first: str = ""
    last: str = ""
    area: int = 0
    region: str = ""
    format: str = ""
    manager: str = ""
    weights: list[int] = field(default_factory=lambda: [100] * 7)
    profile: list[int] = field(default_factory=list)
    unit: int = 1

    def active(self, stamp: str):
        if self.first and self.first > stamp:
            return False
        if self.last and self.last < stamp:
            return False
        return True


@dataclass(frozen=True)
class Notice:
    day: str
    store: str = ""
    region: str = ""
    action: str = "change"
    through: str = ""
    opens: str = ""
    closes: str = ""
    weight: int | None = None
    uplift_bp: int = 0
    reason: str = ""

    def applies(self, stamp: str, rule: CalendarRule):
        if self.store and rule.store != self.store:
            return False
        if self.region and self.region != rule.region:
            return False
        return self.day <= stamp <= (self.through or self.day)


@dataclass
class WorkDate:
    store: str
    day: str
    weekday: int
    trading: bool
    opens: str
    closes: str
    minutes: int
    weight: int
    changes: list[str] = field(default_factory=list)
    history: int | None = None

    def timestamps(self):
        start = datetime.combine(date.fromisoformat(self.day), time.fromisoformat(self.opens))
        return start, start + timedelta(minutes=self.minutes)

    def passed(self, as_of: datetime, profile: list[int] | None = None):
        opens, closes = self.timestamps()
        if as_of <= opens or not self.trading:
            return 0
        if as_of >= closes:
            return 10000
        elapsed = int((as_of - opens) // timedelta(minutes=1))
        if not profile:
            return nearest(elapsed * 10000, self.minutes)
        index, remaining = divmod(elapsed * len(profile), self.minutes)
        covered = sum(profile[:index]) + remaining * profile[index] // self.minutes
        return nearest(covered * 10000, sum(profile))


class Schedule:
    def __init__(self, rules: list[CalendarRule], overrides: list[Notice]):
        self.windows = {item.store: item for item in rules}
        self.overrides = overrides
        self.history = defaultdict(list)

    @classmethod
    def create(cls, stores: list[dict], changes: list[dict] | None = None):
        return cls([CalendarRule(**row) for row in stores], [Notice(**row) for row in changes or []])

    def remember(self, rows: list[dict]):
        for item in rows:
            if not item.get("trading", True):
                continue
            weekday = date.fromisoformat(item["day"]).isoweekday()
            self.history[item["store"], weekday].append(item["sales"])

    def day(self, branch: str, local: date):
        policy = self.windows[branch]
        weekday = local.isoweekday()
        stamp = local.isoformat()
        opening = policy.opens
        closing = policy.closes
        approved = weekday in policy.weekdays
        weight = policy.weights[weekday - 1]
        changes = []
        highlights = []
        for notice in self.overrides:
            if not notice.applies(stamp, policy):
                continue
            changes.append(notice.reason or notice.action)
            if notice.action == "close":
                approved = False
            elif notice.action == "open":
                approved = True
            elif notice.action == "promote":
                highlights.append(notice)
            opening = notice.opens or opening
            closing = notice.closes or closing
            if notice.weight is not None:
                weight = notice.weight
        length = (_minute(closing) - _minute(opening)) % 1440 or 1440
        if not approved:
            weight = 0
        for offer in highlights:
            regular = weight or policy.weights[weekday - 1]
            weight = nearest(regular * (10000 + offer.uplift_bp), 10000)
        if not policy.active(stamp):
            approved = False
            weight = 0
        samples = self.history[branch, weekday]
        typical = _median(samples) if samples else None
        return WorkDate(
            branch, stamp, weekday, approved, opening, closing,
            length if approved else 0, weight, changes, typical,
        )

    def enumerate(self, since: str, through: str, branches: list[str] | None = None):
        return [
            self.day(store, day)
            for store in branches or self.windows for day in dates(since, through)
        ]


def trading_calendar(
    stores: list[dict], since: str, through: str, changes: list[dict] | None = None,
    history: list[dict] | None = None,
):
    calendar = Schedule.create(stores, changes)
    calendar.remember(history or [])
    result = []
    summary = defaultdict(Counter)
    for work in calendar.enumerate(since, through):
        result.append(asdict(work))
        account = summary[work.store]
        account["dates"] += 1
        account["trading"] += int(work.trading)
        account["minutes"] += work.minutes
        account["weight"] += work.weight
    return {
        "since": since, "through": through, "dates": result,
        "stores": [{"store": name, **totals} for name, totals in summary.items()],
    }


def shares(target: int, basis: list[int]):
    """按天下发整数计划。小数部分最大的营业日依次承接不足一个计量单位的尾差。"""
    denominator = sum(basis)
    if not denominator:
        return [0 for _ in basis]
    portions = []
    fractions = []
    count = 0
    for i, weight in enumerate(basis):
        value, remainder = divmod(abs(target) * weight, denominator)
        portions.append(value)
        fractions.append((remainder, -i))
        count += value
    fractions.sort(reverse=True)
    for _, negative_index in fractions[:abs(target) - count]:
        portions[-negative_index] += 1
    if target < 0:
        return [-amount for amount in portions]
    return portions


@dataclass(frozen=True)
class Budget:
    ref: str
    amount: int
    metric: str = "net"
    stores: tuple[str, ...] = ()
    region: str = ""
    department: str = ""
    since: str = ""
    through: str = ""
    method: str = "calendar"
    fixed: list[dict] = field(default_factory=list)
    factor: dict[str, int] = field(default_factory=dict)
    remarks: str = ""

    def includes(self, item: WorkDate, info: CalendarRule):
        if self.stores and item.store not in self.stores:
            return False
        if self.region and info.region != self.region:
            return False
        if self.since and item.day < self.since:
            return False
        if self.through and item.day > self.through:
            return False
        return True

    def rate(self, slot: WorkDate, store: CalendarRule):
        relative = self.factor.get(slot.store, 10000)
        size = store.unit
        if self.method == "history" and slot.history is not None:
            size = max(0, slot.history)
        elif self.method == "area":
            size = store.area
        elif self.method == "minutes":
            size = slot.minutes
        elif self.method == "flat":
            return relative * int(slot.trading)
        return size * relative * slot.weight


class PlanDesk:
    def __init__(self, schedule: Schedule, dates: list[WorkDate]):
        self.schedule = schedule
        self.dates = dates
        self.entries = []
        self.residual = []
        self.notes = []
        self.by_store = defaultdict(Counter)
        self.by_day = defaultdict(Counter)
        self.total = Counter()
        self.allocated = Counter()

    def assign(self, plan: Budget):
        frozen = {(row["store"], row["day"]): row["amount"] for row in plan.fixed}
        dates = []
        rates = []
        reserve = []
        for item in self.dates:
            store = self.schedule.windows[item.store]
            if not plan.includes(item, store):
                continue
            pin = frozen.pop((item.store, item.day), None)
            if pin is not None and not item.trading:
                self.notes.append({"ref": plan.ref, "store": store.store, "day": item.day, "reason": "closed"})
                pin = None
            dates.append(item)
            reserve.append(pin)
            rates.append(0 if pin is not None else plan.rate(item, store))
        for store, day in frozen:
            self.notes.append({"ref": plan.ref, "store": store, "day": day, "reason": "not_scheduled"})
        reserved = sum(amount for amount in reserve if amount is not None)
        flexible = plan.amount - reserved
        spread = shares(flexible, rates)
        self.total[plan.metric] += plan.amount
        scheduled = 0
        for item, share, fixed, weight in zip(dates, spread, reserve, rates):
            value = share if fixed is None else fixed
            store = self.schedule.windows[item.store]
            entry = {
                **asdict(item), "ref": plan.ref, "metric": plan.metric,
                "department": plan.department, "region": store.region,
                "manager": store.manager, "fixed": fixed is not None, "basis": weight,
                "amount": value, "profile": store.profile,
            }
            self.entries.append(entry)
            self.by_day[item.day][plan.metric] += value
            self.by_store[item.store][plan.metric] += value
            self.allocated[plan.metric] += value
            scheduled += value
        if scheduled != plan.amount:
            self.residual.append({
                "ref": plan.ref, "metric": plan.metric, "amount": plan.amount,
                "assigned": scheduled, "unplaced": plan.amount - scheduled,
            })

    def export(self):
        return {
            "lines": self.entries,
            "stores": [{"store": key, **data} for key, data in self.by_store.items()],
            "daily": [{"day": key, **data} for key, data in sorted(self.by_day.items())],
            "targets": dict(self.total), "allocated": dict(self.allocated),
            "unplaced": self.residual, "review": self.notes,
        }


def allocate_plan(
    stores: list[dict], since: str, through: str, targets: list[dict],
    changes: list[dict] | None = None, history: list[dict] | None = None,
):
    schedule = Schedule.create(stores, changes)
    schedule.remember(history or [])
    planner = PlanDesk(schedule, schedule.enumerate(since, through))
    for source in targets:
        planner.assign(Budget(**source))
    return {"since": since, "through": through, **planner.export()}


@dataclass
class Attainment:
    ref: str
    store: str
    metric: str
    department: str = ""
    applied: int = 0
    planned: int = 0
    posted: int = 0
    pending: int = 0
    minutes: int = 0
    work_days: int = 0
    elapsed: int = 0
    days_left: int = 0

    def add(self, item: dict, progress: int, current: int):
        self.planned += item["amount"]
        self.applied += nearest(item["amount"] * progress, 10000)
        self.posted += current
        self.pending += item["amount"] if not progress else 0
        if item["trading"]:
            self.work_days += 1
            self.minutes += item["minutes"]
            self.elapsed += nearest(item["minutes"] * progress, 10000)
            if progress < 10000:
                self.days_left += 1

    def summary(self):
        projected = ratio(self.posted, self.applied, self.planned)
        remaining = self.planned - self.posted
        required = ratio(max(0, remaining), self.days_left, 1)
        return {
            **asdict(self), "delta": self.posted - self.applied,
            "remaining": remaining, "achievement_bp": ratio(self.posted, self.planned),
            "pace_bp": ratio(self.posted, self.applied), "elapsed_bp": ratio(self.elapsed, self.minutes),
            "projected": projected, "needed_daily": required,
            "gap": self.planned - projected if projected is not None else None,
        }


def _recognition(item: dict, at: datetime):
    fields = {name: item[name] for name in WorkDate.__annotations__ if name in item}
    slot = WorkDate(**fields)
    return slot.passed(at, item.get("profile"))


def track_plan(
    plan: dict, rows: list[dict], at: str, warn_bp: int = 9000, include_daily: bool = True,
):
    """截至本地时刻，按门店营业时段折合应完成金额。"""
    cutoff = datetime.fromisoformat(at)
    relevant = [row for row in rows if datetime.fromisoformat(row["at"]) <= cutoff]
    whole = sales_table(relevant, ["store", "day"])
    departments = sales_table(relevant, ["store", "day", "department"])
    receipt = {(row["store"], row["day"], ""): row for row in whole["items"]}
    receipt.update({
        (row["store"], row["day"], row["department"]): row
        for row in departments["items"] if row["department"]
    })
    entries = []
    targets = {}
    by_store = {}
    seen = set()
    for item in plan["lines"]:
        ref = item["ref"]
        store = item["store"]
        metric = item["metric"]
        department = item["department"]
        key = store, item["day"], department
        values = receipt.get(key, {})
        posted = values.get(metric, 0) or 0
        progress = _recognition(item, cutoff)
        expected = nearest(item["amount"] * progress, 10000)
        targets.setdefault(ref, Attainment(ref, "", metric, department)).add(item, progress, posted)
        branch = by_store.setdefault((ref, store), Attainment(ref, store, metric, department))
        branch.add(item, progress, posted)
        if include_daily:
            entries.append({
                "ref": ref, "store": store, "day": item["day"], "metric": metric,
                "department": department, "planned": item["amount"], "progress_bp": progress,
                "expected": expected, "posted": posted, "delta": posted - expected,
            })
        seen.add((store, item["day"]))
    shops = [record.summary() for record in by_store.values()]
    review = [row for row in shops if row["pace_bp"] is not None and row["pace_bp"] < warn_bp]
    extra = [
        {"store": row["store"], "day": row["day"], "net": row["net"]}
        for row in whole["items"]
        if (row["store"], row["day"]) not in seen and plan["since"] <= row["day"] <= plan["through"]
    ]
    return {
        "at": at, "targets": [record.summary() for record in targets.values()],
        "stores": shops, "slow": review, "daily": entries, "other_sales": extra,
    }


def like_for_like(
    stores: list[dict], rows: list[dict], current: dict, previous: dict,
    changes: list[dict] | None = None, metric: str = "net",
    require_days: int = 1, comparable_days: bool = True,
):
    """两期均在册且有足够完整营业日的门店，按营业日相对顺序配对。"""
    shifts = Schedule.create(stores, changes)
    now, then = (_periods(period["since"], period["through"]) for period in (current, previous))
    summary = sales_table(rows, ["day", "store"])
    amounts = {(item["store"], item["day"]): item.get(metric, 0) or 0 for item in summary["items"]}
    rejected = []
    accepted = []
    by_market = defaultdict(Counter)
    totals = Counter()
    for store, info in shifts.windows.items():
        if not all(info.active(day) for day in (now[0], now[-1], then[0], then[-1])):
            rejected.append({"store": store, "reason": "new_or_closed"})
            continue
        pairs = []
        old_amount = 0
        new_amount = 0
        both = 0
        for index in range(max(len(now), len(then))):
            right = now[index] if index < len(now) else ""
            left = then[index] if index < len(then) else ""
            opened_new = bool(right) and shifts.day(store, date.fromisoformat(right)).trading
            opened_old = bool(left) and shifts.day(store, date.fromisoformat(left)).trading
            shared = opened_old and opened_new
            if shared:
                both += 1
            if comparable_days and not shared:
                continue
            prior = amounts.get((store, left), 0) if opened_old else 0
            value = amounts.get((store, right), 0) if opened_new else 0
            old_amount += prior
            new_amount += value
            pairs.append({"current_day": right, "old_day": left, "shared": shared, **compare(value, prior)})
        if both < require_days:
            rejected.append({"store": store, "reason": "trading_days", "shared": both})
            continue
        by_market[info.region].update(current=new_amount, previous=old_amount, stores=1)
        totals.update(current=new_amount, previous=old_amount)
        accepted.append({
            "store": store, "region": info.region, "common_days": both,
            "pairs": pairs, **compare(new_amount, old_amount),
        })
    markets = [
        {"region": region, "stores": item["stores"], **compare(item["current"], item["previous"])}
        for region, item in by_market.items()
    ]
    return {
        "metric": metric, "stores": accepted, "regions": markets, "excluded": rejected,
        "total": compare(totals["current"], totals["previous"]),
    }
