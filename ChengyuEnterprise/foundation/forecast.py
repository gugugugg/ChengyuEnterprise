"""门店补货建议与采购日历。表中数量一律使用品类部门的库存计量单位。"""

from __future__ import annotations

import ctypes as ct
from dataclasses import dataclass
from datetime import date, timedelta
from enum import IntEnum
from typing import Iterable

from .abi import Quantity, Record, Status, check, entry


class Policy(IntEnum):
    DAILY = 0
    WEEKDAY = 1
    LEVEL_TREND = 2
    INTERMITTENT = 3


class _Day(Record):
    _fields_ = [
        ("sold", Quantity),
        ("lost", Quantity),
        ("open_minutes", ct.c_int32),
        ("normal_minutes", ct.c_int32),
        ("stockout_minutes", ct.c_int32),
        ("event_bp", ct.c_int32),
        ("weekday", ct.c_int32),
    ]


class _Policy(Record):
    _fields_ = [
        ("method", ct.c_int32),
        ("lead", ct.c_int32),
        ("review", ct.c_int32),
        ("next_weekday", ct.c_int32),
        ("trend_bp", ct.c_int32),
        ("safety_bp", ct.c_int32),
        ("season_bp", ct.c_int32),
        ("arrival_days", ct.c_int32),
        ("available", Quantity),
        ("on_order", Quantity),
        ("committed", Quantity),
        ("face_stock", Quantity),
        ("pack", Quantity),
        ("order_min", Quantity),
        ("life_limit", Quantity),
    ]


class _Plan(Record):
    _fields_ = [
        ("lead_need", Quantity),
        ("cycle_need", Quantity),
        ("safety", Quantity),
        ("presentation", Quantity),
        ("expected", Quantity),
        ("target", Quantity),
        ("gap", Quantity),
        ("suggested", Quantity),
        ("excess", Quantity),
        ("planned_balance", Quantity),
        ("days_used", ct.c_int32),
        ("missing_days", ct.c_int32),
        ("zero_days", ct.c_int32),
        ("cover_days", ct.c_int32),
        ("method", ct.c_int32),
        ("clipped", ct.c_int32),
    ]


class _Point(Record):
    _fields_ = [
        ("baseline", ct.c_double),
        ("seasonal", ct.c_double),
        ("running", ct.c_double),
        ("weekday", ct.c_int32),
        ("day", ct.c_int32),
    ]


@dataclass(frozen=True)
class TradingDay:
    sold: int
    lost: int = 0
    open_minutes: int = 720
    normal_minutes: int = 720
    stockout_minutes: int = 0
    event_bp: int = 10000

    def native(self, weekday: int) -> _Day:
        return _Day(
            self.sold,
            self.lost,
            self.open_minutes,
            self.normal_minutes,
            self.stockout_minutes,
            self.event_bp,
            weekday,
        )


@dataclass(frozen=True)
class PurchasePolicy:
    lead_days: int
    review_days: int
    on_hand: int
    incoming: int = 0
    pack_size: int = 1
    method: Policy = Policy.DAILY
    trend_bp: int = 3000
    safety_bp: int = 0
    season_bp: int = 10000
    arrival_days: int = 0
    committed: int = 0
    face_stock: int = 0
    order_min: int = 0
    life_limit: int = 0

    @property
    def horizon(self) -> int:
        return self.lead_days + self.review_days

    def native(self, next_weekday: int) -> _Policy:
        return _Policy(
            self.method,
            self.lead_days,
            self.review_days,
            next_weekday,
            self.trend_bp,
            self.safety_bp,
            self.season_bp,
            self.arrival_days,
            self.on_hand,
            self.incoming,
            self.committed,
            self.face_stock,
            self.pack_size,
            self.order_min,
            self.life_limit,
        )


class SalesWindow:
    def __init__(self, history: Iterable[TradingDay], as_of: date):
        self.history = tuple(history)
        self.as_of = as_of
        self.start = as_of - timedelta(days=len(self.history))
        self.records = (_Day * len(self.history))(
            *(row.native((self.start.weekday() + i) % 7) for i, row in enumerate(self.history))
        )

    def normalized(self) -> list[dict]:
        normalize = entry(
            "cy_history_units", Status, ct.POINTER(_Day), ct.c_int32,
            ct.POINTER(ct.c_double), ct.POINTER(ct.c_int32),
        )
        count = len(self.records)
        volumes = (ct.c_double * count)()
        included = (ct.c_int32 * count)()
        check(normalize(self.records, count, volumes, included))
        return [
            {
                "date": (self.start + timedelta(days=i)).isoformat(),
                "sold": day.sold,
                "normalized": volumes[i],
                "included": bool(included[i]),
            }
            for i, day in enumerate(self.history)
        ]

    def plan(self, policy: PurchasePolicy, detail: bool = True) -> dict:
        plan = entry(
            "cy_plan_stock", Status, ct.POINTER(_Day), ct.c_int32,
            ct.POINTER(_Policy), ct.POINTER(_Plan), ct.POINTER(_Point),
        )
        params = policy.native(self.as_of.weekday())
        out = _Plan()
        if policy.horizon < 0 or policy.horizon > 366:
            raise ValueError("采购计划最长为 366 天")
        curve = (_Point * policy.horizon)()
        check(plan(self.records, len(self.records), ct.byref(params), ct.byref(out), curve))

        response = out.as_dict()
        response["method"] = Policy(out.method).name.lower()
        response["clipped"] = bool(out.clipped)
        response["arrival"] = (self.as_of + timedelta(days=policy.lead_days)).isoformat()
        if detail:
            response["history"] = self.normalized()
            response["calendar"] = [
                {
                    **point.as_dict(),
                    "date": (self.as_of + timedelta(days=point.day - 1)).isoformat(),
                    "inbound": policy.incoming if point.day - 1 == policy.arrival_days else 0,
                }
                for point in curve
            ]
        return response


def stock_sheet(as_of: str, history: list[dict | int], policy: dict, detail: bool = True) -> dict:
    history_rows = [
        TradingDay(row) if isinstance(row, int) else TradingDay(**row)
        for row in history
    ]
    criteria = dict(policy)
    if isinstance(criteria.get("method"), str):
        criteria["method"] = Policy[criteria["method"].upper()]
    return SalesWindow(history_rows, date.fromisoformat(as_of)).plan(PurchasePolicy(**criteria), detail)


def replenishment(
    sales: list[int],
    lead_days: int,
    review_days: int,
    on_hand: int,
    incoming: int = 0,
    pack_size: int = 1,
) -> int:
    """按平均日销估算订货量。负值为闭店日，零值视为开门零销量。"""
    sample = [
        TradingDay(value) if value >= 0 else TradingDay(0, open_minutes=0)
        for value in sales
    ]
    window = SalesWindow(sample, date.today())
    params = PurchasePolicy(lead_days, review_days, on_hand, incoming, pack_size)
    return window.plan(params, detail=False)["suggested"]
