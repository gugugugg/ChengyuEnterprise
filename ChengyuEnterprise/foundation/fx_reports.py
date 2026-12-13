"""外币业务日结单、清算建议和门店交接封套。"""

from __future__ import annotations

from collections import Counter, defaultdict
from typing import Iterable

from integrations.legacy.quote_sheet import edit_rates, read_rates

from .abi import RegisterError
from .cash_fx import counter_cash
from .clearing_fx import clearing_round, clearing_statement, issue_calendar
from .foreign_tender import confirm_channel, currency_shift, translated_invoice
from .forex import Market, factor, money
from .printshop import Printer, stationery
from .receipt import decimal
from .revaluation import aging_report, cash_due, revalue


def _label(text: str, amount: int, code: str, printer: Printer):
    return printer.pair(text, money(amount, code))


def _line(printer: Printer, item: dict, currency: str):
    name = item["sku"] + (" " + item["name"] if item["name"] else "")
    result = printer.fit(name)
    description = decimal(item["qty_milli"], 3, True) + " × " + money(item["unit_price"], currency, False)
    result.extend(printer.pair(description, money(item["net"], currency)))
    if item["discount"]:
        result.extend(_label("  折让", -item["discount"], currency, printer))
    return result


def fx_slip(
    bill: dict, printer: dict | None = None, title: str = "外币收款凭证",
    store_label: str = "", footer: list[str] | None = None, copy: str = "顾客联",
):
    paper = Printer(**(printer or {}))
    local = bill["currency"]
    lines = paper.fit(store_label or bill["store"], "center")
    lines.extend(paper.fit(title, "center"))
    lines.extend(paper.pair(bill["ticket"], copy))
    lines.extend(paper.pair("开单", bill["at"]))
    lines.append(paper.rule())
    for row in bill["lines"]:
        lines.extend(_line(paper, row, local))
    lines.append(paper.rule("="))
    lines.extend(_label("商品价款", bill["gross"], local, paper))
    lines.extend(_label("优惠合计", -bill["discount"], local, paper))
    lines.extend(_label("本币合计", bill["net"], local, paper))
    if bill["tax"]:
        lines.extend(_label("其中税额", bill["tax"], local, paper))
    for part in bill["payments"]:
        lines.append(paper.rule())
        lines.extend(paper.pair(part["label"], part["serial"]))
        lines.extend(_label("  原币实收", part["given"], part["source"], paper))
        if part["source"] != part["target"]:
            from_rate = part["source_rate"]
            to_rate = part["target_rate"]
            lines.extend(paper.pair("  收款报价", f"1 {part['source']} = {from_rate} CNY"))
            if part["target"] != "CNY":
                lines.extend(paper.pair("  记账报价", f"1 {local} = {to_rate} CNY"))
            lines.extend(_label("  本币折合", part["converted"], local, paper))
        if part["change"]:
            lines.extend(_label("  本币找赎", part["change"], local, paper))
    if bill["unpaid"]:
        lines.extend(_label("尚未收款", bill["unpaid"], local, paper))
    if bill["returned"]:
        lines.extend(_label("已办退货", bill["returned"], local, paper))
    for note in footer or ():
        lines.extend(paper.fit(note))
    return {"printer": paper.name, "ticket": bill["ticket"], "lines": paper.emit(lines)}


def fx_credit_slip(note: dict, printer: dict | None = None):
    paper = Printer(**(printer or {}))
    body = paper.fit("外币退货凭证", "center")
    body.extend(paper.pair("退货号", note["ticket"]))
    body.extend(paper.pair("销售号", note["original"]))
    body.extend(paper.pair("登记", note["at"]))
    body.append(paper.rule())
    for row in note["lines"]:
        caption = f"{row['sku']} × {decimal(row['qty_milli'], 3, True)}"
        body.extend(_label(caption, row["amount"], note["currency"], paper))
    body.append(paper.rule("="))
    body.extend(_label("退货合计", note["amount"], note["currency"], paper))
    for line in note["payments"]:
        body.extend(paper.pair(line["serial"], line["channel"]))
        body.extend(paper.pair("  原币退回", line["label"]))
    body.extend(_label("原单剩余", note["balance"], note["currency"], paper))
    body.extend(paper.fit("经办人 __________"))
    return {"ticket": note["ticket"], "printer": paper.name, "lines": paper.emit(body)}


