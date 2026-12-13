"""库存批次分配、货位波次与不停业盘点。"""

from __future__ import annotations

import ctypes as ct
from dataclasses import dataclass, replace
from datetime import date, datetime
from enum import IntEnum
from typing import Iterable

from .abi import Amount, Quantity, Record, Status, check, entry


class Rule(IntEnum):
    FEFO = 0
    FIFO = 1
    NEAREST = 2


class Condition(IntEnum):
    READY = 0
    INSPECT = 1
    RECALLED = 2
    BLOCKED = 3
    DISPOSAL = 4


class Decision(IntEnum):
    PICKABLE = 0
    NOT_RELEASED = 1
    EXPIRED = 2
    REMAINING_LIFE = 3
    NOT_RECEIVED = 4
    NO_FREE_UNITS = 5
    OTHER_BATCH = 6
    REMAINDER_ONLY = 7
    OTHER_SECTION = 8


class _Lot(Record):
    _fields_ = [
        ("lot_id", ct.c_int32),
        ("section", ct.c_int32),
        ("route", ct.c_int32),
        ("received", ct.c_int32),
        ("expires", ct.c_int32),
        ("status", ct.c_int32),
        ("on_hand", Quantity),
        ("held", Quantity),
        ("own_hold", Quantity),
        ("damaged", Quantity),
        ("pack", Quantity),
        ("unit_cost", Amount),
    ]


class _Request(Record):
    _fields_ = [
        ("as_of", ct.c_int32),
        ("journey", ct.c_int32),
        ("keep_days", ct.c_int32),
        ("rule", ct.c_int32),
        ("lot_id", ct.c_int32),
        ("section", ct.c_int32),
        ("split", ct.c_int32),
        ("partial", ct.c_int32),
        ("need", Quantity),
    ]


class _Result(Record):
    _fields_ = [
        ("lot_id", ct.c_int32),
        ("rank", ct.c_int32),
        ("reason", ct.c_int32),
        ("remaining_days", ct.c_int32),
        ("eligible", Quantity),
        ("usable", Quantity),
        ("picked", Quantity),
        ("released", Quantity),
        ("balance", Quantity),
        ("cost", Amount),
    ]


class _Totals(Record):
    _fields_ = [
        ("physical", Quantity),
        ("eligible", Quantity),
        ("usable", Quantity),
        ("reserved", Quantity),
        ("damaged", Quantity),
        ("blocked", Quantity),
        ("expired", Quantity),
        ("picked", Quantity),
        ("released", Quantity),
        ("shortage", Quantity),
        ("amount", Amount),
        ("touched", ct.c_int32),
        ("earliest", ct.c_int32),
    ]


class _JournalEntry(Record):
    _fields_ = [
        ("occurred", ct.c_int32),
        ("posted", ct.c_int32),
        ("physical", ct.c_int32),
        ("reversal", ct.c_int32),
        ("change", Quantity),
    ]


class _Check(Record):
    _fields_ = [
        ("started", ct.c_int32),
        ("counted", ct.c_int32),
        ("closed", ct.c_int32),
        ("use_scale", ct.c_int32),
        ("opening", Quantity),
        ("submitted", Quantity),
        ("tare", Quantity),
        ("tolerance", Quantity),
        ("cost", Amount),
    ]


class _Variance(Record):
    _fields_ = [
        ("actual", Quantity),
        ("before", Quantity),
        ("during", Quantity),
        ("after", Quantity),
        ("at_count", Quantity),
        ("at_close", Quantity),
        ("difference", Quantity),
        ("change", Quantity),
        ("adjusted", Quantity),
        ("amount", Amount),
        ("posted_late", ct.c_int32),
        ("requires_review", ct.c_int32),
    ]


def _ordinal(day: str | None) -> int:
    return date.fromisoformat(day).toordinal() if day else 0


