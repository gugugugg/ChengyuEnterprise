"""门店不停业盘点。货架按区域封签，初盘、复盘和领班审核分别记账。"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from typing import Iterable

from integrations.legacy.handheld import Reading, receive_stations, tray

from .abi import RegisterError
from .branch_sync import post_stock
from .devices import count_review
from .measures import Packaging
from .receipt import decimal


@dataclass(frozen=True, order=True)
class Slot:
    store: str
    zone: str
    sku: str
    lot: str

    @classmethod
    def from_row(cls, row: dict) -> "Slot":
        return cls(row["store"], row.get("zone", ""), row["sku"], row.get("lot", ""))

    def text(self):
        return " · ".join(value for value in (self.store, self.zone, self.sku, self.lot) if value)

    def room(self):
        return self.store, self.zone


@dataclass
class StockFile:
    slot: Slot
    quantity: int = 0
    booked: int = 0
    isolated: int = 0
    unit_cost: int = 0
    category: str = ""
    name: str = ""
    packaging: dict = field(default_factory=dict)

    @classmethod
    def open(cls, row: dict) -> "StockFile":
        key = Slot.from_row(row)
        record = cls(key)
        for name in ("quantity", "booked", "isolated", "unit_cost", "category", "name", "packaging"):
            if name in row:
                setattr(record, name, row[name])
        return record

    def original(self):
        return {
            **vars(self.slot), "quantity": self.quantity, "booked": self.booked,
            "isolated": self.isolated, "unit_cost": self.unit_cost,
        }

    def describe(self, quantity: int):
        if self.packaging:
            return Packaging(**self.packaging).display(quantity)
        return decimal(quantity, 3, True)


@dataclass
class CounterPass:
    entries: list[Reading] = field(default_factory=list)
    voided: list[Reading] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    loss: int = 0

    def count(self, row: Reading):
        if row.kind == "count":
            self.entries.append(row)
        elif row.kind == "count_void":
            for i in range(len(self.entries) - 1, -1, -1):
                reading = self.entries[i]
                if reading.terminal == row.terminal and reading.quantity == row.quantity:
                    self.voided.append(self.entries.pop(i))
                    return
            self.notes.append(f"未勾销盘点记录 {row.sid}")
        elif row.kind == "waste":
            self.loss += row.quantity
        elif row.kind == "mark":
            self.notes.append(row.name)

    def summary(self):
        return {
            "terminals": sorted({row.terminal for row in self.entries}),
            "count": len(self.entries),
            "quantity": sum(row.quantity for row in self.entries),
            "voided": [row.sid for row in self.voided],
            "entries": [row.sid for row in self.entries],
            "notes": self.notes,
            "last": max((row.at for row in self.entries), default=""),
            "damaged": self.loss,
        }


@dataclass(frozen=True)
class Tolerance:
    category: str
    quantity: int = 0
    percent_bp: int = 0
    amount: int = 0
    second_required: bool = False
    stop_negative: bool = True


@dataclass(frozen=True)
class SignOff:
    store: str
    zone: str
    at: str
    supervisor: str
    absent_zero: bool = False
    scope: tuple[str, ...] = ()
    note: str = ""

    def covers(self, record: StockFile):
        if self.store != record.slot.store or self.zone != record.slot.zone:
            return False
        if self.scope and record.category not in self.scope:
            return False
        return True


@dataclass(frozen=True)
class Approval:
    store: str
    zone: str
    sku: str
    lot: str
    supervisor: str
    decision: str
    at: str
    quantity: int | None = None
    reason: str = ""

    @property
    def key(self):
        return Slot(self.store, self.zone, self.sku, self.lot)


@dataclass
class ShelfAudit:
    stock: StockFile
    first: CounterPass = field(default_factory=CounterPass)
    second: CounterPass = field(default_factory=CounterPass)
    shifts: list[dict] = field(default_factory=list)
    approval: Approval | None = None
    signoff: SignOff | None = None

    def read(self, item: Reading):
        if "second_count" in item.flags:
            self.second.count(item)
        else:
            self.first.count(item)

    def movement(self, event: dict):
        self.shifts.append(event)

    def snapshot(self, stop: str):
        incoming = 0
        outgoing = 0
        reserved = self.stock.booked
        damage = self.stock.isolated
        counted = []
        after = []
        for transfer in sorted(self.shifts, key=lambda move: move["at"]):
            if transfer["at"] > stop:
                after.append(transfer["ref"])
                continue
            units = transfer["quantity"]
            counted.append(transfer["ref"])
            reserved += transfer.get("booked", 0)
            damage += transfer.get("isolated", 0)
            if units >= 0:
                incoming += units
            else:
                outgoing -= units
        return {
            "entering": incoming, "leaving": outgoing,
            "pending": reserved, "damaged": damage,
            "counted": counted, "after": after,
        }

    def excerpt(self, as_of: str, policy: Tolerance) -> dict:
        original = self.stock
        first = self.first.summary()
        second = self.second.summary()
        current = second if second["count"] else first
        state = "second" if second["count"] else "first"
        seal = self.signoff
        if not current["count"]:
            state = "absent"
            if seal and seal.absent_zero:
                state = "zero"
        moment = current["last"] or (seal.at if seal else as_of)
        quantity = current["quantity"]
        if self.approval:
            decision = self.approval.decision
            if decision == "set":
                if self.approval.quantity is None:
                    raise RegisterError(4, "领班指定实数时必须填写实盘数量")
                quantity = self.approval.quantity
                moment = self.approval.at
            elif decision == "first":
                quantity = first["quantity"]
                moment = first["last"]
            elif decision == "second":
                quantity = second["quantity"]
                moment = second["last"]
            elif decision not in ("accept", "rescan", "defer"):
                raise RegisterError(3, f"未登记审核结果 {decision}")
        changes = self.snapshot(moment)
        result = count_review(
            original.quantity, quantity, changes["entering"], changes["leaving"],
            changes["pending"], changes["damaged"] + current["damaged"],
            policy.percent_bp, policy.quantity,
        )
        adjustment = result["adjustment"]
        difference = (abs(adjustment) * original.unit_cost + 500) // 1000
        reasons = []
        if state == "absent":
            reasons.append("not_counted")
        if result["review"]:
            reasons.append("quantity")
        if policy.amount and difference > policy.amount:
            reasons.append("value")
        if policy.second_required and not second["count"]:
            reasons.append("second_pass")
        if second["count"] and first["quantity"] != second["quantity"]:
            reasons.append("counts_differ")
        if result["projected"] < 0 and policy.stop_negative:
            reasons.append("negative_book")
        if result["shortage"]:
            reasons.append("insufficient_reserve")
        if current["notes"]:
            reasons.append("notes")

        stage = "matched" if not reasons else "review"
        if self.approval:
            stage = {
                "rescan": "recount", "defer": "deferred",
            }.get(self.approval.decision, "approved")
        if not seal and stage == "matched":
            stage = "counting"
        return {
            **vars(original.slot),
            "name": original.name,
            "category": original.category,
            "status": stage,
            "reasons": reasons,
            "as_of": moment,
            "method": state,
            "opening": original.quantity,
            "counted": quantity,
            "projected": result["projected"],
            "adjustment": adjustment,
            "cost_difference": difference if adjustment >= 0 else -difference,
            "salable": result["salable"],
            "reserved": changes["pending"],
            "damaged": result["isolated"],
            "shortage": result["shortage"],
            "counted_text": original.describe(quantity),
            "difference_text": original.describe(adjustment),
            "first": first,
            "second": second,
            "movement": changes,
            "approved_by": self.approval.supervisor if self.approval else "",
            "signed_by": seal.supervisor if seal else "",
        }


class CountSession:
    def __init__(
        self, ref: str, as_of: str, stock: list[dict], tolerances: list[dict] | None = None,
    ):
        self.ref = ref
        self.as_of = as_of
        self.shelves = {}
        self.tolerances = {row["category"]: Tolerance(**row) for row in tolerances or ()}
        self.exceptional = []
        self.sealed = {}
        for item in stock:
            original = StockFile.open(item)
            current = self.shelves.get(original.slot)
            if current:
                current.stock.quantity += original.quantity
                current.stock.booked += original.booked
                current.stock.isolated += original.isolated
            else:
                self.shelves[original.slot] = ShelfAudit(original)

    def cell(self, key: Slot, name: str = ""):
        if key not in self.shelves:
            self.shelves[key] = ShelfAudit(StockFile(slot=key, name=name))
        return self.shelves[key]

    def receive(self, rows: Iterable[dict]):
        for source in rows:
            item = Reading(**source)
            if item.at > self.as_of:
                continue
            if item.kind not in {"count", "count_void", "waste", "mark"}:
                self.exceptional.append({"id": item.sid, "reason": "other_document"})
                continue
            shelf = self.cell(Slot(*item.position), item.name)
            shelf.read(item)

    def take_movements(self, shifts: list[dict]):
        for row in shifts:
            if row["at"] <= self.as_of:
                self.cell(Slot.from_row(row)).movement(row)

    def close_zone(self, seals: list[dict]):
        for source in seals:
            seal = SignOff(**source)
            if seal.at <= self.as_of:
                self.sealed[seal.store, seal.zone] = seal
        for key, shelf in self.shelves.items():
            seal = self.sealed.get(key.room())
            if seal and seal.covers(shelf.stock):
                shelf.signoff = seal

    def decide(self, decisions: list[dict]):
        for source in sorted(decisions, key=lambda action: action["at"]):
            approval = Approval(**{"lot": "", **source})
            if approval.at <= self.as_of:
                self.cell(approval.key).approval = approval

    def rows(self):
        policy = self.tolerances.get("", Tolerance(""))
        for key in sorted(self.shelves):
            entry = self.shelves[key]
            selected = self.tolerances.get(entry.stock.category, policy)
            yield entry.excerpt(self.as_of, selected)

    def changes(self, entries: list[dict]):
        for line, row in enumerate(entries, 1):
            if row["status"] not in ("approved", "matched"):
                continue
            source = self.shelves[Slot.from_row(row)].stock
            current = {
                "ref": self.ref, "slot": line,
                "store": row["store"], "zone": row["zone"],
                "sku": row["sku"], "lot": row["lot"],
                "at": self.as_of, "clerk": row["approved_by"] or row["signed_by"],
            }
            if row["adjustment"]:
                yield {**current, "kind": "adjust", "quantity": row["adjustment"]}
            damaged = row["damaged"] - source.isolated
            if damaged:
                yield {
                    **current, "kind": "damage" if damaged > 0 else "restore",
                    "quantity": abs(damaged),
                }

    def summary(self):
        entries = list(self.rows())
        zones = defaultdict(Counter)
        outstanding = []
        for item in entries:
            room = item["store"], item["zone"]
            totals = zones[room]
            totals["lines"] += 1
            if item["status"] in ("review", "recount", "deferred"):
                outstanding.append({
                    "location": Slot.from_row(item).text(),
                    "name": item["name"],
                    "status": item["status"],
                    "reasons": item["reasons"],
                    "difference": item["difference_text"],
                })
                totals["pending"] += 1
            if item["method"] != "absent":
                totals["counted"] += 1
            if item["adjustment"] > 0:
                totals["gain"] += item["cost_difference"]
            elif item["adjustment"] < 0:
                totals["loss"] -= item["cost_difference"]
        return {
            "sheet": self.ref, "as_of": self.as_of,
            "items": entries,
            "zones": [
                {"store": store, "zone": zone, **row}
                for (store, zone), row in sorted(zones.items())
            ],
            "adjustments": list(self.changes(entries)),
            "review": outstanding,
            "exceptions": self.exceptional,
        }


def count_session(
    ref: str, as_of: str, opening: list[dict], batches: list[dict],
    seals: list[dict] | None = None, movements: list[dict] | None = None,
    decisions: list[dict] | None = None, tolerances: list[dict] | None = None,
) -> dict:
    """导入门店多台机器的上传记录，生成待复核及可过账的库存调整表。"""
    data = receive_stations(batches)
    desk = CountSession(ref, as_of, opening, tolerances)
    desk.receive(data["readings"])
    desk.take_movements(movements or [])
    desk.close_zone(seals or [])
    desk.decide(decisions or [])
    return {
        **desk.summary(),
        "terminal_upload": {
            "duplicates": data["duplicates"],
            "missing": data["missing"],
            "accepted": data["accepted"],
        },
    }


def count_and_post(
    ref: str, as_of: str, opening: list[dict], handhelds: list[dict],
    movements: list[dict] | None = None, **session
) -> dict:
    """盘点练习台。按配置下发机身记录、接收、复核并在临时库存中试过账。"""
    batches = [tray(**device) for device in handhelds]
    actions = movements or []
    report = count_session(
        ref, as_of, opening, batches, movements=actions, **session,
    )
    inventory = [StockFile.open(row).original() for row in opening]
    entries = []
    for row in actions:
        if row["at"] > as_of:
            continue
        item = {**vars(Slot.from_row(row)), "at": row["at"], "ref": row["ref"]}
        if row["quantity"]:
            entries.append({**item, "kind": "adjust", "quantity": row["quantity"]})
        if row.get("booked"):
            qty = row["booked"]
            entries.append({
                **item, "kind": "book" if qty > 0 else "unbook",
                "quantity": abs(qty), "opening_order": True,
            })
        if row.get("isolated"):
            qty = row["isolated"]
            entries.append({
                **item, "kind": "damage" if qty > 0 else "restore",
                "quantity": abs(qty),
            })
    result = post_stock(entries + report["adjustments"], inventory)
    return {
        "report": report, "stock": result,
        "reception": [batch["progress"] for batch in batches],
    }
