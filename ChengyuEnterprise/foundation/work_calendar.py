"""门店后台机时与班表。按营业部的作业、班次、共享设备和截止时间排程。"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Iterable

from .abi import RegisterError
from .dispatching import dispatch_batch


@dataclass(frozen=True)
class Clock:
    beginning: datetime
    ending: datetime

    @classmethod
    def period(cls, starts: str, ends: str):
        left = datetime.fromisoformat(starts)
        right = datetime.fromisoformat(ends)
        if right <= left:
            raise RegisterError(1, "作业计划结束早于开始")
        return cls(left, right)

    def tick(self, value: str | int):
        if isinstance(value, int):
            return value
        return (datetime.fromisoformat(value) - self.beginning) // timedelta(seconds=1)

    @property
    def until(self):
        return (self.ending - self.beginning) // timedelta(seconds=1)

    def text(self, n: int | None):
        if n is None:
            return ""
        return (self.beginning + timedelta(seconds=n)).isoformat(timespec="seconds")


@dataclass(frozen=True, order=True)
class Span:
    start: int
    stop: int

    @property
    def duration(self):
        return max(0, self.stop - self.start)

    def contains(self, at: int):
        return self.start <= at < self.stop

    def fits(self, at: int, duration: int):
        return self.contains(at) and at + duration <= self.stop

    def overlap(self, other: "Span"):
        return Span(max(self.start, other.start), min(self.stop, other.stop))

    def subtract(self, closure: "Span"):
        common = self.overlap(closure)
        if not common.duration:
            yield self
            return
        if common.start > self.start:
            yield Span(self.start, common.start)
        if common.stop < self.stop:
            yield Span(common.stop, self.stop)


def _active_shifts(clock: Clock, shifts: list[dict], breaks: list[dict]) -> tuple[Span, ...]:
    scheduled = []
    day = Span(0, clock.until)
    for source in shifts:
        period = Span(clock.tick(source["start"]), clock.tick(source["stop"]))
        part = day.overlap(period)
        if part.duration:
            scheduled.append(part)
    if not shifts:
        scheduled.append(day)
    merged = []
    for current in sorted(scheduled):
        if not merged or current.start > merged[-1].stop:
            merged.append(current)
        else:
            previous = merged.pop()
            merged.append(Span(previous.start, max(previous.stop, current.stop)))
    for block in breaks:
        absence = Span(clock.tick(block["start"]), clock.tick(block["stop"]))
        merged = [portion for period in merged for portion in period.subtract(absence)]
    return tuple(merged)


@dataclass(frozen=True)
class Order:
    id: str
    store_id: str
    kind: str
    seq: int
    released: str | int
    seconds: int
    priority: int = 5
    before: str | int | None = None
    device: str = ""
    destination: str = ""
    group: str = ""
    previous: tuple[str, ...] = ()
    operator: str = ""
    manual: int = 0
    stockroom: str = ""
    starts_after: str | int | None = None
    retries: int = 0
    changeover: int = 0
    batch: str = ""
    label: str = ""


@dataclass
class Task:
    order: Order
    arrived: int
    since: int
    due: int | None
    earliest: int
    held: bool = False
    stage: str = "pending"
    note: str = ""
    operator: str = ""
    machine: str = ""
    begin: int | None = None
    end: int | None = None
    dispatched: int = 0
    effective: int = 0
    donated: int = 0
    inherited: list[str] = field(default_factory=list)
    setup: int = 0
    bumped: int = 0

    @classmethod
    def create(cls, source: dict, clock: Clock, seq: int):
        rows = {"seq": seq, "released": 0, **source}
        if isinstance(rows.get("previous"), str):
            rows["previous"] = [rows["previous"]]
        order = Order(**rows)
        if order.seconds <= 0:
            raise RegisterError(1, f"请为 {order.id} 提供所需机时")
        arrived = clock.tick(order.released)
        earliest = clock.tick(order.starts_after) if order.starts_after is not None else arrived
        due = clock.tick(order.before) if order.before is not None else None
        return cls(order, arrived, arrived, due, earliest)

    @property
    def key(self):
        return self.order.id

    def age(self, now: int):
        return max(0, now - self.since)

    def visible(self, at: int):
        return self.stage == "pending" and self.arrived <= at

    def available(self, at: int):
        return self.visible(at) and self.earliest <= at and not self.held

    def priority(self):
        return max(self.order.priority, self.donated, self.bumped)

    def rank_input(self, at: int) -> dict:
        remaining = None if self.due is None else self.due - at
        return {
            "id": self.key, "seq": self.order.seq,
            "priority": self.priority(), "store_id": self.order.store_id,
            "kind": self.order.kind, "age": self.age(at),
            "remaining": remaining, "retries": self.order.retries,
            "manual": self.order.manual,
        }

    def block(self, reason: str, at: int):
        self.note = reason
        if reason == "station_busy":
            self.since = at

    def begin_work(self, station: "Station", at: int, setup: int, number: int, score: int):
        self.stage = "running"
        self.note = ""
        self.operator = station.name
        self.machine = self.order.device
        self.dispatched = number
        self.effective = score
        self.begin = at
        self.end = at + setup + self.order.seconds
        self.setup = setup

    def finish(self):
        self.stage = "done"
        if self.due is not None and self.end > self.due:
            self.note = "late"

    def result(self, clock: Clock):
        start = self.begin if self.begin is not None else clock.until
        waited = max(0, start - self.arrived)
        actual = self.end if self.end is not None else clock.until
        delay = max(0, actual - self.due) if self.due is not None else 0
        return {
            "id": self.key, "store_id": self.order.store_id, "kind": self.order.kind,
            "position": self.dispatched,
            "arrival": clock.text(self.arrived),
            "operator": self.operator, "device": self.order.device, "batch": self.order.batch,
            "starts": clock.text(self.begin), "ends": clock.text(self.end),
            "due": clock.text(self.due),
            "duration": self.order.seconds, "waited": waited,
            "delay": delay, "changeover": self.setup,
            "state": self.stage, "note": self.note,
            "base": self.order.priority, "effective": self.effective,
            "inherited": self.inherited,
        }


@dataclass
class Station:
    name: str
    hours: tuple[Span, ...]
    stores: tuple[str, ...] = ()
    skills: tuple[str, ...] = ()
    devices: tuple[str, ...] = ()
    simultaneous: int = 1
    turnover: int = 0
    rate: int = 0
    setup: dict[str, int] = field(default_factory=dict)
    active: list[Task] = field(default_factory=list)
    history: list[Task] = field(default_factory=list)
    previous: str = ""
    enabled: bool = True

    @classmethod
    def create(cls, source: dict, clock: Clock):
        fields = dict(source)
        shifts = fields.pop("shifts", [])
        pause = fields.pop("breaks", [])
        hours = _active_shifts(clock, shifts, pause)
        return cls(hours=hours, **fields)

    def accepts(self, item: Order):
        if self.stores and item.store_id not in self.stores:
            return False
        if self.skills and item.kind not in self.skills:
            return False
        if self.devices and item.device and item.device not in self.devices:
            return False
        if item.operator and item.operator != self.name:
            return False
        return True

    def available(self, at: int):
        if not self.enabled or len(self.active) >= self.simultaneous:
            return False
        return any(window.contains(at) for window in self.hours)

    def change(self, item: Order):
        if self.previous == item.kind:
            return 0
        delay = self.turnover if self.previous else 0
        return delay + self.setup.get(item.kind, item.changeover)

    def fits(self, item: Order, at: int):
        duration = item.seconds + self.change(item)
        return any(period.fits(at, duration) for period in self.hours)

    def workload(self):
        return sum(task.order.seconds + task.setup for task in self.history)

    def start(self, item: Task, at: int, number: int, rank: int):
        item.begin_work(self, at, self.change(item.order), number, rank)
        self.active.append(item)
        self.history.append(item)
        self.previous = item.order.kind

    def collect(self, at: int):
        done = []
        for item in list(self.active):
            if item.end <= at:
                item.finish()
                done.append(item)
                self.active.remove(item)
        return done

    def utilization(self, clock: Clock):
        planned = sum(period.duration for period in self.hours) * self.simultaneous
        used = self.workload()
        work = sum(item.order.seconds for item in self.history)
        return {
            "name": self.name,
            "shifts": [{"start": clock.text(piece.start), "stop": clock.text(piece.stop)} for piece in self.hours],
            "assigned": [item.key for item in self.history],
            "capacity_seconds": planned,
            "busy_seconds": used,
            "processing_seconds": work,
            "setup_seconds": used - work,
            "idle_seconds": planned - used,
            "utilization_bp": (used * 10000 + planned // 2) // planned if planned else 0,
            "labor_cost": (self.rate * used + 1800) // 3600,
        }


@dataclass
class Device:
    name: str
    capacity: int = 1
    online: bool = True
    jobs: set[str] = field(default_factory=set)
    uses: int = 0
    busy: int = 0
    peak: int = 0

    def available(self):
        return self.online and len(self.jobs) < self.capacity

    def acquire(self, item: Task):
        self.jobs.add(item.key)
        self.uses += 1
        self.busy += item.order.seconds + item.setup
        self.peak = max(self.peak, len(self.jobs))

    def release(self, item: Task):
        self.jobs.discard(item.key)


class DailyQueue:
    def __init__(
        self, clock: Clock, orders: list[dict], stations: list[dict], devices: list[dict],
        policy: dict, changes: list[dict], inherit: bool = True,
    ):
        self.clock = clock
        self.orders = {}
        self.stations = {}
        self.devices = {}
        self.policy = policy
        self.changes = defaultdict(list)
        self.ticks = {0, self.clock.until}
        self.log = []
        self.dispatches = []
        self.inherit = inherit
        self.active_keys = {}
        for i, source in enumerate(orders, 1):
            item = Task.create(source, clock, i)
            if item.key in self.orders:
                raise RegisterError(9, f"重复作业号 {item.key}")
            self.orders[item.key] = item
            self.ticks.add(item.arrived)
            self.ticks.add(item.earliest)
            if item.due is not None:
                self.ticks.add(item.due - policy.get("due_soon", 0))
            if item.order.device:
                self.devices.setdefault(item.order.device, Device(item.order.device))
        for source in stations:
            station = Station.create(source, clock)
            self.stations[station.name] = station
            for window in station.hours:
                self.ticks.update((window.start, window.stop))
        for item in devices:
            device = Device(**item)
            self.devices[device.name] = device
        for entry in changes:
            at = clock.tick(entry["at"])
            self.changes[at].append(entry)
            self.ticks.add(at)

    def apply_changes(self, at: int):
        for event in self.changes[at]:
            action = event["action"]
            target = event["target"]
            if action in ("online", "offline"):
                self.devices[target].online = action == "online"
            elif action in ("enter", "leave"):
                self.stations[target].enabled = action == "enter"
            else:
                task = self.orders[target]
                if action == "pause":
                    task.held = True
                elif action == "resume":
                    task.held = False
                elif action == "bump":
                    task.bumped = event["priority"]
                elif action == "cancel":
                    if task.stage == "pending":
                        task.stage = "cancelled"
                        task.note = event.get("reason", "")
                else:
                    raise RegisterError(3, f"未登记排班动作 {action}")
            self.log.append({"at": self.clock.text(at), "action": action, "target": target})

    def collect(self, at: int):
        for station in self.stations.values():
            for item in station.collect(at):
                if item.order.device:
                    self.devices[item.order.device].release(item)
                if item.order.group:
                    self.active_keys.pop(item.order.group, None)
                self.log.append({
                    "at": self.clock.text(at), "action": "finish",
                    "target": item.key, "operator": station.name,
                })

    def usable(self, item: Task, at: int) -> bool:
        order = item.order
        if not item.available(at):
            return False
        if order.group and order.group in self.active_keys:
            item.block("same_group", at)
            return False
        for previous in order.previous:
            if previous not in self.orders:
                item.block("missing_input", at)
                return False
            if self.orders[previous].stage != "done":
                item.block("prerequisite", at)
                return False
        if order.device and not self.devices[order.device].available():
            item.block("device_busy", at)
            return False
        return True

    def inherit_priority(self, at: int):
        for task in self.orders.values():
            task.donated = 0
            task.inherited.clear()
        for item in self.orders.values():
            if not item.available(at):
                continue
            for key in item.order.previous:
                prior = self.orders.get(key)
                if prior and prior.visible(at):
                    value = max(item.order.priority, item.bumped)
                    if prior.order.priority < value:
                        prior.donated = max(prior.donated, value)
                        prior.inherited.append(item.key)

    def find_station(self, item: Task, at: int):
        matching = [line for line in self.stations.values() if line.accepts(item.order)]
        if not matching:
            item.block("qualification", at)
            return None
        free = [line for line in matching if line.available(at)]
        if not free:
            item.block("station_busy", at)
            return None
        lines = [line for line in free if line.fits(item.order, at)]
        if not lines:
            item.block("short_shift", at)
            return None
        return min(lines, key=lambda line: (
            line.change(item.order), line.workload(), line.name,
        ))

    def rank(self, at: int):
        if self.inherit:
            self.inherit_priority(at)
        eligible = [item for item in self.orders.values() if self.usable(item, at)]
        if not eligible:
            return []
        vacancies = sum(
            line.simultaneous - len(line.active) for line in self.stations.values() if line.available(at)
        )
        mode = dict(self.policy)
        requested = mode.get("maximum", 0)
        if vacancies:
            mode["maximum"] = min(requested, vacancies) if requested else vacancies
        rows = [item.rank_input(at) for item in eligible]
        batch = dispatch_batch(rows, policy=mode)
        return [row for row in batch["ranking"] if row["accepted"]]

    def dispatch(self, at: int):
        candidates = self.rank(at)
        for row in candidates:
            item = self.orders[row["id"]]
            if not self.usable(item, at):
                continue
            station = self.find_station(item, at)
            if not station:
                continue
            number = len(self.dispatches) + 1
            station.start(item, at, number, row["priority"])
            if item.order.device:
                self.devices[item.order.device].acquire(item)
            if item.order.group:
                self.active_keys[item.order.group] = item.key
            self.ticks.add(item.end)
            self.dispatches.append(item.key)
            self.log.append({
                "at": self.clock.text(at), "action": "start", "target": item.key,
                "operator": station.name, "priority": row["priority"],
                "reasons": row["reasons"], "due": self.clock.text(item.due),
            })

    def run(self):
        at = 0
        while at <= self.clock.until:
            self.collect(at)
            self.apply_changes(at)
            if at == self.clock.until:
                break
            self.dispatch(at)
            self.ticks = {tick for tick in self.ticks if at < tick <= self.clock.until}
            if not self.ticks:
                break
            at = min(self.ticks)
        return self.summary()

    def summary(self):
        details = [item.result(self.clock) for item in self.orders.values()]
        stations = [line.utilization(self.clock) for line in self.stations.values()]
        submitted = [entry for entry in details if entry["state"] == "done"]
        waiting = [entry for entry in details if entry["state"] == "pending"]
        missed = sum(1 for row in details if row["delay"] and row["state"] != "cancelled")
        return {
            "summary": {
                "jobs": len(details),
                "planned": len(submitted),
                "unplaced": len(waiting),
                "missed": missed,
                "peak_wait": max((row["waited"] for row in submitted), default=0),
                "cost": sum(line["labor_cost"] for line in stations),
                "setup_seconds": sum(line["setup_seconds"] for line in stations),
                "idle_seconds": sum(line["idle_seconds"] for line in stations),
            },
            "jobs": details,
            "sequence": self.dispatches,
            "pending": [row["id"] for row in waiting],
            "stations": stations,
            "devices": [
                {"name": device.name, "uses": device.uses, "seconds": device.busy, "peak": device.peak}
                for device in self.devices.values()
            ],
            "events": self.log,
        }


def plan_window(
    starts: str, ends: str, orders: list[dict], stations: list[dict],
    devices: list[dict] | None = None, policy: dict | None = None,
    changes: list[dict] | None = None, inherit: bool = True,
) -> dict:
    clock = Clock.period(starts, ends)
    day = DailyQueue(clock, orders, stations, devices or [], policy or {}, changes or [], inherit)
    return day.run()


def staffing_options(
    starts: str, ends: str, orders: list[dict], options: list[dict],
    devices: list[dict] | None = None, **settings,
):
    scores = []
    plans = {}
    for variant in options:
        code = variant["name"]
        plan = plan_window(
            starts, ends, orders, variant["stations"],
            variant.get("devices", devices), **{**settings, **variant.get("settings", {})},
        )
        plans[code] = plan
        scores.append({"name": code, **plan["summary"]})
    scores.sort(key=lambda entry: (
        entry["unplaced"], entry["missed"], entry["cost"], entry["peak_wait"],
    ))
    return {
        "options": scores,
        "recommended": scores[0]["name"] if scores else "",
        "selected": plans[scores[0]["name"]] if scores else None,
    }


def schedule_sheet(plan: dict, reference: str, branch: str, printer: dict | None = None) -> dict:
    from .printshop import stationery
    fields = [
        {"name": "id", "label": "作业号", "width": 12},
        {"name": "kind", "label": "类型", "width": 15},
        {"name": "store_id", "label": "门店", "width": 9},
        {"name": "operator", "label": "工作台", "width": 10},
        {"name": "starts", "label": "开始", "width": 6, "format": "time"},
        {"name": "ends", "label": "结束", "width": 6, "format": "time"},
        {"name": "duration", "label": "用时秒", "width": 8, "align": "right", "aggregate": "sum"},
    ]
    work = sorted((row for row in plan["jobs"] if row["position"]), key=lambda row: row["position"])
    return stationery(
        "后台作业轮候表", reference, fields, work, printer or {"columns": 80, "rows": 40},
        branch=branch, footer=["值班员 __________    复核人 __________"],
    )
