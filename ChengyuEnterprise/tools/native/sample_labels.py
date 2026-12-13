"""印签工作表。货架换价、称重和卸货班共用一次领签。"""

def bar_encode(book):
    label = book.run("key-test")["samples"][0]["label"]
    return {"text": label, "format": "ean13", "unit": 3, "height": 57}


def bar_read(book):
    job = book.run("bar-encode")
    return {"spans": list(reversed(job["spans"])), "format": job["format"]}


def bar_inspect(book):
    cases = []
    for kind, value in [
        ("ean13", book.data("bar-encode")["text"]),
        ("code39", "XM104-01"),
        ("ean8", "6901267"),
        ("upca", "01234567890"),
    ]:
        request = book.jobs["bar-encode"](value, kind, check=True, unit=4)
        spans = request["spans"]
        if kind == "ean13":
            spans[1] += 1
            spans[2] -= 1
        cases.append({
            "sample": kind.upper(), "expected": request["text"], "spans": spans,
            "unit": 4, "format": kind, "check": True,
        })
    return {"inputs": cases}


def label_stations(book):
    return {}


def label_calibrate(book):
    return {
        "station": "P1", "samples": [
            {"number": 1, "left": 5.25, "top": 4.75},
            {"number": 5, "left": 5.25, "top": 5.25},
            {"number": 9, "left": 5.20, "top": 5.75},
        ],
    }


def label_weight(book):
    request = book.data("key-rollout")
    request["at"] = "2026-12-17T08:12"
    weighed = book.jobs["key-rollout"](**request)
    return {
        "reference": "W1217", "store": "CN01", "at": request["at"],
        "weighed": weighed["samples"]["samples"], "station": "P2",
        "products": [
            {"sku": "F327", "origin": "福建平和", "zone": "蔬果"},
            {"sku": "F561", "origin": "陕西洛川", "zone": "蔬果"},
            {"sku": "B103", "zone": "烘焙", "expires": "2026-12-18"},
        ],
    }


def label_carton(book):
    receiving = book.run("dock-costs")["receiving"]
    return {
        "reference": "DH1217", "store": "CN01", "at": "2026-12-17T08:14",
        "receipts": receiving["receipts"],
        "products": [
            {"sku": "P000018", "name": "原味轻盐海苔", "package": 12000, "price": 780, "unit": "袋"},
            {"sku": "P000011", "name": "金橙果汁", "package": 10000, "price": 880, "unit": "瓶"},
        ],
    }


def label_short(book):
    markdown = book.run("markdown")
    sales = book.data("markdown")["book"]
    return {
        "at": "2026-12-12T11:30", "store": "CN01", "reference": "M1212",
        "goods": sales["items"], "decisions": markdown["decisions"], "by_pack": True,
        "placements": [
            {"sku": "S13", "batch": "S801", "shelf": "D-03", "zone": "烘焙", "front": 2},
            {"sku": "S13", "batch": "S801", "shelf": "D-09", "zone": "烘焙", "front": 1},
        ],
    }


def label_shift(book):
    day = book.file("label-shift-settings")
    day["sources"] = [
        {"kind": "shelf", **book.data("label-shelf")},
        {"kind": "weighed", **book.data("label-weight")},
        {"kind": "carton", **book.data("label-carton")},
    ]
    return day


def label_production(book):
    day = book.data("label-shift")
    return {"reference": day["reference"], "sources": day["sources"], **day["settings"]}


def label_merge(book):
    source = book.data("label-production")
    return {
        "reference": source["reference"], "sequence": source["order"],
        "packets": [book.run(name) for name in ("label-shelf", "label-weight", "label-carton")],
    }


def label_reprint(book):
    return {
        "run": book.run("label-merge"), "reference": "LY17R", "serials": ["LY17-00003"],
        "damaged": [{"first": 2, "last": 3}], "reason": "货架卡受潮",
    }


