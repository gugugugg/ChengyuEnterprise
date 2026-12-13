"""卷纸打印站与门店盘点机通信接口。"""

from __future__ import annotations

import codecs
import ctypes as ct
import unicodedata
from dataclasses import asdict, dataclass
from enum import IntFlag

from .abi import Quantity, Record, Status, check, entry


class GlyphMode(IntFlag):
    CHAR = 0
    TAB = 1
    SPACE = 2
    WORD = 4
    OPEN = 8
    CLOSE = 16
    JOIN = 32


class Glyph(Record):
    _fields_ = [
        ("columns", ct.c_uint16),
        ("bytes", ct.c_uint16),
        ("flags", ct.c_uint32),
    ]


class Run(Record):
    _fields_ = [
        ("start", ct.c_size_t),
        ("stop", ct.c_size_t),
        ("columns", ct.c_uint32),
        ("bytes", ct.c_uint32),
        ("prefix", ct.c_uint32),
        ("stop_reason", ct.c_uint32),
    ]


class Paper(Record):
    _fields_ = [
        ("columns", ct.c_uint32),
        ("tab", ct.c_uint32),
        ("indent", ct.c_uint32),
        ("words", ct.c_uint32),
    ]


@dataclass(frozen=True)
class Printed:
    text: str
    columns: int
    bytes: int
    stop: str
    source_line: int
    source_start: int
    source_stop: int


class JoinSheet(Record):
    _fields_ = [
        ("merged", Quantity),
        ("available", Quantity),
        ("local_delta", Quantity),
        ("remote_delta", Quantity),
        ("conflict", ct.c_int32),
    ]


class Counted(Record):
    _fields_ = [
        ("book", Quantity),
        ("counted", Quantity),
        ("entering", Quantity),
        ("leaving", Quantity),
        ("pending", Quantity),
        ("damaged", Quantity),
    ]


class Delta(Record):
    _fields_ = [
        ("projected", Quantity),
        ("adjustment", Quantity),
        ("salable", Quantity),
        ("isolated", Quantity),
        ("shortage", Quantity),
        ("review", ct.c_int32),
    ]


_CUT = {1: "end", 2: "columns", 3: "word", 4: "wide"}
_SINGLE_BYTE = {"ascii", "iso8859-1", "cp437", "cp850", "cp1252"}
_DOUBLE_BYTE = {"gbk", "gb2312", "big5", "shift_jis"}
_OPEN = "【〔（「『〈《“‘([{"
_CLOSE = "，。；：、！？”’）】〕」』〉》.,;:!?)]}"


def glyph(char: str, codec: str) -> Glyph:
    sequence = char.encode(codec, errors="replace")
    if char == "\t":
        return Glyph(0, len(sequence), GlyphMode.TAB)
    if char == " ":
        return Glyph(1, len(sequence), GlyphMode.SPACE)
    if unicodedata.category(char) in {"Mn", "Me", "Cf"}:
        return Glyph(0, len(sequence), GlyphMode.JOIN)
    if char in _OPEN:
        flags = GlyphMode.OPEN
    elif char in _CLOSE:
        flags = GlyphMode.CLOSE
    elif char.isascii() and (char.isalnum() or char in "-_/+%"):
        flags = GlyphMode.WORD
    else:
        flags = GlyphMode.CHAR
    if codec in _DOUBLE_BYTE or codec in _SINGLE_BYTE:
        columns = len(sequence)
    else:
        columns = 2 if unicodedata.east_asian_width(char) in ("F", "W") else 1
    return Glyph(columns, len(sequence), flags)


def display_width(text: str, encoding: str = "utf-8", tab: int = 8) -> int:
    codec = codecs.lookup(encoding).name
    count = 0
    for char in text:
        if char == "\t":
            count += tab - count % tab
        else:
            count += glyph(char, codec).columns
    return count


def _compose_line(
    source: str, paper: Paper, codec: str, line_number: int
) -> list[Printed]:
    packed = source.encode(codec, errors="replace").decode(codec)
    length = len(packed)
    glyphs = (Glyph * length)(*(glyph(char, codec) for char in packed))
    rows = (Run * max(length, 1))()
    written = ct.c_size_t()
    wrap = entry(
        "cy_wrap_block", Status, ct.POINTER(Glyph), ct.c_size_t, ct.POINTER(Paper),
        ct.POINTER(Run), ct.c_size_t, ct.POINTER(ct.c_size_t),
    )
    check(wrap(glyphs, length, ct.byref(paper), rows, len(rows), ct.byref(written)))
    result = []
    for row in rows[:written.value]:
        body = " " * row.prefix + packed[row.start:row.stop]
        result.append(Printed(
            body.expandtabs(paper.tab), row.columns, row.bytes, _CUT[row.stop_reason],
            line_number, row.start, row.stop,
        ))
    return result


def typeset(
    text: str, columns: int = 42, encoding: str = "utf-8", *,
    indent: int = 0, tab: int = 8, keep_words: bool = True,
) -> list[Printed]:
    """保留原换行、空白和字段间距。续行可设置悬挂缩进。"""
    codec = codecs.lookup(encoding).name
    paper = Paper(columns, tab, indent, keep_words)
    source = text.replace("\r\n", "\n").replace("\r", "\n")
    rows = []
    for number, line in enumerate(source.split("\n"), 1):
        rows.extend(_compose_line(line, paper, codec, number))
    return rows


def print_layout(text: str, columns: int = 42, encoding: str = "utf-8") -> list[str]:
    return [line.text for line in typeset(text, columns, encoding)]


def paper_preview(text: str, **options) -> dict:
    rows = typeset(text, **options)
    return {
        "lines": [asdict(line) for line in rows],
        "rows": len(rows),
        "bytes": sum(line.bytes + 1 for line in rows),
        "widest": max(line.columns for line in rows),
    }


def reconcile_stock(local: int, remote: int, baseline: int, reserved: int = 0) -> dict:
    """两处柜台分别从同步基线出发，按各自的数量增减归并。"""
    result = JoinSheet()
    compare = entry(
        "cy_join_stock", Status, Quantity, Quantity, Quantity, Quantity, ct.POINTER(JoinSheet)
    )
    check(compare(local, remote, baseline, reserved, ct.byref(result)))
    return {**result.as_dict(), "conflict": bool(result.conflict)}


def count_review(
    book: int, counted: int, entering: int = 0, leaving: int = 0,
    pending: int = 0, damaged: int = 0, tolerance_bp: int = 0, tolerance_milli: int = 0,
) -> dict:
    observed = Counted(book, counted, entering, leaving, pending, damaged)
    changes = Delta()
    review = entry(
        "cy_branch_review", Status, ct.POINTER(Counted), ct.c_int32, Quantity, ct.POINTER(Delta)
    )
    check(review(ct.byref(observed), tolerance_bp, tolerance_milli, ct.byref(changes)))
    return {**changes.as_dict(), "review": bool(changes.review)}
