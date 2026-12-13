"""门店营业时段、区域时差表和中心清算日。"""

from __future__ import annotations

import ctypes as ct
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from enum import IntEnum
from functools import lru_cache
from typing import Iterable

from .abi import Record, RegisterError, Status, check, entry


class Missing(IntEnum):
    REJECT = 0
    NEXT = 1
    PREVIOUS = 2
    SLIDE = 3


class _Offset(Record):
    _fields_ = [("at", ct.c_int64), ("minutes", ct.c_int32)]


class _Instant(Record):
    _fields_ = [
        ("utc", ct.c_int64),
        ("wall", ct.c_int64),
        ("adjusted", ct.c_int64),
        ("offset", ct.c_int32),
        ("period", ct.c_int32),
        ("fold", ct.c_int32),
        ("occurrences", ct.c_int32),
    ]


class _Wall(Record):
    _fields_ = [
        ("clock", ct.c_int64),
        ("fold", ct.c_int32),
        ("missing", ct.c_int32),
    ]


class _Plan(Record):
    _fields_ = [
        ("offset", ct.c_int32),
        ("cutover", ct.c_int32),
        ("boundary_fold", ct.c_int32),
        ("missing", ct.c_int32),
        ("late_margin", ct.c_int32),
    ]


class _Hours(Record):
    _fields_ = [
        ("date", ct.c_int64),
        ("starts", ct.c_int64),
        ("stops", ct.c_int64),
        ("seconds", ct.c_int64),
        ("upload_until", ct.c_int64),
        ("opening_offset", ct.c_int32),
        ("closing_offset", ct.c_int32),
    ]


_EPOCH = datetime(2000, 1, 1)


def _parse(text: str):
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def _to_second(dt: datetime):
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return (dt - _EPOCH) // timedelta(seconds=1)


def _from_second(stamp: int):
    return _EPOCH + timedelta(seconds=stamp)


def _utc_text(stamp: int):
    return _from_second(stamp).isoformat(timespec="seconds") + "Z"


def _as_seconds(value: str):
    at = time.fromisoformat(value)
    return at.hour * 3600 + at.minute * 60 + at.second


def _offset_text(minutes: int):
    hours, minutes_remainder = divmod(abs(minutes), 60)
    sign = "+" if minutes >= 0 else "-"
    return f"{sign}{hours:02d}:{minutes_remainder:02d}"


@dataclass(frozen=True)
class Interval:
    day: str
    starts: int
    stops: int
    upload_until: int
    opening_offset: int
    closing_offset: int

    @property
    def length(self):
        return self.stops - self.starts

    def contains(self, instant: int):
        return self.starts <= instant < self.stops

    def late(self, instant: int):
        return instant >= self.upload_until

    def report(self):
        return {
            "day": self.day,
            "starts": _utc_text(self.starts),
            "stops": _utc_text(self.stops),
            "upload_until": _utc_text(self.upload_until),
            "seconds": self.length,
            "opening_offset": self.opening_offset,
            "closing_offset": self.closing_offset,
        }


@dataclass(frozen=True)
class ClockReading:
    instant: int
    wall: int
    offset: int
    fold: int
    occurrences: int
    adjusted: int

    @classmethod
    def read(cls, result: _Instant) -> "ClockReading":
        return cls(
            result.utc, result.wall, result.offset, result.fold,
            result.occurrences, result.adjusted,
        )

    @property
    def utc(self):
        return _utc_text(self.instant)

    @property
    def day(self):
        return _from_second(self.wall).date()

    @property
    def local(self):
        return _from_second(self.wall).isoformat(timespec="seconds") + _offset_text(self.offset)

    def report(self):
        return {
            "utc": self.utc,
            "local": self.local,
            "offset": self.offset,
            "fold": self.fold,
            "occurrences": self.occurrences,
            "moved": self.adjusted,
        }


class Zone:
    def __init__(
        self, code: str, minutes: int, changes: list[dict] | None = None,
        description: str = "",
    ):
        self.code = code
        self.minutes = minutes
        self.description = description
        shifts = [(_to_second(_parse(value["at"])), value["minutes"]) for value in changes or ()]
        shifts.sort(key=lambda row: row[0])
        self.table = (_Offset * len(shifts))(*(_Offset(*row) for row in shifts))

    def from_utc(self, instant: int) -> ClockReading:
        result = _Instant()
        convert = entry(
            "cy_from_utc", Status, ct.POINTER(_Offset), ct.c_size_t,
            ct.c_int32, ct.c_int64, ct.POINTER(_Instant),
        )
        check(convert(self.table, len(self.table), self.minutes, instant, ct.byref(result)))
        return ClockReading.read(result)

    def resolve(self, wall: str, fold: int = 0, missing: str = "reject"):
        stamp = _parse(wall).replace(tzinfo=None)
        request = _Wall(_to_second(stamp), fold, Missing[missing.upper()])
        result = _Instant()
        convert = entry(
            "cy_from_wall", Status, ct.POINTER(_Offset), ct.c_size_t,
            ct.c_int32, ct.POINTER(_Wall), ct.POINTER(_Instant),
        )
        status = convert(
            self.table, len(self.table), self.minutes, ct.byref(request), ct.byref(result)
        )
        if status == 2:
            raise RegisterError(2, f"{wall} 在 {self.code} 的时差表中没有对应时刻")
        check(status)
        return ClockReading.read(result)


