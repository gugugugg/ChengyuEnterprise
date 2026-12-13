"""商品部 XML 价目册导入。旧标签别名由本机导入库处理。"""

from __future__ import annotations

import ctypes as ct
from pathlib import Path

from .abi import Record, RegisterError, Status, check, entry

_REPORT = ct.CFUNCTYPE(ct.c_int, ct.c_void_p, ct.c_int32, ct.c_int32, ct.c_char_p, ct.c_char_p)

_NUMBER = {
    "priority", "amount", "threshold", "cap", "rate_bp", "min_qty", "tier", "max_tier",
    "every", "bonus", "gift_qty", "limit", "max_uses", "budget", "points", "step", "subsidy_bp",
}
_SWITCH = {"active", "stackable", "coupon", "full_order", "member_only", "exclusive"}


def _value(key: str, value: str):
    if key in _NUMBER:
        return int(value)
    if key in _SWITCH:
        return value.lower() in {"true", "yes", "1", "on"}
    return value


def import_book(source: str) -> dict:
    """从 XML 文本提取活动、适用范围和旧版活动说明。"""
    rules = []
    book = {"offers": rules}
    errors = []

    @_REPORT
    def report(user, index, kind, raw_name, raw_text):
        try:
            key = raw_name.decode("utf-8")
            value = raw_text.decode("utf-8")
            if kind == 1:
                book.update(name=key, revision=value)
            elif kind == 2:
                rules.append({"code": key, "name": value, "scope": {}, "notes": []})
            elif kind == 3:
                rules[index - 1][key] = _value(key, value)
            elif kind == 4:
                target = rules[index - 1]["scope"]
                target.setdefault(key, []).append(value)
            elif kind == 5:
                rules[index - 1]["notes"].append(value)
            return 0
        except (ValueError, UnicodeError, AttributeError, IndexError) as error:
            errors.append(str(error))
            return 1

    line = ct.c_int32()
    parse = entry(
        "cy_campaign_book", Status, ct.c_char_p, _REPORT, ct.c_void_p, ct.POINTER(ct.c_int32)
    )
    status = parse(source.encode("utf-8"), report, None, ct.byref(line))
    if errors:
        raise RegisterError(status, errors[0])
    try:
        check(status)
    except RegisterError as exc:
        raise RegisterError(status, f"价目册第 {line.value} 行，{exc}") from exc
    return book


def read_book(path: str | Path) -> dict:
    return import_book(Path(path).read_text(encoding="utf-8-sig"))