def label_plan(book):
    return {
        "run": book.run("label-merge"), "preferences": book.data("label-production")["preferences"],
        "inventory": [
            {"station": "P1", "available": 202}, {"station": "P2", "available": 35},
            {"station": "D1", "available": 100},
        ],
    }


def label_draw(book):
    return {"label": book.run("label-merge")["labels"][3], "station": "P1"}


def label_batch(book):
    return {"run": book.run("label-merge"), "plan": book.run("label-plan")}


def label_preview(book):
    return {"card": book.run("label-draw")}


def label_pages(book):
    return {"batch": book.run("label-batch"), "paper": book.data("label-production")["paper"]}


def label_book(book):
    return {"pages": book.run("label-pages")}


def label_write(book):
    return {"batch": book.run("label-batch")}


def label_read(book):
    return {"text": book.run("label-write")["files"][0]["text"]}


def label_check(book):
    return {"files": book.run("label-write")["files"], "run": book.run("label-merge")}


def label_spool(book):
    return book.part("label-spool", "label-shift", files=book.run("label-write")["files"])


def label_receive(book):
    shift = book.run("label-spool")
    readings = [
        {"serial": row["serial"], "barcode": row["code"]}
        for row in shift["printed"] if row["station"] != "D1"
    ]
    return {"shift": shift, "run": book.run("label-merge"), "scans": readings}


def label_sheet(book):
    return {"shift": book.run("label-spool"), "run": book.run("label-merge")}


def label_walk(book):
    return {**book.data("label-shift")["walk"], **book.data("label-sheet")}


def label_route(book):
    return {"walk": book.run("label-walk"), **book.data("label-shift")["routes"]}


def label_prices(book):
    return {"walk": book.run("label-walk"), "receipts": book.data("label-shift")["test_sales"]}


def label_retire(book):
    day = book.data("label-shift")
    return {"walk": book.run("label-walk"), "as_of": day["walk"]["as_of"], "through": day["return_by"]}


def label_cost(book):
    return {"shift": book.run("label-spool"), **book.data("label-shift")["costs"]}


def label_stock(book):
    return {
        "run": book.run("label-merge"),
        "forecast": [
            {"template": "shelf", "station": "P1", "batches": 40, "alignment": 1},
            {"template": "special", "station": "P1", "batches": 16, "spoil_bp": 250},
            {"template": "weighed", "station": "P2", "batches": 8, "extra": 15},
            {"template": "carton", "station": "D1", "batches": 20, "spoil_bp": 50},
        ],
        "paper": [
            {"stock": "货架白签", "balance": 55, "per_roll": 200, "reserve": 12, "price": 800},
            {"stock": "低温不干胶", "balance": 120, "per_roll": 100, "reserve": 8, "price": 800},
            {"stock": "周转箱签", "balance": 42, "per_roll": 100, "price": 550},
        ],
    }


def label_hours(book):
    return {"shift": book.run("label-spool"), "labor": book.data("label-shift")["labor"]}


def label_list(book):
    return {
        "run": book.run("label-merge"), "templates": ["shelf", "special"], "include_price": False,
    }


def label_scan(book):
    values = book.data("label-shift")
    return {
        "terminal": "H21", "manifest": "LY17-A", "events": values["walk"]["readings"],
    }


def label_upload(book):
    return {"text": book.run("label-scan")["text"]}


def label_csv(book):
    from .counter_files import delimited

    source = book.data("label-scan")
    table = delimited(
        source["events"],
        fields=[
            "serial=签号", "at=扫描时间", "operator=经办人", "action=操作", "shelf=货架",
            "barcode=条码", "price=核对价", "previous=已撤签号",
        ],
    )
    return {"terminal": "H21", "manifest": "LY17-A", "text": table}


def label_history(book):
    return {
        "reports": [book.run("label-shift")], "uploads": [book.run("label-upload")],
        "operator": "陈班长", "as_of": "2026-12-17T08:35",
        "scope": {"template": ["special", "shelf"]}, "find": "LY17-00004",
    }
