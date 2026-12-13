"""区域经理的营业周报。明细与成套报表共用柜台生成的营业账。"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import date, timedelta

from . import merchandising, printshop, sales_plan, sales_traffic, stock_yield
from .sales_cube import Selection, pivot_sales, ratio, sales_journal, sales_table
from .sales_import import documents as convert_windows
from .summary import compare, ranking, statement


@dataclass(frozen=True)
class Range:
    since: str
    through: str

    def select(self, ledger: list[dict]):
        return list(Selection(since=self.since, through=self.through).read(ledger))

    def previous(self):
        first = date.fromisoformat(self.since)
        last = date.fromisoformat(self.through)
        length = last - first + timedelta(days=1)
        return Range((first - length).isoformat(), (last - length).isoformat())

    def period(self):
        return {"since": self.since, "through": self.through}


@dataclass(frozen=True)
class Rule:
    metric: str
    title: str
    when: str
    value: int
    dimension: str = "store"
    priority: int = 1
    unit: str = ""
    minimum: int = 0

    def evaluate(self, current: dict, prior: dict | None):
        amount = current.get(self.metric)
        if amount is None or current.get("tickets", 0) < self.minimum:
            return None
        previous = prior.get(self.metric) if prior else None
        if self.when in {"growth", "drop"}:
            if not previous:
                return None
            rate = compare(amount, previous)["growth_bp"]
            observed = rate if self.when == "growth" else -rate
            matched = observed >= self.value
        else:
            observed = amount
            matched = observed < self.value if self.when == "below" else observed > self.value
        if matched:
            return {
                "dimension": self.dimension, "code": current["code"],
                "metric": self.metric, "title": self.title, "priority": self.priority,
                "unit": self.unit, "when": self.when, "threshold": self.value,
                "actual": observed, "amount": amount, "previous": previous,
            }
        return None


DEFAULT_RULES = [
    {"metric": "margin_bp", "when": "below", "value": 1000,
     "title": "部门毛利低于一成", "unit": "bp", "priority": 3, "dimension": "department"},
    {"metric": "return_bp", "when": "above", "value": 1500,
     "title": "退货比例较高", "unit": "bp", "priority": 2},
    {"metric": "net", "when": "drop", "value": 2500,
     "title": "净额较上期降逾四分之一", "unit": "bp", "priority": 2},
    {"metric": "unpriced_costs", "when": "above", "value": 0,
     "title": "入库成本待补", "unit": "行", "priority": 3, "dimension": "sku"},
]


def report_flags(
    current: list[dict], previous: list[dict] | None = None, rules: list[dict] | None = None,
):
    checks = [Rule(**row) for row in (DEFAULT_RULES if rules is None else rules)]
    groups = {}
    output = []
    categories = Counter()
    for rule in checks:
        axis = rule.dimension
        if axis not in groups:
            source = sales_table(current, [axis])
            past = sales_table(previous or [], [axis])
            groups[axis] = source["items"], {entry["code"]: entry for entry in past["items"]}
        actual, reference = groups[axis]
        for entry in actual:
            observation = rule.evaluate(entry, reference.get(entry["code"]))
            if observation:
                output.append(observation)
                categories[rule.title] += 1
    output.sort(key=lambda item: (-item["priority"], item["title"], item["code"]))
    return {"items": output, "counts": dict(categories), "tested": len(checks)}


def _valid(day: dict, store: str):
    return not day.get("store") or day["store"] == store


def rolling_sales(
    rows: list[dict], stores: list[str], since: str, through: str, window: int = 7,
    metric: str = "net", days_off: list[dict] | None = None, preceding: int = 1,
):
    """完整营业日序列。静止营业日计零，休息日不占移动窗口。"""
    table = sales_table(rows, ["store", "day"])
    data = {(item["store"], item["day"]): item for item in table["items"]}
    records = []
    summary = []
    for store in stores:
        closed = {entry["day"] for entry in days_off or [] if _valid(entry, store)}
        running = []
        high = low = None
        recent = []
        for day in sales_plan.dates(since, through):
            mark = day.isoformat()
            entry = data.get((store, mark))
            value = (entry.get(metric) or 0) if entry is not None else 0
            if mark in closed:
                records.append({
                    "store": store, "day": mark, "closed": True, "posted": value,
                    "review": value != 0,
                })
                continue
            running.append(value)
            recent = running[-window:]
            before = running[-preceding - 1] if len(running) > preceding else None
            difference = compare(value, before) if before is not None else None
            row = {
                "store": store, "day": mark, "closed": False, "posted": value,
                "period": len(recent), "sum": sum(recent),
                "mean": ratio(sum(recent), len(recent), 1),
                "day_no": len(running), "complete": len(recent) == window,
                "growth_bp": difference["growth_bp"] if difference else None,
                "difference": difference["variance"] if difference else None,
                "high": max(recent), "low": min(recent),
            }
            records.append(row)
            if not high or value > high["posted"]:
                high = row
            if not low or value < low["posted"]:
                low = row
        summary.append({
            "store": store, "open_days": len(running), "total": sum(running),
            "mean": ratio(sum(running), len(running), 1),
            "recent": ratio(sum(recent), len(recent), 1), "high_day": high, "low_day": low,
        })
    return {"metric": metric, "window": window, "days": records, "summary": summary}


def _money(name: str, label: str, width: int = 12):
    return {
        "name": name, "label": label, "width": width,
        "format": "money", "align": "right", "aggregate": "sum",
    }


def report_sheets(
    reference: str, report: dict, printer: dict | None = None, copies: list[str] | None = None,
):
    output = {}
    options = {"printer": printer or {"columns": 80, "rows": 48}, "copies": copies}

    def page(section, title, columns, data):
        output[section] = printshop.stationery(
            title, reference, columns, data, **options,
        )

    columns = [
        {"name": "code", "label": "柜组", "width": 14}, _money("sales", "销售"),
        _money("refunds", "退货"), _money("net", "净额"), _money("margin", "毛利"),
        {"name": "margin_bp", "label": "毛利率", "format": "percent", "width": 9, "align": "right"},
    ]
    page("branches", "分店经营汇总表", columns, report["branches"]["items"])
    page("departments", "部门经营汇总表", columns, report["departments"]["items"])
    page("walk", "商品毛利变动", [
        {"name": "code", "label": "货号", "width": 12},
        _money("opening", "上期", 11), _money("closing", "本期", 11), _money("movement", "变动", 11),
        _money("price", "售价", 11), _money("procurement", "进价", 11),
    ], report["walk"]["products"])
    if report.get("progress"):
        page("plans", "门店预算进度", [
            {"name": "store", "label": "门店", "width": 10},
            {"name": "ref", "label": "批次", "width": 10},
            _money("planned", "全期计划"), _money("applied", "当期应完"), _money("posted", "已完成"),
            {"name": "pace_bp", "label": "比进度", "format": "percent", "width": 10, "align": "right"},
        ], [item for item in report["progress"]["stores"] if item["metric"] in ("net", "margin", "sales")])
    if report.get("stock"):
        page("turnover", "库存余额和商品周转", [
            {"name": "store", "label": "门店", "width": 8},
            {"name": "sku", "label": "货号", "width": 11},
            {"name": "sold", "label": "销售数", "width": 10, "align": "right", "format": "quantity"},
            {"name": "closing", "label": "期末余额", "width": 10, "align": "right", "format": "quantity"},
            _money("closing_value", "存货金额"), _money("margin", "毛利"),
            {"name": "sold_bp", "label": "售罄率", "width": 10, "format": "percent", "align": "right"},
        ], report["stock"]["items"])
    return output


class WeeklyClose:
    def __init__(self, reference: str, current: Range, previous: Range, ledger: dict):
        self.reference = reference
        self.current = current
        self.previous = previous
        self.ledger = ledger
        self.rows = current.select(ledger["rows"])
        self.prior = previous.select(ledger["rows"])
        self.report = {
            "reference": reference, "currency": ledger["currency"],
            "period": current.period(), "previous": previous.period(),
        }

    def sales(self, ranking_metric: str):
        self.report["branches"] = sales_table(self.rows, ["store"], sort="net")
        self.report["departments"] = sales_table(self.rows, ["department"], sort="net")
        self.report["items"] = sales_table(self.rows, ["sku"], sort="net")
        self.report["cashiers"] = sales_table(self.rows, ["store", "operator"])
        self.report["daily"] = sales_table(self.rows, ["day", "store"], levels=True)
        self.report["matrix"] = pivot_sales(
            self.rows, ["region", "store"], ["department"], ["net", "margin", "tickets"],
        )
        self.report["ranking"] = ranking(self.report["items"]["items"], metric=ranking_metric)
        prev_skus = sales_table(self.prior, ["sku"])
        prev_shops = sales_table(self.prior, ["store"])
        self.report["walk"] = merchandising.margin_walk(prev_skus["items"], self.report["items"]["items"])
        self.report["comparison"] = statement(self.report["branches"]["items"], prev_shops["items"])
        self.report["summary"] = self.report["branches"]["total"]
        self.report["review"] = self.ledger["review"]
        self.report["ignored"] = self.ledger["ignored"]

    def selections(self, rules, options):
        self.report["flags"] = report_flags(self.rows, self.prior, rules)
        self.report["association"] = merchandising.basket_links(self.rows, **options)

    def schedule(self, stores, changes, targets, at, history):
        current = self.current.period()
        self.report["same_store"] = sales_plan.like_for_like(
            stores, self.ledger["rows"], current, self.previous.period(), changes,
        )
        closure = []
        table = sales_plan.trading_calendar(stores, **current, changes=changes)
        for row in table["dates"]:
            if not row["trading"]:
                closure.append({"store": row["store"], "day": row["day"]})
        self.report["rolling"] = rolling_sales(
            self.rows, [outlet["store"] for outlet in stores], **current, days_off=closure,
        )
        if targets:
            plan = sales_plan.allocate_plan(stores, **current, targets=targets, changes=changes, history=history)
            self.report["budget"] = plan
            self.report["progress"] = sales_plan.track_plan(plan, self.rows, at or self.current.through + "T23:59:59")
        self.report["calendar"] = table

    def visits(self, traffic, stores, changes):
        settings = dict(traffic)
        policy = settings.pop("staffing", None)
        desk = sales_traffic.footfall(settings.pop("meters"), settings.pop("readings"))
        result = sales_traffic.store_yield(
            stores, **self.current.period(), rows=self.rows, visits=desk["entries"],
            changes=changes, **settings,
        )
        self.report["meters"] = desk
        self.report["labor"] = result
        if policy:
            self.report["staffing"] = sales_traffic.staffing_demand(result, policy)

    def inventories(self, stock):
        options = dict(stock)
        markdown = options.pop("markdown", None)
        report = stock_yield.turnover_book(**self.current.period(), rows=self.rows, **options)
        self.report["stock"] = report
        if markdown:
            self.report["markdown"] = stock_yield.markdown_round(report, **markdown)

    def summary(self, printer, copies, details):
        self.report["forms"] = report_sheets(self.reference, self.report, printer, copies)
        if details:
            self.report["journal"] = self.ledger
        return self.report


def operating_report(
    reference: str, outlets: list[dict], articles: list[dict], current: dict,
    documents: list[dict] | None = None, sources: list[dict] | None = None,
    quotes: list[dict] | None = None, currency: str = "CNY", rate_at: str = "",
    previous: dict | None = None, ranking_metric: str = "net",
    rules: list[dict] | None = None, associations: dict | None = None,
    calendar: list[dict] | None = None, changes: list[dict] | None = None,
    targets: list[dict] | None = None, as_of: str = "", history: list[dict] | None = None,
    traffic: dict | None = None, stock: dict | None = None, printer: dict | None = None,
    copies: list[str] | None = None, detail: bool = True,
):
    """本期和上期按营业日筛选。未填上期时取紧邻本期的等长期间。"""
    from dataclasses import asdict
    receipts = list(documents or ())
    receipts.extend(asdict(slip) for slip in convert_windows(sources or []))
    ledger = sales_journal(outlets, articles, receipts, quotes, currency, rate_at)
    period = Range(**current)
    before = Range(**previous) if previous else period.previous()
    book = WeeklyClose(reference, period, before, ledger)
    book.sales(ranking_metric)
    book.selections(rules, associations or {})
    shops = calendar or [
        {"store": row["store"], "area": row.get("area", 0), "region": row.get("region", "")}
        for row in outlets
    ]
    book.schedule(shops, changes, targets, as_of, history)
    if traffic:
        book.visits(traffic, shops, changes)
    if stock:
        book.inventories(stock)
    return book.summary(printer, copies, detail)
