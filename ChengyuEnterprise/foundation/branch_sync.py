"""门店日包接收、保留号断点和离线库存流水。"""

from __future__ import annotations

import ctypes as ct
import datetime as dt
import json
from collections import Counter, defaultdict
from dataclasses import dataclass
from enum import IntEnum
from typing import Iterable

from .abi import Amount, Quantity, Record, RegisterError, Status, check, entry
from .devices import reconcile_stock


class _Page(Record):
    _fields_ = [
        ("source", ct.c_int32),
        ("session", ct.c_int32),
        ("content", ct.c_int32),
        ("revision", ct.c_int32),
        ("sequence", ct.c_int64),
        ("clock", ct.c_int64),
    ]


class _Checkpoint(Record):
    _fields_ = [
        ("source", ct.c_int32),
        ("session", ct.c_int32),
        ("confirmed", ct.c_int64),
    ]


class _Decision(Record):
    _fields_ = [
        ("state", ct.c_int32),
        ("position", ct.c_int32),
        ("first_missing", ct.c_int64),
        ("last_missing", ct.c_int64),
        ("confirmed", ct.c_int64),
    ]


class _Opening(Record):
    _fields_ = [
        ("stock_key", ct.c_int32),
        ("branch", ct.c_int32),
        ("units", Quantity),
        ("booked", Quantity),
        ("isolated", Quantity),
        ("transit", Quantity),
        ("unit_cost", Amount),
    ]


class _Event(Record):
    _fields_ = [
        ("stock_key", ct.c_int32),
        ("branch", ct.c_int32),
        ("kind", ct.c_int32),
        ("document", ct.c_int32),
        ("slot", ct.c_int32),
        ("locked", ct.c_int32),
        ("units", Quantity),
        ("unit_cost", Amount),
    ]


class _Effect(Record):
    _fields_ = [
        ("inventory", Quantity),
        ("booking", Quantity),
        ("isolated", Quantity),
        ("in_transit", Quantity),
        ("available", Quantity),
        ("allocated", Quantity),
        ("balance", Quantity),
        ("value", Amount),
        ("unit_cost", Amount),
        ("state", ct.c_int32),
        ("review", ct.c_int32),
    ]


class Action(IntEnum):
    SALE = 1
    RETURN = 2
    STOCK_IN = 3
    STOCK_OUT = 4
    BOOK = 5
    UNBOOK = 6
    PICKUP = 7
    ADJUST = 8
    DAMAGE = 9
    RESTORE = 10
    TRANSFER = 11
    ARRIVAL = 12
    COUNT = 13
    DISCARD = 14


_PAGE_STATE = {
    0: "new",
    1: "ready",
    2: "known",
    3: "repeat",
    4: "future",
    5: "held",
    6: "conflict",
}


_REASON = {
    0: "posted",
    1: "insufficient",
    2: "unmatched",
    3: "already_closed",
    4: "unknown",
    5: "exceeds_balance",
    6: "out_of_range",
    7: "no_dispatch",
}


def _clock(timestamp: str):
    moment = dt.datetime.fromisoformat(timestamp)
    if moment.tzinfo:
        moment = moment.astimezone(dt.timezone.utc).replace(tzinfo=None)
    return (moment - dt.datetime(2000, 1, 1)) // dt.timedelta(microseconds=1)


class Symbols:
    """本次收单使用独立的符号表。单据号、货号和批号保留文本。"""

    def __init__(self):
        self.dictionary = {}

    def __call__(self, *parts) -> int:
        return self.dictionary.setdefault(parts, len(self.dictionary) + 1)


@dataclass(frozen=True)
class Page:
    store: str
    terminal: str
    session: str
    sequence: int
    at: str
    rows: list[dict]
    revision: int = 1
    invoice: str = ""
    clerk: str = ""

    @property
    def key(self):
        return self.store, self.terminal, self.session

    def ref(self):
        return self.invoice or "/".join((*self.key, str(self.sequence)))

    def prepare(self, codes: Symbols) -> _Page:
        identity = json.dumps(self.rows, sort_keys=True, ensure_ascii=False)
        return _Page(
            codes(self.store, self.terminal), codes(self.session), codes(self.invoice, identity),
            self.revision, self.sequence, _clock(self.at),
        )

    def details(self):
        return {
            "store": self.store, "terminal": self.terminal, "session": self.session,
            "sequence": self.sequence, "revision": self.revision, "at": self.at,
            "invoice": self.ref(), "clerk": self.clerk,
        }


