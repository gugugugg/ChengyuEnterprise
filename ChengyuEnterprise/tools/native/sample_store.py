"""青禾路店，开柜、变价、称重、收款及交班。"""

from .samples import take


def subtotal(book):
    basket = book.run("post-shift")
    lines = [basket[3]["lines"][0], basket[5]["lines"][0]]
    return {
        "lines": [
            {"unit_price": 4680, "qty_milli": lines[0]["qty_milli"]},
            {"unit_price": 500, "qty_milli": lines[1]["qty_milli"], "tax_bp": 900},
        ]
    }


def tender(book):
    return {
        "due": book.run("subtotal")["net"], "number": 3,
        "payments": [
            {"method": "wallet", "amount": 1170},
            {"method": "cash", "amount": 2000},
        ],
    }


def print_sale(book):
    return {"receipt": book.run("post-shift")[5], "printer": {"columns": 42}}


def close_drawer(book):
    sale = book.run("post-shift")
    register = book.data("post-shift")
    return {
        "opening": register["opening"],
        "movements": sale[3]["payments"] + sale[5]["payments"],
        "counted": register["actions"][-1]["counted"],
    }


def make_change(book):
    return {
        "amount": book.run("tender")["change"],
        "stock": [
            {"value": 500, "total": 6, "reserve": 2},
            {"value": 100, "total": 18, "soiled": 1},
            {"value": 50, "total": 8},
        ],
    }


def print_scale(book):
    grape = book.data("post-shift")["products"][1]
    return {**take(grape, "price", "plu", "tare", "unit"), "grams": 270, "format": "gross"}


def read_scale(book):
    label = book.data("print-scale")
    code = book.run("print-scale")
    return {**take(label, "price", "unit", "tare"), "barcode": code["barcode"]}


def check_prices(book):
    order = book.data("post-shift")
    offer = order["offers"]["P000018"]
    return {
        "offers": [
            *offer,
            {"ticket": 5103, "priority": 1, "discount_bp": 500,
             "valid_from": "2026-12-10", "valid_until": "2026-12-20"},
        ],
        "visits": [
            {"at": "2026-12-08T08:13:00", "shelf_price": 560, "quantity": 3000},
            {"at": "2026-12-12T10:20:00", "shelf_price": 560, "quantity": 1000},
        ],
    }


def split_pack(book):
    return {
        "packaging": {"units_per_box": 6, "boxes_per_case": 2},
        "quantity": 26000, "unit": "each", "split": False,
    }


def compare_packs(book):
    return {
        "items": [
            {"sku": "P000023", "price": 4680, "unit": "kg"},
            {"sku": "P000024", "price": 2450, "unit": "jin"},
        ],
        "unit": "gram",
    }