def _amount_fields(code: str, pairs: list[tuple[str, str]], width: int = 11):
    style = "integer" if factor(code) == 1 else "money"
    return [
        {"name": name, "label": label, "width": width, "align": "right",
         "format": style, "aggregate": "sum"}
        for name, label in pairs
    ]


def channel_forms(shift: dict, reference: str, printer: dict | None = None):
    by_currency = defaultdict(list)
    for row in shift["channels"]:
        by_currency[row["store"], row["target"], row["source"]].append(row)
    documents = []
    for (store, local, given), rows in sorted(by_currency.items()):
        columns = [
            {"name": "channel", "label": "方式", "width": 10},
            {"name": "day", "label": "营业日", "width": 10},
            *_amount_fields(given, [("given", "原币")]),
            *_amount_fields(local, [("credited", "折合"), ("fees", "手续费"), ("settle", "结算")]),
        ]
        documents.append(stationery(
            "外币收单日结表", reference, columns, rows,
            printer or {"columns": 80, "rows": 32},
            branch=f"{store} · {given} / {local}", carry=True,
            footer=["收款员 __________  复核人 __________"],
        ))
    return documents


def claim_forms(statement: dict, reference: str, printer: dict | None = None):
    selected = defaultdict(list)
    for item in statement["items"]:
        selected[item["store"], item["kind"], item["currency"]].append(item)
    documents = []
    for (store, kind, source), lines in sorted(selected.items()):
        target = statement["base"]
        columns = [
            {"name": "ref", "label": "单据", "width": 14},
            {"name": "partner", "label": "往来单位", "width": 12},
            *_amount_fields(source, [("open", "原币余额")]),
            *_amount_fields(target, [("carrying", "账面"), ("value", "期末"), ("unrealized", "浮动差额")]),
        ]
        title = "外币应收重估表" if kind == "customer" else "外币应付重估表"
        documents.append(stationery(
            title, reference, columns, lines, printer or {"columns": 80, "rows": 36},
            branch=f"{store} · {source} / {target}", issued=statement["at"],
            footer=["核算 __________  复核 __________"],
        ))
    return documents


def settlement_forms(run: dict, printer: dict | None = None):
    forms = []
    for instruction in run["instructions"]:
        source = instruction["currency"]
        columns = [
            {"name": "ref", "label": "业务单号", "width": 18},
            *_amount_fields(source, [("amount", "清算额"), ("fee", "费用")], 15),
        ]
        description = (
            f"{instruction['payer']} {instruction['from_account']} → "
            f"{instruction['payee']} {instruction['to_account']}"
        )
        forms.append(stationery(
            "中心清算通知", instruction["ref"], columns, instruction["lines"],
            printer or {"columns": 66, "rows": 24},
            branch=description, issued="到期 " + instruction["due"],
            footer=["出账合计 " + money(instruction["outbound"], source), "审核 __________"],
        ))
    return forms


def _branch_stats(shift: dict, invoices: list[dict]):
    translated = {item["ticket"]: item for item in invoices}
    totals = defaultdict(Counter)
    for bill in shift["orders"]:
        key = bill["store"], bill["day"], bill["currency"]
        summary = totals[key]
        summary["invoices"] += 1
        summary["gross"] += bill["gross"]
        summary["discount"] += bill["discount"]
        summary["sales"] += bill["net"]
        summary["credit"] += bill["returned"]
        summary["exposure"] += bill["balance"]
        summary["base_sales"] += translated[bill["ticket"]]["converted"]
        summary["tax"] += bill["tax"]
    return [
        {"store": store, "date": day, "currency": code, **row}
        for (store, day, code), row in sorted(totals.items())
    ]


