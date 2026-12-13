"""经营日报的同口径合并、排行和计划比较。"""

from __future__ import annotations

import ctypes as ct
from enum import IntEnum

from .abi import Amount, Quantity, Record, Status, check, entry


class Metric(IntEnum):
    SALES = 0
    REFUNDS = 1
    QUANTITY = 2
    TICKETS = 3
    COST = 4
    NET = 5
    MARGIN = 6
    MARGIN_BP = 7
    AVERAGE = 8


MEASURES = ("sales", "refunds", "quantity", "tickets", "cost")
TOTALS = (*MEASURES, "net", "margin")


class _Line(Record):
    _fields_ = [
        ("key", ct.c_int64),
        ("sales", Amount),
        ("refunds", Amount),
        ("quantity", Quantity),
        ("tickets", ct.c_int64),
        ("cost", Amount),
    ]


class _Total(Record):
    _fields_ = [
        ("first", ct.c_size_t),
        ("rows", ct.c_size_t),
        ("sales", Amount),
        ("refunds", Amount),
        ("quantity", Quantity),
        ("tickets", ct.c_int64),
        ("cost", Amount),
        ("net", Amount),
        ("margin", Amount),
    ]


class _Rank(Record):
    _fields_ = [
        ("index", ct.c_size_t),
        ("value", Amount),
        ("running", Amount),
        ("proportion", ct.c_int64),
        ("accumulated", ct.c_int64),
        ("rank", ct.c_int32),
        ("tier", ct.c_int32),
        ("tied", ct.c_int32),
    ]


class _Comparison(Record):
    _fields_ = [
        ("current", Amount),
        ("prior", Amount),
        ("plan", Amount),
        ("variance", Amount),
        ("shortfall", Amount),
        ("achievement", ct.c_int64),
        ("growth", ct.c_int64),
        ("has_prior", ct.c_int32),
        ("has_plan", ct.c_int32),
    ]


def _aggregate(groups: list[dict]):
    labels = {}
    records = []
    for row in groups:
        key = labels.setdefault(row["code"], len(labels))
        records.append(_Line(key, *(row.get(name, 0) for name in MEASURES)))
    batch = (_Line * len(records))(*records)
    totals = (_Total * len(labels))()
    count = ct.c_size_t()
    combine = entry(
        "cy_rollup", Status, ct.POINTER(_Line), ct.c_size_t,
        ct.POINTER(_Total), ct.c_size_t, ct.POINTER(ct.c_size_t),
    )
    check(combine(batch, len(batch), totals, len(totals), ct.byref(count)))
    return totals


def _result(rows: list[dict], summary: _Total):
    return {"code": rows[summary.first]["code"], **{name: getattr(summary, name) for name in TOTALS}}


def rollup(groups: list[dict]) -> list[dict]:
    """按 code 首次出现的顺序归并，退款以正数列示，成本为扣除退回后的净成本。"""
    rows = list(groups)
    return [_result(rows, summary) for summary in _aggregate(rows)]


def ranking(
    groups: list[dict], metric: str = "net", ascending: bool = False,
    upper_bp: int = 7000, middle_bp: int = 9000, top: int = 0,
):
    totals = _aggregate(groups)
    order = (_Rank * len(totals))()
    sort = entry(
        "cy_rank_business", Status, ct.POINTER(_Total), ct.c_size_t, ct.c_int32,
        ct.c_int32, ct.c_int32, ct.c_int32, ct.POINTER(_Rank),
    )
    check(sort(totals, len(totals), Metric[metric.upper()], ascending, upper_bp, middle_bp, order))
    result = []
    for row in order:
        if top and row.rank > top:
            continue
        item = totals[row.index]
        result.append({
            **_result(groups, item),
            "rank": row.rank, "tied": bool(row.tied), "value": row.value,
            "running": row.running, "share_bp": row.proportion,
            "cumulative_bp": row.accumulated, "class": "ABC"[row.tier - 1],
        })
    return result


def compare(current: int, previous: int = 0, planned: int = 0) -> dict:
    record = _Comparison()
    calculate = entry(
        "cy_compare_indicator", Status, Amount, Amount, Amount, ct.POINTER(_Comparison)
    )
    check(calculate(current, previous, planned, ct.byref(record)))
    return {
        "current": current,
        "previous": previous,
        "planned": planned,
        "variance": record.variance,
        "shortfall": record.shortfall,
        "achievement_bp": record.achievement if record.has_plan else None,
        "growth_bp": record.growth if record.has_prior else None,
    }


def statement(
    current: list[dict], previous: list[dict] | None = None, planned: list[dict] | None = None,
    metrics: list[str] | None = None,
):
    sheets = []
    labels = {}
    for batch in (current, previous, planned):
        table = {}
        for row in rollup(batch or []):
            code = row["code"]
            labels[code] = None
            table[code] = row
        sheets.append(table)
    output = []
    for code in labels:
        cells = {}
        for metric in metrics or TOTALS:
            values = [sheet.get(code, {}).get(metric, 0) for sheet in sheets]
            cells[metric] = compare(*values)
        output.append({"code": code, "indicators": cells})
    return output