@dataclass(frozen=True)
class Lot:
    batch: str
    received: str
    on_hand: int
    expires: str | None = None
    section: str = ""
    bin: str = ""
    route: int = 0
    status: str = "ready"
    held: int = 0
    own_hold: int = 0
    damaged: int = 0
    pack: int = 1000
    unit_cost: int = 0

    def native(self, batch_id: int, section_id: int) -> _Lot:
        return _Lot(
            batch_id,
            section_id,
            self.route,
            _ordinal(self.received),
            _ordinal(self.expires),
            Condition[self.status.upper()],
            self.on_hand,
            self.held,
            self.own_hold,
            self.damaged,
            self.pack,
            self.unit_cost,
        )

    def reduced(self, taken: int, released: int) -> Lot:
        return replace(
            self,
            on_hand=self.on_hand - taken,
            held=self.held - released,
            own_hold=self.own_hold - released,
        )


@dataclass(frozen=True)
class Dispatch:
    as_of: str
    need: int
    journey: int = 0
    keep_days: int = 0
    rule: str = "fefo"
    batch: str = ""
    section: str = ""
    split: bool = True
    partial: bool = True

    def native(self, batch_id: int, section_id: int) -> _Request:
        return _Request(
            _ordinal(self.as_of),
            self.journey,
            self.keep_days,
            Rule[self.rule.upper()],
            batch_id,
            section_id,
            int(self.split),
            int(self.partial),
            self.need,
        )


class StockCard:
    """一次只处理一个货号。批号跨货位时共享批号索引、保留各自库位。"""

    def __init__(self, lots: Iterable[Lot]):
        self.lots = list(lots)
        self.batches = {}
        self.sections = {}
        for item in self.lots:
            self.batches.setdefault(item.batch, len(self.batches) + 1)
            self.sections.setdefault(item.section, len(self.sections) + 1)

    def _request(self, request: Dispatch) -> _Request:
        batch_key = self.batches.get(request.batch, -1) if request.batch else 0
        section_key = self.sections.get(request.section, -1) if request.section else 0
        return request.native(batch_key, section_key)

    def issue(self, order: Dispatch, commit: bool = False) -> dict:
        records = [
            item.native(self.batches[item.batch], self.sections[item.section])
            for item in self.lots
        ]
        positions = (_Lot * len(records))(*records)
        request = self._request(order)
        outcome = (_Result * len(records))()
        totals = _Totals()

        allocate = entry(
            "cy_allocate_lots", Status, ct.POINTER(_Request), ct.POINTER(_Lot), ct.c_size_t,
            ct.POINTER(_Result), ct.POINTER(_Totals),
        )
        check(allocate(ct.byref(request), positions, len(positions), outcome, ct.byref(totals)))

        detail = []
        for index, (item, row) in enumerate(zip(self.lots, outcome)):
            data = row.as_dict()
            data.pop("lot_id")
            data.update(
                batch=item.batch,
                bin=item.bin,
                section=item.section,
                route=item.route,
                expires=item.expires,
                reason=Decision(row.reason).name.lower(),
            )
            if commit and row.picked:
                self.lots[index] = item.reduced(row.picked, row.released)
            detail.append(data)

        result = totals.as_dict()
        result["earliest"] = date.fromordinal(totals.earliest).isoformat() if totals.earliest else None
        result["complete"] = totals.shortage == 0
        result["detail"] = detail
        result["pick_list"] = sorted(
            (line for line in detail if line["picked"] > 0), key=lambda line: line["rank"]
        )
        return result

    def balance(self) -> list[dict]:
        return [
            {
                "batch": item.batch,
                "bin": item.bin,
                "on_hand": item.on_hand,
                "held": item.held,
                "free": item.on_hand - item.held - item.damaged,
            }
            for item in self.lots
        ]


def release(lots: list[dict], order: dict) -> dict:
    card = StockCard(Lot(**lot) for lot in lots)
    return card.issue(Dispatch(**order))


