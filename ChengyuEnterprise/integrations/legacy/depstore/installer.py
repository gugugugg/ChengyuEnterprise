"""Prepare back-office calendars and terminal membership."""

from __future__ import annotations

import csv
from datetime import date
import json
from pathlib import Path


def _save(path: Path, rows: list[str]):
    path.parent.mkdir(exist_ok=True, parents=True)
    data = ("\n".join(rows) + "\n").encode("utf-8")
    if not path.exists() or path.read_bytes() != data:
        path.write_bytes(data)
    return path


def _input(source: Path):
    with source.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def holiday_book(folder: Path, out: Path):
    roster = {}
    for row in _input(folder / "bank.csv"):
        day = date.fromisoformat(row["day"])
        roster[day] = int(row["open"])
    rows = [
        "#ifndef DP_BUSINESS_H",
        "#define DP_BUSINESS_H",
        "struct dp_bank_day { int day; int open; };",
        "static const struct dp_bank_day dp_bank_hours[] = {",
    ]
    for day, open_state in sorted(roster.items()):
        code = day.strftime("%Y%m%d")
        rows.append(f"    {{{code}, {open_state}}},")
    rows.extend(["};", "#endif"])
    return _save(out / "DPBusiness.h", rows)


def controllers(folder: Path, out: Path, region: str = ""):
    agreements = {row["code"]: row for row in _input(folder / "contracts.csv")}
    rows = [
        "#ifndef DP_CONTROLLER_H",
        "#define DP_CONTROLLER_H",
        "struct dp_terminal {",
        "    const char *number;",
        "    const char *agreement;",
        "    int commission;",
        "    int hold;",
        "};",
        "static const struct dp_terminal dp_terminals[] = {",
    ]
    for store in _input(folder / "regions.csv"):
        if region and store["region"] != region:
            continue
        terms = agreements[store["billing"]]
        number = json.dumps(store["store"])
        plan = json.dumps(terms["code"])
        values = [number, plan, str(int(terms["fee_bp"])), str(int(terms["hold_bp"]))]
        rows.append("    {" + ", ".join(values) + "},")
    rows.extend([
        "};",
        "#define DP_TERMINAL_COUNT (sizeof(dp_terminals) / sizeof(dp_terminals[0]))",
        "#endif",
    ])
    return _save(out / "DPController.h", rows)
