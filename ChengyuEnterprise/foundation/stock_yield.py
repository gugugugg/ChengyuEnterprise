"""把销售明细、采购到货和店存批次合并为商品部的周转表。"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta

from .abi import RegisterError
from .forecast import stock_sheet
from .sales_cube import nearest, ratio
from .sales_plan import dates
from .stock import Lot, release


@dataclass(frozen=True)
class RangeItem:
    store: str
    sku: str
    price: int
    name: str = ""
    department: str = ""
    supplier: str = ""
    rule: str = "fefo"
    unit: str = "件"
    terms: dict = field(default_factory=dict)
    active: str = ""
    discontinued: str = ""
    minimum: int = 0

    @property
    def key(self):
        return self.store, self.sku

    def on_sale(self, stamp: str):
        return (not self.active or stamp >= self.active) and (
            not self.discontinued or stamp <= self.discontinued
        )

    def labels(self):
        return {
            "store": self.store, "sku": self.sku, "name": self.name,
            "department": self.department, "supplier": self.supplier, "unit": self.unit,
        }


@dataclass
class Layer:
    batch: str
    received: str
    on_hand: int
    unit_cost: int
    expires: str = ""
    bin: str = ""
    held: int = 0
    damaged: int = 0
    status: str = "ready"
    warehouse: str = ""
    source: str = ""

    @property
    def balance(self):
        return nearest(self.unit_cost * self.on_hand, 1000)

    @property
    def available(self):
        return max(0, self.on_hand - self.held - self.damaged)

    def as_lot(self):
        return asdict(Lot(
            self.batch, self.received, self.on_hand, self.expires or None,
            self.warehouse, self.bin, status=self.status, held=self.held, damaged=self.damaged,
            unit_cost=self.unit_cost,
        ))

    def summary(self, today: str):
        day = date.fromisoformat(today)
        age = (day - date.fromisoformat(self.received)).days
        days = (date.fromisoformat(self.expires) - day).days + 1 if self.expires else None
        eligible = self.status == "ready" and (days is None or days > 0)
        return {
            **asdict(self), "age": age, "days": days,
            "value": self.balance, "available": self.available if eligible else 0,
        }


@dataclass(frozen=True)
class Event:
    store: str
    sku: str
    ref: str
    day: str
    kind: str
    quantity: int
    unit_cost: int = 0
    batch: str = ""
    expires: str = ""
    bin: str = ""
    amount: int = 0
    booked_cost: int = 0
    time: str = ""
    original: str = ""
    line: int = 0
    settled: bool = False

    @property
    def key(self):
        return self.store, self.sku

    @property
    def order(self):
        return self.day, self.time, self.line

    @classmethod
    def journal(cls, row: dict):
        credit = row["action"] != "sale"
        return cls(
            row["store"], row["sku"], row["ticket"], row["day"], "credit" if credit else "sale",
            abs(row["quantity"]), amount=row["net"], booked_cost=row["cost"],
            time=row["at"][11:19], original=row["original"], line=row["line"],
            settled=row["has_cost"],
        )


class StoreShelf:
    def __init__(self, item: RangeItem):
        self.item = item
        self.layers = {}
        self.turnover = Counter()
        self.valuation = []
        self.history = []
        self.days = []
        self.review = []
        self.sales = defaultdict(list)
        self.start = {}

    def add_lot(self, parcel: Layer):
        key = parcel.batch, parcel.bin
        existing = self.layers.get(key)
        if existing is None:
            self.layers[key] = parcel
            return
        value = existing.balance + parcel.balance
        existing.on_hand += parcel.on_hand
        existing.damaged += parcel.damaged
        existing.held += parcel.held
        if existing.on_hand:
            existing.unit_cost = nearest(value * 1000, existing.on_hand)

    def opening(self):
        self.start = {
            "quantity": sum(layer.on_hand for layer in self.layers.values()),
            "value": sum(layer.balance for layer in self.layers.values()),
        }

    def receive(self, move: Event):
        layer = Layer(
            move.batch or move.ref, move.day, move.quantity,
            move.unit_cost, move.expires, move.bin, source=move.ref,
        )
        self.add_lot(layer)
        return {"quantity": move.quantity, "value": layer.balance, "batch": layer.batch}

    def return_goods(self, move: Event):
        remaining = move.quantity
        returned = []
        sold = self.sales[move.original, move.line]
        restored = 0
        for piece in reversed(sold):
            take = min(remaining, piece["out"])
            if not take:
                continue
            original = self.layers[piece["batch"], piece["bin"]]
            before = original.balance
            original.on_hand += take
            restored += original.balance - before
            remaining -= take
            piece["out"] -= take
            returned.append({"batch": original.batch, "quantity": take})
            if not remaining:
                break
        if remaining:
            name = move.batch or ("退-" + move.ref)
            unit = move.unit_cost or nearest(abs(move.booked_cost) * 1000, move.quantity)
            layer = Layer(name, move.day, remaining, unit, move.expires, move.bin, source=move.ref)
            self.add_lot(layer)
            restored += layer.balance
            returned.append({"batch": name, "quantity": remaining})
        return {"quantity": move.quantity, "value": restored, "details": returned}

    def pick(self, move: Event):
        if self.layers:
            dispatch = release(
                [layer.as_lot() for layer in self.layers.values()],
                {"as_of": move.day, "need": move.quantity, "batch": move.batch, "rule": self.item.rule},
            )
        else:
            dispatch = {"pick_list": [], "shortage": move.quantity, "picked": 0}
        if dispatch["shortage"]:
            self.review.append({
                **self.item.labels(), "ref": move.ref, "day": move.day,
                "reason": "shortage", "shortage": dispatch["shortage"],
            })
        expense = 0
        details = []
        for line in dispatch["pick_list"]:
            source = self.layers[line["batch"], line["bin"]]
            before = source.balance
            source.on_hand -= line["picked"]
            amount = before - source.balance
            expense += amount
            details.append({
                "batch": source.batch, "bin": source.bin, "quantity": line["picked"], "cost": amount,
            })
            if move.kind == "sale":
                self.sales[move.ref, move.line].append({
                    "batch": source.batch, "bin": source.bin, "out": line["picked"],
                })
        return {"quantity": -dispatch["picked"], "value": -expense, "details": details}

    def operate(self, event: Event, totals: Counter):
        if event.kind in {"arrival", "transfer_in", "surplus"}:
            result = self.receive(event)
        elif event.kind in {"sale", "transfer_out", "shrink"}:
            result = self.pick(event)
        elif event.kind == "credit":
            result = self.return_goods(event)
        else:
            raise RegisterError(3, f"周转表中未登记 {event.kind}")
        totals[event.kind] += abs(result["quantity"])
        totals[event.kind + "_value"] += abs(result["value"])
        if event.kind in {"sale", "credit"}:
            totals["net"] += event.amount
            totals["cost"] -= result["value"]
            totals["margin"] += event.amount + result["value"]
            if event.settled:
                totals["difference"] += event.booked_cost + result["value"]
        self.valuation.append({
            "day": event.day, "sku": event.sku, "store": event.store,
            "kind": event.kind, "ref": event.ref, "line": event.line, **result,
        })

    def close(self, day: str, operations: list[Event], trading: bool):
        movement = Counter()
        for item in operations:
            self.operate(item, movement)
        self.turnover.update(movement)
        final = [layer.summary(day) for layer in self.layers.values()]
        available = sum(item["available"] for item in final)
        value = sum(item["value"] for item in final)
        quantity = sum(item["on_hand"] for item in final)
        usable = trading and self.item.on_sale(day)
        if usable:
            self.history.append(max(0, movement["sale"] - movement["credit"]))
            self.turnover["open_days"] += 1
            self.turnover["empty_days"] += available == 0
            self.turnover["low_days"] += available < self.item.minimum
        self.days.append({
            **self.item.labels(), "day": day, "trading": usable, "available": available,
            "closing": quantity, "value": value, "movements": dict(movement),
        })

    def yield_statement(self):
        end = self.days[-1]
        day_count = len(self.days)
        values = [day["value"] for day in self.days]
        average = nearest(sum(values), day_count)
        moved = self.turnover
        supply = self.start["quantity"] + moved["arrival"] + moved["transfer_in"]
        sales = moved["sale"] - moved["credit"]
        return {
            **self.item.labels(), **self.turnover,
            "opening": self.start["quantity"], "opening_value": self.start["value"],
            "closing": end["closing"], "closing_value": end["value"],
            "available": end["available"], "average_inventory": average,
            "sold": sales, "supply": supply, "sold_bp": ratio(sales, supply),
            "turns_milli": ratio(moved["cost"], average, 1000),
            "cover_milli": ratio(end["available"] * moved["open_days"], sales, 1000),
            "holding_milli": ratio(average * day_count, moved["cost"], 1000),
            "gmroi_bp": ratio(moved["margin"], average),
            "return_bp": ratio(moved["credit"], moved["sale"]),
            "outage_bp": ratio(moved["empty_days"], moved["open_days"]),
            "active_days": moved["open_days"], "history": self.history,
            "price": self.item.price,
        }

    def order(self):
        if not self.history or not self.item.terms:
            return None
        final = self.days[-1]
        next_day = (date.fromisoformat(final["day"]) + timedelta(days=1)).isoformat()
        if not self.item.on_sale(next_day):
            return None
        terms = {**self.item.terms, "on_hand": final["available"]}
        sheet = stock_sheet(next_day, self.history, terms)
        return {
            **self.item.labels(), "start": next_day,
            "suggested": sheet["suggested"], "arrives": sheet["arrival"],
            "cover": sheet["cover_days"], "detail": sheet,
        }

    def remaining(self):
        end = self.days[-1]["day"]
        return [
            {**self.item.labels(), **layer.summary(end)}
            for layer in self.layers.values() if layer.on_hand
        ]


def turnover_book(
    since: str, through: str, assortment: list[dict], opening: list[dict],
    rows: list[dict], changes: list[dict] | None = None, closures: list[dict] | None = None,
    detail: bool = True,
):
    """店货号为核算单位，日期含首尾，使用柜台营业日。批次成本取到货或接收值。"""
    shelves = {}
    ignored = []
    for profile in assortment:
        item = RangeItem(**profile)
        shelves[item.key] = StoreShelf(item)
    for batch in opening:
        data = dict(batch)
        key = data.pop("store"), data.pop("sku")
        shelves[key].add_lot(Layer(**data))
    for desk in shelves.values():
        desk.opening()
    flow = defaultdict(list)
    operations = [Event(**source) for source in changes or []]
    operations.extend(Event.journal(row) for row in rows if not row["gift"] or row["quantity"])
    for operation in sorted(operations, key=lambda e: e.order):
        if operation.key not in shelves or not since <= operation.day <= through:
            ignored.append({
                "ref": operation.ref, "store": operation.store, "sku": operation.sku,
                "day": operation.day, "reason": "assortment" if operation.key not in shelves else "period",
            })
            continue
        flow[operation.key, operation.day].append(operation)
    closed = {(record["store"], record["day"]) for record in closures or []}
    for day in dates(since, through):
        stamp = day.isoformat()
        for key, desk in shelves.items():
            desk.close(stamp, flow[key, stamp], (desk.item.store, stamp) not in closed)
    items = [desk.yield_statement() for desk in shelves.values()]
    recommendations = [desk.order() for desk in shelves.values()]
    return {
        "since": since, "through": through, "items": items,
        "replenishment": [item for item in recommendations if item],
        "layers": [row for desk in shelves.values() for row in desk.remaining()],
        "days": [row for desk in shelves.values() for row in desk.days] if detail else [],
        "valuation": [row for desk in shelves.values() for row in desk.valuation] if detail else [],
        "review": [row for desk in shelves.values() for row in desk.review], "ignored": ignored,
    }


@dataclass(frozen=True)
class Markdown:
    days: int
    discount_bp: int
    uplift_bp: int = 0
    limit_milli: int = 0
    label: str = ""


def _suggest(
    sale: dict, row: dict, policy: list[Markdown], prior: int,
    keep: int, horizon: int, floor_bp: int,
):
    offered = row["available"]
    allowed = row["days"]
    remaining = horizon if allowed is None else max(0, min(horizon, allowed - keep))
    expected = max(0, sale["sold"]) * remaining // (sale["active_days"] or 1)
    normal = max(0, expected - prior)
    excess = max(0, offered - normal)
    scenarios = []
    for band in policy:
        if not allowed or allowed > band.days:
            continue
        price = nearest(sale["price"] * (10000 - band.discount_bp), 10000)
        lowest = nearest(row["unit_cost"] * (10000 + floor_bp), 10000)
        if price < lowest:
            continue
        demand = max(0, expected * (10000 + band.uplift_bp) // 10000 - prior)
        suggested = min(offered, demand, band.limit_milli or offered)
        gross = nearest(price * suggested, 1000)
        at_cost = nearest(row["unit_cost"] * suggested, 1000)
        discard = nearest(row["unit_cost"] * (offered - suggested), 1000)
        scenarios.append({
            "label": band.label, "price": price, "qty": suggested, "discount_bp": band.discount_bp,
            "gross": gross, "cost": at_cost, "margin": gross - at_cost,
            "estimated_loss": discard, "contribution": gross - at_cost - discard,
        })
    candidates = sorted(scenarios, key=lambda item: (-item["contribution"], item["discount_bp"]))
    return {
        "store": row["store"], "sku": row["sku"], "batch": row["batch"], "expires": row["expires"],
        "remaining": remaining, "available": offered, "ahead": prior, "normal": normal, "excess": excess,
        "recommended": candidates[0] if candidates else None, "scenarios": candidates,
    }


def markdown_round(
    book: dict, bands: list[dict], horizon: int = 21, keep_days: int = 0,
    floor_bp: int = 0, all_layers: bool = False,
):
    """按到期先后扣减常规需求，比较价签促销和售后剩余商品的合计贡献。"""
    policies = [Markdown(**record) for record in bands]
    stock = {(row["store"], row["sku"]): row for row in book["items"]}
    queue = sorted(book["layers"], key=lambda row: (row["expires"] or "9999", row["received"]))
    reserved = Counter()
    proposals = []
    warnings = []
    for layer in queue:
        key = layer["store"], layer["sku"]
        sale = stock[key]
        if layer["days"] is not None and layer["days"] <= keep_days:
            warnings.append({
                "store": key[0], "sku": key[1], "batch": layer["batch"],
                "expires": layer["expires"], "quantity": layer["on_hand"], "status": "withdraw",
            })
            continue
        recommendation = _suggest(sale, layer, policies, reserved[key], keep_days, horizon, floor_bp)
        reserved[key] += layer["available"]
        if recommendation["excess"] or all_layers:
            proposals.append(recommendation)
    return {
        "as_of": book["through"], "decisions": proposals, "withdraw": warnings,
        "value": sum((row["recommended"] or {}).get("gross", 0) for row in proposals),
    }
