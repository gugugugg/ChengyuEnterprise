"""柜台和仓库用的一维条码。模组为一条窄线的宽度。"""

from __future__ import annotations

import ctypes as ct
from dataclasses import dataclass
from itertools import groupby
from statistics import median

from .abi import Record, RegisterError, Status, check, entry
from .bridge import barcode_check
from .sales_cube import nearest


TYPES = ("auto", "ean13", "ean8", "upca", "code39")
MARGINS = {
    "ean13": (11, 7),
    "ean8": (7, 7),
    "upca": (9, 9),
    "code39": (10, 10),
}
FIELDS = ("format", "check", "left", "right", "ratio")
GUARDS = {
    "ean13": (0, 2, 46, 48, 92, 94),
    "upca": (0, 2, 46, 48, 92, 94),
    "ean8": (0, 2, 32, 34, 64, 66),
}


class _Settings(Record):
    _fields_ = [(name, ct.c_int32) for name in FIELDS]


class _Reading(Record):
    _fields_ = [
        ("format", ct.c_int32), ("reverse", ct.c_int32), ("check", ct.c_int32),
        ("unit", ct.c_int32), ("margin", ct.c_int32), ("drift", ct.c_int32),
        ("symbols", ct.c_size_t),
    ]


def identify(text):
    if text.isascii() and text.isdecimal():
        by_length = {7: "ean8", 8: "ean8", 11: "upca", 12: "upca", 13: "ean13"}
        return by_length.get(len(text), "code39")
    return "code39"


@dataclass(frozen=True)
class Marking:
    format: str
    check: bool = False
    ratio: int = 3
    left: int | None = None
    right: int | None = None

    def native(self):
        left, right = MARGINS[self.format]
        return _Settings(
            TYPES.index(self.format), self.check,
            left if self.left is None else self.left, right if self.right is None else self.right,
            self.ratio,
        )

    def complete(self, text):
        if self.format == "code39":
            return text.upper()
        expected = {"ean13": 13, "ean8": 8, "upca": 12}[self.format]
        if len(text) == expected - 1:
            text += barcode_check(text)
        return text

    def mark(self, text):
        full = self.complete(text)
        settings = self.native()
        draw = entry(
            "cy_symbol_draw", Status, ct.POINTER(_Settings), ct.c_char_p,
            ct.POINTER(ct.c_char), ct.c_size_t, ct.POINTER(ct.c_size_t),
        )
        length = ct.c_size_t()
        data = full.encode("ascii")
        check(draw(ct.byref(settings), data, None, 0, ct.byref(length)))
        stream = ct.create_string_buffer(length.value)
        check(draw(ct.byref(settings), data, stream, length.value, ct.byref(length)))
        return full, stream.raw.decode("ascii")

    def read(self, bits):
        config = self.native()
        reader = entry(
            "cy_symbol_read", Status, ct.POINTER(_Settings), ct.c_char_p, ct.c_size_t,
            ct.POINTER(ct.c_char), ct.c_size_t, ct.POINTER(_Reading),
        )
        result = _Reading()
        target = ct.create_string_buffer(max(14, len(bits) // 10 + 2))
        check(reader(
            ct.byref(config), bits.encode("ascii"), len(bits), target, len(target), ct.byref(result),
        ))
        return {
            "format": TYPES[result.format], "text": target.value.decode("ascii"),
            "reverse": bool(result.reverse), "check": result.check,
            "symbols": result.symbols, "margin": result.margin,
        }


def segments(bits):
    position = 0
    for mark, section in groupby(bits):
        length = sum(1 for _ in section)
        yield mark, position, length
        position += length


def encode_symbol(
    text: str, format: str = "auto", check: bool = False, ratio: int = 3,
    left: int | None = None, right: int | None = None, unit: int = 2, height: int = 64,
    extension: int = 4,
):
    """将商品条码或库内单号编制为黑白模组，返回分段尺寸和试读结果。"""
    name = identify(text) if format == "auto" else format.lower()
    option = Marking(name, check, ratio, left, right)
    content, bits = option.mark(text)
    origin = option.native().left
    rects = []
    spans = []
    for bit, begin, length in segments(bits):
        spans.append(length * unit)
        if bit == "1":
            guard = begin - origin in GUARDS.get(name, ())
            rects.append({
                "left": begin * unit, "width": length * unit,
                "height": height + extension if guard else height, "guard": guard,
            })
    info = option.read(bits)
    return {
        "format": name, "text": content, "bits": bits, "check": info["check"],
        "ratio": ratio, "checked": check or name != "code39",
        "width": len(bits) * unit, "height": max(row["height"] for row in rects),
        "unit": unit, "modules": len(bits), "left": origin, "right": option.native().right,
        "bars": rects, "spans": spans,
    }


def estimate_width(spans, unit=0):
    narrow = sorted(spans[1:-1])
    if not narrow or narrow[0] < 1:
        raise RegisterError(4, "缺少条纹分段宽度")
    if not unit:
        group = max(1, len(narrow) // 4)
        unit = round(median(narrow[:group]))
    displacements = []
    labels = []
    for index, width in enumerate(spans):
        multiple = max(1, nearest(width, unit))
        displacements.append(width - multiple * unit)
        labels.append(("1" if index % 2 else "0") * multiple)
    return "".join(labels), unit, displacements


def read_symbol(
    bits: str = "", spans: list[int] | None = None, format: str = "auto",
    unit: int = 0, check: bool = False, ratio: int = 3,
):
    """按模组或扫描到的白黑交替宽度回读，支持反向进纸。"""
    movement = []
    if spans:
        bits, unit, movement = estimate_width(spans, unit)
    width = len(bits.strip("0"))
    if format == "auto":
        formats = []
        if width == 95:
            formats.append("ean13")
        if width == 67:
            formats.append("ean8")
        formats.append("code39")
    else:
        formats = [format]
    last = None
    data = None
    for standard in formats:
        try:
            data = Marking(standard, check, ratio).read(bits)
            break
        except RegisterError as exc:
            last = exc
    if not data:
        raise last
    left = len(bits) - len(bits.lstrip("0"))
    right = len(bits) - len(bits.rstrip("0"))
    required = MARGINS[data["format"]]
    if data["reverse"]:
        left, right = right, left
    return {
        **data, "unit": unit or 1, "modules": len(bits), "left": left, "right": right,
        "sufficient": left >= required[0] and right >= required[1],
        "drift": max(map(abs, movement), default=0), "offsets": movement,
    }


def inspect_symbols(inputs: list[dict], max_drift: int = 1):
    """抽测卷首、中段及卷尾样签。标出读码不一致、空白区不足或线宽漂移的样张。"""
    results = []
    for sequence, sample in enumerate(inputs, 1):
        name = sample.get("sample", str(sequence))
        expected = sample.get("expected", "")
        try:
            reading = read_symbol(
                sample.get("bits", ""), sample.get("spans"), sample.get("format", "auto"),
                sample.get("unit", 0), sample.get("check", False), sample.get("ratio", 3),
            )
        except RegisterError as error:
            results.append({
                "sample": name, "expected": expected, "accepted": False,
                "causes": ["unreadable"], "detail": str(error),
            })
            continue
        issues = []
        if expected and reading["text"] != expected:
            issues.append("content")
        if not reading["sufficient"]:
            issues.append("margin")
        if reading["drift"] > max_drift:
            issues.append("deviation")
        results.append({
            "sample": name, "expected": expected, **reading, "causes": issues,
            "accepted": not issues,
        })
    count = sum(row["accepted"] for row in results)
    return {
        "samples": results, "tested": len(results), "accepted": count,
        "review": len(results) - count,
    }
