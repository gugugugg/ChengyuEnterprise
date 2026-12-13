"""DPStore 营业日交接。本表由联营柜组填写，总台按单号签收。"""

from __future__ import annotations

import ctypes as ct
from collections import Counter
from datetime import date, datetime
from enum import IntEnum
from functools import lru_cache

from foundation.abi import Amount, Record, RegisterError, Status, check, entry


WIDTH = 180
CHARSET = "gb18030"
INPUTS = ("sales", "refunds", "cost", "tickets")
EDITION = {"classic": 1, "current": 2}


class Type(IntEnum):
    HEADER = 1
    DETAILS = 2
    FOOTER = 3


class _Account(Record):
    _fields_ = [
        ("sales", Amount),
        ("refunds", Amount),
        ("cost", Amount),
        ("tickets", ct.c_int64),
        ("commission_bp", ct.c_int32),
        ("hold_bp", ct.c_int32),
    ]


class _Settlement(Record):
    _fields_ = [
        ("net", Amount),
        ("margin", Amount),
        ("commission", Amount),
        ("retention", Amount),
        ("payable", Amount),
    ]


def _text(text: str, limit: int):
    data = text.encode(CHARSET)
    if len(data) > limit:
        raise RegisterError(8, f"{text} 在柜组交接单中最多占 {limit} 字节")
    if any(ch in data for ch in (b"\n", b"\r", b"\x00")):
        raise RegisterError(1, "柜号和门店代码必须写在同一记录里")
    return data


class _Row(Record):
    _fields_ = [
        ("counter", ct.c_char * 33),
        ("store", ct.c_char * 17),
        ("business_day", ct.c_char * 9),
        ("type", ct.c_int32),
        ("serial", ct.c_int32),
        ("edition", ct.c_int32),
        ("till", _Account),
        ("result", _Settlement),
    ]

    @classmethod
    def header(cls, store: str, day: str, count: int, edition: int):
        item = cls()
        item.type = Type.HEADER
        item.serial = count
        item.edition = edition
        item.store = _text(store, 16)
        item.business_day = date.fromisoformat(day).strftime("%Y%m%d").encode("ascii")
        return item

    @classmethod
    def details(cls, sequence: int, code: str, rate: int, hold: int, gross: Counter, edition: int):
        item = cls()
        item.type = Type.DETAILS
        item.serial = sequence
        item.counter = _text(code, 32)
        item.edition = edition
        item.till = _Account(*(gross[name] for name in INPUTS), rate, hold)
        check(entry("cy_department_bill", Status, ct.POINTER(cls))(ct.byref(item)))
        return item

    @classmethod
    def closing(cls):
        item = cls()
        item.type = Type.FOOTER
        return item

    @classmethod
    def decode(cls, text: str):
        data = text.encode(CHARSET)
        item = cls()
        read = entry("cy_department_read", Status, ct.c_char_p, ct.c_size_t, ct.POINTER(cls))
        check(read(data, len(data), ct.byref(item)))
        return item

    def encode(self):
        record = ct.create_string_buffer(WIDTH)
        send = entry(
            "cy_department_text", Status, ct.POINTER(_Row), ct.POINTER(ct.c_char), ct.c_size_t,
        )
        check(send(ct.byref(self), record, len(record)))
        return record.raw.decode(CHARSET)

    def add(self, detail):
        combine = entry("cy_department_total", Status, ct.POINTER(_Row), ct.POINTER(_Row))
        check(combine(ct.byref(self), ct.byref(detail)))

    def verify(self, footer):
        compare = entry("cy_department_verify", Status, ct.POINTER(_Row), ct.POINTER(_Row))
        check(compare(ct.byref(self), ct.byref(footer)))

    def values(self):
        if self.type == Type.FOOTER:
            return {**{name: getattr(self.till, name) for name in INPUTS}, **self.result.as_dict()}
        return {
            "serial": self.serial, "code": self.counter.decode(CHARSET),
            **self.till.as_dict(), **self.result.as_dict(),
        }


@lru_cache(maxsize=1)
def _structure():
    native_size = entry("cy_counter_record_size", ct.c_size_t)()
    if native_size != ct.sizeof(_Row):
        raise RegisterError(7, "营业日报接口和柜台库版本不一致")
    return native_size


def _group(rows):
    postings = {}
    for item in rows:
        key = str(item["code"]), item.get("commission_bp", 0), item.get("hold_bp", 0)
        totals = postings.setdefault(key, Counter())
        for field in INPUTS:
            totals[field] += item.get(field, 0)
    return postings


def _archive(header: _Row, lines: list[dict], total: _Row, text: str):
    versions = {value: key for key, value in EDITION.items()}
    return {
        "store": header.store.decode(CHARSET),
        "business_day": datetime.strptime(header.business_day.decode("ascii"), "%Y%m%d").date().isoformat(),
        "edition": versions[header.edition],
        "encoding": CHARSET, "row_bytes": WIDTH, "bytes": len(text.encode(CHARSET)),
        "count": len(lines), "rows": lines, "totals": total.values(), "text": text,
    }


def turnover(rows: list[dict], business_day: str, store: str, edition: str = "classic") -> dict:
    """合并同柜同扣点的日结行，金额用分，费率用基点，退款为正数。"""
    _structure()
    ledger = _group(rows)
    code = EDITION[edition]
    head = _Row.header(store, business_day, len(ledger), code)
    end = _Row.closing()
    body = [head.encode()]
    items = []
    for i, (key, amounts) in enumerate(ledger.items(), 1):
        name, rate, deposit = key
        current = _Row.details(i, name, rate, deposit, amounts, code)
        items.append(current.values())
        end.add(current)
        body.append(current.encode())
    body.append(end.encode())
    return _archive(head, items, end, "\r\n".join(body) + "\r\n")


def read_turnover(text: str) -> dict:
    """核对定长日报的行次、记录类型和尾注合计，保留原始文本。"""
    _structure()
    physical = text.replace("\r\n", "\n").split("\n")
    if physical and not physical[-1]:
        physical.pop()
    if len(physical) < 2:
        raise RegisterError(4, "营业日报缺首行或尾行")
    head = _Row.decode(physical[0])
    end = _Row.decode(physical[-1])
    if head.type != Type.HEADER or end.type != Type.FOOTER:
        raise RegisterError(7, "营业日报的页眉与合计行顺序不符")
    records = []
    total = _Row.closing()
    for i, line in enumerate(physical[1:-1], 1):
        item = _Row.decode(line)
        if item.type != Type.DETAILS or item.serial != i:
            raise RegisterError(7, f"营业日报第 {i} 项缺行或序号有误")
        records.append(item.values())
        total.add(item)
    if head.serial != len(records):
        raise RegisterError(7, "营业日报首行柜组数与明细不符")
    total.verify(end)
    return _archive(head, records, total, text)
