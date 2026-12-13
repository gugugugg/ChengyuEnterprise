"""日结岗从柜台原单提取凭证，并和渠道回单核对。"""

from .samples import take


def return_note(book):
    ticket = book.data("aftercare")["ticket"]
    return {**take(ticket, "lines", "payments"), "returns": [{"line": 1, "qty_milli": 1000}]}


def refund_route(book):
    return {
        "amount": 1500, "payments": [
            {"ref": "GH-102", "method": "gift", "amount": 1200},
            {"ref": "CA-804", "method": "cash", "amount": 1600, "change": 100},
        ],
    }


def period_table(book):
    return {
        "calendar": {"start": "2026-01-05", "following": "2027-01-04"},
        "previous": {"start": "2025-01-06", "following": "2026-01-05"},
        "dates": ["2026-11-30", "2026-12-08", "2026-12-31"], "opening": "03:00",
    }


def bank_days(book):
    shift = book.data("cashier-day")
    incoming = []
    for ticket in shift["transactions"]:
        for part in ticket["payments"]:
            if part["method"] not in shift["bank_terms"]:
                continue
            incoming.append({
                "ref": ticket["ref"], "amount": part["amount"],
                "stamp": ticket["timestamp"], "offset": 1,
            })
    return {"activity": incoming, "calendar": {"holidays": ["2027-01-01"]}}


def counter_record(book):
    return {"face": 34900, "allowance": 3400, "coupon": 1200, "delivery": 800, "compensation": 600}


def counter_fee(book):
    return {
        "sales": book.run("counter-record")["basis"], "calculation": "progressive",
        "rate_bp": 1500, "minimum": 1800, "withholding_bp": 100,
        "tiers": [{"after": 0, "rate_bp": 1500}, {"after": 28000, "rate_bp": 1320}],
    }


def floor_statement(book):
    kiosk = book.data("counter-fee")
    kiosk.pop("sales")
    return {
        "contracts": {"礼品部": kiosk, "园艺": {"rate_bp": 1100}},
        "movements": [
            {"counter": "礼品部", "ref": "QH-1208", "entry": book.data("counter-record")},
            {"counter": "园艺", "ref": "QY-1208", "entry": {"face": 25000, "refund": 1600}},
            {"counter": "园艺", "ref": "QY-1209", "entry": {"face": 37700, "delivery": 1200}},
        ],
    }


def sales_book(book):
    day = book.data("cashier-day")
    stores = {entry["ref"]: entry["store"] for entry in day["shifts"]}
    transactions = []
    for ticket in day["transactions"]:
        doc = {"store": stores[ticket["shift"]], **ticket}
        doc.pop("shift")
        if ticket["ref"] == "S2":
            doc["payments"][0]["change"] = 500
        transactions.append(doc)
    return {"since": day["day"], "through": day["day"], "transactions": transactions}


def bank_clear(book):
    day = book.data("cashier-day")
    payment = day["transactions"][0]
    part = payment["payments"][0]
    return {
        "payments": [
            {"ref": payment["ref"], "store": day["shifts"][0]["store"], "channel": part["method"],
             "gross": part["amount"], "stamp": payment["timestamp"], "trace": part["trace"]},
        ],
        "terms": day["bank_terms"], "statement": day["statement"],
    }


def credit_book(book):
    return {
        "customers": {"东浦酒店": {"days": 30, "limit": 200000, "grace": 3}},
        "invoices": [
            {"ref": "DO-11-08", "customer": "东浦酒店", "issued": "2026-11-08", "amount": 42000},
            {"ref": "DO-11-15", "customer": "东浦酒店", "issued": "2026-11-15", "amount": 17100},
        ],
        "events": [
            {"number": "SH048", "customer": "东浦酒店", "posted": "2026-12-08", "amount": 50000},
        ],
        "as_of": "2026-12-31",
    }


def gift_book(book):
    return {
        "batches": {"WY": {"issuer": "CN01", "face": 10000, "sold": 9500, "valid_days": 180}},
        "actions": [
            {"action": "issue", "number": "WY3001", "series": "WY",
             "owner": "V180", "store": "CN01", "at": "2026-12-06"},
            {"action": "redeem", "cards": ["WY3001"], "amount": 3200,
             "ref": "W26A", "store": "CN02", "at": "2026-12-08"},
        ],
        "as_of": "2026-12-08",
    }


def cashier_period(book):
    opening = book.data("cashier-day")
    following = {
        "day": "2026-12-09",
        "shifts": [
            {"ref": "D2", "store": "CN01", "register": "A03", "operator": "徐颖",
             "opening": 51500, "counted": [{"value": 10000, "total": 5}, {"value": 500, "total": 4}]},
        ],
        "transactions": [
            {"ref": "S3", "shift": "D2", "substance": "sale", "timestamp": "2026-12-09T08:23:14",
             "lines": [{"sku": "P000018", "department": "早餐", "net": 500, "tax": 41, "cost_total": 359}],
             "payments": [{"method": "cash", "amount": 500}]},
        ],
    }
    return {"days": [opening, following]}
