"""柜台汇兑与报价簿。金额单位为各币种的最小结算单位。"""

from __future__ import annotations

import ctypes as ct
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import IntEnum
from typing import Iterable

from .abi import Amount, Record, RegisterError, Status, check, entry
from .receipt import decimal


class Currency(IntEnum):
    CNY = 1
    USD = 2
    JPY = 3


class Round(IntEnum):
    RETAIL = 0
    EVEN = 1
    FLOOR = 2
    CEIL = 3
    TRUNC = 4


class Side(IntEnum):
    MID = 0
    BUY = 1
    SELL = 2


class _Line(Record):
    _fields_ = [
        ("amount", Amount),
        ("source", ct.c_int32),
        ("target", ct.c_int32),
        ("source_rate", ct.c_int64),
        ("target_rate", ct.c_int64),
        ("rounding", ct.c_int32),
        ("cash_step", ct.c_int32),
    ]


class _Converted(Record):
    _fields_ = [
        ("exact_minor", Amount),
        ("booked", Amount),
        ("cash", Amount),
        ("adjustment", Amount),
        ("multiplier", ct.c_int64),
        ("denominator", ct.c_int64),
        ("residue", ct.c_int64),
        ("source_scale", ct.c_int32),
        ("target_scale", ct.c_int32),
    ]


class _FeeSchedule(Record):
    _fields_ = [
        ("conversion", _Line),
        ("fee_bp", ct.c_int32),
        ("recovery_bp", ct.c_int32),
        ("minimum", Amount),
        ("maximum", Amount),
        ("fixed", Amount),
        ("inclusive", ct.c_int32),
        ("refund", ct.c_int32),
    ]


class _Net(Record):
    _fields_ = [
        ("tender", _Converted),
        ("service", Amount),
        ("retained", Amount),
        ("charged", Amount),
        ("credited", Amount),
    ]


class _Quote(Record):
    _fields_ = [
        ("mid", ct.c_int64),
        ("buy", ct.c_int64),
        ("sell", ct.c_int64),
        ("effective", ct.c_int64),
        ("revoked", ct.c_int64),
        ("currency", ct.c_int32),
        ("region", ct.c_int32),
        ("revision", ct.c_int32),
        ("enabled", ct.c_int32),
    ]


class _Request(Record):
    _fields_ = [
        ("currency", ct.c_int32),
        ("region", ct.c_int32),
        ("side", ct.c_int32),
        ("at", ct.c_int64),
        ("max_age", ct.c_int64),
    ]


class _Selection(Record):
    _fields_ = [
        ("row", ct.c_int32),
        ("revision", ct.c_int32),
        ("price", ct.c_int64),
        ("age", ct.c_int64),
        ("generic", ct.c_int32),
    ]


def currency(name: str) -> Currency:
    try:
        return Currency[name.upper()]
    except KeyError:
        raise RegisterError(3, f"价目表未登记币种 {name}") from None


def factor(code: str) -> int:
    scale = entry("cy_currency_scale", ct.c_int32, ct.c_int32)
    return scale(currency(code))


def money(amount: int, code: str, include_code: bool = True):
    precision = len(str(factor(code))) - 1
    visible = decimal(amount, precision)
    return f"{code} {visible}" if include_code else visible


def rate(text: str) -> int:
    value = ct.c_int64()
    parse = entry("cy_quote_read", Status, ct.c_char_p, ct.POINTER(ct.c_int64))
    check(parse(str(text).encode("ascii"), ct.byref(value)))
    return value.value


def _display(number: int, precision: int = 9, trim: bool = True):
    raw = decimal(number, 9)
    if precision < 9:
        point = raw.index(".")
        raw = raw[:point + 1 + precision]
    if trim:
        raw = raw.rstrip("0")
    return raw.rstrip(".")


def _seconds(timestamp: str):
    parsed = datetime.fromisoformat(timestamp)
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
    return parsed.toordinal() * 86400 + parsed.hour * 3600 + parsed.minute * 60 + parsed.second


