"""门店营业日与商品部四四五会计日历。"""

from __future__ import annotations

import calendar
import ctypes as ct
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Iterable

from .abi import Record, Status, check, entry


class _Period(Record):
    _fields_ = [
        ("first", ct.c_int32),
        ("next", ct.c_int32),
        ("extra_period", ct.c_int32),
        ("weeks", ct.c_int32 * 12),
    ]


class _BusinessDay(Record):
    _fields_ = [
        ("day", ct.c_int32),
        ("weekday", ct.c_int32),
        ("week", ct.c_int32),
        ("period", ct.c_int32),
        ("quarter", ct.c_int32),
        ("part", ct.c_int32),
        ("day_of_period", ct.c_int32),
        ("first_day", ct.c_int32),
        ("last_day", ct.c_int32),
        ("next", ct.c_int32),
        ("extra", ct.c_int32),
    ]


def _minute(clock: str) -> int:
    at = time.fromisoformat(clock)
    return at.hour * 60 + at.minute


def trading_day(stamp: str, opening: str = "00:00") -> str:
    """收银机已按门店当地时区上传。时间戳切换为营业日后才允许按账期归集。"""
    point = datetime.fromisoformat(stamp)
    minute = point.hour * 60 + point.minute
    opening_minute = _minute(opening)
    day = entry("cy_trading_day", ct.c_int32, ct.c_int32, ct.c_int32, ct.c_int32)
    shifted = day(point.date().toordinal(), minute, opening_minute)
    return date.fromordinal(shifted).isoformat()


@dataclass(frozen=True)
class TradingCalendar:
    start: str
    following: str
    pattern: str = "445"
    extra_period: int = 12

    def native(self) -> _Period:
        weeks = tuple(int(value) for value in self.pattern)
        if len(weeks) == 3:
            weeks = 4 * weeks
        return _Period(
            date.fromisoformat(self.start).toordinal(),
            date.fromisoformat(self.following).toordinal(),
            self.extra_period,
            (ct.c_int32 * 12)(*weeks),
        )

    def period(self, day: str) -> dict:
        table = self.native()
        day_number = date.fromisoformat(day).toordinal()
        result = _BusinessDay()
        select = entry(
            "cy_period_lookup", Status, ct.POINTER(_Period), ct.c_int32, ct.POINTER(_BusinessDay)
        )
        check(select(ct.byref(table), day_number, ct.byref(result)))
        data = result.as_dict()
        data["extra"] = bool(data["extra"])
        for column in ("day", "first_day", "last_day", "next"):
            data[column] = date.fromordinal(data[column]).isoformat()
        return data

    def periods(self):
        day = self.start
        records = []
        while day < self.following:
            current = self.period(day)
            next_day = current["next"]
            first = date.fromisoformat(day)
            last = date.fromisoformat(next_day)
            count = (last - first).days
            records.append({
                "period": current["period"],
                "quarter": current["quarter"],
                "first": day,
                "last": current["last_day"],
                "weeks": count // 7,
                "days": count,
            })
            day = next_day
        return records

    def counterpart(self, stamp: str, previous: TradingCalendar) -> str:
        current = self.period(stamp)
        base = previous.periods()[current["period"] - 1]
        offset = min(current["day_of_period"], base["days"]) - 1
        peer = date.fromisoformat(base["first"]) + timedelta(days=offset)
        return peer.isoformat()


@dataclass(frozen=True)
class BankDays:
    weekends: tuple[int, ...] = (5, 6)
    holidays: tuple[str, ...] = ()
    makeup: tuple[str, ...] = ()

    def trading(self, day: date) -> bool:
        key = day.isoformat()
        if key in self.makeup:
            return True
        return day.weekday() not in self.weekends and key not in self.holidays

    def settle(self, day: str, offset: int, use_bank_days: bool = True) -> str:
        current = date.fromisoformat(day)
        if not use_bank_days:
            current += timedelta(days=offset)
        else:
            count = abs(offset)
            step = timedelta(days=-1 if offset < 0 else 1)
            while count:
                current += step
                if self.trading(current):
                    count -= 1
        while not self.trading(current):
            current += timedelta(days=1)
        return current.isoformat()

    def by_month(self, day: str, months: int, payment_day: int) -> str:
        entered = date.fromisoformat(day)
        target = entered.month - 1 + months
        years, month = divmod(target, 12)
        year = entered.year + years
        last = calendar.monthrange(year, month + 1)[1]
        actual = min(payment_day or last, last)
        date_due = date(year, month + 1, actual)
        return self.settle(date_due.isoformat(), 0)

    def calendar(self, start: str, last: str) -> list[str]:
        first = date.fromisoformat(start)
        through = date.fromisoformat(last)
        days = []
        while first <= through:
            if self.trading(first):
                days.append(first.isoformat())
            first += timedelta(days=1)
        return days


def period_table(
    calendar: dict,
    dates: list[str] | None = None,
    previous: dict | None = None,
    opening: str = "00:00",
) -> dict:
    table = TradingCalendar(**calendar)
    prior = TradingCalendar(**previous) if previous else None
    selected = []
    for stamp in dates or ():
        day = trading_day(stamp, opening) if "T" in stamp or " " in stamp else stamp
        entry_data = table.period(day)
        if prior:
            entry_data["comparable"] = table.counterpart(day, prior)
        selected.append({"stamp": stamp, **entry_data})
    return {"periods": table.periods(), "entries": selected}


def bank_schedule(
    activity: list[dict], calendar: dict | None = None, opening: str = "00:00"
) -> dict:
    workdays = BankDays(**(calendar or {}))
    rows = []
    by_day = defaultdict(int)
    for row in activity:
        book = trading_day(row["stamp"], opening)
        if "payment_day" in row:
            due = workdays.by_month(book, row.get("months", 1), row["payment_day"])
        else:
            due = workdays.settle(book, row.get("offset", 1), row.get("bank_days", True))
        by_day[due] += row["amount"]
        rows.append({**row, "trading_day": book, "due": due})
    return {"details": rows, "calendar": dict(sorted(by_day.items()))}