@dataclass(frozen=True)
class Calendar:
    store: str
    zone: Zone
    cutover: str = "00:00"
    boundary_fold: int = 0
    missing: str = "next"
    late_margin: int = 0
    currency: str = "CNY"

    def periods(self, first: str, days: int) -> list[Interval]:
        mode = _Plan(
            self.zone.minutes, _as_seconds(self.cutover), self.boundary_fold,
            Missing[self.missing.upper()], self.late_margin,
        )
        opening = _to_second(datetime.combine(date.fromisoformat(first), time()))
        segments = (_Hours * days)()
        expand = entry(
            "cy_trading_hours", Status, ct.POINTER(_Offset), ct.c_size_t,
            ct.POINTER(_Plan), ct.c_int64, ct.c_size_t, ct.POINTER(_Hours),
        )
        check(expand(
            self.zone.table, len(self.zone.table), ct.byref(mode), opening, days, segments
        ))
        return [
            Interval(
                _from_second(section.date).date().isoformat(), section.starts, section.stops,
                section.upload_until, section.opening_offset, section.closing_offset,
            )
            for section in segments
        ]

    @lru_cache(maxsize=512)
    def day(self, day: date) -> Interval:
        return self.periods(day.isoformat(), 1)[0]

    def interval(self, instant: int):
        clock = self.zone.from_utc(instant)
        current = self.day(clock.day)
        if instant < current.starts:
            return self.day(clock.day - timedelta(days=1))
        return current

    def receive(self, at: str, source: str, fold: int = 0, missing: str = "reject"):
        if source == "utc":
            return self.zone.from_utc(_to_second(_parse(at)))
        if source == "local":
            return self.zone.resolve(at, fold, missing)
        if source == "terminal":
            raw = _parse(at)
            return self.zone.resolve(raw.replace(tzinfo=None).isoformat(), fold, missing)
        raise RegisterError(3, f"时刻来源 {source} 未登记")


class Timetable:
    def __init__(self, zones: Iterable[dict], stores: Iterable[dict], center: str):
        self.zones = {item["code"]: Zone(**item) for item in zones}
        self.stores = {}
        for item in stores:
            record = dict(item)
            location = self.zones[record.pop("zone")]
            desk = Calendar(zone=location, **record)
            self.stores[desk.store] = desk
        self.center = self.stores[center]

    def event(
        self, store: str, at: str, source: str = "terminal", fold: int = 0,
        missing: str = "reject", uploaded: str = "",
    ) -> dict:
        local = self.stores[store]
        original = local.receive(at, source, fold, missing)
        interval = local.interval(original.instant)
        center = self.center
        base = center.zone.from_utc(original.instant)
        home = center.interval(original.instant)
        if uploaded:
            arrived = _to_second(_parse(uploaded))
            latency = arrived - original.instant
            late = interval.late(arrived)
        else:
            latency = None
            late = False
        return {
            "store": store,
            "currency": local.currency,
            "zone": local.zone.code,
            "source": source,
            "given": at,
            "time": original.report(),
            "day": interval.day,
            "center": base.local,
            "center_day": home.day,
            "duration": interval.length,
            "upload_until": _utc_text(interval.upload_until),
            "delay": latency,
            "late": late,
        }

    def day_table(self, first: str, days: int):
        output = []
        for location in self.stores.values():
            periods = location.periods(first, days)
            for entry in periods:
                output.append({
                    "store": location.store,
                    "currency": location.currency,
                    "local_start": location.zone.from_utc(entry.starts).local,
                    "local_end": location.zone.from_utc(entry.stops).local,
                    "center_start": self.center.zone.from_utc(entry.starts).local,
                    "center_end": self.center.zone.from_utc(entry.stops).local,
                    **entry.report(),
                })
        return output

    def shared_windows(self, first: str, days: int, members: list[str]):
        for index in range(days):
            day = date.fromisoformat(first) + timedelta(days=index)
            hours = [self.stores[label].day(day) for label in members]
            start = max(value.starts for value in hours)
            end = min(value.stops for value in hours)
            yield {
                "date": day.isoformat(),
                "from": _utc_text(start),
                "until": _utc_text(end),
                "seconds": max(0, end - start),
                "overlap": end > start,
                "local": [
                    {
                        "store": label,
                        "from": self.stores[label].zone.from_utc(start).local,
                        "until": self.stores[label].zone.from_utc(end).local,
                    }
                    for label in members
                ],
            }