@dataclass(frozen=True)
class Exchange:
    amount: int
    source: str
    target: str
    source_rate: str
    target_rate: str
    rounding: str = "retail"
    cash_step: int = 1

    def native(self):
        return _Line(
            self.amount,
            currency(self.source),
            currency(self.target),
            rate(self.source_rate),
            rate(self.target_rate),
            Round[self.rounding.upper()],
            self.cash_step,
        )

    def result(self, converted: _Converted):
        return {
            **vars(self),
            **converted.as_dict(),
            "given": money(self.amount, self.source),
            "settled": money(converted.booked, self.target),
            "payable": money(converted.cash, self.target),
        }

    def quote(self):
        line = self.native()
        calculated = _Converted()
        compute = entry("cy_fx_line", Status, ct.POINTER(_Line), ct.POINTER(_Converted))
        check(compute(ct.byref(line), ct.byref(calculated)))
        return calculated


def convert(amount: int, source: str, target: str, source_rate: str, target_rate: str) -> int:
    """报价均为一单位该币折合的人民币元，结果按目标币精度四舍五入。"""
    return Exchange(amount, source, target, source_rate, target_rate).quote().booked


def quote_amount(
    amount: int, source: str, target: str, source_rate: str, target_rate: str,
    rounding: str = "retail", cash_step: int = 1,
) -> dict:
    request = Exchange(amount, source, target, source_rate, target_rate, rounding, cash_step)
    return request.result(request.quote())


def convert_lines(lines: list[dict]) -> list[dict]:
    requests = [Exchange(**row) for row in lines]
    source = (_Line * len(requests))(*(request.native() for request in requests))
    output = (_Converted * len(requests))()
    batch = entry(
        "cy_fx_lines", Status, ct.POINTER(_Line), ct.c_size_t, ct.POINTER(_Converted)
    )
    check(batch(source, len(source), output))
    return [request.result(row) for request, row in zip(requests, output)]


def fee_quote(
    amount: int, source: str, target: str, source_rate: str, target_rate: str,
    rounding: str = "retail", cash_step: int = 1, fee_bp: int = 0,
    minimum: int = 0, maximum: int = 0, fixed: int = 0,
    inclusive: bool = True, refund: bool = False, recovery_bp: int = 10000,
):
    request = Exchange(amount, source, target, source_rate, target_rate, rounding, cash_step)
    schedule = _FeeSchedule(
        request.native(), fee_bp, recovery_bp, minimum, maximum, fixed, inclusive, refund,
    )
    paid = _Net()
    charge = entry("cy_fx_fee", Status, ct.POINTER(_FeeSchedule), ct.POINTER(_Net))
    check(charge(ct.byref(schedule), ct.byref(paid)))
    return {
        **request.result(paid.tender),
        "fee": paid.service,
        "retained": paid.retained,
        "charged": paid.charged,
        "credited": paid.credited,
    }


def spread(mid: str, buy_bp: int, sell_bp: int, places: int = 6):
    buy = ct.c_int64()
    sell = ct.c_int64()
    quote = entry(
        "cy_make_spread", Status, ct.c_int64, ct.c_int32, ct.c_int32, ct.c_int32,
        ct.POINTER(ct.c_int64), ct.POINTER(ct.c_int64),
    )
    check(quote(rate(mid), buy_bp, sell_bp, places, ct.byref(buy), ct.byref(sell)))
    return {
        "mid": mid,
        "buy": _display(buy.value, places, False),
        "sell": _display(sell.value, places, False),
    }


@dataclass(frozen=True)
class Quotation:
    currency: str
    effective: str
    mid: str
    source: str = ""
    buy: str = ""
    sell: str = ""
    revision: int = 1
    enabled: bool = True
    revoked: str = ""
    region: str = ""
    ref: str = ""

    def native(self, area: int):
        return _Quote(
            rate(self.mid), rate(self.buy or self.mid), rate(self.sell or self.mid),
            _seconds(self.effective), _seconds(self.revoked) if self.revoked else 0,
            currency(self.currency), area, self.revision, self.enabled,
        )


