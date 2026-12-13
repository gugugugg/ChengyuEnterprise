"""零售基础算法。金额为最小货币单位，数量为千分单位，费率为基点。"""

from __future__ import annotations

import ctypes as ct
from typing import Iterable, Mapping

from .abi import Amount, Quantity, Rate, Record, RegisterError, Status, check, entry

from .forecast import replenishment
from .returns import refund_amount
from .member import member_offer
from .devices import print_layout, reconcile_stock
from .dispatching import task_order
from .forex import convert

__all__ = ["RegisterError", "price_line", "basket", "barcode_check", "valid_barcode", "replenishment", "refund_amount", "member_offer",
           "print_layout", "reconcile_stock", "task_order", "convert"]


class Request(Record):
    _fields_ = [
        ("unit_price", Amount),
        ("qty_milli", Quantity),
        ("discount_bp", Rate),
        ("tax_bp", Rate),
    ]


class Totals(Record):
    _fields_ = [
        ("gross", Amount),
        ("discount", Amount),
        ("net", Amount),
        ("tax", Amount),
        ("ex_tax", Amount),
    ]


def price_line(
    unit_price: int, qty_milli: int = 1000, discount_bp: int = 0, tax_bp: int = 0
) -> dict[str, int]:
    """折让在价内税拆分之前计算，折让率 1000 表示九折。"""
    request = Request(unit_price, qty_milli, discount_bp, tax_bp)
    totals = Totals()
    calculate = entry("cy_rate", Status, ct.POINTER(Request), ct.POINTER(Totals))
    check(calculate(ct.byref(request), ct.byref(totals)))
    return totals.as_dict()


def basket(lines: Iterable[Mapping[str, int]]) -> dict:
    """按小票顺序逐项计算，合计数等于明细显示值之和。"""
    items = [
        Request(
            line["unit_price"],
            line.get("qty_milli", 1000),
            line.get("discount_bp", 0),
            line.get("tax_bp", 0),
        )
        for line in lines
    ]
    count = len(items)
    detail = (Totals * count)()
    totals = Totals()
    calculate = entry(
        "cy_extend", Status, ct.POINTER(Request), ct.c_size_t, ct.POINTER(Totals), ct.POINTER(Totals)
    )
    check(calculate((Request * count)(*items), count, detail, ct.byref(totals)))
    return {**totals.as_dict(), "lines": [row.as_dict() for row in detail]}


def barcode_check(stem: str) -> str:
    """按 EAN 权重生成校验位，不丢弃编码前导零。"""
    calculate = entry("cy_barcode_digit", ct.c_int, ct.c_char_p)
    digit = calculate(stem.encode("ascii"))
    if digit < 0:
        raise RegisterError(1, "编码主体应为 1 至 17 位数字")
    return str(digit)


def valid_barcode(digits: str) -> bool:
    calculate = entry("cy_validate_barcode", ct.c_int, ct.c_char_p)
    return bool(calculate(digits.encode("ascii")))


def main() -> None:
    import argparse
    import json

    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="operation", required=True)

    line = commands.add_parser("price-line", help="输入单价、数量、折让率、税率")
    line.add_argument("unit_price", type=int)
    line.add_argument("qty_milli", type=int, nargs="?", default=1000)
    line.add_argument("discount_bp", type=int, nargs="?", default=0)
    line.add_argument("tax_bp", type=int, nargs="?", default=0)
    barcode = commands.add_parser("barcode", help="打印完整条形码")
    barcode.add_argument("stem")
    args = parser.parse_args()
    if args.operation == "price-line":
        result = price_line(args.unit_price, args.qty_milli, args.discount_bp, args.tax_bp)
    else:
        result = {"barcode": args.stem + barcode_check(args.stem)}
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
