"""柜台汇价表、现钞牌价和地区下发记录。"""

from __future__ import annotations

import csv
import io
import re
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from foundation.abi import RegisterError
from foundation.forex import Quotation, market_board, rate
from foundation.printshop import Printer


_COLUMNS = {
    "ref": ("牌价号", "流水", "ref"),
    "code": ("币种", "货币代码", "Currency", "CCY"),
    "unit": ("报价单位", "外币单位", "Unit", "LOT"),
    "date": ("日期", "生效日", "RateDate"),
    "time": ("时段", "生效时间", "RateTime"),
    "source": ("牌价机构", "来源", "Source"),
    "region": ("地区", "分区", "Region"),
    "revision": ("修订", "版本", "Rev"),
    "buy": ("现汇买入", "买入价", "Buy"),
    "cash_buy": ("现钞买入", "钞买", "Banknote"),
    "sell": ("卖出价", "现汇卖出", "Sell"),
    "mid": ("中间价", "核算价", "Mid"),
    "active": ("有效", "启用", "Enabled"),
    "end": ("截止时刻", "撤牌时刻", "Withdraw"),
}
_NAMES = {"人民币": "CNY", "美元": "USD", "美金": "USD", "日元": "JPY", "日圆": "JPY"}
_DATES = ("%Y-%m-%d", "%Y/%m/%d", "%Y%m%d", "%Y.%m.%d")
_TIMES = ("%H:%M", "%H:%M:%S", "%H%M%S", "%H%M")


def _field_map(names: list[str]):
    reverse = {name.casefold(): key for key, choices in _COLUMNS.items() for name in choices}
    return {index: reverse[raw.strip().casefold()] for index, raw in enumerate(names)
            if raw.strip().casefold() in reverse}


def _parse(value: str, patterns: tuple[str, ...]):
    for pattern in patterns:
        try:
            return datetime.strptime(value, pattern)
        except ValueError:
            pass
    raise RegisterError(1, f"未识别的牌价时刻 {value}")


def _instant(day: str, clock: str):
    if "T" in day or " " in day:
        return datetime.fromisoformat(day).isoformat(timespec="seconds")
    listed = _parse(day, _DATES)
    issued = _parse(clock or "00:00", _TIMES)
    return datetime.combine(listed.date(), issued.time()).isoformat(timespec="seconds")


def _unit(value: str, default: int = 1):
    if not value:
        return default
    digits = re.match(r"([0-9]+)", value)
    if not digits:
        raise RegisterError(1, f"无法识别外币单位 {value}")
    lot = int(digits[1])
    if not lot:
        raise RegisterError(1, "牌价单位不能为空")
    return lot


def _price(value: str):
    if not value or value in ("—", "-", "停"):
        return None
    return Decimal(value.replace(",", "").replace("，", ""))


def _per_unit(value: Decimal | None, multiplier: int):
    if value is None:
        return ""
    fixed = (value / multiplier).quantize(Decimal("0.000000001"), rounding=ROUND_HALF_UP)
    text = format(fixed, "f").rstrip("0").rstrip(".")
    rate(text)
    return text


def _print_rate(value: str, unit: int, places: int):
    if not value:
        return ""
    amount = Decimal(value) * unit
    rounded = amount.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
    return format(rounded, f".{places}f")


@dataclass(frozen=True)
class Feed:
    source: str
    unit: int = 1
    region: str = ""
    side: str = "remit"
    start: str = ""
    date: str = ""
    encoding: str = "gb18030"

    def convert(self, fields: dict) -> Quotation:
        code = fields.get("code", "").upper()
        currency = _NAMES.get(code, code)
        lot = _unit(fields.get("unit", ""), self.unit)
        at = _instant(fields.get("date") or self.date, fields.get("time") or self.start)
        purchase = _price(fields.get("buy", ""))
        disposal = _price(fields.get("sell", ""))
        middle = _price(fields.get("mid", ""))
        if middle is None and purchase and disposal:
            middle = (purchase + disposal) / 2
        if middle is None:
            raise RegisterError(4, "牌价行欠缺中间价或双向报价")
        buy = _per_unit(purchase, lot)
        if self.side == "cash" and fields.get("cash_buy"):
            buy = _per_unit(_price(fields["cash_buy"]), self.unit)
        sell = _per_unit(disposal, lot)
        indicator = fields.get("active", "Y")
        if indicator in ("是", "否", "停用", "N", "Y"):
            enabled = indicator in ("是", "Y")
        else:
            enabled = bool(indicator)
        revoke = fields.get("end", "")
        if revoke and len(revoke) <= 10:
            revoke = _instant(revoke, "00:00")
        return Quotation(
            currency=currency, effective=at, mid=_per_unit(middle, lot),
            buy=buy, sell=sell, enabled=enabled, revoked=revoke,
            region=fields.get("region") or self.region,
            revision=int(fields.get("revision") or 1),
            source=fields.get("source") or self.source, ref=fields.get("ref", ""),
        )


def read_rates(
    text: str, source: str, delimiter: str = "", mode: str = "collect", **settings,
):
    feed = Feed(source, **settings)
    buffer = io.StringIO(text.lstrip("\ufeff"), newline="")
    first = next((row for row in text.splitlines() if row.strip()), "")
    separator = delimiter or ("\t" if "\t" in first else ",")
    records = csv.reader(buffer, delimiter=separator)
    accepted = []
    refused = []
    counts = Counter()
    names = {}
    for record in records:
        if not record or not any(raw.strip() for raw in record):
            continue
        if not names:
            names = _field_map(record)
            if "code" not in names.values():
                raise RegisterError(4, "牌价表第一行应包含币种")
            continue
        fields = {
            names[index]: raw.strip() for index, raw in enumerate(record) if index in names
        }
        try:
            row = feed.convert(fields)
            accepted.append(vars(row))
            counts[row.currency] += 1
        except (RegisterError, ValueError, InvalidOperation) as exc:
            if mode == "strict":
                raise RegisterError(1, f"第 {records.line_num} 行，{exc}") from exc
            refused.append({"line": records.line_num, "fields": fields, "reason": str(exc)})
    return {"quotes": accepted, "rejected": refused, "currencies": dict(counts)}


