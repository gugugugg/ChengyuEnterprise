"""签纸班组的派印、领用、撤签和耗材日报。"""

from __future__ import annotations

from collections import Counter, defaultdict

from foundation.printshop import stationery

from .device import assign_stations
from .layout import render_batch
from .materials import machine_time, material_costs
from .program import program_checks, write_programs
from .proof import page_proofs, proof_book
from .routes import walk_route
from .spool import reconcile_shift, spool_shift
from .stock import carton_orders, merge_orders, reduced_orders, shelf_orders, weighed_orders
from .walk import retire_cards, scan_prices, shop_walk


def source_packets(sources):
    operations = {
        "shelf": shelf_orders, "carton": carton_orders, "weighed": weighed_orders, "short": reduced_orders,
    }
    for source in sources:
        if "orders" in source:
            yield source
        else:
            classification = source["kind"]
            values = {key: value for key, value in source.items() if key != "kind"}
            yield operations[classification](**values)


def default_supply(plan: dict):
    result = []
    for line in plan["machines"]:
        code = line["station"]
        initial = {
            "serial": f"{plan['reference']}-{code}",
            "stock": line["stock"], "remaining": line["labels"],
        }
        result.append({"code": code, "reels": [initial]})
    return result


def production_run(
    reference: str, sources: list[dict], order: str = "route", company: str = "",
    printers: list[dict] | None = None, templates: list[dict] | None = None,
    inventory: list[dict] | None = None, preferences: dict | None = None,
    keep_order: bool = True, paper: dict | None = None,
):
    """合并各岗签条申请，分机排印，生成程序、读码抽检和送审样。"""
    orders = list(source_packets(sources))
    merged = merge_orders(reference, orders, order)
    plan = assign_stations(merged, printers, templates, inventory, preferences, keep_order)
    cards = render_batch(merged, plan, printers, templates, company)
    files = write_programs(cards, printers)
    checks = program_checks(files["files"], merged)
    previews = page_proofs(cards, paper)
    summary = {
        "reference": reference, "sources": len(orders), "requests": merged["requests"],
        "requested": merged["total"], "assigned": plan["assigned"], "pending": plan["unassigned"],
        "prepared": cards["prepared"], "warnings": len(cards["attention"]), "files": len(files["files"]),
        "pages": previews["sheets"], "verified": checks["accepted"], "bytes": files["bytes"],
    }
    return {
        "reference": reference, "summary": summary, "orders": orders, "run": merged, "plan": plan,
        "batch": cards, "files": files, "checks": checks, "proof": previews,
    }


def receipt_sheet(
    run: dict, shift: dict, printer: dict | None = None, copies: list[str] | None = None,
):
    """按岗位汇总发签联，签纸损耗及未完成数量分开打印。"""
    selected = {row["serial"]: row for row in run["labels"]}
    grouped = defaultdict(Counter)
    for serial, entry in selected.items():
        key = entry["packet"], entry["ref"]
        grouped[key]["requested"] += 1
    for name, counter in (("printed", "printed"), ("waste", "wasted")):
        for piece in shift[name]:
            tag = selected.get(piece["serial"])
            if tag:
                grouped[tag["packet"], tag["ref"]][counter] += 1
    tables = []
    for packet in run["packets"]:
        reference = packet["reference"]
        source = {row["ref"]: row for row in selected.values() if row["packet"] == reference}
        work = []
        for (original, ref), values in sorted(grouped.items()):
            if original != reference:
                continue
            ticket = source[ref]
            work.append({
                "ref": ref, "sku": ticket["sku"], "name": ticket["name"],
                "shelf": ticket["shelf"] or ticket["data"].get("batch", ""),
                "requested": values["requested"], "printed": values["printed"], "waste": values["wasted"],
                "left": values["requested"] - values["printed"], "_ref": ref,
            })
        if not work:
            continue
        columns = [
            {"name": "ref", "label": "申请号", "width": 16},
            {"name": "sku", "label": "货号", "width": 12},
            {"name": "name", "label": "商品", "width": 18},
            {"name": "shelf", "label": "位置批次", "width": 10},
        ]
        for name, title in (("requested", "申请"), ("printed", "实发"), ("waste", "损耗"), ("left", "待办")):
            columns.append({"name": name, "label": title, "width": 5, "align": "right", "aggregate": "sum"})
        report = stationery(
            "领签单", reference, columns, work, printer or {"columns": 88, "rows": 38},
            copies or ["领用联"], issued=packet["at"].replace("T", " "), branch=packet["store"],
            carry=True, footer=["发签人                       领签人                        日期"],
        )
        tables.append({"packet": reference, "station": packet["store"], "rows": work, **report})
    return {"forms": tables, "count": len(tables), "pages": sum(len(row["pages"]) for row in tables)}


def operator_totals(production: dict, report: dict, resources: dict):
    issued = report["totals"]
    active = production["summary"]
    feed = resources["time_ms"]
    other = resources["longest_ms"]
    jobs = report["jobs"]
    pending = [
        {
            "station": row["station"], "job": row["job"], "next": row["next"],
            "count": row["remaining"], "reason": row["pending"],
        }
        for row in jobs if row["remaining"] and row["state"] != "cancelled"
    ]
    return {
        **active, "produced": issued.get("produced", 0), "damaged": issued.get("damaged", 0),
        "cancelled": issued.get("cancelled_labels", 0), "not_printed": issued.get("waiting_labels", 0),
        "unconfirmed": len(report["unconfirmed"]), "jobs": len(jobs),
        "printed_jobs": sum(row["state"] == "printed" for row in jobs),
        "waiting": pending, "machine_ms": feed, "longest_ms": other,
    }


def label_shift(
    reference: str, sources: list[dict], operator: str, devices: list[dict] | None = None,
    operations: list[dict] | None = None, settings: dict | None = None,
    claims: list[dict] | None = None, receipts: dict | None = None,
    walk: dict | None = None, routes: dict | None = None, test_sales: list[dict] | None = None,
    return_by: str = "", costs: dict | None = None, labor: dict | None = None,
):
    """门店签纸班组联合工作表，含下发、走纸、退签、领取和现场核对。"""
    settings = settings or {}
    work = production_run(reference, sources, **settings)
    shift = spool_shift(
        devices if devices is not None else default_supply(work["plan"]),
        work["files"]["files"], operations, operator, reference,
    )
    result = {
        "production": work, "shift": shift, "book": proof_book(work["proof"]),
        "audit": reconcile_shift(work["run"], shift, claims),
        "receipts": receipt_sheet(work["run"], shift, **receipts or {}),
        "time": machine_time(shift, settings.get("printers"), labor),
    }
    result["summary"] = operator_totals(work, shift, result["time"])
    if costs:
        result["materials"] = material_costs(shift, **costs)
    if walk:
        log = shop_walk(work["run"], shift=shift, **walk)
        result["walk"] = log
        if routes:
            result["routes"] = walk_route(log, **routes)
        if test_sales:
            result["sales"] = scan_prices(log, test_sales)
        if return_by:
            result["recalls"] = retire_cards(log, walk["as_of"], return_by)
    return result
