"""会籍服务台的发卡、活动、积分和月末导入。"""

from .samples import take


def grade(book):
    return {"tier": book.data("club-shift")["actions"][0]["tier"]}


def campaign_book(book):
    return {"path": book.data("club-shift")["workbook"]}


def offers_session(book):
    shift = book.data("club-shift")
    account, _, sale, _ = shift["actions"]
    return {
        "workbook": shift["workbook"],
        "receipts": [{
            **take(sale, "ref", "lines", "points"),
            "shopper": {
                **take(sale, "member", "at", "store"), "tier": account["tier"], "point_balance": 100,
            },
        }],
    }


def passbooks(book):
    return {
        "actions": [
            {"action": "join", "number": "V180", "tier": 2, "at": "2026-12-08", "home": "CN01"},
            {"action": "credit", "ref": "新店邀约", "number": "V180",
             "at": "2026-12-09", "amount": 30, "expires": "2026-12-31"},
            {"action": "debit", "ref": "A910", "number": "V180", "amount": 50, "at": "2026-12-11"},
        ],
        "as_of": "2026-12-12",
    }


def coupons(book):
    shift = book.data("club-shift")
    issue = shift["actions"][1]
    issue.pop("activity")
    sale = shift["actions"][2]
    return {
        "batches": shift["series"],
        "actions": [
            issue,
            {"action": "redeem", "code": issue["serial"], "order": sale["ref"],
             "at": sale["at"][:10], **take(sale, "store", "member"),
             "lines": [{"sku": "C50", "amount": 4400, "category": "茶饮"}]},
        ],
        "as_of": shift["as_of"],
    }


def grade_review(book):
    return {
        "members": [
            {"number": "V180", "joined": "2026-12-08", "home": "CN01",
             "birthday": "1992-12-18", "tier": 2, "expiry": "2027-12-07"},
            {"number": "V191", "joined": "2026-03-03", "home": "CN02",
             "birthday": "1985-01-01", "tier": 1, "expiry": "2027-03-02"},
        ],
        "activities": [
            {"ref": "A910", "number": "V180", "day": "2026-12-11", "store": "CN01",
             "amount": 8466, "refunded": 1973},
            {"ref": "X116", "number": "V191", "day": "2026-11-06", "store": "CN02", "amount": 24600},
            {"ref": "X311", "number": "V191", "day": "2026-12-03", "store": "CN01", "amount": 35500},
        ],
        "requirements": [
            {"tier": 1}, {"tier": 2, "spending": 50000}, {"tier": 3, "spending": 150000},
        ],
        "as_of": "2026-12-12",
    }


def birthday(book):
    return book.part("birthday", "grade-review", start="2026-12-13", days=21)


def spending(book):
    return book.part("spending", "grade-review", recency_days=[7, 30, 90],
                     frequency=[2, 5, 12], monetary=[10000, 30000, 90000])


def club_clearing(book):
    return {"shifts": [book.run("club-shift")], "gift_costs": {"MUG": 760}}


def card_import(book):
    return {"path": "tools/native/examples/cards.csv", "revision": 2}


def card_export(book):
    return {"revision": 1, "movements": book.run("card-import")["movements"]}


def card_merge(book):
    return {
        "sheets": [book.data("card-import")],
        "mapping": [
            {"store": "CN01", "card": "000781", "number": "V180"},
            {"store": "CN02", "card": "008903", "number": "V191"},
        ],
        "opening": {"V180": 50, "V191": 165},
    }


def member_offer(book):
    sale = book.data("club-shift")["actions"][2]
    face = sum(line["price"] * line.get("qty_milli", 1000) // 1000 for line in sale["lines"])
    return {"gross": face, "tier": 2, "threshold": 3500, "fixed": 300, "points": sale["points"]}