def write_rates(
    quotes: list[dict], units: dict[str, int] | None = None, places: int = 6,
    delimiter: str = "\t", encoding: str = "gb18030", language: str = "CN",
):
    scale = units or {}
    columns = [
        "ref", "code", "unit", "date", "time", "source", "region",
        "mid", "buy", "sell", "revision", "active", "end",
    ]
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, delimiter=delimiter, lineterminator="\r\n")
    dialect = -1 if language == "EN" else 0
    writer.writerow([_COLUMNS[name][dialect] for name in columns])
    for row in quotes:
        quote = Quotation(**row)
        timestamp = datetime.fromisoformat(quote.effective)
        lot = scale.get(quote.currency, 1)
        record = {
            "ref": quote.ref,
            "code": quote.currency, "unit": lot,
            "date": timestamp.strftime("%Y%m%d"),
            "time": timestamp.strftime("%H:%M:%S"),
            "source": quote.source, "region": quote.region,
            "buy": _print_rate(quote.buy, lot, places),
            "sell": _print_rate(quote.sell, lot, places),
            "mid": _print_rate(quote.mid, lot, places),
            "active": "Y" if quote.enabled else "N",
            "revision": quote.revision, "end": quote.revoked,
        }
        writer.writerow([record[key] for key in columns])
    payload = buffer.getvalue().encode(encoding)
    return {
        "bytes": len(payload), "rows": len(quotes), "encoding": encoding,
        "text": payload.decode(encoding),
    }


def edit_rates(
    quotes: list[dict], at: str, region: str = "", title: str = "外币收付参考价",
    printer: dict | None = None, units: dict[str, int] | None = None, places: int = 4,
):
    layout = Printer(**(printer or {"columns": 48}))
    table = market_board(quotes, at, region)
    scale = units or {"JPY": 100}
    body = layout.fit(title, "center")
    body.extend(layout.fit(at, "center"))
    body.append(layout.rule())
    for row in table["rates"]:
        if row["currency"] == "CNY":
            continue
        lot = scale.get(row["currency"], 1)
        body.extend(layout.pair(f"{lot} {row['currency']}", row["source"]))
        body.extend(layout.pair("  买入", _print_rate(row["buy"], lot, places)))
        body.extend(layout.pair("  卖出", _print_rate(row["sell"], lot, places)))
        body.extend(layout.pair("  中间价", _print_rate(row["price"], lot, places)))
        body.append(layout.rule())
    for row in table["missing"]:
        body.extend(layout.pair(row["currency"], "暂未挂牌"))
    return {"currency": "CNY", "lines": layout.emit(body), "region": region, "at": at}


@dataclass
class Dispatch:
    quote: Quotation
    posted: str
    status: str
    batch: str

    def key(self):
        return self.quote.currency, self.quote.effective, self.quote.revision

    def summary(self):
        return {
            "batch": self.batch, "posted": self.posted, "status": self.status,
            **vars(self.quote),
        }


class Rack:
    def __init__(self, store: str, region: str, enabled: bool = True):
        self.store = store
        self.region = region
        self.enabled = enabled
        self.items = {}
        self.archive = []
        self.pending = []

    def accept(self, quote: Quotation, at: str, batch: str):
        if quote.region and quote.region != self.region:
            return
        notice = Dispatch(quote, at, "new", batch)
        if not self.enabled:
            notice.status = "queued"
            self.pending.append(notice)
        else:
            self.place(notice)

    def place(self, notice: Dispatch):
        key = notice.key()
        current = self.items.get(key)
        if current is not None:
            if current.quote == notice.quote:
                notice.status = "repeat"
                self.archive.append(notice)
                return
            current.status = "superseded"
        notice.status = "published"
        self.items[key] = notice
        self.archive.append(notice)

    def resume(self):
        self.enabled = True
        for entry in self.pending:
            self.place(entry)
        self.pending.clear()

    def current(self, at: str):
        prices = [vars(item.quote) for item in self.items.values()]
        return market_board(prices, at, self.region)

    def summary(self, at: str):
        return {
            "store": self.store,
            "online": self.enabled,
            "region": self.region,
            "board": self.current(at),
            "history": [item.summary() for item in self.archive],
            "pending": [item.summary() for item in self.pending],
        }


def post_rates(
    stores: list[dict], activity: list[dict], as_of: str,
):
    racks = {item["store"]: Rack(**item) for item in stores}
    history = []
    for operation in activity:
        at = operation["at"]
        if at > as_of:
            continue
        action = operation["action"]
        destinations = operation.get("stores") or list(racks)
        if action == "publish":
            quotes = operation.get("quotes")
            if quotes is None:
                quotes = read_rates(mode="strict", **operation["feed"])["quotes"]
            for target in destinations:
                for row in quotes:
                    racks[target].accept(Quotation(**row), at, operation["batch"])
        elif action == "pause":
            for target in destinations:
                racks[target].enabled = False
        elif action == "resume":
            for target in destinations:
                racks[target].resume()
        elif action == "snapshot":
            history.append({
                "at": at,
                "stores": [racks[target].summary(at) for target in destinations],
            })
        else:
            raise RegisterError(3, f"未识别的牌价分发动作 {action}")
    return {"stores": [rack.summary(as_of) for rack in racks.values()], "snapshots": history}
