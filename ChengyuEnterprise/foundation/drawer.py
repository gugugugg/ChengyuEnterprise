"""交班凭证、实收与找赎。

营业员可在款项未结清时查看缺口，在结清后将 payments 中的记录
原样追加到交班流水。作废时复制原流水并改变 operation。
"""

from __future__ import annotations

import ctypes as ct
from typing import Iterable

from .abi import Amount, Record, Status, check, entry

CHANNELS = ("", "cash", "card", "wallet", "gift", "account", "paper")
OPERATIONS = (
    "",
    "sale",
    "void",
    "refund",
    "float_in",
    "safe_drop",
    "expense",
    "reimbursed",
    "float_return",
)
_PARTIAL = 4


class _Payment(Record):
    _fields_ = [
        ("channel", ct.c_int32),
        ("number", ct.c_int32),
        ("received", Amount),
    ]


class _Movement(Record):
    _fields_ = [
        ("operation", ct.c_int32),
        ("channel", ct.c_int32),
        ("received", Amount),
        ("change", Amount),
        ("number", ct.c_int32),
        ("part", ct.c_int32),
    ]

    @classmethod
    def parse(cls, item: dict):
        return cls(
            OPERATIONS.index(item["operation"]),
            CHANNELS.index(item.get("method", "cash")),
            item["amount"],
            item.get("change", 0),
            item.get("number", 0),
            item.get("part", 1),
        )

    def public(self) -> dict:
        return {
            "operation": OPERATIONS[self.operation],
            "method": CHANNELS[self.channel],
            "amount": self.received,
            "change": self.change,
            "number": self.number,
            "part": self.part,
        }


class _Ticket(Record):
    _fields_ = [
        ("sale", Amount),
        ("paid", Amount),
        ("change", Amount),
        ("outstanding", Amount),
        ("non_cash", Amount),
        ("applied_cash", Amount),
        ("credit", Amount),
        ("components", ct.c_int32),
    ]


class _Statement(Record):
    _fields_ = [
        ("opening", Amount),
        ("cash_in", Amount),
        ("cash_reversed", Amount),
        ("change", Amount),
        ("cash_out", Amount),
        ("card", Amount),
        ("wallet", Amount),
        ("gift", Amount),
        ("account", Amount),
        ("paper", Amount),
        ("deposits", Amount),
        ("drops", Amount),
        ("expenses", Amount),
        ("returned", Amount),
        ("sales", Amount),
        ("reversals", Amount),
        ("refunds", Amount),
        ("expected", Amount),
        ("counted", Amount),
        ("over_short", Amount),
        ("tickets", ct.c_int32),
        ("voids", ct.c_int32),
        ("credits", ct.c_int32),
    ]


class _Cash(Record):
    _fields_ = [
        ("value", ct.c_int32),
        ("total", ct.c_int32),
        ("reserve", ct.c_int32),
        ("soiled", ct.c_int32),
    ]


class _Pick(Record):
    _fields_ = [
        ("requested", Amount),
        ("supplied", Amount),
        ("missing", Amount),
        ("units", ct.c_int32),
    ]


def _cash_records(stock: Iterable[dict]):
    rows = [
        _Cash(note["value"], note["total"], note.get("reserve", 0), note.get("soiled", 0))
        for note in stock
    ]
    return (_Cash * len(rows))(*rows)


def tender(due: int, payments: Iterable[dict], number: int = 0) -> dict:
    """按小票分配收款与找零，非现金渠道不允许超额支付。"""
    parts = [_Payment(CHANNELS.index(p["method"]), number, p["amount"]) for p in payments]
    rows = (_Payment * len(parts))(*parts)
    detail = (_Movement * len(parts))()
    invoice = _Ticket()
    post = entry(
        "cy_apply_tenders", Status, Amount, ct.POINTER(_Payment), ct.c_size_t,
        ct.POINTER(_Ticket), ct.POINTER(_Movement),
    )
    status = post(due, rows, len(rows), ct.byref(invoice), detail)
    if status != _PARTIAL:
        check(status)
    return {
        **invoice.as_dict(),
        "complete": status == 0,
        "payments": [item.public() for item in detail],
    }


def reverse(payments: Iterable[dict]) -> list[dict]:
    return [{**line, "operation": "void"} for line in payments]


def close(opening: int, movements: Iterable[dict], counted: Iterable[dict]) -> dict:
    journal = [_Movement.parse(item) for item in movements]
    details = (_Movement * len(journal))(*journal)
    stock = _cash_records(counted)
    statement = _Statement()
    settle = entry(
        "cy_drawer_close", Status, Amount, ct.POINTER(_Movement), ct.c_size_t,
        ct.POINTER(_Cash), ct.c_size_t, ct.POINTER(_Statement),
    )
    check(settle(opening, details, len(details), stock, len(stock), ct.byref(statement)))
    return statement.as_dict()


def make_change(amount: int, stock: Iterable[dict]) -> dict:
    """根据钱箱库存给出可付张数。预留的次日备用金和破损币不参与找零。"""
    notes = _cash_records(stock)
    plan = _Pick()
    quantities = (ct.c_int32 * len(notes))()
    select = entry(
        "cy_count_change", Status, Amount, ct.POINTER(_Cash), ct.c_size_t,
        ct.POINTER(ct.c_int32), ct.POINTER(_Pick),
    )
    status = select(amount, notes, len(notes), quantities, ct.byref(plan))
    if status != _PARTIAL:
        check(status)
    return {
        **plan.as_dict(),
        "complete": status == 0,
        "issued": [
            {"value": note.value, "issued": quantity, "left": note.total - quantity}
            for note, quantity in zip(notes, quantities)
        ],
    }
