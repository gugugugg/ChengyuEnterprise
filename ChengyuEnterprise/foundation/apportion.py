"""柜组拆分及原日报尾数分配。"""

from __future__ import annotations

import ctypes as ct
from collections import Counter
from dataclasses import dataclass

from .abi import Amount, Record, RegisterError, Status, check, entry

WEIGHTS = ("share", "refund_share", "cost_share", "customer_share")
COLUMNS = ("sales", "refunds", "cost", "tickets", "fee", "retention")


class _Movement(Record):
    _fields_ = [(name, Amount) for name in COLUMNS]

    @classmethod
    def from_record(cls, row):
        values = {**row, "fee": row.get("fee", row.get("commission", 0))}
        return cls(*(values.get(key, 0) for key in COLUMNS))


class _Terms(Record):
    _fields_ = [
        ("id", Amount),
        *((field, ct.c_uint32) for field in WEIGHTS),
        ("guaranteed", Amount),
        ("cap", Amount),
        ("priority", ct.c_int32),
    ]


class _Part(Record):
    _fields_ = [
        ("id", Amount), ("parts", _Movement), ("balance", Amount),
        ("margin", Amount), ("profit", Amount),
        ("guaranteed", ct.c_int32), ("capped", ct.c_int32),
    ]


@dataclass(frozen=True)
class Share:
    counter: str
    store: str = ""
    contract: str = ""
    share: int = 1
    refund_share: int | None = None
    cost_share: int | None = None
    customer_share: int | None = None
    guaranteed: int = 0
    cap: int = 0
    priority: int = 0
    commission_bp: int | None = None
    hold_bp: int | None = None
    group: str = ""
    seller: str = ""

    def weights(self):
        values = []
        for column in WEIGHTS:
            weight = getattr(self, column)
            if weight is not None and weight < 0:
                raise RegisterError(1, f"{self.counter} 的分摊权重 {column} 不能为负")
            values.append(self.share if weight is None else weight)
        return values

    def terms(self, number):
        return _Terms(number, *self.weights(), self.guaranteed, self.cap, self.priority)

    def result(self, original: dict, part: _Part):
        amounts = part.parts.as_dict()
        fee = self.commission_bp
        hold = self.hold_bp
        return {
            "index": part.id, "store": self.store or original.get("store", ""),
            "counter": self.counter, "contract": self.contract, "seller": self.seller,
            "group": self.group, "share": self.share, **amounts,
            "net": amounts["sales"] - amounts["refunds"],
            "payable": part.balance, "margin": part.margin, "profit": part.profit,
            "commission_bp": original.get("commission_bp", 0) if fee is None else fee,
            "hold_bp": original.get("hold_bp", 0) if hold is None else hold,
            "meets_minimum": bool(part.guaranteed), "at_cap": bool(part.capped),
        }


def split_counter(source: dict, targets: list[dict]):
    """按分摊表拆解一行旧柜营业额，保留原有净销、扣款、留存和票数。"""
    sale = _Movement.from_record(source)
    rules = [Share(**row) for row in targets]
    terms = (_Terms * len(rules))(*(card.terms(i) for i, card in enumerate(rules, 1)))
    parts = (_Part * len(terms))()
    unpaid = _Movement()
    allocate = entry(
        "cy_movements_split", Status, ct.POINTER(_Movement), ct.POINTER(_Terms),
        ct.c_size_t, ct.POINTER(_Part), ct.POINTER(_Movement),
    )
    check(allocate(ct.byref(sale), terms, len(terms), parts, ct.byref(unpaid)))
    rows = [rule.result(source, entry) for rule, entry in zip(rules, parts)]
    remained = unpaid.as_dict()
    totals = Counter()
    for item in rows:
        for field in COLUMNS:
            totals[field] += item[field]
    differences = {field: getattr(sale, field) - totals[field] - remained[field] for field in COLUMNS}
    return {
        "store": source.get("store", ""), "code": source.get("code", ""),
        "source": sale.as_dict(), "parts": rows, "totals": dict(totals),
        "unassigned": remained, "differences": differences, "covered": not any(remained.values()),
    }