class Wave:
    """将门店要货单转成同批出库任务，按拣货路线汇总相同货位。"""

    def __init__(self, cards: dict[str, StockCard]):
        self.cards = cards
        self.shipments = []
        self.stops = {}

    def _add_stops(self, ref: str, sku: str, picks: list[dict]) -> None:
        for row in picks:
            key = (row["route"], row["section"], row["bin"], sku, row["batch"])
            stop = self.stops.setdefault(key, {
                "route": row["route"],
                "section": row["section"],
                "bin": row["bin"],
                "sku": sku,
                "batch": row["batch"],
                "total": 0,
                "targets": [],
            })
            stop["total"] += row["picked"]
            stop["targets"].append({"ref": ref, "qty": row["picked"]})

    def issue(self, ref: str, lines: list[dict], entire: bool = False, **terms) -> dict:
        touched = {}
        detail = []
        amount = 0
        missing = False
        for line in lines:
            sku = line["sku"]
            if sku not in self.cards:
                self.cards[sku] = StockCard([])
            card = self.cards[sku]
            if entire and sku not in touched:
                touched[sku] = list(card.lots)
            overrides = {key: value for key, value in line.items() if key != "sku"}
            request = Dispatch(**{**terms, **overrides})
            delivery = card.issue(request, commit=True)
            detail.append({"sku": sku, **delivery})
            amount += delivery["amount"]
            if not delivery["complete"]:
                missing = True

        if missing and entire:
            for sku, previous in touched.items():
                self.cards[sku].lots = previous
            result = {"ref": ref, "status": "held", "amount": 0, "lines": detail}
        else:
            for shipment in detail:
                self._add_stops(ref, shipment["sku"], shipment["pick_list"])
            status = "partial" if missing else "allocated"
            result = {"ref": ref, "status": status, "amount": amount, "lines": detail}
        self.shipments.append(result)
        return result

    def route(self) -> dict:
        return {
            "shipments": self.shipments,
            "stops": [self.stops[key] for key in sorted(self.stops)],
            "remaining": {sku: card.balance() for sku, card in self.cards.items()},
            "dispatched": sum(order["status"] == "allocated" for order in self.shipments),
            "held": sum(order["status"] == "held" for order in self.shipments),
        }


def dispatch_wave(stock: dict[str, list[dict]], orders: list[dict]) -> dict:
    batch = Wave({
        sku: StockCard(Lot(**item) for item in inventory)
        for sku, inventory in stock.items()
    })
    for item in orders:
        batch.issue(**item)
    return batch.route()


def cycle_count(snapshot: dict, movements: list[dict]) -> dict:
    started = datetime.fromisoformat(snapshot["started"])

    def offset(stamp: str) -> int:
        return int((datetime.fromisoformat(stamp) - started).total_seconds())

    snapshot_row = _Check(
        0,
        offset(snapshot["counted"]),
        offset(snapshot["closed"]),
        int(snapshot.get("use_scale", False)),
        snapshot["opening"],
        snapshot["submitted"],
        snapshot.get("tare", 0),
        snapshot.get("tolerance", 0),
        snapshot.get("cost", 0),
    )
    journal = []
    for entry_data in movements:
        occurred = entry_data["occurred"]
        posted = entry_data.get("posted", occurred)
        journal.append(_JournalEntry(
            offset(occurred),
            offset(posted),
            int(entry_data.get("physical", True)),
            int(entry_data.get("reversal", False)),
            entry_data["change"],
        ))
    events = (_JournalEntry * len(journal))(*journal)
    variance = _Variance()
    reconcile = entry(
        "cy_cycle_count", Status, ct.POINTER(_Check), ct.POINTER(_JournalEntry),
        ct.c_size_t, ct.POINTER(_Variance),
    )
    check(reconcile(ct.byref(snapshot_row), events, len(events), ct.byref(variance)))
    data = variance.as_dict()
    data["requires_review"] = bool(data["requires_review"])
    return data
