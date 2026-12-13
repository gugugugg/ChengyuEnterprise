"""采购员、验货员、库管和配送主管共用的一批单据。"""

from .samples import take


def stock_sheet(book):
    round = book.data("purchase-round")
    row = round["requirements"][0]
    return {"as_of": round["at"], "history": row["history"], "policy": row["stock"]}


def compare_bids(book):
    request = book.data("purchase-round")
    row = request["requirements"][0]
    quantity = book.run("stock-sheet")["suggested"]
    return {
        "demand": {"order_day": request["at"], "requested_milli": quantity, **row["terms"]},
        "bids": row["quotes"],
    }


def receive_goods(book):
    return book.data("dock-costs")["receiving"]


def invoice_review(book):
    return {
        "orders": book.run("purchase-round")["orders"],
        "receipts": book.run("receive-goods")["receipts"],
        "invoices": [
            {
                "number": "XM142", "supplier": "星坪食品", "gross": 17232,
                "lines": [
                    {"purchase": "WH01-20261214-001-001", "qty_milli": 48000, "amount": 17232},
                ],
            }
        ],
    }


def allocate(book):
    dock = book.data("dock-costs")
    parcels = []
    for line in book.run("receive-goods")["receipts"]:
        cargo = dock["logistics"][line["purchase"]]
        parcels.append({
            **take(line, "sku", "qty_milli"), **cargo,
            "ref": line["ticket"], "purchase": line["net"], "tax": line["tax"],
        })
    return {"parcels": parcels, **take(dock, "expenses", "tax_credit")}


def compare_routes(book):
    return {
        "parcels": book.data("allocate")["parcels"],
        "rates": {
            "快线到店": {"first_charge": 1200, "first_grams": 10000, "step_charge": 48},
            "月台自提": {"minimum": 1800, "step_grams": 2000, "step_charge": 103},
        },
    }


def pallet(book):
    return {
        "carton": {
            "sku": "P000018", "gross": 6600, "max_stack": 4,
            "shape": {"length": 450, "width": 280, "height": 325},
        },
        "platform": {"length": 1200, "width": 1000, "height": 1500},
        "board_height": 150, "board_weight": 21000,
        "quantity": 4, "gross_limit": 400000, "clearance": 10,
    }


def put_away(book):
    unit = book.data("pallet")
    return {
        "items": [unit["carton"]],
        "slots": [
            {
                "code": "B-006", "shape": unit["platform"], "load": 400000,
                "area": "常温", "route": 5, "fixed": "P000018",
            },
            {
                "code": "B-008", "shape": unit["platform"], "load": 400000,
                "area": "常温", "route": 7, "pick": True,
            },
        ],
        "arrivals": [{"sku": "P000018", "quantity": 4, "batch": "M08", "area": "常温"}],
    }


def schedule_bays(book):
    return {
        "bays": [
            {"code": "北1", "trailer_max": 9500, "area": "干货", "opens": 420, "closes": 1080},
        ],
        "visits": [
            {"ref": "XM104", "earliest": 480, "latest": 540,
             "duration": 25, "trailer": 5800, "area": "干货"},
            {"ref": "BD009", "earliest": 485, "latest": 560,
             "duration": 30, "trailer": 7200, "area": "干货"},
        ],
        "occupied": [{"bay": "北1", "start": 525, "end": 535}],
    }


def release(book):
    wave = book.data("wave")
    front = wave["orders"][0]
    return {
        "lots": wave["stock"][front["lines"][0]["sku"]],
        "order": {"as_of": front["as_of"], "need": front["lines"][0]["need"], "keep_days": 45},
    }


def cycle_count(book):
    return {
        "snapshot": {
            "opening": 8000, "submitted": 6000, "cost": 367, "tolerance": 0,
            "started": "2026-12-15T10:00:00", "counted": "2026-12-15T10:18:00",
            "closed": "2026-12-15T10:30:00",
        },
        "movements": [
            {"occurred": "2026-12-15T10:09:00", "change": -2000},
            {"occurred": "2026-12-15T10:27:00", "change": 1000},
        ],
    }


def ration(book):
    return {
        "stock": 51000, "reserve": 3000,
        "requests": [
            {"store": "CN01", "requested": 36000, "pack": 12000, "available": 6000, "daily": 8000},
            {"store": "CN02", "requested": 24000, "pack": 12000, "available": 1500, "daily": 6000},
        ],
    }


def campaign(book):
    needs = book.data("ration")
    return {
        "as_of": "2026-12-14",
        "warehouse": {"P000018": take(needs, "stock", "reserve")},
        "stores": {
            "CN01": {"defaults": {"lead_days": 1, "review_days": 3}, "stop": 1},
            "CN02": {"defaults": {"lead_days": 1, "review_days": 3}, "stop": 2},
        },
        "requirements": [
            {
                "sku": "P000018", "store": "CN01", "history": [9000, 7000, 8000],
                "policy": {"on_hand": 6000, "pack_size": 12000},
            },
            {
                "sku": "P000018", "store": "CN02", "history": [4000, 6000, 8000],
                "policy": {"on_hand": 1500, "pack_size": 12000},
            },
        ],
    }


def delivery_board(book):
    campaign = book.run("campaign")
    delivery = []
    stores = book.data("campaign")["stores"]
    parcel = book.data("pallet")["carton"]
    for store, lines in campaign["by_store"].items():
        cartons = sum(line["cartons"] for line in lines)
        delivery.append({
            "ref": "SF-" + store, "store": store, "stop": stores[store]["stop"],
            "service": 15, "boxes": cartons, "weight": parcel["gross"] * cartons,
            "cube": 41_000 * cartons, "ready": 480, "deadline": 690,
        })
    return {
        "trucks": [
            {"plate": "澄屿配送一号", "weight": 800000, "cube": 4000000,
             "available": 465, "return_before": 720, "load_minutes": 15},
        ],
        "orders": delivery, "intervals": [25, 20],
    }
