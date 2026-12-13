"""计量、陈列价签与秤码接口。"""

from __future__ import annotations

import ctypes as ct
from dataclasses import dataclass
from enum import IntEnum

from .abi import Amount, Quantity, Record, Status, check, entry


class Unit(IntEnum):
    EACH = 1
    BOX = 2
    CASE = 3
    GRAM = 4
    KG = 5
    JIN = 6
    ML = 7
    LITRE = 8
    CM = 9
    METRE = 10


class ScaleFormat(IntEnum):
    GROSS = 20
    NET = 21
    AMOUNT = 22
    COUNT = 23


class _Pack(Record):
    _fields_ = [
        ("units_per_box", ct.c_int32),
        ("boxes_per_case", ct.c_int32),
        ("min_sale_milli", ct.c_int32),
    ]


class _Breakdown(Record):
    _fields_ = [
        ("cases", ct.c_int32),
        ("boxes", ct.c_int32),
        ("pieces", ct.c_int32),
        ("fraction", ct.c_int32),
    ]


class _Label(Record):
    _fields_ = [
        ("type", ct.c_int32),
        ("plu", ct.c_int32),
        ("payload", ct.c_int32),
    ]


class _Reading(Record):
    _fields_ = [
        ("type", ct.c_int32),
        ("plu", ct.c_int32),
        ("quantity", Quantity),
        ("amount", Amount),
        ("grams", ct.c_int32),
        ("tare", ct.c_int32),
    ]


class _Key(Record):
    _fields_ = [
        ("plu", ct.c_int32),
        ("unit", ct.c_int32),
        ("shelf_price", Amount),
        ("tare", ct.c_int32),
    ]


@dataclass(frozen=True)
class Packaging:
    """装箱关系按最小销售件数定义，不与净含量混用。"""

    units_per_box: int = 1
    boxes_per_case: int = 1
    min_sale_milli: int = 1000

    @property
    def capacity_milli(self) -> int:
        return self.units_per_box * self.boxes_per_case * 1000

    def _record(self) -> _Pack:
        return _Pack(self.units_per_box, self.boxes_per_case, self.min_sale_milli)

    def convert(self, qty_milli: int, source: Unit, target: Unit) -> int:
        quantity = Quantity()
        record = self._record()
        convert = entry(
            "cy_change_measure", Status, Quantity, ct.c_int, ct.c_int,
            ct.POINTER(_Pack), ct.POINTER(Quantity),
        )
        check(convert(qty_milli, source, target, ct.byref(record), ct.byref(quantity)))
        return quantity.value

    def unit_price(self, price: int, sell_unit: Unit, tag_unit: Unit) -> int:
        """返回门店标准价签的对比金额，克/毫升按百，厘米按十。"""
        amount = Amount()
        record = self._record()
        price_basis = entry(
            "cy_label_basis", Status, Amount, ct.c_int, ct.c_int,
            ct.POINTER(_Pack), ct.POINTER(Amount),
        )
        check(price_basis(price, sell_unit, tag_unit, ct.byref(record), ct.byref(amount)))
        return amount.value

    def split(self, qty_milli: int) -> dict[str, int]:
        detail = _Breakdown()
        record = self._record()
        split = entry(
            "cy_pack_breakdown", Status, Quantity, ct.POINTER(_Pack), ct.POINTER(_Breakdown)
        )
        check(split(qty_milli, ct.byref(record), ct.byref(detail)))
        return detail.as_dict()

    def join(self, cases: int = 0, boxes: int = 0, pieces: int = 0, fraction: int = 0) -> int:
        detail = _Breakdown(cases, boxes, pieces, fraction)
        record = self._record()
        amount = Quantity()
        join = entry(
            "cy_pack_join", Status, ct.POINTER(_Breakdown), ct.POINTER(_Pack), ct.POINTER(Quantity)
        )
        check(join(ct.byref(detail), ct.byref(record), ct.byref(amount)))
        return amount.value

    def round_up(self, qty_milli: int, allow_split: bool = True) -> int:
        result = Quantity()
        record = self._record()
        increment = entry(
            "cy_sell_increment", Status, Quantity, ct.POINTER(_Pack), ct.c_int, ct.POINTER(Quantity)
        )
        check(increment(qty_milli, ct.byref(record), int(allow_split), ct.byref(result)))
        return result.value

    def display(self, qty_milli: int) -> str:
        parts = self.split(abs(qty_milli))
        fields = []
        for field, mark in (("cases", "箱"), ("boxes", "盒")):
            if parts[field]:
                fields.append(f"{parts[field]}{mark}")
        value = str(parts["pieces"])
        if parts["fraction"]:
            value += f".{parts['fraction']:03}".rstrip("0")
        if not fields or parts["pieces"] or parts["fraction"]:
            fields.append(value + "件")
        return ("-" if qty_milli < 0 else "") + "".join(fields)


def scale_label(type: ScaleFormat, plu: int, payload: int) -> str:
    """为已经换算成设备单位的原始数据生成秤码。"""
    digits = ct.create_string_buffer(14)
    label = _Label(type, plu, payload)
    generate = entry("cy_make_scale", Status, ct.POINTER(_Label), ct.c_char_p, ct.c_size_t)
    check(generate(ct.byref(label), digits, len(digits)))
    return digits.value.decode("ascii")


def parse_label(digits: str) -> dict[str, int]:
    label = _Label()
    read = entry("cy_decode_scale", Status, ct.c_char_p, ct.POINTER(_Label))
    check(read(digits.encode("ascii"), ct.byref(label)))
    return label.as_dict()


@dataclass(frozen=True)
class ScaleButton:
    plu: int
    unit: Unit
    shelf_price: int
    tare: int = 0

    def _record(self) -> _Key:
        return _Key(self.plu, self.unit, self.shelf_price, self.tare)

    def weigh(self, gross_grams: int, scale_type: ScaleFormat = ScaleFormat.GROSS) -> str:
        """输入称重台的毛重和标签制式，返回 13 位秤码。"""
        key = self._record()
        label = _Label()
        weigh = entry(
            "cy_weigh", Status, ct.POINTER(_Key), ct.c_int, ct.c_int, ct.POINTER(_Label)
        )
        check(weigh(ct.byref(key), gross_grams, scale_type, ct.byref(label)))
        return scale_label(label.type, label.plu, label.payload)

    def scan(self, digits: str) -> dict[str, int]:
        """返回计价单位的千分数、实际克数、应收和扣除的皮重。"""
        key = self._record()
        reading = _Reading()
        assess = entry(
            "cy_price_scale", Status, ct.c_char_p, ct.POINTER(_Key), ct.POINTER(_Reading)
        )
        check(assess(digits.encode("ascii"), ct.byref(key), ct.byref(reading)))
        return reading.as_dict()