@dataclass(frozen=True)
class Checkpoint:
    store: str
    terminal: str
    session: str
    confirmed: int

    @property
    def key(self):
        return self.store, self.terminal, self.session

    def prepare(self, codes: Symbols):
        return _Checkpoint(codes(self.store, self.terminal), codes(self.session), self.confirmed)


def collect_pages(
    pages: list[dict], checkpoints: list[dict] | None = None,
    through: str = "", accept_partial: bool = False,
) -> dict:
    """形成接单顺序与回执。未提交的门店补传页保留原序号。"""
    items = [Page(**page) for page in pages]
    heads = [Checkpoint(**row) for row in checkpoints or ()]
    codes = Symbols()
    batch = (_Page * len(items))(*(page.prepare(codes) for page in items))
    state = (_Checkpoint * len(heads))(*(head.prepare(codes) for head in heads))
    outcomes = (_Decision * len(items))()
    cutoff = _clock(through) if through else 2**63 - 1
    collate = entry(
        "cy_organize_pages", Status, ct.POINTER(_Page), ct.c_size_t,
        ct.POINTER(_Checkpoint), ct.c_size_t, ct.c_int64, ct.c_int32,
        ct.POINTER(_Decision),
    )
    check(collate(batch, len(batch), state, len(state), cutoff, accept_partial, outcomes))

    receipts = []
    gaps = {}
    submitted = []
    held = []
    latest = {head.key: head.confirmed for head in heads}
    for page, outcome in zip(items, outcomes):
        state = _PAGE_STATE[outcome.state]
        event = {
            **page.details(),
            "state": state,
            "position": outcome.position,
            "confirmed": outcome.confirmed,
        }
        receipts.append(event)
        if outcome.first_missing:
            key = page.key, outcome.first_missing
            if key not in gaps:
                gaps[key] = {
                    "store": page.store, "terminal": page.terminal, "session": page.session,
                    "first": outcome.first_missing, "last": outcome.last_missing,
                }
        if state == "ready":
            latest[page.key] = max(latest.get(page.key, 0), outcome.confirmed)
            submitted.append((outcome.position, page))
        elif state in ("held", "conflict", "future"):
            held.append(vars(page))

    accepted = [vars(page) for _, page in sorted(submitted)]
    resume = [vars(Checkpoint(*key, seq)) for key, seq in sorted(latest.items())]
    return {
        "receipts": receipts,
        "accepted": accepted,
        "waiting": held,
        "gaps": list(gaps.values()),
        "checkpoints": resume,
        "counts": dict(Counter(row["state"] for row in receipts)),
    }


@dataclass
class Position:
    store: str
    sku: str
    lot: str = ""
    zone: str = ""
    quantity: int = 0
    booked: int = 0
    isolated: int = 0
    transit: int = 0
    unit_cost: int = 0

    @property
    def key(self):
        return self.store, self.sku, self.lot, self.zone

    @property
    def available(self):
        return max(0, self.quantity - self.booked - self.isolated)

    def native(self, codes: Symbols):
        return _Opening(
            codes(self.sku, self.lot, self.zone), codes(self.store), self.quantity,
            self.booked, self.isolated, self.transit, self.unit_cost,
        )

    def update(self, effect: _Effect):
        self.quantity = effect.balance
        self.booked = effect.allocated
        self.transit += effect.in_transit
        self.isolated += effect.isolated
        self.unit_cost = effect.unit_cost

    def snapshot(self):
        return {
            **vars(self),
            "available": self.available,
            "deficit": max(0, self.booked + self.isolated - self.quantity),
        }


