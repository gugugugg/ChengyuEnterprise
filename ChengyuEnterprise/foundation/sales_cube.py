"""销售明细账。

收款、退货记录均从当日流水读取，保留小票上的原币金额和商品信息。
营业日归属在入账时决定。同一批明细可用于多种截面的门店报表。
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, time, timedelta
from typing import Iterable, Iterator

from .cash_fx import distribute
from .forex import Market
from .summary import TOTALS, rollup


def nearest(numerator: int, denominator: int) -> int:
    sign = -1 if (numerator < 0) != (denominator < 0) else 1
    return sign * ((abs(numerator) + abs(denominator) // 2) // abs(denominator))


def ratio(value: int, base: int, scale: int = 10000):
    if not base:
        return None
    return nearest(value * scale, base)


@dataclass(frozen=True)
class Outlet:
    store: str
    name: str = ""
    region: str = ""
    district: str = ""
    format: str = ""
    currency: str = "CNY"
    cutover: str = "00:00"
    first_day: str = ""
    last_day: str = ""
    area: int = 0
    earnings_center: str = ""

    def assign(self, stamp: str):
        parsed = datetime.fromisoformat(stamp)
        day = parsed.date()
        if len(stamp) > 10 and parsed.time() < time.fromisoformat(self.cutover):
            day -= timedelta(days=1)
        return day.isoformat()

    def included(self, day: str):
        if self.first_day and self.first_day > day:
            return False
        if self.last_day and self.last_day < day:
            return False
        return True


@dataclass(frozen=True)
class Article:
    sku: str
    name: str = ""
    department: str = ""
    category: str = ""
    brand: str = ""
    supplier: str = ""
    counter: str = ""
    unit: str = "件"
    unit_cost: int | None = None
    costs: dict[str, int] = field(default_factory=dict)
    group: str = ""


@dataclass(frozen=True)
class Value:
    currency: str
    gross: int
    discount: int
    net: int
    tax: int
    cost: int
    has_cost: bool


@dataclass(frozen=True)
class Goods:
    sku: str
    line: int
    qty_milli: int
    amount: int
    gross: int
    tax: int
    campaign: str
    source: str
    item: Article
    unit_cost: int | None
    cost_total: int | None
    gift: bool

    @classmethod
    def read(cls, raw: dict, position: int, catalog: dict[str, Article], store: str):
        sku = raw["sku"]
        item = catalog.get(sku, Article(sku))
        amount = raw.get("net", raw.get("amount"))
        if amount is None:
            amount = raw["gross"] - raw.get("discount", 0)
        unit_cost = raw.get("unit_cost", item.costs.get(store, item.unit_cost))
        return cls(
            sku=sku,
            line=raw.get("line", position),
            qty_milli=raw.get("qty_milli", 1000),
            amount=amount,
            gross=raw.get("gross", amount + raw.get("discount", 0)),
            tax=raw.get("tax", 0),
            campaign=str(raw.get("campaign") or raw.get("offer") or ""),
            source=raw.get("source", ""),
            item=item,
            unit_cost=unit_cost,
            cost_total=raw.get("cost_total"),
            gift=raw.get("gift", False),
        )

    def terms(self, currency: str):
        cost = self.cost_total
        if cost is None and self.unit_cost is not None:
            cost = nearest(self.unit_cost * self.qty_milli, 1000)
        return Value(
            currency, self.gross, self.gross - self.amount, self.amount,
            self.tax, cost or 0, cost is not None,
        )


@dataclass(frozen=True)
class Receipt:
    ticket: str
    store: str
    at: str
    lines: list[dict]
    register: str = ""
    channel: str = "store"
    action: str = "sale"
    original: str = ""
    operator: str = ""
    member: str = ""
    day: str = ""
    currency: str = ""
    shift: str = ""
    status: str = "posted"
    delivery: str = ""
    promotion: str = ""
    tier: str = ""
    source: str = ""

    @property
    def credit(self):
        return self.action in {"return", "refund", "credit"}

    @property
    def sign(self):
        return -1 if self.credit else 1

    def key(self, day: str):
        return self.store, self.register, day, self.ticket, self.action

    def label(self):
        return {"store": self.store, "register": self.register, "ticket": self.ticket, "at": self.at}


@dataclass(frozen=True)
class Conversion:
    source: str
    target: str
    effective: str
    source_rate: str
    target_rate: str
    source_ref: str
    target_ref: str

    def field(self, amounts: list[Value], attr: str):
        if self.source == self.target:
            return [getattr(item, attr) for item in amounts]
        distribution = distribute(
            [{"amount": getattr(item, attr)} for item in amounts],
            self.source, self.target, self.source_rate, self.target_rate,
        )
        return [row["allocated"] for row in distribution["lines"]]

    def apply(self, amounts: list[Value]):
        sale_values = self.field(amounts, "net")
        gross = self.field(amounts, "gross")
        tax = self.field(amounts, "tax")
        costs = self.field(amounts, "cost")
        return [
            Value(
                currency=self.target, gross=gross[i], discount=gross[i] - sale_values[i],
                net=sale_values[i], tax=tax[i], cost=costs[i], has_cost=amount.has_cost,
            )
            for i, amount in enumerate(amounts)
        ]


class Translator:
    def __init__(self, target: str, quotes: list[dict], rate_at: str):
        self.target = target
        self.exchange = Market.from_rows(quotes)
        self.fixed = rate_at
        self.book = {}

    def lookup(self, code: str, at: str, region: str):
        stamp = self.fixed or at
        key = code, stamp, region
        if key not in self.book:
            if code == self.target:
                quote = Conversion(code, code, stamp, "1", "1", "", "")
            else:
                pair = self.exchange.pair(code, self.target, stamp, region)
                quote = Conversion(
                    code, self.target, stamp, pair["source_rate"], pair["target_rate"],
                    pair["given"]["ref"], pair["taken"]["ref"],
                )
            self.book[key] = quote
        return self.book[key]


class TradingJournal:
    def __init__(self, outlets: Iterable[Outlet], catalog: Iterable[Article], translator: Translator):
        self.outlets = {store.store: store for store in outlets}
        self.catalog = {item.sku: item for item in catalog}
        self.translator = translator
        self.ledger = []
        self.discrepancies = []
        self.ignored = []
        self.accepted = set()
        self.totals = defaultdict(Counter)
        self.categories = Counter()

    def dimensions(self, store: Outlet, slip: Receipt, business_day: str):
        day = date.fromisoformat(business_day)
        iso = day.isocalendar()
        moment = datetime.fromisoformat(slip.at)
        return {
            "region": store.region, "district": store.district, "store": store.store,
            "branch": store.name or store.store, "format": store.format,
            "center": store.earnings_center or store.store,
            "register": slip.register, "operator": slip.operator,
            "ticket": slip.ticket, "action": slip.action, "original": slip.original,
            "shift": slip.shift, "day": business_day, "at": slip.at,
            "year": day.year, "month": business_day[:7], "weekday": day.isoweekday(),
            "hour": moment.hour, "week": f"{iso.year}-W{iso.week:02d}",
            "quarter": f"{day.year}-Q{(day.month - 1) // 3 + 1}",
            "channel": slip.channel, "delivery": slip.delivery,
            "member": slip.member, "tier": slip.tier, "source": slip.source,
            "customer": "member" if slip.member else "guest",
        }

    def detail(
        self, head: dict, store: Outlet, slip: Receipt, line: Goods,
        source: Value, local: Value, rate: Conversion, serial: int,
    ):
        item = line.item
        original = asdict(source)
        original.pop("has_cost")
        output = {
            **head, "line": line.line, "sequence": serial,
            "sku": line.sku, "name": item.name or line.sku, "category": item.category,
            "department": item.department, "group": item.group, "brand": item.brand,
            "supplier": item.supplier, "counter": item.counter or item.department,
            "unit": item.unit, "promotion": line.campaign or slip.promotion,
            "gift": line.gift, "native": original, "currency": local.currency,
            "quantity": line.qty_milli * slip.sign,
            "returned_units": line.qty_milli if slip.credit else 0,
            "sold_units": line.qty_milli if not slip.credit else 0,
            "list_price": slip.sign * local.gross,
            "discount": slip.sign * local.discount, "tax": slip.sign * local.tax,
            "sales": local.net if not slip.credit else 0, "refunds": local.net if slip.credit else 0,
            "cost": slip.sign * local.cost, "has_cost": local.has_cost,
            "net": slip.sign * local.net, "margin": slip.sign * (local.net - local.cost),
            "rate_at": rate.effective, "origin_quote": rate.source_ref, "local_quote": rate.target_ref,
        }
        if not local.has_cost:
            self.discrepancies.append({
                **slip.label(), "line": line.line, "sku": line.sku, "reason": "cost",
            })
        if line.sku not in self.catalog:
            self.discrepancies.append({
                **slip.label(), "line": line.line, "sku": line.sku, "reason": "catalogue",
            })
        self.ledger.append(output)
        balances = self.totals[store.store, source.currency]
        balances["original"] += slip.sign * source.net
        balances["converted"] += output["net"]
        balances["cost"] += output["cost"]
        balances["margin"] += output["margin"]
        balances["lines"] += 1

    def append(self, slip: Receipt):
        if slip.status not in {"posted", "settled", "closed"}:
            self.ignored.append({**slip.label(), "reason": slip.status})
            return
        store = self.outlets[slip.store]
        day = slip.day or store.assign(slip.at)
        key = slip.key(day)
        if key in self.accepted:
            self.ignored.append({**slip.label(), "reason": "duplicate"})
            return
        if not store.included(day):
            self.discrepancies.append({**slip.label(), "reason": "outside_trading_days"})
        if not slip.lines:
            self.ignored.append({**slip.label(), "reason": "empty"})
            return
        currency = slip.currency or store.currency
        quote = self.translator.lookup(currency, slip.at, store.region)
        lines = [
            Goods.read(row, pos, self.catalog, store.store)
            for pos, row in enumerate(slip.lines, 1)
        ]
        original = [line.terms(currency) for line in lines]
        translated = quote.apply(original)
        headings = self.dimensions(store, slip, day)
        self.accepted.add(key)
        index = len(self.accepted)
        for item, source, local in zip(lines, original, translated):
            self.detail(headings, store, slip, item, source, local, quote, index)
        self.categories[slip.action] += 1

    def emit(self):
        return {
            "currency": self.translator.target, "receipts": len(self.accepted),
            "lines": len(self.ledger), "actions": dict(self.categories),
            "rows": self.ledger, "ignored": self.ignored, "review": self.discrepancies,
            "rates": [asdict(rate) for rate in self.translator.book.values()],
            "balances": [
                {"store": store, "currency": currency, **values}
                for (store, currency), values in sorted(self.totals.items())
            ],
        }


def sales_journal(
    outlets: list[dict], articles: list[dict], documents: list[dict],
    quotes: list[dict] | None = None, currency: str = "CNY", rate_at: str = "",
):
    """价税、销售和退货均为正数输入。action=refund 时调减数量、销售和成本。"""
    rules = Translator(currency, quotes or [], rate_at)
    journal = TradingJournal(
        (Outlet(**source) for source in outlets),
        (Article(**source) for source in articles),
        rules,
    )
    for source in documents:
        journal.append(Receipt(**source))
    return journal.emit()


@dataclass
class Selection:
    values: dict[str, list] = field(default_factory=dict)
    except_values: dict[str, list] = field(default_factory=dict)
    since: str = ""
    through: str = ""
    from_hour: int | None = None
    to_hour: int | None = None
    with_cost: bool = False

    def selected(self, row: dict):
        if self.since and row["day"] < self.since:
            return False
        if self.through and row["day"] > self.through:
            return False
        if self.with_cost and not row["has_cost"]:
            return False
        if self.from_hour is not None and self.to_hour is not None:
            hour = row["hour"]
            if self.from_hour < self.to_hour:
                if not self.from_hour <= hour < self.to_hour:
                    return False
            elif self.from_hour > self.to_hour:
                if self.to_hour <= hour < self.from_hour:
                    return False
        for key, values in self.values.items():
            if row.get(key) not in values:
                return False
        for key, values in self.except_values.items():
            if row.get(key) in values:
                return False
        return True

    def read(self, entries: Iterable[dict]) -> Iterator[dict]:
        return (row for row in entries if self.selected(row))


@dataclass
class Customers:
    bought: set = field(default_factory=set)
    returned: set = field(default_factory=set)
    known: set = field(default_factory=set)
    paid_by_member: int = 0
    turnover_lines: int = 0
    no_cost: int = 0
    overall: Counter = field(default_factory=Counter)

    def record(self, row: dict):
        ticket = row["ticket"]
        if row["action"] == "sale":
            self.bought.add(ticket)
            self.turnover_lines += 1
        else:
            self.returned.add(ticket)
        if row["member"]:
            self.known.add(row["member"])
            self.paid_by_member += row["net"]
        if not row["has_cost"]:
            self.no_cost += 1
        for key in ("discount", "list_price", "tax", "sold_units", "returned_units"):
            self.overall[key] += row[key]

    def indicators(self, total: dict) -> dict:
        tickets = len(self.bought)
        return {
            **self.overall, "tickets": tickets, "return_tickets": len(self.returned),
            "line_count": self.turnover_lines, "unpriced_costs": self.no_cost,
            "members": len(self.known), "member_sales": self.paid_by_member,
            "member_bp": ratio(self.paid_by_member, total["net"]),
            "average": ratio(total["net"], tickets, 1),
            "basket_milli": ratio(self.overall["sold_units"], tickets, 1),
            "unit_price": ratio(total["net"], total["quantity"], 1000),
            "ex_tax": total["net"] - self.overall["tax"],
            "margin_bp": ratio(total["margin"], total["net"]),
            "discount_bp": ratio(self.overall["discount"], self.overall["list_price"]),
            "return_bp": ratio(total["refunds"], total["sales"]),
        }


class Axis:
    def __init__(self, dimensions: list[str]):
        self.fields = dimensions
        self.keys = {}
        self.labels = []
        self.customers = defaultdict(Customers)
        self.values = []

    def identify(self, row: dict):
        key = tuple(row.get(name, "") for name in self.fields)
        if key not in self.keys:
            self.keys[key] = len(self.labels)
            self.labels.append(dict(zip(self.fields, key)))
        return self.keys[key]

    def push(self, row: dict):
        index = self.identify(row)
        self.customers[index].record(row)
        self.values.append({"code": index, **{key: row[key] for key in ("sales", "refunds", "quantity", "cost")}})

    def summarize(self):
        records = []
        for total in rollup(self.values):
            index = total["code"]
            fields = self.labels[index]
            display = " / ".join(str(v) for v in fields.values()) or "合计"
            indicators = self.customers[index].indicators(total)
            records.append({**fields, **total, **indicators, "code": display})
        return records


def sales_table(
    rows: list[dict], dimensions: list[str], selection: dict | None = None,
    sort: str = "", ascending: bool = False, limit: int = 0, detail: bool = False,
    levels: bool = False,
):
    """维度按所列次序嵌套，每个小计和总计在本层按小票统计客流。"""
    condition = Selection(**selection or {})
    table = Axis(dimensions)
    all_items = Axis([])
    drill = []
    groups = [Axis(dimensions[:end]) for end in range(1, len(dimensions))] if levels else []
    for row in condition.read(rows):
        all_items.push(row)
        table.push(row)
        for group in groups:
            group.push(row)
        if detail:
            drill.append(row)
    entries = table.summarize()
    totals = all_items.summarize()
    summary = totals[0] if totals else {"code": "合计", **dict.fromkeys(TOTALS, 0)}
    if sort:
        stamped = [item for item in entries if item.get(sort) is not None]
        unknown = [item for item in entries if item.get(sort) is None]
        stamped.sort(key=lambda item: item[sort], reverse=not ascending)
        entries = stamped + unknown
    for record in entries:
        record["share_bp"] = ratio(record["net"], summary["net"])
    return {
        "columns": dimensions, "groups": len(entries), "total": summary,
        "items": entries[:limit] if limit else entries,
        "subtotals": [{"columns": axis.fields, "items": axis.summarize()} for axis in groups],
        "detail": drill,
    }


def pivot_sales(
    rows: list[dict], side: list[str], heading: list[str], indicators: list[str],
    selection: dict | None = None, blank=None, include_totals: bool = True,
):
    """先逐票分组，再形成二维报表。门店合计和商品合计各自统计客流。"""
    source = list(Selection(**selection or {}).read(rows))
    side_lines = sales_table(source, side)
    head_lines = sales_table(source, heading)
    coordinates = sales_table(source, [*side, *heading])
    matrix = {}

    def take(item):
        return {name: item.get(name, blank) for name in indicators}

    def identify(item, labels):
        return tuple(item.get(name) for name in labels)

    for item in coordinates["items"]:
        matrix[identify(item, side), identify(item, heading)] = take(item)
    headers = [
        {
            "label": row["code"], "key": dict(zip(heading, identify(row, heading))),
            "total": take(row) if include_totals else None,
        }
        for row in head_lines["items"]
    ]
    records = []
    for line in side_lines["items"]:
        key = identify(line, side)
        cells = []
        for other in head_lines["items"]:
            key2 = identify(other, heading)
            cells.append(matrix.get((key, key2), dict.fromkeys(indicators, blank)))
        records.append({
            "label": line["code"], "key": dict(zip(side, key)), "values": cells,
            "total": take(line) if include_totals else None,
        })
    return {
        "headings": headers, "measures": indicators, "side": side, "heading": heading,
        "rows": records, "total": take(side_lines["total"]) if include_totals else None,
    }
