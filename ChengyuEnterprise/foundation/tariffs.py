"""柜台变价单。日期与时刻以价签所在门店为准。"""

from __future__ import annotations

import ctypes as ct
from dataclasses import dataclass
from datetime import date, datetime, time
from enum import IntEnum
from typing import Iterable

from .abi import Amount, Quantity, Record, Status, check, entry
from .bridge import Totals


class PriceSource(IntEnum):
    TAG = 0
    MEMBER = 1
    EVENT = 2
    CLEARANCE = 3
    CASE = 4
    SUPERVISOR = 5


_REASONS = (
    "适用",
    "尚未生效",
    "已结束",
    "星期不符",
    "不在活动时段",
    "会员级别不符",
    "未达起售量",
    "需主管确认",
    "缺少变价内容",
)


class _Offer(Record):
    _fields_ = [
        ("ticket", ct.c_int32),
        ("type", ct.c_int32),
        ("level", ct.c_int32),
        ("priority", ct.c_int32),
        ("valid_from", ct.c_int32),
        ("valid_until", ct.c_int32),
        ("weekdays", ct.c_int32),
        ("opening", ct.c_int32),
        ("closing", ct.c_int32),
        ("discount_bp", ct.c_int32),
        ("threshold", Quantity),
        ("fixed_price", Amount),
        ("bundle_qty", Quantity),
        ("bundle_price", Amount),
    ]


class _Visit(Record):
    _fields_ = [
        ("date", ct.c_int32),
        ("weekday", ct.c_int32),
        ("minute", ct.c_int32),
        ("level", ct.c_int32),
        ("shelf_price", Amount),
        ("quantity", Quantity),
        ("tax_bp", ct.c_int32),
        ("manual", ct.c_int32),
    ]


class _Selection(Record):
    _fields_ = [
        ("ticket", ct.c_int32),
        ("type", ct.c_int32),
        ("priority", ct.c_int32),
        ("matched", ct.c_int32),
        ("price", Amount),
        ("sets", ct.c_int64),
        ("loose", Quantity),
        ("totals", Totals),
    ]


def _minutes(hm: str) -> int:
    clock = time.fromisoformat(hm)
    return clock.hour * 60 + clock.minute


def _ordinal(day: str | None) -> int:
    return date.fromisoformat(day).toordinal() if day else 0


@dataclass(frozen=True)
class PriceNotice:
    ticket: int
    type: PriceSource = PriceSource.EVENT
    level: int = 0
    priority: int = 1
    valid_from: str | None = None
    valid_until: str | None = None
    weekdays: tuple[int, ...] = (0, 1, 2, 3, 4, 5, 6)
    opening: str = "00:00"
    closing: str = "00:00"
    discount_bp: int = 0
    threshold: int = 0
    fixed_price: int | None = None
    bundle_qty: int = 0
    bundle_price: int = 0

    def native(self) -> _Offer:
        return _Offer(
            self.ticket,
            self.type,
            self.level,
            self.priority,
            _ordinal(self.valid_from),
            _ordinal(self.valid_until),
            sum(1 << day for day in set(self.weekdays)),
            _minutes(self.opening),
            _minutes(self.closing),
            self.discount_bp,
            self.threshold,
            -1 if self.fixed_price is None else self.fixed_price,
            self.bundle_qty,
            self.bundle_price,
        )


@dataclass(frozen=True)
class Visit:
    at: datetime
    shelf_price: int
    quantity: int = 1000
    level: int = 0
    tax_bp: int = 0
    supervisor: bool = False

    def native(self) -> _Visit:
        return _Visit(
            self.at.date().toordinal(),
            self.at.weekday(),
            self.at.hour * 60 + self.at.minute,
            self.level,
            self.shelf_price,
            self.quantity,
            self.tax_bp,
            int(self.supervisor),
        )


class PriceBook:
    def __init__(self, notices: Iterable[PriceNotice]) -> None:
        self.notices = list(notices)
        self.records = (_Offer * len(self.notices))(*(rule.native() for rule in self.notices))

    def quote(self, visit: Visit) -> dict:
        select = entry(
            "cy_choose_offer", Status, ct.POINTER(_Visit), ct.POINTER(_Offer),
            ct.c_size_t, ct.POINTER(_Selection),
        )
        request = visit.native()
        selected = _Selection()
        check(select(ct.byref(request), self.records, len(self.notices), ct.byref(selected)))
        result = selected.as_dict()
        result["type"] = PriceSource(result["type"]).name.lower()
        result["totals"] = selected.totals.as_dict()
        if not selected.ticket:
            result["priority"] = None
        return result

    def explain(self, visit: Visit) -> list[dict]:
        examine = entry(
            "cy_examine_offer", Status, ct.POINTER(_Visit), ct.POINTER(_Offer),
            ct.c_size_t, ct.POINTER(ct.c_int32),
        )
        request = visit.native()
        reasons = (ct.c_int32 * len(self.notices))()
        check(examine(ct.byref(request), self.records, len(self.notices), reasons))
        selected = self.quote(visit)["ticket"]
        return [
            {
                "ticket": rule.ticket,
                "priority": rule.priority,
                "matched": reason == 0,
                "reason": _REASONS[reason],
                "selected": selected == rule.ticket,
            }
            for rule, reason in zip(self.notices, reasons)
        ]