@dataclass(frozen=True)
class Movement:
    store: str
    sku: str
    kind: str
    quantity: int
    ref: str
    at: str
    lot: str = ""
    zone: str = ""
    unit_cost: int = 0
    linked: str = ""
    slot: int = 1
    opening_order: bool = False
    terminal: str = ""
    clerk: str = ""
    note: str = ""

    @property
    def key(self):
        return self.store, self.sku, self.lot, self.zone

    def prepare(self, codes: Symbols):
        return _Event(
            codes(self.sku, self.lot, self.zone), codes(self.store),
            Action[self.kind.upper()], codes(self.linked or self.ref),
            self.slot, self.opening_order, self.quantity, self.unit_cost,
        )

    def audit(self, effect: _Effect):
        return {
            **vars(self),
            "receipt_cost": self.unit_cost,
            **effect.as_dict(),
            "state": _REASON[effect.state],
            "review": bool(effect.review),
        }


def post_stock(movements: list[dict], opening: list[dict] | None = None) -> dict:
    positions = [Position(**row) for row in opening or ()]
    movements = [Movement(**event) for event in movements]
    codes = Symbols()
    cells = (_Opening * len(positions))(*(row.native(codes) for row in positions))
    requests = (_Event * len(movements))(*(event.prepare(codes) for event in movements))
    outcomes = (_Effect * len(requests))()
    apply = entry(
        "cy_branch_post", Status, ct.POINTER(_Opening), ct.c_size_t, ct.POINTER(_Event),
        ct.c_size_t, ct.POINTER(_Effect),
    )
    check(apply(cells, len(cells), requests, len(requests), outcomes))

    positions = {cell.key: cell for cell in positions}
    journal = []
    review = []
    totals = defaultdict(Counter)
    for request, result in zip(movements, outcomes):
        position = positions.setdefault(request.key, Position(*request.key))
        position.update(result)
        posted = request.audit(result)
        journal.append(posted)
        if result.review:
            review.append({
                "store": request.store, "ref": request.ref, "sku": request.sku,
                "quantity": request.quantity, "reason": posted["state"],
                "deficit": max(0, position.booked + position.isolated - position.quantity),
                "available": position.available,
            })
        if not result.state:
            key = request.store, request.kind
            totals[key]["entries"] += 1
            totals[key]["quantity"] += result.inventory
            totals[key]["value"] += result.value
            totals[key]["booked"] += result.booking
            totals[key]["in_transit"] += result.in_transit

    return {
        "journal": journal,
        "closing": [positions[key].snapshot() for key in sorted(positions)],
        "totals": [
            {"store": store, "kind": kind, **summary}
            for (store, kind), summary in sorted(totals.items())
        ],
        "review": review,
        "posted": sum(row["state"] == "posted" for row in journal),
        "rejected": sum(row["state"] != "posted" for row in journal),
    }


def _expand(page: Page) -> Iterable[dict]:
    for line, source in enumerate(page.rows, 1):
        fields = {
            "store": page.store,
            "terminal": page.terminal,
            "clerk": page.clerk,
            "ref": page.ref(),
            "at": page.at,
            "slot": line,
        }
        if source["kind"] == "receive_transfer":
            origin = source["from_store"]
            part = {name: value for name, value in source.items() if name != "from_store"}
            yield {**fields, **part, "store": origin, "kind": "arrival"}
            yield {**fields, **part, "kind": "stock_in"}
        else:
            yield {**fields, **source}


def import_day(
    pages: list[dict], checkpoints: list[dict] | None = None,
    through: str = "", accept_partial: bool = False, opening: list[dict] | None = None,
) -> dict:
    batch = collect_pages(pages, checkpoints, through, accept_partial)
    journal = []
    for page in batch["accepted"]:
        journal.extend(_expand(Page(**page)))
    results = post_stock(journal, opening)
    return {"handover": batch, **results}


