"""柜台、区域中心、会员台和售后回单的统一销售登记。"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import asdict, dataclass
from typing import Iterator

from .abi import RegisterError
from .sales_cube import Receipt, sales_journal


def _sheet(data: dict, *fields) -> dict:
    return {name: data[name] for name in fields if name in data}


@dataclass(frozen=True)
class Window:
    kind: str
    report: dict | list
    store: str = ""
    register: str = ""
    operator: str = ""
    shift: str = ""
    original: str = ""
    currency: str = ""
    source: str = ""
    channel: str = "store"

    def submit(
        self, ref, at, lines, store="", register="", operator="", shift="", currency="",
        channel="", **values
    ) -> Receipt:
        return Receipt(
            ticket=ref, at=at, lines=lines, store=self.store or store,
            register=self.register or register, operator=self.operator or operator,
            currency=self.currency or currency, shift=self.shift or shift,
            source=self.source or self.kind, channel=channel or self.channel,
            **values,
        )


def _cashier(window: Window):
    for sale in window.report:
        if "id" not in sale or "payments" not in sale:
            continue
        yield window.submit(
            sale["id"], sale["created_at"], sale["lines"], store=sale["store"],
            register=sale["register"], operator=sale["operator"],
            tier=str(sale.get("level") or ""),
        )


def _regional(window: Window):
    forms = window.report.get("shift", window.report)
    for action, collection in (("sale", "orders"), ("refund", "credits")):
        for receipt in forms[collection]:
            yield window.submit(
                receipt["ticket"], receipt["at"], receipt["lines"], action=action,
                **_sheet(receipt, "store", "day", "currency", "original", "operator", "member"),
            )


def _club(window: Window):
    sales = {}
    for receipt in window.report["receipts"]:
        ref = receipt["ref"]
        sales[ref] = receipt
        details = []
        for row in receipt["sales"]["lines"]:
            offers = [part["activity"] for part in row.get("campaigns", [])]
            details.append({**row, "campaign": ",".join(offers)})
        yield window.submit(
            ref, receipt["at"], details, store=receipt["store"], member=receipt["member"],
        )
    for credit in window.report.get("returns", []):
        receipt = sales[credit["original"]]
        original = {row["line"]: row for row in receipt["sales"]["lines"]}
        details = []
        for row in credit["lines"]:
            source = original[row["line"]]
            details.append({
                "line": row["line"], "sku": source["sku"], "qty_milli": row["qty_milli"],
                "net": row["refund"], "campaign": ",".join(
                    part["activity"] for part in source.get("campaigns", [])
                ),
            })
        yield window.submit(
            credit["ref"], credit["at"], details, store=credit["store"], member=receipt["member"],
            action="refund", original=credit["original"],
        )


def _returns(window: Window):
    for claim in window.report["claims"]:
        if claim["status"] != "accepted":
            continue
        credit = claim["credit"]
        rows = [
            {
                "line": row["line"], "sku": row["sku"], "qty_milli": row["quantity"],
                "net": row["net"], "tax": row["tax"], "gross": row["gross"],
            }
            for row in credit["lines"]
        ]
        yield window.submit(
            claim["ref"], claim["at"], rows, store=claim["store"],
            action="refund", original=window.original,
        )


def _office(window: Window):
    shifts = {item["ref"]: item for item in window.report["shifts"]}
    for doc in window.report["transactions"]:
        shift = shifts[doc["shift"]]
        kind = doc["substance"]
        if kind not in ("sale", "return", "refund"):
            continue
        yield window.submit(
            doc["ref"], doc["timestamp"], doc["lines"], store=shift["store"],
            register=shift["register"], operator=shift["operator"], shift=shift["ref"],
            action=kind, original=doc.get("original", ""),
        )


ADAPTERS = {
    "post-shift": _cashier,
    "currency-shift": _regional,
    "retail-close": _regional,
    "club-shift": _club,
    "aftercare": _returns,
    "daybook": _office,
}


def documents(sources: list[dict]) -> Iterator[Receipt]:
    """逐岗转换。只有收银小票同时保存了门店全名和收银机号，需以门店档案号接收。"""
    for item in sources:
        window = Window(**item)
        if window.kind not in ADAPTERS:
            raise RegisterError(3, f"未登记的营业单据 {window.kind}")
        yield from ADAPTERS[window.kind](window)


def import_windows(
    sources: list[dict], outlets: list[dict], articles: list[dict],
    quotes: list[dict] | None = None, currency: str = "CNY", rate_at: str = "",
):
    receipts = []
    postings = defaultdict(int)
    for document in documents(sources):
        receipts.append(asdict(document))
        postings[document.source] += 1
    ledger = sales_journal(outlets, articles, receipts, quotes, currency, rate_at)
    return {"counts": dict(postings), "documents": receipts, "journal": ledger}


def tie_out(journal: dict, statements: list[dict], tolerance: int = 0):
    """逐店逐日核对转换结果。柜台端保存原币的销售扣退款和税额。"""
    keys = {}
    expected = defaultdict(lambda: defaultdict(int))
    actual = defaultdict(lambda: defaultdict(int))
    tickets = defaultdict(set)
    returns = defaultdict(set)
    for row in journal["rows"]:
        source = row["native"]
        group = row["day"], row["store"], source["currency"]
        keys[group] = None
        record = expected[group]
        if row["action"] == "sale":
            record["sales"] += source["net"]
            record["tax"] += source["tax"]
            tickets[group].add(row["sequence"])
        else:
            record["refunds"] += source["net"]
            record["tax"] -= source["tax"]
            returns[group].add(row["sequence"])
    for key, data in expected.items():
        data["tickets"] = len(tickets[key])
        data["returns"] = len(returns[key])
        data["net"] = data["sales"] - data["refunds"]
    grouped = defaultdict(list)
    for line in statements:
        group = line["day"], line["store"], line["currency"]
        keys[group] = None
        grouped[group].append(line["ref"])
        data = actual[group]
        fields = _sheet(line, "sales", "refunds", "tax", "returns", "tickets", "net")
        for name, amount in fields.items():
            data[name] += amount
        if "net" not in line:
            data["net"] += line.get("sales", 0) - line.get("refunds", 0)
    summary = []
    differences = []
    for key in keys:
        day, store, currency = key
        row = {"day": day, "store": store, "currency": currency, "references": grouped[key]}
        discrepancies = []
        if key not in actual:
            discrepancies.append("missing_statement")
        if key not in expected:
            discrepancies.append("missing_sales")
        for name, value in actual[key].items():
            delta = value - expected[key][name]
            row[name] = {"expected": expected[key][name], "statement": value, "gap": delta}
            limit = 0 if name in ("tickets", "returns") else tolerance
            if abs(delta) > limit:
                discrepancies.append(name)
        summary.append({**row, "status": "review" if discrepancies else "matched"})
        if discrepancies:
            differences.append({**row, "reasons": discrepancies})
    return {"register": summary, "review": differences, "balanced": not differences}
