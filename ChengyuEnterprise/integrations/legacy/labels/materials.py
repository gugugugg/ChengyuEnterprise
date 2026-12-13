"""耗材结存、按卷成本分摊、机时和下次领料。"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from math import ceil

from foundation.sales_cube import nearest

from .device import Workshop, measure


@dataclass(frozen=True)
class StockCard:
    item: str
    quantity: int
    cost: int
    title: str = ""
    quantity_used: int = 0
    converted: int = 0
    reorder: int = 0
    lead_days: int = 0
    order_size: int = 1
    warehouse: str = ""
    supplier: str = ""

    def estimated(self, used):
        return nearest(self.cost * (self.quantity_used + used), self.quantity) - self.converted

    def proposal(self, remaining, daily, days):
        target = max(self.reorder, daily * (days + self.lead_days))
        missing = max(0, target - remaining)
        packages = ceil(missing / self.order_size) if missing else 0
        return packages, packages * self.order_size, target


class CostAccount:
    def __init__(self, card):
        self.material = card
        self.used = 0
        self.posted = 0
        self.scrap = 0
        self.scrap_value = 0

    def take(self, count=1, damaged=False):
        self.used += count
        current = self.material.estimated(self.used)
        charge = current - self.posted
        self.posted = current
        if damaged:
            self.scrap += count
            self.scrap_value += charge
        return charge

    def report(self, average, days):
        article = self.material
        start = article.quantity - article.quantity_used
        balance = start - self.used
        packs, order, target = article.proposal(balance, average, days)
        return {
            "item": article.item, "title": article.title, "supplier": article.supplier,
            "warehouse": article.warehouse, "opening": start, "quantity": article.quantity,
            "cost": article.cost, "before": article.converted, "used": self.used,
            "charged": self.posted, "scrap": self.scrap, "loss": self.scrap_value,
            "balance": balance, "closing": article.cost - article.converted - self.posted,
            "demand": average, "target": target, "reorder": order, "packs": packs,
            "worth": nearest(order * article.cost, article.quantity),
        }


def timeline(shift):
    for program in shift["terminal"]:
        rows = {}
        for reason, items in (("feed", program["printed"]), ("waste", program["waste"])):
            for record in items:
                rows[reason, record["reel"], record["slot"]] = record
        for event in program["journal"]:
            activity = event["operation"]
            if activity in ("feed", "waste"):
                key = activity, event["reel"], event["position"]
                yield rows[key], activity == "waste"


def material_costs(
    shift: dict, materials: list[dict], bindings: list[dict], daily: dict | None = None,
    coverage: int = 7,
):
    """按每卷起始成本累计分摊，坏签单独计入损耗。纸张和碳带分别按走纸张数核销。"""
    accounts = {row["item"]: CostAccount(StockCard(**row)) for row in materials}
    mapping = {(row["station"], row["serial"]): row["item"] for row in bindings}
    records = []
    unassigned = []
    by_machine = defaultdict(Counter)
    by_job = defaultdict(Counter)
    for event, spoiled in timeline(shift):
        key = event["station"]
        row = {
            "job": event["job"], "serial": event["serial"], "station": key,
            "position": event["slot"], "reel": event["reel"], "ribbon": event["ribbon"],
            "waste": spoiled, "stock": event["stock"], "sku": event["sku"],
        }
        value = 0
        for kind in ("reel", "ribbon"):
            serial = event[kind]
            if not serial:
                continue
            material = mapping.get((key, serial))
            if material not in accounts:
                unassigned.append({
                    "station": key, "kind": kind, "serial": serial, "label": event["serial"],
                    "job": event["job"], "item": material or "",
                })
                continue
            actual = accounts[material].take(1, spoiled)
            row[kind + "_cost"] = actual
            value += actual
        row["cost"] = value
        records.append(row)
        for group in (by_machine[key], by_job[event["job"]]):
            group.update(cost=value, consumed=1)
            if spoiled:
                group.update(loss=value, wasted=1)
            else:
                group.update(produced=1)
    statements = [
        item.report((daily or {}).get(name, 0), coverage) for name, item in sorted(accounts.items())
    ]
    return {
        "transactions": records, "materials": statements, "unassigned": unassigned,
        "orders": [item for item in statements if item["reorder"]],
        "stations": [{"station": key, **values} for key, values in sorted(by_machine.items())],
        "jobs": [{"job": key, **values} for key, values in sorted(by_job.items())],
        "expenses": sum(row["charged"] for row in statements), "loss": sum(row["loss"] for row in statements),
    }


def coverage_plan(
    run: dict, forecast: list[dict], paper: list[dict], printers: list[dict] | None = None,
):
    """把近期新增签和预计补打量换算为整卷纸、预计耗时和走纸米数。"""
    office = Workshop(printers)
    today = Counter()
    for task in run["labels"]:
        today[task["template"]] += 1
    requests = []
    by_stock = defaultdict(Counter)
    shelf = {item["stock"]: item for item in paper}
    for row in forecast:
        layout = row["template"]
        printer = office.printers[row["station"]]
        amount = today[layout]
        extra = row.get("extra", 0)
        batches = row.get("batches", 1)
        share = row.get("share_bp", 10000)
        planned = nearest(amount * share, 10000) * batches + extra
        waste = ceil(planned * row.get("spoil_bp", 0) / 10000)
        waste += row.get("alignment", 0) * batches
        gross = planned + waste
        cuts = ceil(gross / printer.cut_after) if printer.cut_after else 0
        distance = measure(printer.pitch * gross, printer.dpi)
        requests.append({
            "template": layout, "station": printer.code, "stock": printer.paper,
            "sample": amount, "batches": batches, "plan": planned, "extra": extra,
            "waste": waste, "consumption": gross, "metres": round(distance / 1000000, 3),
            "time_ms": printer.duration(gross, cuts), "cuts": cuts,
        })
        by_stock[printer.paper].update(planned=planned, waste=waste, consumption=gross)
    orders = []
    for kind, quantities in sorted(by_stock.items()):
        stock = shelf[kind]
        expected = quantities["consumption"] + stock.get("reserve", 0)
        short = max(0, expected - stock["balance"])
        rolls = ceil(short / stock["per_roll"])
        projected = stock["balance"] + rolls * stock["per_roll"] - quantities["consumption"]
        orders.append({
            "stock": kind, **quantities, "available": stock["balance"], "required": expected,
            "shortage": short, "rolls": rolls, "closing": projected,
            "order_cost": rolls * stock["price"],
        })
    return {"workloads": requests, "orders": orders, "cost": sum(row["order_cost"] for row in orders)}


def machine_time(shift: dict, printers: list[dict] | None = None, labor: dict | None = None):
    """以实际走纸和重启次数复核计件工时，汇总领用纸与废签。"""
    office = Workshop(printers)
    result = []
    for work in shift["terminal"]:
        station = work["status"]["station"]
        device = office.printers[station]
        paper = Counter()
        for stock in work["reels"]:
            paper.update(consumed=stock["consumed"], wasted=stock["waste"], free=stock["free"])
        cut = sum(job["cuts"] for job in work["jobs"])
        starts = sum(job["runs"] for job in work["jobs"])
        count = paper["consumed"] + paper["wasted"]
        drive = device.duration(count, cut, cold=False)
        setup = device.warmup * starts
        rate = (labor or {}).get(station, 0)
        cost = nearest((drive + setup) * rate, 3600000)
        distance = measure(device.pitch * count, device.dpi)
        result.append({
            "station": station, "name": device.name, "jobs": len(work["jobs"]),
            "printed": paper["consumed"], "waste": paper["wasted"], "free": paper["free"],
            "success_bp": nearest(paper["consumed"] * 10000, count) if count else 0,
            "metres": round(distance / 1000000, 4), "starts": starts, "cuts": cut,
            "feed_ms": drive, "setup_ms": setup, "duration_ms": drive + setup, "charge": cost,
        })
    return {
        "stations": result, "charges": sum(item["charge"] for item in result),
        "time_ms": sum(item["duration_ms"] for item in result),
        "longest_ms": max((item["duration_ms"] for item in result), default=0),
    }