class Market:
    def __init__(self, rows: Iterable[Quotation]):
        self.items = list(rows)
        self.regions = {"": 0}
        self.table = (_Quote * len(self.items))(*(
            quote.native(self.regions.setdefault(quote.region, len(self.regions)))
            for quote in self.items
        ))

    @classmethod
    def from_rows(cls, entries: Iterable[dict]) -> "Market":
        return cls(Quotation(**source) for source in entries)

    def lookup(self, code: str, at: str, region: str = "", side: str = "mid", max_age: int = 0):
        if currency(code) == Currency.CNY:
            return {
                "currency": "CNY", "price": "1", "effective": at, "source": "base",
                "revision": 0, "age": 0, "side": side, "region": region, "generic": True,
                "ref": "base",
            }
        query = _Request(
            currency(code), self.regions.get(region, -1),
            Side[side.upper()], _seconds(at), max_age,
        )
        hit = _Selection()
        find = entry(
            "cy_find_rate", Status, ct.POINTER(_Quote), ct.c_size_t,
            ct.POINTER(_Request), ct.POINTER(_Selection),
        )
        status = find(self.table, len(self.table), ct.byref(query), ct.byref(hit))
        if status == 2:
            raise RegisterError(2, f"{at} 没有可用的 {code} 报价")
        check(status)
        item = self.items[hit.row - 1]
        return {
            "currency": item.currency, "price": _display(hit.price), "source": item.source,
            "effective": item.effective, "region": item.region, "revision": item.revision,
            "age": hit.age, "generic": bool(hit.generic), "side": side,
            "ref": item.ref or str(hit.row),
        }

    def pair(
        self, source: str, target: str, at: str, region: str = "",
        customer: bool = False, max_age: int = 0,
    ):
        sell = "sell" if customer and source != target else "mid"
        buy = "buy" if customer and source != target else "mid"
        provided = self.lookup(source, at, region, buy, max_age)
        required = self.lookup(target, at, region, sell, max_age)
        return {
            "source": source, "target": target, "at": at,
            "source_rate": provided["price"], "target_rate": required["price"],
            "given": provided, "taken": required,
        }

    def exchange(
        self, amount: int, source: str, target: str, at: str,
        region: str = "", customer: bool = False, max_age: int = 0, **terms,
    ) -> dict:
        pair = self.pair(source, target, at, region, customer, max_age)
        result = fee_quote(
            amount, source, target, pair["source_rate"], pair["target_rate"], **terms,
        )
        return {
            **result, "at": at, "region": region, "customer": customer,
            "source_quote": pair["given"], "target_quote": pair["taken"],
        }


def market_board(
    quotes: list[dict], at: str, region: str = "",
    currencies: list[str] | None = None, max_age: int = 0,
):
    source = Market.from_rows(quotes)
    items = []
    missing = []
    for code in currencies or ("CNY", "USD", "JPY"):
        try:
            row = source.lookup(code, at, region, "mid", max_age)
            buy = source.lookup(code, at, region, "buy", max_age)
            sell = source.lookup(code, at, region, "sell", max_age)
        except RegisterError as exc:
            missing.append({"currency": code, "reason": str(exc)})
            continue
        items.append({
            **row, "buy": buy["price"], "sell": sell["price"],
            "factor": factor(code),
        })
    return {"at": at, "region": region, "rates": items, "missing": missing}


def market_batch(quotes: list[dict], lines: list[dict], **defaults):
    book = Market.from_rows(quotes)
    result = []
    totals = {}
    for record in lines:
        source = {**defaults, **record}
        ref = source.pop("ref", "")
        answer = book.exchange(**source)
        target = source["target"]
        ledger = totals.setdefault(target, {"booked": 0, "fee": 0, "charged": 0, "credited": 0})
        for name in ledger:
            ledger[name] += answer[name]
        result.append({"ref": ref, **answer})
    return {"lines": result, "totals": totals}