def opening_table(
    zones: list[dict], stores: list[dict], center: str, first: str, days: int = 1,
    selected: list[str] | None = None,
):
    network = Timetable(zones, stores, center)
    periods = network.day_table(first, days)
    common = list(network.shared_windows(first, days, selected or list(network.stores)))
    shorter = [row for row in periods if row["seconds"] < 86400]
    longer = [row for row in periods if row["seconds"] > 86400]
    return {
        "periods": periods,
        "overlap": common,
        "short_days": [{"store": row["store"], "day": row["day"]} for row in shorter],
        "long_days": [{"store": row["store"], "day": row["day"]} for row in longer],
    }


def assign_dates(
    zones: list[dict], stores: list[dict], center: str, receipts: list[dict],
):
    network = Timetable(zones, stores, center)
    local = defaultdict(Counter)
    home = defaultdict(Counter)
    processing = []
    delayed = []
    for raw in receipts:
        request = dict(raw)
        ticket = request.pop("ticket")
        amount = request.pop("amount", 0)
        quantity = request.pop("quantity", 0)
        result = network.event(**request)
        item = {"ticket": ticket, "amount": amount, "quantity": quantity, **result}
        processing.append(item)
        store = result["store"]
        currency = result["currency"]
        groups = (
            local[store, result["day"], currency],
            home[store, result["center_day"], currency],
        )
        for counter in groups:
            counter["amount"] += amount
            counter["quantity"] += quantity
            counter["receipts"] += 1
            counter["delayed"] += int(result["late"])
        if result["late"]:
            delayed.append({"store": store, "ticket": ticket, "delay": result["delay"]})

    def totals(groups):
        return [
            {"store": store, "day": day, "currency": currency, **values}
            for (store, day, currency), values in sorted(groups.items())
        ]

    return {
        "records": processing,
        "store_days": totals(local),
        "center_days": totals(home),
        "delayed": delayed,
    }


def route_clock(
    zones: list[dict], visits: list[dict], issue_times: list[str],
    unloading_seconds: int = 0,
):
    """根据首站出发时刻和各段耗时给出到达、等候、卸货与返程安排。"""
    places = {entry["code"]: Zone(**entry) for entry in zones}
    options = []
    for issue in issue_times:
        start = _to_second(_parse(issue))
        current = start
        travel = 0
        stopped = 0
        unload = 0
        route = []
        for stop in visits:
            zone = places[stop["zone"]]
            duration = stop.get("travel_seconds", 0)
            current += duration
            travel += duration
            arrival = zone.from_utc(current)
            wall = _from_second(arrival.wall)
            left = time.fromisoformat(stop.get("opens", "00:00"))
            right = time.fromisoformat(stop.get("closes", "00:00"))
            date_open = wall.date()
            if left < right and wall.time() >= right:
                date_open += timedelta(days=1)
            if left > right and wall.time() < right:
                date_open -= timedelta(days=1)
            opens = datetime.combine(date_open, left)
            closes = datetime.combine(date_open, right)
            if right <= left:
                closes += timedelta(days=1)
            first = zone.resolve(opens.isoformat(), missing="next")
            last = zone.resolve(closes.isoformat(), fold=1, missing="next")
            waiting = max(0, first.instant - current)
            stopped += waiting
            current += waiting
            started = zone.from_utc(current)
            amount = stop.get("unloading_seconds", unloading_seconds)
            current += amount
            unload += amount
            departed = zone.from_utc(current)
            route.append({
                "store": stop["store"],
                "arrival": arrival.local,
                "starts": started.local,
                "departs": departed.local,
                "wait": waiting,
                "unloading": amount,
                "outside": current > last.instant,
            })
        options.append({
            "issued": issue,
            "arrives": _utc_text(current),
            "duration": current - start,
            "driving": travel,
            "waiting": stopped,
            "unloading": unload,
            "late_stops": sum(row["outside"] for row in route),
            "route": route,
        })
    options.sort(key=lambda item: (item["late_stops"], item["duration"], item["issued"]))
    return {"options": options, "recommended": options[0]["issued"] if options else ""}
