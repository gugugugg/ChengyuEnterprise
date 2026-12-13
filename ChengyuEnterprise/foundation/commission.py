"""联营、租赁和专柜结算台账。"""

from __future__ import annotations

import ctypes as ct
from collections import defaultdict
from enum import IntEnum

from .abi import Amount, Record, Status, check, entry


class CounterMode(IntEnum):
    BRANCH = 1
    CONCESSION = 2
    RENTAL = 3
    COUNTER = 4


class _Floor(Record):
    _fields_ = [
        ("mode", ct.c_int32),
        ("event", ct.c_int32),
        ("face", Amount),
        ("allowance", Amount),
        ("coupon", Amount),
        ("delivery", Amount),
        ("refund", Amount),
        ("compensation", Amount),
    ]


class _Income(Record):
    _fields_ = [
        ("sale", Amount),
        ("paid", Amount),
        ("basis", Amount),
        ("collection", Amount),
        ("subsidy", Amount),
        ("rebate", Amount),
        ("shipping", Amount),
        ("reversed", Amount),
        ("invoice", Amount),
    ]


class _Tier(Record):
    _fields_ = [
        ("after", Amount),
        ("rate_bp", ct.c_int32),
    ]


class _Contract(Record):
    _fields_ = [
        ("mode", ct.c_int32),
        ("calculation", ct.c_int32),
        ("rate_bp", ct.c_int32),
        ("tax_bp", ct.c_int32),
        ("withholding_bp", ct.c_int32),
        ("allowance", Amount),
        ("cap", Amount),
        ("minimum", Amount),
        ("advance", Amount),
        ("guarantee", Amount),
    ]


class _Closing(Record):
    _fields_ = [
        ("reported", Amount),
        ("basis", Amount),
        ("fee", Amount),
        ("floor_difference", Amount),
        ("waived", Amount),
        ("recovered_tax", Amount),
        ("reserve", Amount),
        ("unearned", Amount),
        ("channel", Amount),
        ("net", Amount),
    ]


def counter_record(
    face: int,
    mode: str = "branch",
    event: int = 0,
    allowance: int = 0,
    coupon: int = 0,
    delivery: int = 0,
    refund: int = 0,
    compensation: int = 0,
) -> dict:
    row = _Floor(
        CounterMode[mode.upper()], event, face, allowance, coupon, delivery, refund, compensation
    )
    result = _Income()
    enroll = entry("cy_counter_record", Status, ct.POINTER(_Floor), ct.POINTER(_Income))
    check(enroll(ct.byref(row), ct.byref(result)))
    return result.as_dict()


def counter_statement(
    sales: int,
    mode: str = "branch",
    calculation: str = "progressive",
    rate_bp: int = 0,
    tax_bp: int = 0,
    withholding_bp: int = 0,
    allowance: int = 0,
    cap: int = 0,
    minimum: int = 0,
    advance: int = 0,
    guarantee: int = 0,
    tiers: list[dict] | None = None,
) -> dict:
    rules = sorted(tiers or (), key=lambda row: row["after"])
    ordered = (_Tier * len(rules))(*(_Tier(row["after"], row["rate_bp"]) for row in rules))
    contract = _Contract(
        CounterMode[mode.upper()], int(calculation == "threshold"), rate_bp, tax_bp,
        withholding_bp, allowance, cap, minimum, advance, guarantee,
    )
    statement = _Closing()
    pieces = (Amount * len(rules))()
    post = entry(
        "cy_counter_statement", Status, ct.POINTER(_Contract), Amount,
        ct.POINTER(_Tier), ct.c_size_t, ct.POINTER(Amount), ct.POINTER(_Closing),
    )
    check(post(ct.byref(contract), sales, ordered, len(ordered), pieces, ct.byref(statement)))
    return {
        **statement.as_dict(),
        "tiers": [{**rule, "commission": pieces[i]} for i, rule in enumerate(rules)],
    }


def floor_summary(contracts: dict[str, dict], movements: list[dict]) -> dict:
    ledger = defaultdict(list)
    for document in movements:
        name = document["counter"]
        mode = contracts[name].get("mode", "branch")
        activity = counter_record(**document["entry"], mode=mode)
        ledger[name].append({"ref": document["ref"], **activity})

    postings = []
    reported = 0
    transferred = 0
    for name, record in ledger.items():
        gross = sum(row["basis"] for row in record)
        cash = sum(row["collection"] for row in record)
        delivery = sum(row["shipping"] for row in record)
        adjustment = sum(row["subsidy"] for row in record)
        settled = counter_statement(gross, **contracts[name])
        reported += settled["basis"]
        transferred += settled["net"]
        postings.append({
            "counter": name,
            "collections": cash,
            "delivery": delivery,
            "compensation": adjustment,
            "settled": settled,
            "turnover": record,
        })
    return {"counters": postings, "sales": reported, "transfer": transferred}
