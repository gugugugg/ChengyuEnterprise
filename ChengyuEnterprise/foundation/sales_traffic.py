"""客流计数和营业工时。门店按营业班历切时段，自动门计数器按实际时钟上报。"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta
from typing import Iterable

from .abi import RegisterError
from .sales_cube import nearest, ratio, sales_table
from .sales_plan import Schedule, WorkDate


@dataclass(frozen=True)
class Meter:
    store: str
    entrance: str
    incoming: int = 0
    outgoing: int = 0
    style: str = "cumulative"
    modulus: int = 0
    employee_bp: int = 0
    group_bp: int = 10000
    active: bool = True


@dataclass(frozen=True)
class Detection:
    store: str
    entrance: str
    at: str
    incoming: int
    outgoing: int = 0
    staff: int | None = None
    reset: bool = False
    revision: int = 1
    skip: bool = False
    memo: str = ""

    def identity(self):
        return self.store, self.entrance, self.at


class VisitMeter:
    def __init__(self, unit: Meter):
        self.setup = unit
        self.first = unit.incoming
        self.last = unit.outgoing
        self.totals = Counter()

    def change(self, value: int, last: int, reset: bool):
        if self.setup.style == "period" or reset:
            return value
        if value > last:
            return value - last
        if self.setup.modulus:
            return self.setup.modulus - last + value
        return value

    def capture(self, line: Detection):
        plus = self.change(line.incoming, self.first, line.reset)
        minus = self.change(line.outgoing, self.last, line.reset)
        self.first = line.incoming
        self.last = line.outgoing
        if line.skip or not self.setup.active:
            self.totals["ignored"] += 1
            return None
        remove = line.staff
        if remove is None:
            remove = nearest(plus * self.setup.employee_bp, 10000)
        guests = max(0, plus - remove)
        parties = nearest(guests * 10000, self.setup.group_bp)
        self.totals.update(
            incoming=plus, outgoing=minus, staff=remove,
            visitors=guests, parties=parties, observations=1,
        )
        return {
            "store": line.store, "entrance": line.entrance, "at": line.at,
            "incoming": plus, "outgoing": minus, "staff": remove,
            "visitors": guests, "parties": parties, "reset": line.reset,
        }


def footfall(meters: list[dict], readings: list[dict]):
    """同一门店、入口和时刻采用最后一次校正，原始读数可按时段或累计提交。"""
    desks = {}
    for source in meters:
        meter = Meter(**source)
        desks[meter.store, meter.entrance] = VisitMeter(meter)
    log = {}
    duplicates = []
    for data in readings:
        item = Detection(**data)
        key = item.identity()
        if key in log:
            prior = log[key]
            if prior.revision > item.revision:
                duplicates.append(asdict(item))
                continue
            duplicates.append(asdict(prior))
        log[key] = item
    entries = []
    missing = []
    store_totals = defaultdict(Counter)
    for row in sorted(log.values(), key=lambda record: record.at):
        device = desks.get((row.store, row.entrance))
        if device is None:
            missing.append(asdict(row))
            continue
        delta = device.capture(row)
        if not delta:
            continue
        entries.append(delta)
        for column in ("incoming", "outgoing", "staff", "visitors", "parties"):
            store_totals[row.store][column] += delta[column]
    return {
        "entries": entries,
        "entrances": [
            {"store": shop, "entrance": entry, **device.totals}
            for (shop, entry), device in desks.items()
        ],
        "stores": [{"store": shop, **totals} for shop, totals in store_totals.items()],
        "superseded": duplicates, "unregistered": missing,
    }


@dataclass(frozen=True, order=True)
class Segment:
    start: datetime
    end: datetime

    @classmethod
    def read(cls, source: dict):
        return cls(datetime.fromisoformat(source["start"]), datetime.fromisoformat(source["end"]))

    @property
    def seconds(self):
        return max(0, (self.end - self.start) // timedelta(seconds=1))

    def between(self, other):
        return Segment(max(self.start, other.start), min(self.end, other.end))

    def includes(self, stamp):
        return self.start <= stamp < self.end

    def without(self, periods: list["Segment"]):
        remaining = self.seconds
        for slot in periods:
            remaining -= self.between(slot).seconds
        return max(0, remaining)


def union(periods: Iterable[Segment]):
    merged = []
    for window in sorted(periods):
        if not window.seconds:
            continue
        if merged and merged[-1].end >= window.start:
            last = merged.pop()
            merged.append(Segment(last.start, max(last.end, window.end)))
        else:
            merged.append(window)
    return merged


@dataclass
class Labor:
    store: str
    clerk: str
    start: str
    end: str
    hourly: int = 0
    role: str = "cashier"
    section: str = ""
    breaks: list[dict] = field(default_factory=list)
    commission_bp: int = 0
    fixed: int = 0
    task: str = ""
    premium_bp: int = 10000

    def __post_init__(self):
        self.shift = Segment(datetime.fromisoformat(self.start), datetime.fromisoformat(self.end))
        self.recess = union(Segment.read(row) for row in self.breaks if not row.get("paid"))
        self.meetings = union(Segment.read(row) for row in self.breaks)
        self.paid = self.shift.without(self.recess)

    def sliced(self, window: Segment):
        span = self.shift.between(window)
        if not span.seconds:
            return None
        active = span.without(self.meetings)
        paid = span.without(self.recess)
        fee = self.fixed if span.start == self.shift.start else 0
        hourly = nearest(paid * self.premium_bp * self.hourly, 3600 * 10000)
        return {
            "clerk": self.clerk, "role": self.role, "section": self.section,
            "seconds": span.seconds, "serving": active, "paid": paid, "task": self.task,
            "allowance": fee, "wage": hourly + fee, "commission_bp": self.commission_bp,
        }


@dataclass
class Interval:
    segment: Segment
    shop: str
    day: str
    area: int
    customers: Counter = field(default_factory=Counter)
    clerks: list[dict] = field(default_factory=list)
    ledger: list[dict] = field(default_factory=list)

    def exports(self):
        money = sales_table(self.ledger, [])["total"]
        employees = []
        for worker in self.clerks:
            sales = sum(
                row["net"] for row in self.ledger
                if row["operator"] == worker["clerk"]
                and (not worker["section"] or row["department"] == worker["section"])
            )
            award = nearest(sales * worker["commission_bp"], 10000)
            employees.append({**worker, "sales": sales, "commission": award, "wage": worker["wage"] + award})
        wages = sum(row["wage"] for row in employees)
        paid = sum(row["paid"] for row in self.clerks)
        active = sum(row["serving"] for row in self.clerks)
        visitors = self.customers["visitors"]
        buyer_groups = self.customers["parties"]
        return {
            "store": self.shop, "day": self.day,
            "start": self.segment.start.isoformat(), "end": self.segment.end.isoformat(),
            "minutes": self.segment.seconds // 60,
            "visitors": visitors, "parties": buyer_groups,
            "tickets": money["tickets"], "net": money["net"], "margin": money["margin"],
            "refunds": money["refunds"], "units": money["quantity"],
            "conversion_bp": ratio(money["tickets"], buyer_groups),
            "visit_value": ratio(money["net"], visitors, 1),
            "staff": len({row["clerk"] for row in self.clerks}),
            "paid_seconds": paid, "service_seconds": active, "wages": wages,
            "contribution": money["margin"] - wages,
            "per_hour": ratio(money["net"], paid, 3600),
            "per_sqm": ratio(money["net"], self.area, 1),
            "efficiency_bp": ratio(active, paid),
            "tickets_per_hour": ratio(money["tickets"], active, 3600),
            "employees": employees,
        }


class ServiceDay:
    def __init__(self, timetable: WorkDate, minutes: int, area: int):
        self.date = timetable
        opening, closing = timetable.timestamps()
        self.period = Segment(opening, closing)
        self.whole = Interval(self.period, timetable.store, timetable.day, area)
        self.slots = []
        self.step = timedelta(minutes=minutes)
        if self.step <= timedelta(0):
            raise RegisterError(1, "时段分钟数须为正数")
        cursor = opening
        while cursor < closing:
            stop = min(closing, cursor + self.step)
            self.slots.append(Interval(Segment(cursor, stop), timetable.store, timetable.day, area))
            cursor = stop

    def settle(self, labor: Labor):
        combined = labor.sliced(self.period)
        if not combined:
            return
        self.whole.clerks.append(combined)
        for part in self.slots:
            local = labor.sliced(part.segment)
            if local:
                part.clerks.append(local)

    def enter(self, at: datetime, data: dict, receipt: bool):
        if not self.period.includes(at):
            return False
        pos = (at - self.period.start) // self.step
        for area in (self.whole, self.slots[pos]):
            if receipt:
                area.ledger.append(data)
            else:
                for field in ("visitors", "parties"):
                    area.customers[field] += data[field]
        return True

    def detail(self):
        return [part.exports() for part in self.slots]


def store_yield(
    stores: list[dict], since: str, through: str, rows: list[dict],
    visits: list[dict], attendance: list[dict], interval: int = 60,
    changes: list[dict] | None = None, detail: bool = True,
):
    """营业时段左闭右开，支持跨午夜班。工时费和固定补贴为分。"""
    hours = Schedule.create(stores, changes)
    dates = {}
    by_store = defaultdict(list)
    for entry in hours.enumerate(since, through):
        if not entry.trading:
            continue
        trace = ServiceDay(entry, interval, hours.windows[entry.store].area)
        dates[entry.store, entry.day] = trace
        by_store[entry.store].append(trace)
    overtime = []
    for clock in attendance:
        assignment = Labor(**clock)
        allocated = 0
        for work in by_store[assignment.store]:
            work.settle(assignment)
            scheduled = assignment.shift.between(work.period)
            allocated += scheduled.without(assignment.recess)
        if allocated < assignment.paid:
            overtime.append({
                "store": assignment.store, "clerk": assignment.clerk,
                "from": assignment.start, "unscheduled": assignment.paid - allocated,
            })
    outside = []
    for kind, collection in (("entry", visits), ("ticket", rows)):
        for item in collection:
            stamp = datetime.fromisoformat(item["at"])
            for work in by_store[item["store"]]:
                if work.enter(stamp, item, kind == "ticket"):
                    break
            else:
                outside.append({
                    "store": item["store"], "at": item["at"], "kind": kind,
                    "reference": item.get("ticket", item.get("entrance")),
                })
    reports = []
    periods = []
    for key, workspace in dates.items():
        reports.append(workspace.whole.exports())
        if detail:
            periods.extend(workspace.detail())
    return {
        "days": reports, "intervals": periods, "unscheduled": overtime,
        "outside": outside, "interval_minutes": interval,
    }


@dataclass(frozen=True)
class Staffing:
    service_seconds: int
    headroom_bp: int = 1500
    minimum: int = 1
    maximum: int = 0
    hourly: int = 0
    conversion_bp: int | None = None


def staffing_demand(report: dict, policy: dict, stores: dict[str, dict] | None = None):
    """按客群数、成交比例和单客服务时间估计下一周期柜台岗位数。"""
    rows = []
    summary = defaultdict(Counter)
    store_rules = stores or {}
    for record in report["intervals"]:
        code = record["store"]
        terms = Staffing(**{**policy, **store_rules.get(code, {})})
        tickets = record["tickets"]
        if terms.conversion_bp is not None:
            tickets = nearest(record["parties"] * terms.conversion_bp, 10000)
        workload = tickets * terms.service_seconds
        seconds = record["minutes"] * 60
        capacity = max(1, seconds * (10000 - terms.headroom_bp) // 10000)
        forecast = max(terms.minimum, -(-workload // capacity))
        seats = min(forecast, terms.maximum) if terms.maximum else forecast
        current = record["staff"]
        labor = nearest(seats * seconds * terms.hourly, 3600)
        additional = max(0, seats - current)
        unfilled = max(0, forecast - seats)
        summary[code].update(
            demand=forecast, filled=seats, staff=current, unfilled=unfilled,
            predicted_tickets=tickets, labor=labor, additions=additional,
        )
        rows.append({
            "store": code, "day": record["day"], "start": record["start"], "end": record["end"],
            "customers": tickets, "workload_seconds": workload, "capacity_seconds": capacity,
            "demand": forecast, "seats": seats, "current": current,
            "additional": additional, "unfilled": unfilled, "predicted_wage": labor,
        })
    return {"periods": rows, "stores": [{"store": code, **data} for code, data in summary.items()]}
