"""售后复核与原支付路径退款。"""

from __future__ import annotations

import ctypes as ct
from enum import IntEnum

from .abi import Amount, Quantity, Record, Status, check, entry
from .drawer import CHANNELS


class Strategy(IntEnum):
    ORIGINAL_PROPORTION = 0
    CASH_FIRST = 1
    CASH_LAST = 2
    LAST_TENDER = 3


class _Sold(Record):
    _fields_ = [
        ("line", ct.c_int32),
        ("period", ct.c_int32),
        ("quantity", Quantity),
        ("returned", Quantity),
        ("gross", Amount),
        ("discount", Amount),
        ("voucher", Amount),
        ("tax", Amount),
        ("deposit", Amount),
        ("loyalty", ct.c_int32),
        ("accounted", ct.c_int32),
    ]


class _Request(Record):
    _fields_ = [
        ("line", ct.c_int32),
        ("cause", ct.c_int32),
        ("quantity", Quantity),
        ("packaging", Quantity),
        ("deduction", Amount),
    ]


class _Credit(Record):
    _fields_ = [
        ("line", ct.c_int32),
        ("cause", ct.c_int32),
        ("quantity", Quantity),
        ("balance", Quantity),
        ("gross", Amount),
        ("discount", Amount),
        ("voucher", Amount),
        ("net", Amount),
        ("tax", Amount),
        ("deposit", Amount),
        ("deduction", Amount),
        ("payable", Amount),
        ("points", ct.c_int64),
        ("full_line", ct.c_int32),
    ]


class _Paid(Record):
    _fields_ = [
        ("channel", ct.c_int32),
        ("sequence", ct.c_int32),
        ("original", Amount),
        ("refunded", Amount),
        ("held", Amount),
    ]


class _Transfer(Record):
    _fields_ = [
        ("channel", ct.c_int32),
        ("sequence", ct.c_int32),
        ("available", Amount),
        ("transfer", Amount),
        ("after", Amount),
    ]


def refund_amount(paid: int, sold_milli: int, returned_milli: int, new_milli: int) -> int:
    """以累计应退减去此前应退，保证最后一笔释放余下的分。"""
    amount = Amount()
    reverse = entry(
        "cy_refund_amount", Status, Amount, Quantity, Quantity, Quantity, ct.POINTER(Amount)
    )
    check(reverse(paid, sold_milli, returned_milli, new_milli, ct.byref(amount)))
    return amount.value


def reverse_items(lines: list[dict], returns: list[dict]) -> dict:
    sold = (_Sold * len(lines))()
    requests = (_Request * len(returns))()
    credits = (_Credit * len(returns))()
    index = {}
    for i, row in enumerate(lines):
        line = row.get("line", i + 1)
        index[line] = row
        sold[i] = _Sold(
            line,
            row.get("period", 0),
            row["qty_milli"],
            row.get("returned_milli", 0),
            row["gross"],
            row.get("discount", 0),
            row.get("voucher", 0),
            row.get("tax", 0),
            row.get("deposit", 0),
            row.get("points", 0),
            int(row.get("accounted", False)),
        )
    for i, row in enumerate(returns):
        requests[i] = _Request(
            row["line"],
            row.get("cause", 0),
            row["qty_milli"],
            row.get("packaging", row["qty_milli"]),
            row.get("deduction", 0),
        )

    refund = entry(
        "cy_reverse_items", Status, ct.POINTER(_Sold), ct.c_size_t,
        ct.POINTER(_Request), ct.c_size_t, ct.POINTER(_Credit),
    )
    check(refund(sold, len(sold), requests, len(requests), credits))
    details = []
    for credit in credits:
        row = credit.as_dict()
        row["sku"] = index[credit.line].get("sku", "")
        row["full_line"] = bool(credit.full_line)
        details.append(row)
    summed = {
        key: sum(row[key] for row in details)
        for key in ("gross", "discount", "net", "voucher", "tax", "points", "deposit", "deduction", "payable")
    }
    return {"lines": details, **summed}


def route(amount: int, payments: list[dict], strategy: str = "original_proportion") -> list[dict]:
    parts = (_Paid * len(payments))()
    transfers = (_Transfer * len(payments))()
    for index, item in enumerate(payments):
        parts[index] = _Paid(
            CHANNELS.index(item["method"]),
            item.get("sequence", index + 1),
            item["amount"] - item.get("change", 0),
            item.get("refunded", 0),
            item.get("held", 0),
        )

    allocate = entry(
        "cy_refund_channels", Status, ct.POINTER(_Paid), ct.c_size_t, ct.c_int32,
        Amount, ct.POINTER(_Transfer),
    )
    check(allocate(parts, len(parts), Strategy[strategy.upper()], amount, transfers))
    result = []
    for item, transfer in zip(payments, transfers):
        data = transfer.as_dict()
        data["method"] = CHANNELS[data.pop("channel")]
        data["ref"] = item.get("ref", "")
        result.append(data)
    return result


def credit_note(
    lines: list[dict],
    returns: list[dict],
    payments: list[dict],
    strategy: str = "original_proportion",
) -> dict:
    note = reverse_items(lines, returns)
    note["refunds"] = route(note["payable"], payments, strategy)
    return note
