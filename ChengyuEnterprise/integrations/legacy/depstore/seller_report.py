"""商户往来对账函、分户账、发票核对和签件登记。"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field

from foundation.printshop import stationery
from foundation.receipt import decimal

from .contracts import Seller


NAMES = {
    "goods": "柜款",
    "retention": "保证金",
    "cost": "月租",
    "service": "调整",
    "payment": "转账",
    "return": "退汇",
    "carried": "已付",
    "deduction": "核减",
}


@dataclass
class Folio:
    seller: Seller
    currency: str
    totals: Counter = field(default_factory=Counter)
    activity: list = field(default_factory=list)
    invoices: dict = field(default_factory=dict)
    deposits: list = field(default_factory=list)
    pending: list = field(default_factory=list)
    settled: list = field(default_factory=list)
    fees: list = field(default_factory=list)

    def line(self, day, reference, kind, amount, store="", counter="", source="", note=""):
        self.activity.append({
            "day": day, "ref": reference, "code": kind, "title": NAMES[kind],
            "change": amount, "store": store, "counter": counter, "source": source,
            "memo": note, "credit": max(0, amount), "debit": max(0, -amount),
        })

    def sale(self, item):
        for column in ("sales", "refunds", "net", "fee", "retention", "service", "payable"):
            self.totals[column] += item[column]
        self.totals["counters"] += 1
        if item["variance"]:
            self.totals["adjusted"] += 1
        ref = item["invoice"] or item["sheet"]
        summary = self.invoices.setdefault(ref, Counter())
        summary["reported"] += item["reported_payable"]
        summary["contract"] += item["payable"]
        summary["retention"] += item["retention"]
        summary["commission"] += item["fee"]
        summary["tax"] += item["tax"]
        summary["sales"] += item["net"]
        summary["lines"] += 1

    def charge(self, item):
        self.line(
            item["issued"], item["ref"], item["kind"], item["amount"], item["store"],
            item["counter"], item["source"], item["memo"],
        )
        self.totals["accrual"] += item["amount"]
        self.totals["assessed"] += item["deduction"]
        if item["amount"] < 0:
            self.totals["uncovered"] += item["remaining"]
            self.totals["offset"] += item["offset"]
        if item["deduction"]:
            self.line(
                item["issued"], item["ref"], "deduction", -item["deduction"],
                item["store"], item["counter"], item["source"], "争议处理",
            )

    def obligation(self, item):
        self.totals["balance"] += item["remaining"]
        self.totals["due"] += item["available"]
        self.totals["restricted"] += item["restricted"]
        self.totals["frozen"] += item["frozen"]
        self.totals["overdue"] += item["overdue"]
        if item["carried"]:
            self.line(
                item["issued"], item["ref"], "carried", -item["carried"],
                item["store"], item["counter"], item["source"], "期前核销",
            )
            self.totals["previous"] += item["carried"]
        if item["remaining"]:
            self.pending.append({
                "ref": item["ref"], "kind": item["kind"], "issued": item["issued"],
                "store": item["store"], "counter": item["counter"], "memo": item["memo"],
                "maturity": item["maturity"], "amount": item["amount"],
                "paid": item["paid"], "balance": item["remaining"], "available": item["available"],
                "restricted": item["restricted"], "stage": item["stage"], "delay": item["delay"],
            })
        if item["kind"] == "retention":
            self.totals["deposit_balance"] += item["remaining"]
            self.deposits.append({
                "ref": item["ref"], "store": item["store"], "counter": item["counter"],
                "issued": item["issued"], "maturity": item["maturity"], "amount": item["amount"],
                "paid": item["paid"], "held": item["remaining"], "available": item["available"],
            })

    def assignment(self, row):
        self.line(
            row["date"], row["payment"], "return" if row["original"] else "payment",
            -row["applied"], row["store"], row["counter"], row["order"], row["original"],
        )
        self.settled.append(row)
        self.totals["paid"] += max(0, row["applied"])
        self.totals["returned"] += max(0, -row["applied"])

    def present(self, first):
        history = sorted(self.activity, key=lambda row: row["day"])
        lines = []
        balance = 0
        opening = 0
        credit = 0
        debit = 0
        for row in history:
            balance += row["change"]
            if first and row["day"] < first:
                opening = balance
                continue
            credit += row["credit"]
            debit += row["debit"]
            lines.append({**row, "balance": balance})
        overview = {
            "seller": self.seller.seller, "title": self.seller.title,
            "account": self.seller.account(self.currency), "currency": self.currency,
            "contact": self.seller.contact, "office": self.seller.office,
            "opening": opening, "credit": credit, "debit": debit, "closing": balance,
            "difference": balance - self.totals["balance"] + self.totals["uncovered"],
        }
        for name in (
            "sales", "refunds", "net", "fee", "service", "retention", "payable",
            "counters", "adjusted", "accrual", "assessed", "uncovered", "offset",
            "previous", "paid", "returned", "balance", "restricted", "due",
            "overdue", "frozen", "deposit_balance", "unmatched",
        ):
            overview[name] = self.totals[name]
        return {
            "overview": overview, "journal": lines, "settled": self.settled,
            "deposits": sorted(self.deposits, key=lambda row: row["maturity"]),
            "outstanding": sorted(self.pending, key=lambda row: row["maturity"]),
            "monthly": self.fees,
            "invoices": [
                {"invoice": ref, **data, "difference": data["reported"] - data["contract"]}
                for ref, data in self.invoices.items()
            ],
        }


def merchant_statement(
    intake: dict, statement: dict, sellers: list[dict], first: str = "", selected: list[str] | None = None,
):
    """按收款户和币种生成往来对账函。选择起日时把之前的收付结转成期初。"""
    profiles = {item["seller"]: Seller(**item) for item in sellers}
    books = {}
    for entries, action in (
        (intake["details"], Folio.sale), (intake["history"], Folio.charge),
        (statement["items"], Folio.obligation), (statement["assignments"], Folio.assignment),
    ):
        for item in entries:
            if selected and item["seller"] not in selected:
                continue
            key = item["seller"], item["currency"]
            if key not in books:
                books[key] = Folio(profiles[key[0]], key[1])
            action(books[key], item)
    for notice in intake["month_close"]:
        target = books.get((notice["seller"], notice["currency"]))
        if target:
            target.fees.append(notice)
    for unused in statement["unassigned"]:
        target = books.get((unused["seller"], unused["currency"]))
        if target:
            target.totals["unmatched"] += unused["amount"]
    result = [books[key].present(first) for key in sorted(books)]
    summary = [item["overview"] for item in result]
    control = defaultdict(Counter)
    for merchant in summary:
        for column in ("opening", "credit", "debit", "closing", "overdue", "due", "difference"):
            control[merchant["currency"]][column] += merchant[column]
    return {
        "first": first, "through": statement["as_of"], "summary": summary, "accounts": result,
        "totals": [{"currency": code, **values} for code, values in sorted(control.items())],
    }


def compare_invoices(overview: dict, invoices: list[dict], tolerance: int = 0):
    """核对商户开票的净销售、扣点、留存和应付，允许一张发票分批寄达。"""
    sources = defaultdict(Counter)
    expected = {}
    details = []
    for sheet in overview["accounts"]:
        title = sheet["overview"]
        for row in sheet["invoices"]:
            key = title["seller"], title["currency"], row["invoice"]
            expected[key] = row
    for invoice in invoices:
        key = invoice["seller"], invoice.get("currency", "CNY"), invoice["invoice"]
        values = sources[key]
        factor = -1 if invoice.get("cancel") else 1
        for column in ("sales", "commission", "retention", "tax", "payable"):
            if column in invoice:
                values[column] += factor * invoice[column]
        values["notices"] += 1
    statuses = Counter()
    amounts = defaultdict(Counter)
    for key in sorted(set(sources) | set(expected)):
        invoice = sources.get(key, {})
        account = expected.get(key, {})
        checks = {}
        for column in ("sales", "commission", "retention", "tax", "payable"):
            if column in invoice or column == "payable":
                checks[column] = invoice.get(column, 0) - account.get(
                    "contract" if column == "payable" else column, 0,
                )
        if not invoice:
            state = "awaiting"
        elif not account:
            state = "unassigned"
        elif any(abs(value) > tolerance for value in checks.values()):
            state = "different"
        else:
            state = "matched"
        statuses[state] += 1
        amounts[key[1]][state] += account.get("contract", 0)
        details.append({
            "seller": key[0], "currency": key[1], "invoice": key[2], "state": state,
            "notices": invoice.get("notices", 0), "expected": account.get("contract", 0),
            "reported": invoice.get("payable", 0), "difference": checks["payable"],
            "columns": checks,
        })
    return {
        "through": overview["through"], "statuses": dict(statuses), "details": details,
        "amounts": [{"currency": code, **values} for code, values in sorted(amounts.items())],
    }


def merchant_forms(
    overview: dict, reference: str, printer: dict | None = None,
    copies: list[str] | None = None, show_source: bool = False, footer: list[str] | None = None,
):
    """为每个商户分币种打印往来及应付余额。"""
    fields = [
        {"name": "day", "label": "日期", "width": 5, "format": "date"},
        {"name": "ref", "label": "单号", "width": 16},
        {"name": "counter", "label": "柜台", "width": 10},
        {"name": "title", "label": "项目", "width": 8},
    ]
    pages = []
    for seq, part in enumerate(overview["accounts"], 1):
        card = part["overview"]
        foreign = card["currency"] == "JPY"
        columns = [
            {
                "name": key, "label": heading, "width": 11, "align": "right",
                "format": "integer" if foreign else "money",
                "aggregate": "last" if key == "balance" else "sum", "show_zero": key == "balance",
            }
            for key, heading in (("credit", "应付增加"), ("debit", "冲抵与实付"), ("balance", "结余"))
        ]
        rows = []
        for item in part["journal"]:
            notes = []
            if show_source and item["source"]:
                notes.append("关联 " + item["source"])
            rows.append({**item, "_notes": notes, "_ref": item["ref"]})
        amount = str if foreign else decimal
        ending = [
            f"期初 {amount(card['opening'])}   本期结余 {amount(card['closing'])}   币种 {card['currency']}",
            f"到期可付 {amount(card['due'])}   其余应付 {amount(card['restricted'])}   待扣 {amount(card['uncovered'])}",
            *(footer or ["经办人                       商户确认                       日期"]),
        ]
        number = f"{reference}-{seq:03d}"
        branch = f"{card['seller']}  {card['title']}  {card['currency']}"
        paper = stationery(
            "联营商户往来核对单", number, fields + columns, rows,
            printer=printer or {"columns": 88, "name": "会计室", "rows": 48, "feed": 0},
            copies=copies or ["商户联", "财务联"], carry=True,
            branch=branch, issued="截至 " + overview["through"], footer=ending,
        )
        pages.append({
            **paper, "ref": number, "seller": card["seller"], "currency": card["currency"],
            "closing": card["closing"], "title": card["title"],
        })
    return {
        "forms": pages, "count": len(pages),
        "pages": sum(len(row["pages"]) for row in pages), "bytes": sum(row["bytes"] for row in pages),
    }


def signed_returns(
    forms: dict, arrivals: list[dict], due: str, as_of: str,
):
    """收回签章联，按最后签回的版本登记意见和争议金额。"""
    recent = {}
    rejected = []
    listed = {row["ref"] for row in forms["forms"]}
    for notice in sorted(arrivals, key=lambda row: row["day"]):
        if notice["ref"] not in listed:
            rejected.append(notice)
            continue
        if notice["day"] <= as_of:
            recent[notice["ref"]] = notice
    items = []
    statuses = Counter()
    for form in forms["forms"]:
        notice = recent.get(form["ref"], {})
        signed = notice.get("signed", False)
        value = notice.get("amount")
        diff = value - form["closing"] if value is not None else None
        if not notice:
            state = "late" if as_of > due else "pending"
        elif not signed:
            state = "unsigned"
        elif diff or notice.get("dispute"):
            state = "disputed"
        else:
            state = "confirmed"
        statuses[state] += 1
        items.append({
            "ref": form["ref"], "seller": form["seller"], "title": form["title"],
            "currency": form["currency"], "closing": form["closing"], "state": state,
            "signed": signed, "date": notice.get("day", ""), "reply": value,
            "difference": diff, "contact": notice.get("by", ""), "notes": notice.get("notes", ""),
        })
    return {"due": due, "as_of": as_of, "states": dict(statuses), "details": items, "unlisted": rejected}
