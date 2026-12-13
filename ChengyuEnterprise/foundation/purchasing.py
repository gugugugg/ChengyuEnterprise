"""补货会签清单。采购人员先按库存卡和报价确定建议量，再按供应商归单。"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date
from typing import Iterable

from .abi import RegisterError
from .forecast import stock_sheet
from .freight import allocate
from .receiving import receive_goods
from .sourcing import Demand, Invitation, Quote


@dataclass(frozen=True)
class Requirement:
    sku: str
    history: list[dict | int]
    stock: dict
    quotes: list[dict]
    terms: dict = field(default_factory=dict)
    priority: int = 0
    family: str = ""
    request: int | None = None

    def propose(self, day: str) -> dict:
        sheet = stock_sheet(day, self.history, self.stock, detail=False)
        requested = self.request if self.request is not None else sheet["suggested"]
        if requested <= 0:
            return {
                "sku": self.sku,
                "plan": sheet,
                "status": "covered",
                "requested": requested,
                "choices": [],
            }
        need = Demand(order_day=day, requested_milli=requested, **self.terms)
        bids = Invitation(Quote.from_document(quote) for quote in self.quotes)
        selection = bids.compare(need)
        supplier = selection["selection"]
        return {
            "sku": self.sku,
            "status": "priced" if supplier else "no_offer",
            "requested": requested,
            "plan": sheet,
            "choices": selection["quotes"],
            "selection": supplier,
        }


class Budget:
    def __init__(
        self,
        limit: int | None = None,
        department: dict[str, int] | None = None,
        supplier: dict[str, int] | None = None,
    ):
        self.limit = limit
        self.department = department or {}
        self.supplier = supplier or {}
        self.committed = 0
        self.department_totals = Counter()
        self.supplier_totals = Counter()

    def permitted(self, family: str, bid: dict) -> str:
        amount = bid["payable"]
        vendor = bid["supplier"]
        if self.limit is not None and self.committed + amount > self.limit:
            return "budget"
        if family in self.department and self.department_totals[family] + amount > self.department[family]:
            return "department_limit"
        if vendor in self.supplier and self.supplier_totals[vendor] + amount > self.supplier[vendor]:
            return "supplier_limit"
        return ""

    def book(self, family: str, bid: dict):
        amount = bid["payable"]
        self.committed += amount
        self.department_totals[family] += amount
        self.supplier_totals[bid["supplier"]] += amount

    def summary(self) -> dict:
        return {
            "limit": self.limit,
            "committed": self.committed,
            "remaining": self.limit - self.committed if self.limit is not None else None,
            "departments": dict(self.department_totals),
            "suppliers": dict(self.supplier_totals),
        }


class Round:
    def __init__(self, at: str, warehouse: str, budget: Budget):
        self.at = at
        self.warehouse = warehouse
        self.budget = budget
        self.recommendations = []
        self.priced = []
        self.blocked = []
        self.orders = []

    def collect(self, requests: Iterable[Requirement]):
        for line in requests:
            row = line.propose(self.at)
            if row["status"] == "priced":
                self.priced.append((line, row))
            elif row["status"] != "covered":
                self.blocked.append({"sku": line.sku, "reason": row["status"]})
            self.recommendations.append(row)

    def _rank(self, pair: tuple[Requirement, dict]) -> tuple:
        line, row = pair
        days = row["plan"]["cover_days"]
        gap = days - line.stock["lead_days"]
        return -line.priority, gap, days, line.sku

    @staticmethod
    def _quotes(requirement: Requirement, row: dict):
        chosen = row["selection"]
        yield chosen
        remaining = [entry for entry in row["choices"] if entry["eligible"] and entry != chosen]

        def rank(entry: dict):
            if requirement.terms.get("preference") == "first_available":
                return entry["promised_day"], entry["effective"], entry["bid_id"]
            return entry["effective"], entry["promised_day"], entry["bid_id"]

        yield from sorted(remaining, key=rank)

    def approve(self):
        grouped = defaultdict(list)
        for requirement, row in sorted(self.priced, key=self._rank):
            unavailable = []
            selected = None
            for option in self._quotes(requirement, row):
                reason = self.budget.permitted(requirement.family, option)
                if not reason:
                    selected = option
                    break
                unavailable.append({"supplier": option["supplier"], "reason": reason})

            if selected is None:
                row["status"] = "held"
                self.blocked.append({
                    "sku": requirement.sku,
                    "reason": "funding",
                    "exceptions": unavailable,
                })
                continue
            self.budget.book(requirement.family, selected)
            row["status"] = "approved"
            row["awarded"] = selected["supplier"]
            contract = requirement.quotes[selected["bid_id"] - 1]
            group = (selected["supplier"], selected["promised_day"], selected["due_day"])
            grouped[group].append({
                "sku": requirement.sku,
                "requested": row["requested"],
                "pack_milli": contract.get("pack_milli", 1000),
                "packs": selected["packs"],
                "bonus": selected["free_packs"],
                "pack_cost": selected["selected_cost"],
                "quantity": selected["delivered_milli"],
                "good": selected["acceptable_milli"],
                "goods": selected["goods"] - selected["off"],
                "tax": selected["tax"],
                "carriage": selected["transport"],
                "deposit": selected["deposit"],
                "payable": selected["payable"],
            })
        for group, lines in sorted(grouped.items()):
            self._combine(group, lines)

    def _combine(self, key: tuple, lines: list[dict]):
        supplier, eta, due = key
        serial = f"{self.warehouse}-{self.at.replace('-', '')}-{len(self.orders) + 1:03}"
        amount = sum(row["payable"] for row in lines)
        for position, item in enumerate(lines, 1):
            item["ref"] = f"{serial}-{position:03}"
        self.orders.append({
            "ref": serial,
            "warehouse": self.warehouse,
            "supplier": supplier,
            "ordered_at": self.at,
            "expected_at": eta,
            "due": due,
            "payable": amount,
            "lines": lines,
        })

    def summary(self):
        return {
            "orders": self.orders,
            "details": self.recommendations,
            "held": self.blocked,
            "funding": self.budget.summary(),
        }


def purchase_round(
    at: str, warehouse: str, requirements: list[dict], budget: dict | None = None
) -> dict:
    meeting = Round(at, warehouse, Budget(**(budget or {})))
    meeting.collect(Requirement(**row) for row in requirements)
    meeting.approve()
    return meeting.summary()


def invoice_review(
    orders: list[dict], receipts: list[dict], invoices: list[dict],
    tolerance: int = 0,
) -> dict:
    """采购、收货、开票逐行匹配，已验收未开票的数量随本次核销后显示。"""
    by_order = {}
    for order in orders:
        for line in order["lines"]:
            by_order[line["ref"]] = (order, line)
    goods = Counter()
    for item in receipts:
        goods[item["purchase"]] += item["qty_milli"]
    invoiced = Counter()
    paid = Counter()
    approved_docs = []
    for invoice in invoices:
        details = []
        qty_by_line = Counter()
        price_by_line = Counter()
        reasons = []
        adjustments = 0
        document_total = 0
        for entry in invoice["lines"]:
            ref = entry["purchase"]
            amount = entry["amount"]
            document_total += amount
            if ref not in by_order:
                reasons.append({"purchase": ref, "reason": "unknown_line"})
                continue
            original, position = by_order[ref]
            quantity = entry["qty_milli"]
            qty_before = invoiced[ref] + qty_by_line[ref]
            qty_after = qty_before + quantity
            expected_quantity = position["quantity"]
            goods_amount = position["goods"]
            allocated_before = (qty_before * goods_amount + expected_quantity // 2) // expected_quantity
            allocated_after = (qty_after * goods_amount + expected_quantity // 2) // expected_quantity
            expected = allocated_after - allocated_before
            difference = amount - expected
            if invoice["supplier"] != original["supplier"]:
                reasons.append({"purchase": ref, "reason": "supplier"})
            if qty_after > min(expected_quantity, goods[ref]):
                reasons.append({"purchase": ref, "reason": "not_received"})
            if abs(difference) > tolerance:
                reasons.append({"purchase": ref, "reason": "amount"})
            qty_by_line[ref] += quantity
            price_by_line[ref] += amount
            adjustments += difference
            details.append({
                "ref": ref,
                "sku": position["sku"],
                "quantity": quantity,
                "expected": expected,
                "invoice": amount,
                "difference": difference,
            })
        if invoice.get("gross", document_total) != document_total:
            reasons.append({"reason": "invoice_total"})
        if not reasons:
            invoiced.update(qty_by_line)
            paid.update(price_by_line)
        approved_docs.append({
            "number": invoice["number"],
            "supplier": invoice["supplier"],
            "status": "held" if reasons else "approved",
            "total": document_total,
            "variance": adjustments,
            "lines": details,
            "exceptions": reasons,
        })
    positions = []
    for ref, (_, line) in by_order.items():
        positions.append({
            "ref": ref,
            "sku": line["sku"],
            "ordered": line["quantity"],
            "received": goods[ref],
            "invoiced": invoiced[ref],
            "unbilled": goods[ref] - invoiced[ref],
            "payable": paid[ref],
            "outstanding": line["goods"] - paid[ref],
        })
    return {"invoices": approved_docs, "lines": positions, "payable": sum(paid.values())}


def dock_costs(
    receiving: dict, logistics: dict[str, dict], expenses: list[dict], tax_credit: bool = False
) -> dict:
    received = receive_goods(**receiving)
    items = []
    for i, receipt in enumerate(received["receipts"], 1):
        item = {
            "ref": f"{receipt['ticket']}/{i}",
            "sku": receipt["sku"],
            "purchase": receipt["net"],
            "tax": receipt["tax"],
            "qty_milli": receipt["qty_milli"],
            "batch": receipt["batch"],
            **logistics.get(receipt["purchase"], {}),
        }
        items.append(item)
    if items:
        valuation = allocate(items, expenses, tax_credit)
    else:
        valuation = {"items": [], "inventory": 0, "held_expenses": expenses}
    return {"receiving": received, "valuation": valuation}
