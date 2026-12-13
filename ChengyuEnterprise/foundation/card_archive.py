"""导入联营柜纸卡变动清单，保留卡面编码和转接备注。"""

from __future__ import annotations

from collections import Counter, defaultdict
import csv
import ctypes as ct
from datetime import date
from io import StringIO
from pathlib import Path
from typing import Iterable

from .abi import Record, RegisterError, Status, check, entry

_CARD_ACTIONS = ("", "visit", "grade", "points", "redeem", "state")
_FIELDS = ("store", "card", "stamp", "kind", "value", "memo")
_REPORT = ct.CFUNCTYPE(
    ct.c_int32, ct.c_void_p, ct.c_size_t, ct.c_int32,
    ct.c_char_p, ct.c_char_p, ct.c_char_p, ct.c_int64, ct.c_char_p,
)


class _Summary(Record):
    _fields_ = [
        ("lines", ct.c_int64),
        ("skipped", ct.c_int64),
        ("transactions", ct.c_int64),
        ("earned", ct.c_int64),
        ("used", ct.c_int64),
        ("corrections", ct.c_int64),
    ]


def parse_archive(content: str, revision: int):
    rows = []
    errors = []

    @_REPORT
    def report(_, index, operation, number, store, stamp, value, note):
        try:
            day = date.fromisoformat(stamp.decode("ascii"))
            rows.append({
                "line": index,
                "store": store.decode("utf-8"),
                "card": number.decode("utf-8"),
                "stamp": day.isoformat(),
                "kind": _CARD_ACTIONS[operation],
                "value": value,
                "memo": note.decode("utf-8"),
            })
        except (ValueError, IndexError, UnicodeDecodeError) as problem:
            errors.append(str(problem))
            return 1
        return 0

    reader = entry(
        "cy_read_card_batch", Status, ct.c_char_p, ct.c_int32,
        _REPORT, ct.c_void_p, ct.POINTER(_Summary), ct.POINTER(ct.c_int32),
    )
    summary = _Summary()
    failed = ct.c_int32()
    status = reader(
        content.encode("utf-8"), revision, report, None, ct.byref(summary), ct.byref(failed)
    )
    if errors:
        raise RegisterError(status, f"卡表第 {failed.value} 行，{errors[0]}")
    try:
        check(status)
    except RegisterError as problem:
        raise RegisterError(status, f"卡表第 {failed.value} 行，{problem}") from problem
    return {"summary": summary.as_dict(), "movements": rows}


def load_archive(path: str, revision: int = 1, encoding: str = ""):
    codec = encoding or ("gb18030" if revision == 1 else "utf-8-sig")
    return parse_archive(Path(path).read_text(encoding=codec), revision)


def print_archive(movements: list[dict], revision: int = 2):
    target = StringIO(newline="")
    printer = csv.writer(target, delimiter="," if revision == 2 else "|", lineterminator="\r\n")
    codes = {"visit": "V", "grade": "L", "points": "C", "redeem": "D", "state": "S"}
    if revision == 2:
        printer.writerow(_FIELDS)
    for item in movements:
        stamp = item["stamp"]
        action = item["kind"]
        value = item["value"]
        if action == "state":
            value = "open" if value else "freeze"
        if revision == 1:
            printer.writerow([
                stamp.replace("-", ""), codes[action], item["store"], item["card"],
                value, item.get("memo", ""),
            ])
        else:
            printer.writerow([
                item["store"], item["card"], stamp, action, value, item.get("memo", ""),
            ])
    return {"revision": revision, "text": target.getvalue()}


class Conversion:
    def __init__(self, mapping: list[dict], opening: dict[str, int]):
        self.identity = {}
        self.shared = defaultdict(list)
        for item in mapping:
            key = item["store"], item["card"]
            self.identity[key] = item["number"]
            self.shared[item["number"]].append({"store": key[0], "card": key[1]})
        self.balances = Counter(opening)
        self.tiers = {}
        self.status = {}
        self.visits = defaultdict(list)
        self.applied = []
        self.rejected = []
        self.credit = Counter()
        self.debit = Counter()

    def process(self, row: dict):
        key = row["store"], row["card"]
        account = self.identity.get(key)
        if not account:
            self.rejected.append({**row, "reason": "card_unknown"})
            return
        action = row["kind"]
        value = row["value"]
        if action == "visit":
            self.visits[account].append(row["stamp"])
        elif action == "grade":
            self.tiers[account] = value
        elif action == "state":
            self.status[account] = "active" if value else "frozen"
        elif action == "points":
            self.balances[account] += value
            self.credit[account] += value
        elif action == "redeem":
            if self.status.get(account) == "frozen":
                self.rejected.append({**row, "reason": "frozen"})
                return
            if self.balances[account] < value:
                self.rejected.append({**row, "reason": "insufficient"})
                return
            self.balances[account] -= value
            self.debit[account] += value
        self.applied.append({**row, "number": account, "balance": self.balances[account]})

    def close(self):
        cards = []
        for number, legacy in self.shared.items():
            stamps = self.visits[number]
            cards.append({
                "number": number,
                "links": legacy,
                "visits": len(stamps),
                "latest": max(stamps) if stamps else None,
                "tier": self.tiers.get(number, 1),
                "status": self.status.get(number, "active"),
                "earned": self.credit[number],
                "redeemed": self.debit[number],
                "balance": self.balances[number],
            })
        return {"members": cards, "actions": self.applied, "exceptions": self.rejected}


def migrate_cards(sheets: list[dict], mapping: list[dict], opening: dict[str, int] | None = None):
    desk = Conversion(mapping, opening or {})
    movements = []
    totals = Counter()
    for source in sheets:
        if "content" in source:
            entries = parse_archive(source["content"], source.get("revision", 1))
        else:
            entries = load_archive(**source)
        totals.update(entries["summary"])
        movements.extend(entries["movements"])
    for entry_data in sorted(movements, key=lambda item: item["stamp"]):
        desk.process(entry_data)
    return {"sheet_totals": dict(totals), **desk.close()}
