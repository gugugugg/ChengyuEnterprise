"""区域结算岗。门店收款用门市牌价，集团往来用财务汇率。"""

from .samples import take


def fx_quote(book):
    return {"amount": 1000, "source": "USD", "target": "CNY", "source_rate": "7.1", "target_rate": "1"}


def fx_lines(book):
    return {
        "lines": [
            book.data("fx-quote"),
            {"amount": 1150, "source": "JPY", "target": "CNY", "source_rate": "0.047", "target_rate": "1"},
        ]
    }


def fx_fee(book):
    return book.part("fx-fee", "fx-quote", fee_bp=50, minimum=20)


def rate_spread(book):
    return {"mid": "7.1", "buy_bp": 28, "sell_bp": 28, "places": 4}


def rate_import(book):
    return book.data("retail-close")["feed"]


def rate_export(book):
    return {"quotes": book.run("rate-import")["quotes"], "units": {"JPY": 100, "USD": 1}, "places": 4}


def rate_board(book):
    return {"quotes": book.run("rate-import")["quotes"], "at": "2026-12-11T09:05"}


def rate_print(book):
    return book.part("rate-print", "rate-board", units={"JPY": 100})


def rate_publish(book):
    return {
        "stores": [
            {"store": "CN01", "region": "华东"},
            {"store": "JP01", "region": "东区", "enabled": False},
        ],
        "activity": [
            {"action": "publish", "at": "2026-12-11T08:10", "batch": "C-1202", "feed": book.data("rate-import")},
            {"action": "snapshot", "at": "2026-12-11T08:15"},
            {"action": "resume", "at": "2026-12-11T08:23", "stores": ["JP01"]},
        ],
        "as_of": "2026-12-11T08:25",
    }


def fx_batch(book):
    rows = []
    for event in book.data("fx-closing")["transfers"]:
        rows.append({
            **take(event, "amount", "ref", "at"),
            "source": event["currency"], "target": "CNY",
        })
    return {"quotes": book.data("fx-closing")["quotes"], "lines": rows}


def fx_split(book):
    return {
        "lines": [{"sku": "S13", "amount": 740}, {"sku": "T49", "amount": 410}],
        "source": "JPY", "target": "CNY", "source_rate": "0.047", "target_rate": "1",
    }


def fx_return(book):
    return {
        "paid": 1000, "booked": 7100, "source": "USD", "target": "CNY",
        "requests": [{"ref": "C030", "amount": 3550}, {"ref": "C042", "amount": 3550}],
    }


def float_round(book):
    policy = book.data("float-day")
    location = {"store": "CN01", "currency": "CNY"}
    rows = []
    for day in policy["days"]:
        for slot, clock in enumerate(policy["periods"]):
            timestamp = day["day"] + "T" + clock
            rows.append({**location, "at": timestamp, "amount": day["incoming"][slot]})
            rows.append({**location, "at": timestamp, "amount": -day["outgoing"][slot]})
    return {
        "periods": policy["periods"], "movements": rows,
        "policies": [{**location, **take(policy, "opening", "reserve", "percentile", "step")}],
    }


def currency_cash(book):
    return {
        "opening": [
            {"currency": "CNY", "notes": [
                {"value": 5000, "total": 6}, {"value": 1000, "total": 9},
                {"value": 100, "total": 10}, {"value": 10, "total": 15},
            ]},
            {"currency": "USD", "notes": [{"value": 1000, "total": 5}]},
        ],
        "quotes": book.run("rate-import")["quotes"],
        "actions": [
            {"action": "exchange", "ref": "X01", "at": "2026-12-11T14:50",
             "source": "USD", "target": "CNY", "notes": [{"value": 1000, "total": 1}]},
            {"action": "issue", "ref": "X02", "at": "2026-12-11T17:05",
             "currency": "USD", "amount": 4000},
        ],
        "as_of": "2026-12-11T22:00",
    }


def currency_shift(book):
    return book.part("currency-shift", "retail-close", quotes=book.run("rate-import")["quotes"])


def fx_invoice(book):
    return {
        "bill": book.run("currency-shift")["orders"][1],
        "target": "CNY", "quotes": book.data("currency-shift")["quotes"],
    }


def fx_check(book):
    return book.part("fx-check", "retail-close", shift=book.run("currency-shift"))


def fx_ledger(book):
    return book.part("fx-ledger", "fx-closing")


def fx_age(book):
    return {"statement": book.run("fx-ledger"), "breaks": [7, 14, 30, 60, 90]}


def fx_cash_due(book):
    return {"statement": book.run("fx-ledger"), "days": 14, "starting": "2026-12-13"}


def fx_clearing(book):
    return book.part("fx-clearing", "fx-closing")


def fx_deposits(book):
    clearing = book.run("fx-clearing")
    instruction = clearing["instructions"][0]
    common = {
        "at": instruction["due"], "currency": instruction["currency"],
        "instruction": instruction["ref"], "amount": instruction["amount"],
    }
    return {
        "round": clearing,
        "entries": [
            {**common, "ref": "J30", "direction": "debit", "fee": instruction["fee"],
             "account": instruction["from_account"]},
            {**common, "ref": "C51", "direction": "credit", "account": instruction["to_account"]},
        ],
    }


def local_time(book):
    return book.part("local-time", "local-days", receipts=[
        {"store": "CN01", "ticket": "A1", "at": "2026-11-01T19:15:00Z", "source": "utc", "amount": 1000},
        {"store": "JP01", "ticket": "J1", "at": "2026-11-01T19:15:00Z", "source": "utc", "amount": 650},
    ])


def delivery_time(book):
    return book.part("delivery-time", "local-days",
        visits=[
            {"zone": "C8", "store": "CN01", "travel_seconds": 3600, "opens": "08:00", "closes": "11:00"},
            {"zone": "J9", "store": "JP01", "travel_seconds": 32400, "opens": "17:00", "closes": "21:30"},
        ],
        issue_times=["2026-11-01T22:30:00Z", "2026-11-01T23:15:00Z"], unloading_seconds=1800,
    )
