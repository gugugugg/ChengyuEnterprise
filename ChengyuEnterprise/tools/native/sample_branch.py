"""断网上传、实盘和价签作业复用同一份门店资料。"""

from .samples import take


def stock_compare(book):
    return {"baseline": 25000, "local": 23000, "remote": 19000, "reserved": 2000}


def stock_diff(book):
    return {"book": 22000, "counted": 21000, "pending": 1000, "tolerance_milli": 500}


def stock_join(book):
    opening = book.data("branch-day")["opening"]
    local = [{**opening[0], "quantity": 23000}, opening[1]]
    remote = [{**opening[0], "quantity": 19000}, {**opening[1], "quantity": 10000}]
    return {"baseline": opening, "local": local, "remote": remote}


def restock_list(book):
    return {
        "branch_result": book.run("stock-join"),
        "policies": [
            {"store": "CN01", "sku": "S13", "minimum": 12000, "target": 26000},
            {"store": "CN02", "sku": "S13", "minimum": 14000, "target": 22000, "pack": 4000},
        ],
    }


def receive_pages(book):
    return book.part("receive-pages", "branch-day")


def post_stock(book):
    transfer = next(job for job in book.data("overnight")["jobs"] if job["kind"] == "stock-post")
    return transfer["payload"]


def branch_days(book):
    first = book.data("branch-day")
    return {
        "opening": first["opening"],
        "days": [
            {"day": "2026-12-11", **take(first, "through", "pages")},
            {"day": "2026-12-12", "through": "2026-12-12T22:00",
             "pages": [
                 {"store": "CN01", "session": "20261212", "sequence": 1,
                  "terminal": "T02", "at": "2026-12-12T08:34", "invoice": "O14",
                  "rows": [{"sku": "S13", "kind": "sale", "quantity": 3000}]},
             ]},
        ],
    }


def station_check(book):
    return book.data("shelf-day")["handhelds"][0]


def station_export(book):
    return book.part("station-export", "station-check")


def station_import(book):
    return book.run("station-export")


def station_join(book):
    sheets = book.data("shelf-day")["handhelds"]
    return {"batches": [book.jobs["station-check"](**row) for row in sheets]}


def shelf_count(book):
    return book.part("shelf-count", "shelf-day", **book.data("station-join"))


def paper_fit(book):
    return {
        "text": "澄屿百货  C01  西点自提柜\n当日蛋糕请在二十一点前凭小票领取。",
        "columns": 24, "encoding": "gbk",
    }


def paper_form(book):
    return {
        "title": "门店补货申请", "reference": "CG-1211",
        "fields": [
            {"name": "store", "label": "分店", "width": 6},
            {"name": "sku", "label": "货号", "width": 9},
            {"name": "available", "label": "现存", "width": 8, "align": "right", "format": "quantity"},
            {"name": "request", "label": "申请", "width": 8, "align": "right", "format": "quantity"},
        ],
        "rows": book.run("restock-list")["requests"],
        "copies": ["配送联", "留存联"],
    }


def paper_count(book):
    return {"report": book.run("shelf-day")["report"], "detailed": True}


def paper_stock(book):
    return {"branch_result": book.run("branch-day"), "reference": "KH-1211"}


def paper_queue(book):
    return {
        "printers": [{"name": "总台", "columns": 42}],
        "events": [
            {"action": "register", "ref": "POS-31", "printer": "总台",
             "receipt": book.data("print-sale")["receipt"]},
            {"action": "submit", "ref": "CG-1211", "printer": "总台", "document": book.run("paper-form")},
            {"action": "flush", "printer": "总台"},
        ],
    }


def short_code(book):
    return {"sku": "P000018", "letters": "SGGM", "digits": 4}


def plan_keys(book):
    return book.part("plan-keys", "key-rollout")


def key_changes(book):
    new = book.run("plan-keys")["keys"]
    old = [{**row, "price": 1290} if row["sku"] == "F327" else row for row in new]
    return {"before": old, "after": new}


def key_file(book):
    return {"keys": book.run("plan-keys")["keys"], "decimal_places": 2}


def key_compare(book):
    package = book.data("key-changes")
    return {"reference": package["after"], "collected": package["before"]}


def key_test(book):
    return {"keys": book.run("plan-keys")["keys"], "samples": book.data("key-rollout")["samples"]}


def shelf_labels(book):
    products = []
    for index, row in enumerate(book.data("key-rollout")["products"]):
        products.append({
            **take(row, "sku", "name", "price"),
            "unit": row.get("unit", "kg"), "zone": row["department"], "shelf": f"A-{index+1:02d}",
        })
    return {"products": products, "per_row": 2, "horizontal_space": 4}