def _monetary_movements(shift: dict):
    cash = defaultdict(Counter)
    for event in shift["journal"]:
        if event["method"] != "cash":
            continue
        account = cash[event["store"], event["source"]]
        if event["amount"] > 0:
            account["received"] += event["amount"]
        else:
            account["paid"] -= event["amount"]
        if event["change"]:
            cash[event["store"], event["target"]]["change"] += event["change"]
    return [
        {
            "store": store, "currency": code,
            "received": amounts["received"],
            "returned": amounts["paid"],
            "change": amounts["change"],
            "net": amounts["received"] - amounts["paid"] - amounts["change"],
        }
        for (store, code), amounts in sorted(cash.items())
    ]


def retail_close(
    reference: str, as_of: str, channels: list[dict], branches: list[dict],
    events: list[dict], quotes: list[dict] | None = None, feed: dict | None = None,
    collected: list[dict] | None = None, schedule: dict | None = None,
    base: str = "CNY", printer: dict | None = None, roll: dict | None = None,
    cash: list[dict] | None = None,
):
    rows = list(quotes or [])
    if feed:
        imported = read_rates(**feed)
        rows.extend(imported["quotes"])
    else:
        imported = {"quotes": [], "rejected": [], "currencies": {}}

    selected = [item for item in events if item["at"] <= as_of]
    shift = currency_shift(rows, channels, branches, selected, schedule)
    invoices = [translated_invoice(bill, base, rows) for bill in shift["orders"]]
    results = []
    for branch in branches:
        region = branch.get("region", "")
        sign = edit_rates(rows, as_of, region, printer=roll)
        results.append({"store": branch["store"], **sign})
    receipts = [fx_slip(bill, roll) for bill in shift["orders"]]
    credits = [fx_credit_slip(note, roll) for note in shift["credits"]]
    tills = []
    for item in cash or ():
        store = item["store"]
        desk = counter_cash(
            item["opening"], rows, item.get("actions", []),
            as_of, item.get("main", base), item.get("region", ""),
        )
        tills.append({"store": store, **desk})
    return {
        "reference": reference, "base": base, "closed": as_of,
        "import": imported, "boards": results, "shift": shift, "invoices": invoices,
        "branches": _branch_stats(shift, invoices),
        "cash": _monetary_movements(shift), "drawers": tills,
        "receipts": receipts, "returns": credits,
        "forms": channel_forms(shift, reference, printer),
        "review": confirm_channel(shift, collected or []) if collected is not None else None,
    }


def closing_package(
    reference: str, as_of: str, quotes: list[dict],
    offices: list[dict], contracts: list[dict], transfers: list[dict],
    partners: list[dict], events: list[dict], records: list[dict] | None = None,
    base: str = "CNY", holidays: list[str] | None = None,
    printer: dict | None = None, lookahead: int = 14,
):
    claims = revalue(quotes, partners, events, as_of, base)
    run = clearing_round(offices, contracts, quotes, transfers, as_of, holidays)
    schedule = issue_calendar(run, holidays)
    open_items = cash_due(claims, lookahead, holidays=holidays)
    balances = defaultdict(Counter)
    for row in schedule:
        group = balances[row["day"], row["currency"]]
        group["intercompany_in"] += row["in"]
        group["intercompany_out"] += row["out"]
    for item in open_items["daily"]:
        group = balances[item["day"], item["currency"]]
        group["in"] += item["incoming"]
        group["out"] += item["outgoing"]
    calendar = []
    for (day, code), details in sorted(balances.items()):
        incoming = details["in"] + details["intercompany_in"]
        outgoing = details["out"] + details["intercompany_out"]
        calendar.append({
            "day": day, "currency": code,
            "incoming": incoming, "outgoing": outgoing,
            "net": incoming - outgoing, "details": dict(details),
        })
    return {
        "reference": reference,
        "as_of": as_of,
        "base": base,
        "claims": claims,
        "aging": aging_report(claims),
        "clearing": run,
        "settlement": clearing_statement(run, records or []),
        "calendar": calendar,
        "claims_print": claim_forms(claims, reference, printer),
        "settlement_print": settlement_forms(run, printer),
    }
