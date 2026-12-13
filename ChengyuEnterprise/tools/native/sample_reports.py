"""早班销售额和预算。"""

from .samples import take


def rollup(book):
    groups = []
    for ticket in book.data("cashier-day")["transactions"]:
        for line in ticket["lines"]:
            groups.append({
                "code": line["department"], "sales": line["net"], "tickets": 1,
                "cost": line["cost_total"], "quantity": 250 if line["sku"] == "P000023" else 3000,
            })
    groups.append({"code": "早餐", "sales": 500, "tickets": 1, "cost": 359, "quantity": 1000})
    return {"groups": groups}


def rank(book):
    return {**book.data("rollup"), "metric": "margin"}


def indicator(book):
    return {"current": book.run("rollup")[1]["sales"], "previous": 1850, "planned": 2100}


def comparison(book):
    return {
        "current": book.data("rollup")["groups"],
        "previous": [{"code": "早餐", "sales": 1850, "cost": 1410}, {"code": "生鲜", "sales": 1150, "cost": 830}],
        "planned": [{"code": "早餐", "sales": 2100, "cost": 1470}, {"code": "生鲜", "sales": 1200, "cost": 840}],
        "metrics": ["net", "margin"],
    }

def sales_journal(book):
    return book.part("sales-journal", "operations")


def _period(book, key="current"):
    period = book.data("operations")[key]
    return [
        row for row in book.run("sales-journal")["rows"]
        if period["since"] <= row["day"] <= period["through"]
    ]


def sales_import(book):
    regional = book.data("retail-close")
    return {
        "sources": [
            {"kind": "post-shift", "report": book.run("post-shift"), "store": "CN01"},
            {"kind": "aftercare", "report": book.run("aftercare"), "original": "CN01-A03-000002"},
            {"kind": "retail-close", "report": book.run("retail-close")},
        ],
        "articles": [
            {"sku": "P000018", "name": "手工挂面", "department": "早餐", "unit_cost": 359},
            {"sku": "P000023", "name": "云山青提", "department": "生鲜", "unit_cost": 3320},
            {"sku": "S13", "name": "午茶礼盒", "department": "餐饮", "costs": {"CN01": 1800, "JP01": 400}},
            {"sku": "T49", "name": "帆布袋", "department": "文创", "costs": {"CN01": 680, "JP01": 180}},
        ],
        "outlets": [*regional["branches"], {"store": "CN02"}],
        "quotes": book.run("rate-import")["quotes"],
    }


def sales_table(book):
    return {
        "rows": _period(book), "dimensions": ["region", "store", "department"],
        "levels": True, "sort": "margin",
    }


def sales_matrix(book):
    return {
        "rows": _period(book), "side": ["store"], "heading": ["department"],
        "indicators": ["net", "margin", "tickets"],
    }


def sales_match(book):
    return {
        "journal": book.run("sales-journal"),
        "statements": [
            {"ref": "CN01-D2-09", "day": "2026-12-09", "store": "CN01", "currency": "CNY", "net": 9200},
            {"ref": "CN02-A1-09", "day": "2026-12-09", "store": "CN02", "currency": "CNY", "net": 4200},
            {"ref": "CN01-D2-10", "day": "2026-12-10", "store": "CN01", "currency": "CNY", "net": 6800},
            {"ref": "CN02-A1-10", "day": "2026-12-10", "store": "CN02", "currency": "CNY", "net": 10800},
            {"ref": "CN01-D2-11", "day": "2026-12-11", "store": "CN01", "currency": "CNY", "net": 12666},
            {"ref": "CN02-A1-11", "day": "2026-12-11", "store": "CN02", "currency": "CNY", "net": 9000},
            {"ref": "CN01-D2-12", "day": "2026-12-12", "store": "CN01", "currency": "CNY", "net": 5027},
            {"ref": "CN02-A1-12", "day": "2026-12-12", "store": "CN02", "currency": "CNY", "net": 13200},
        ],
    }


def basket_links(book):
    return {"rows": _period(book), "dimension": "sku", "minimum": 1, "order": "confidence_bp"}


def adjacency(book):
    return {
        "analysis": book.run("basket-links"),
        "displays": [
            {"code": "C50", "department": "餐饮", "shelves": ["茶饮吧"], "fixed": True},
            {"code": "S13", "department": "餐饮", "shelves": ["西点柜"]},
            {"code": "T49", "department": "文创", "shelves": ["礼品架"]},
        ],
        "paths": [
            {"source": "茶饮吧", "target": "西点柜", "steps": 8},
            {"source": "西点柜", "target": "礼品架", "steps": 6},
        ],
        "allowance": 2,
    }


def margin_walk(book):
    return {
        period: book.jobs["sales-table"](_period(book, period), ["sku"])["items"]
        for period in ("previous", "current")
    }


def trading_calendar(book):
    package = book.data("operations")
    return {"stores": package["calendar"], **package["current"], "changes": package["changes"]}


def allocate_plan(book):
    return {**book.data("trading-calendar"), "targets": book.data("operations")["targets"]}


def track_plan(book):
    return {
        "plan": book.run("allocate-plan"), "rows": _period(book),
        "at": "2026-12-12T14:00:00", "warn_bp": 9500,
    }


def same_store(book):
    package = book.data("operations")
    return {
        "stores": package["calendar"], "rows": book.run("sales-journal")["rows"],
        **take(package, "current", "previous", "changes"),
    }


def rolling_sales(book):
    package = book.data("operations")
    return {
        "stores": [store["store"] for store in package["outlets"]],
        "rows": book.run("sales-journal")["rows"], "since": package["previous"]["since"],
        "through": package["current"]["through"], "window": 3,
    }


def sales_flags(book):
    return {
        "current": _period(book), "previous": _period(book, "previous"),
        "rules": [
            {"metric": "return_bp", "when": "above", "value": 800, "unit": "bp",
             "dimension": "store", "title": "门店退货占比高于八个点"},
            {"metric": "net", "when": "growth", "value": 1000, "unit": "bp",
             "dimension": "department", "title": "销售增长超过一成"},
        ],
    }


def footfall(book):
    return take(book.data("operations")["traffic"], "meters", "readings")


def store_yield(book):
    package = book.data("operations")
    return {
        **book.data("trading-calendar"), "rows": _period(book),
        "attendance": package["traffic"]["attendance"], "visits": book.run("footfall")["entries"],
    }


def staff_demand(book):
    return {"report": book.run("store-yield"), "policy": book.data("operations")["traffic"]["staffing"]}


def stock_yield(book):
    package = book.data("operations")
    return {
        "rows": _period(book), **package["current"],
        **take(package["stock"], "assortment", "opening", "changes"),
    }


def markdown(book):
    return {"book": book.run("stock-yield"), **book.data("operations")["stock"]["markdown"]}


def operating_forms(book):
    report = book.run("operations")
    return {
        "reference": report["reference"], "copies": ["运营联", "财务联"],
        "report": take(report, "branches", "departments", "walk", "progress", "stock"),
    }
