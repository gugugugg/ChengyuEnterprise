"""同一联营柜的日报、计费和付款日期。"""


def counter_turnover(book):
    summary = book.jobs["sales-table"](
        book.run("sales-journal")["rows"], ["department"],
        selection={"values": {"store": ["CN01"], "day": ["2026-12-11"]}},
    )
    rows = summary["items"]
    terms = {"餐饮": (1500, 1000), "文创": (1100, 500)}
    counters = []
    for item in rows:
        rate, deposit = terms[item["code"]]
        counters.append({
            "code": item["code"], "sales": item["sales"], "refunds": item["refunds"],
            "cost": item["cost"], "tickets": item["tickets"],
            "commission_bp": rate, "hold_bp": deposit,
        })
    return {"business_day": "2026-12-11", "store": "CN01", "rows": counters}


def counter_import(book):
    return {"text": book.run("counter-turnover")["text"]}


def counter_guide(book):
    return {"region": "W"}


def counter_calendar(book):
    return {
        **book.data("counter-turnover"),
        "agreements": {"餐饮": "F01", "文创": "C02"},
        "holidays": {"holidays": ["2027-01-01"]},
    }

def counter_terms(book):
    return book.part(
        "counter-terms", "merchant-cycle",
        requests=[
            {"store": "CN01", "counter": "餐饮", "day": "2026-12-11", "sales": 10666},
            {"store": "CN01", "counter": "文创", "day": "2026-12-11", "sales": 2200, "refunds": 200},
        ],
    )


def vendor_orders(book):
    sample = book.part("vendor-orders", "merchant-cycle")
    sample["sheets"][1]["text"] = book.run("counter-turnover")["text"]
    del sample["sheets"][1]["rows"]
    return sample


def pay_ledger(book):
    source = book.run("vendor-orders")
    return book.part("pay-ledger", "merchant-cycle", orders=source["orders"])


def vendor_aging(book):
    return {"statement": book.run("pay-ledger"), "ends": [7, 14, 30, 60]}


def reserve_return(book):
    return {"statement": book.run("pay-ledger"), "period": "month", "through": "2027-01-31"}


def pay_plan(book):
    return book.part("pay-plan", "merchant-cycle", statement=book.run("pay-ledger"))


def pay_export(book):
    return book.part("pay-export", "merchant-cycle", plan=book.run("pay-plan"))


def pay_review(book):
    return {"text": book.run("pay-export")["batches"][0]["text"]}


def bank_receipts(book):
    source = book.data("merchant-cycle")["confirmation"]
    export = book.run("pay-export")
    requests = {row["ref"]: row for row in export["instructions"]}
    receipts = []
    for change in source["receipts"]:
        note = requests[change["ref"]]
        receipts.append({
            "currency": note["currency"], "batch": note["batch"], "action": "paid", **change,
        })
    return {"receipts": receipts}


def pay_confirm(book):
    return {
        "exchange": book.run("pay-export"), "files": [book.run("bank-receipts")["text"]],
        "through": "2026-12-22",
    }


def vendor_statement(book):
    source = book.run("merchant-cycle")
    return {
        "intake": source["intake"], "statement": source["settlement"],
        "sellers": book.data("merchant-cycle")["sellers"], "first": "2026-11-01",
    }


def vendor_invoices(book):
    return {
        "overview": book.run("vendor-statement"),
        "invoices": [
            {"seller": "M019", "invoice": "X1130", "sales": 52400, "payable": 40086},
            {"seller": "M019", "invoice": "X1211", "payable": 8161},
            {"seller": "M021", "invoice": "F1130", "payable": 40000},
            {"seller": "M021", "invoice": "F1130", "payable": 1176},
        ],
    }


def vendor_forms(book):
    return {
        "overview": book.run("vendor-statement"), "reference": "AP1218",
        "copies": ["商户联", "财务联"], "show_source": True,
    }


def vendor_returns(book):
    return {
        "forms": book.run("vendor-forms"), "due": "2026-12-26", "as_of": "2026-12-27",
        "arrivals": [
            {"ref": "AP1218-001", "signed": True, "day": "2026-12-25", "by": "金店长", "amount": 5361},
            {"ref": "AP1218-002", "signed": False, "day": "2026-12-26", "notes": "等银行退汇通知"},
        ],
    }

def folder_pack(book):
    from .samples import take

    source = book.data("transfer-round")["folders"][0]
    return take(source, "machine", "reference", "day", "documents")


def folder_read(book):
    return {"data": book.run("folder-pack")["data"], "originals": True}


def folder_join(book):
    from .samples import take

    forms = []
    for record in book.data("transfer-round")["folders"][:2]:
        form = take(record, "machine", "reference", "day", "documents")
        forms.append({"data": book.jobs["folder-pack"](**form)["data"]})
    return {
        "machine": "ZR-01", "reference": "Z1206", "day": "2026-12-06",
        "folders": forms, "qualify": True, "states": ["ready"],
    }


def counter_links(book):
    entries = []
    for parcel in book.data("transfer-round")["folders"]:
        for doc in parcel["documents"]:
            source = doc["source"]
            for row in source["rows"]:
                entries.append({
                    "machine": parcel["machine"], "store": source["store"],
                    "counter": row["code"], "day": source["business_day"],
                })
    return book.part("counter-links", "transfer-round", requests=entries)


def counter_split(book):
    sheet = book.run("folder-read")["documents"][0]
    rule = book.run("counter-links")["selected"][0]
    return {"source": sheet["rows"][0], "targets": rule["rules"]}


def transfer_sheet(book):
    folder = book.run("folder-read")
    doc = folder["documents"][0]
    data = book.part("transfer-sheet", "transfer-round", reference=doc["ref"], machine=folder["machine"])
    return {**data, "source": {"text": doc["text"]}}


def transfer_book(book):
    data = book.part("transfer-book", "transfer-round")
    data["folders"][0] = {"data": book.run("folder-pack")["data"], "operator": "郑店长"}
    return data


def transfer_check(book):
    return book.part("transfer-check", "transfer-round", report=book.run("transfer-book"))


def transfer_days(book):
    spec = book.data("transfer-round")
    return {"report": book.run("transfer-book"), "commitments": spec["commitments"], "as_of": spec["through"]}


def transfer_opening(book):
    return {"report": book.run("transfer-book"), **book.data("transfer-round")["merchant"]}


def transfer_forms(book):
    return {"report": book.run("transfer-book")}
