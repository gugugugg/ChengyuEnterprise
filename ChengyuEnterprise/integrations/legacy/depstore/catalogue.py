"""联营柜使用的总部档案。表头、门店归属和合同口径随柜台库发布。"""

from __future__ import annotations

import ctypes as ct
from collections import Counter, defaultdict
from datetime import date, timedelta

from foundation.abi import Record, RegisterError, entry
from foundation.periods import BankDays
from .daily import turnover


class _Info(Record):
    def decoded(self):
        return {
            name: item.decode("utf-8") if isinstance(item, bytes) else item
            for name, item in self.as_dict().items()
        }


class _Column(_Info):
    _fields_ = [
        ("key", ct.c_char_p), ("offset", ct.c_int), ("width", ct.c_int), ("kind", ct.c_char),
    ]


class _Heading(_Info):
    _fields_ = [("key", ct.c_char_p), ("caption", ct.c_char_p), ("paper", ct.c_char_p)]


class _Contract(_Info):
    _fields_ = [
        ("code", ct.c_char_p), ("title", ct.c_char_p), ("commission_bp", ct.c_int),
        ("hold_bp", ct.c_int), ("delay", ct.c_int), ("hold_days", ct.c_int), ("minimum", ct.c_int),
    ]


class _Region(_Info):
    _fields_ = [
        ("region", ct.c_char_p), ("store", ct.c_char_p), ("name", ct.c_char_p),
        ("cutover", ct.c_int), ("contract", ct.c_char_p), ("minutes", ct.c_int),
    ]


def _read(name, layout):
    find = entry("cy_counter_" + name, ct.POINTER(layout), ct.c_size_t)
    sequence = 0
    while True:
        pointer = find(sequence)
        if not pointer:
            break
        yield pointer.contents.decoded()
        sequence += 1


class Directory:
    def __init__(self):
        self.columns = {row["key"]: row for row in _read("column", _Column)}
        self.headings = {row["key"]: row for row in _read("heading", _Heading)}
        self.contracts = {row["code"]: row for row in _read("contract", _Contract)}
        self.stores = {row["store"]: row for row in _read("region", _Region)}

    def layout(self):
        for name, col in self.columns.items():
            yield {**col, **self.headings[name]}

    def contract(self, code: str, store: str):
        default = self.stores.get(store, {}).get("contract", "")
        target = code or default
        if target not in self.contracts:
            raise RegisterError(2, f"找不到门店 {store} 对应的联营合同 {target}")
        return self.contracts[target]

    def branch(self, number: str, profile: dict):
        hours, minutes = divmod(profile["cutover"], 60)
        agreement = self.contract(profile["contract"], number)
        return {
            **profile, "contract_name": agreement["title"],
            "opening": f"{hours:02d}:{minutes:02d}",
        }


def directory(region: str = "", contract: str = ""):
    records = Directory()
    shops = []
    for code, store in records.stores.items():
        if region and region != store["region"]:
            continue
        if contract and contract != store["contract"]:
            continue
        shops.append(records.branch(code, store))
    options = [value for code, value in records.contracts.items() if not contract or contract == code]
    return {"stores": shops, "contracts": options, "columns": list(records.layout())}


def _date(issued: str, days: int, bank: BankDays):
    due = (date.fromisoformat(issued) + timedelta(days=days)).isoformat()
    return bank.settle(due, 0, False)


def contract_calendar(
    rows: list[dict], business_day: str, store: str, edition: str = "classic",
    agreements: dict[str, str] | None = None, holidays: dict | None = None,
):
    """按各专柜登记的扣点合同编制日报和预计付款日，未指定合同时使用门店常用档。"""
    index = Directory()
    bank = BankDays(**holidays or {})
    settings = agreements or {}
    settlements = {}
    prepared = []
    for row in rows:
        code = str(row["code"])
        contract = index.contract(settings.get(code, ""), store)
        settlements[code] = contract
        prepared.append({
            **row, "commission_bp": contract["commission_bp"], "hold_bp": contract["hold_bp"],
        })
    statement = turnover(prepared, business_day, store, edition)
    payments = []
    schedule = defaultdict(Counter)
    for item in statement["rows"]:
        contract = settlements[item["code"]]
        title = contract["title"]
        code = contract["code"]
        sale = item["net"]
        fee = max(item["commission"], contract["minimum"]) if sale > 0 else item["commission"]
        supplement = fee - item["commission"]
        due = item["payable"] - supplement
        paid_on = _date(business_day, contract["delay"], bank)
        held_to = _date(business_day, contract["hold_days"], bank) if item["retention"] else ""
        schedule[paid_on]["payment"] += due
        schedule[paid_on]["fees"] += fee
        if held_to:
            schedule[held_to]["released"] += item["retention"]
        payments.append({
            "code": item["code"], "contract": code, "title": title,
            "net": sale, "fee": fee, "additional": supplement,
            "due": due, "payment_day": paid_on,
            "held": item["retention"], "release_day": held_to,
        })
    return {
        "statement": statement, "payments": payments,
        "schedule": [
            {
                "day": day, "payment": values["payment"], "fees": values["fees"],
                "released": values["released"], "outflow": values["payment"] + values["released"],
            }
            for day, values in sorted(schedule.items())
        ],
    }