def roll_forward(
    days: list[dict], opening: list[dict] | None = None, checkpoints: list[dict] | None = None,
) -> dict:
    pending = []
    stock = opening or []
    progress = checkpoints or []
    results = []
    for day in days:
        pages = pending + day["pages"]
        batch = import_day(
            pages, progress, day.get("through", ""), day.get("accept_partial", False), stock,
        )
        handover = batch["handover"]
        progress = handover["checkpoints"]
        pending = handover["waiting"]
        stock = [
            {name: amount for name, amount in item.items() if name in Position.__annotations__}
            for item in batch["closing"]
        ]
        results.append({
            "day": day.get("day", ""),
            "posted": batch["posted"],
            "rejected": batch["rejected"],
            "review": batch["review"],
            "shipping": handover["counts"],
            "remaining": len(pending),
            "gaps": handover["gaps"],
            "closing": batch["closing"],
        })
    return {
        "days": results,
        "checkpoints": progress,
        "waiting": pending,
        "opening": stock,
    }


def _buckets(rows: Iterable[dict]) -> dict:
    totals = defaultdict(Counter)
    for row in rows:
        key = (
            row["store"], row["sku"],
            row.get("lot", ""), row.get("zone", ""),
        )
        for field in ("quantity", "booked", "isolated", "transit"):
            totals[key][field] += row.get(field, 0)
    return totals


def join_balances(
    baseline: list[dict], local: list[dict], remote: list[dict],
    local_scope: list[str] | None = None, remote_scope: list[str] | None = None,
) -> dict:
    base = _buckets(baseline)
    counter = _buckets(local)
    branch = _buckets(remote)
    local_scope = set(local_scope or ())
    remote_scope = set(remote_scope or ())
    output = []
    disputes = []
    deltas = defaultdict(Counter)
    for key in sorted(set(base) | set(counter) | set(branch)):
        store, sku, lot, zone = key
        original = base[key]
        till = original if local_scope and store not in local_scope else counter[key]
        current = original if remote_scope and store not in remote_scope else branch[key]
        dimensions = {}
        changed = []
        for field in ("booked", "isolated", "transit", "quantity"):
            reserve = 0
            if field == "quantity":
                reserve = max(0, dimensions["booked"]) + max(0, dimensions["isolated"])
            result = reconcile_stock(till[field], current[field], original[field], reserve)
            dimensions[field] = result["merged"]
            if result["conflict"]:
                changed.append(field)
            if field == "quantity":
                dimensions["available"] = result["available"]
                dimensions["local_delta"] = result["local_delta"]
                dimensions["remote_delta"] = result["remote_delta"]
        row = {
            "store": store, "sku": sku, "lot": lot, "zone": zone,
            **dimensions, "conflicts": changed,
        }
        output.append(row)
        if changed:
            disputes.append({
                "store": store, "sku": sku, "lot": lot, "zone": zone,
                "fields": changed,
                "baseline": dict(original), "local": dict(till), "remote": dict(current),
            })
        deltas[store].update(dimensions)
    return {
        "items": output,
        "review": disputes,
        "totals": [{"store": store, **values} for store, values in sorted(deltas.items())],
    }


def prepare_restock(
    branch_result: dict, policies: list[dict], include_transit: bool = True
) -> dict:
    """将已合并的门店结存变成配送中心的缺货清单。"""
    plans = {(line["store"], line["sku"]): line for line in policies}
    totals = defaultdict(Counter)
    summary = []
    for row in branch_result["items"]:
        key = row["store"], row["sku"]
        totals[key]["available"] += row["available"]
        totals[key]["transit"] += row["transit"]
        if row.get("conflicts"):
            totals[key]["review"] += 1
    for key, condition in sorted(plans.items()):
        transit = totals[key]["transit"] if include_transit else 0
        availability = totals[key]["available"] + transit
        if availability > condition["minimum"]:
            continue
        required = max(0, condition["target"] - availability)
        step = condition.get("pack", 1000)
        requested = -(-required // step) * step
        summary.append({
            "store": key[0],
            "sku": key[1],
            "available": totals[key]["available"],
            "transit": transit,
            "pending_review": totals[key]["review"],
            "request": requested,
            "projected": availability + requested,
        })
    return {"requests": summary, "total_quantity": sum(row["request"] for row in summary)}
