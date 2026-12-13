"""仓储货位建议、分层装板及收货队列。尺寸以毫米计，重量以克计。"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from itertools import permutations
from typing import Iterable


@dataclass(frozen=True, order=True)
class Shell:
    length: int
    width: int
    height: int

    @property
    def volume(self) -> int:
        return self.length * self.width * self.height

    @property
    def floor(self) -> int:
        return self.length * self.width

    def poses(self, upright: bool, rotate: bool) -> list[Shell]:
        if not rotate:
            return [self]
        if upright:
            choices = [self, Shell(self.width, self.length, self.height)]
        else:
            sides = (self.length, self.width, self.height)
            choices = [Shell(*pose) for pose in permutations(sides)]
        return list(dict.fromkeys(choices))


@dataclass(frozen=True)
class Carton:
    sku: str
    shape: Shell
    gross: int
    max_stack: int = 0
    above_max: int = 0
    upright: bool = True
    rotate: bool = True
    temp_low: int | None = None
    temp_high: int | None = None
    family: str = ""
    dedicated: bool = False
    pick_face: bool = False

    @classmethod
    def parse(cls, record: dict) -> Carton:
        return cls(**{**record, "shape": Shell(**record["shape"])})

    def levels(self, height: int, pose: Shell) -> int:
        by_height = height // pose.height
        limit = min(by_height, self.max_stack) if self.max_stack else by_height
        if self.above_max:
            limit = min(limit, 1 + self.above_max // self.gross)
        return limit


@dataclass(frozen=True)
class Strip:
    pose: Shell
    count: int
    boxes: int
    axis: str

    @property
    def qty(self):
        return self.count * self.boxes

    def report(self) -> dict:
        return {
            "axis": self.axis,
            "runs": self.count,
            "across": self.boxes,
            "length": self.pose.length,
            "width": self.pose.width,
            "height": self.pose.height,
        }


@dataclass(frozen=True)
class Layout:
    strips: tuple[Strip, ...]
    layers: int
    space: Shell
    weight_limit: int
    gross: int

    @property
    def boxes(self) -> int:
        return sum(strip.qty for strip in self.strips)

    @property
    def capacity(self) -> int:
        return min(self.boxes * self.layers, self.weight_limit // self.gross)

    @property
    def loss(self) -> int:
        return self.space.floor - sum(strip.qty * strip.pose.floor for strip in self.strips)

    def description(self, count: int | None = None) -> dict:
        packed = self.capacity if count is None else min(count, self.capacity)
        rows = (packed + self.boxes - 1) // self.boxes if self.boxes else 0
        return {
            "layout": [strip.report() for strip in self.strips],
            "layers": self.layers,
            "per_layer": self.boxes,
            "capacity": self.capacity,
            "loaded": packed,
            "used_layers": rows,
            "unfilled_last_layer": rows * self.boxes - packed,
            "unused_mm2": self.loss,
            "weight": packed * self.gross,
        }


def candidates(item: Carton, area: Shell, limit: int) -> Iterable[Layout]:
    """同一层只允许混排等高的两种朝向，便于叉车整层搬移。"""
    seen = set()
    for pose in item.shape.poses(item.upright, item.rotate):
        layers = item.levels(area.height, pose)
        if not layers:
            continue
        key = (pose.height, min(pose.length, pose.width), max(pose.length, pose.width))
        if key in seen:
            continue
        seen.add(key)
        turn = Shell(pose.width, pose.length, pose.height)
        for dim in ("x", "y"):
            if dim == "x":
                long, short = area.length, area.width
                front, side = pose.length, pose.width
            else:
                long, short = area.width, area.length
                front, side = pose.width, pose.length
            across = long // front
            cross = long // side
            max_count = short // side
            for n in range(max_count + 1):
                other = (short - n * side) // front if item.rotate else 0
                strips = []
                if n and across:
                    strips.append(Strip(pose, n, across, dim))
                if other and cross:
                    strips.append(Strip(turn, other, cross, dim))
                if strips:
                    yield Layout(tuple(strips), layers, area, limit, item.gross)


def best_layer(item: Carton, area: Shell, weight: int) -> Layout:
    def rank(plan: Layout):
        return plan.capacity, -len(plan.strips), -plan.loss, plan.boxes

    blank = Layout((), 0, area, weight, item.gross)
    return max(candidates(item, area, weight), key=rank, default=blank)


def plan_pallet(
    carton: dict,
    platform: dict,
    quantity: int,
    gross_limit: int,
    board_height: int = 0,
    board_weight: int = 0,
    clearance: int = 0,
) -> dict:
    item = Carton.parse(carton)
    outer = Shell(**platform)
    inner = Shell(
        outer.length - 2 * clearance,
        outer.width - 2 * clearance,
        outer.height - board_height,
    )
    layout = best_layer(item, inner, gross_limit - board_weight)
    if not layout.capacity:
        return {"fit": False, "remaining": quantity}
    full, remainder = divmod(quantity, layout.capacity)
    boards = full + int(bool(remainder))
    return {
        "fit": True,
        "pallets": boards,
        "full_pallets": full,
        "full": layout.description(),
        "last": layout.description(remainder) if remainder else None,
        "freight_weight": boards * board_weight + quantity * item.gross,
        "gross_per_full": layout.capacity * item.gross + board_weight,
    }


@dataclass
class Bin:
    code: str
    shape: Shell
    load: int
    area: str
    route: int
    pick: bool = False
    status: str = "open"
    fixed: str = ""
    allowed: tuple[str, ...] = ()
    low: int | None = None
    high: int | None = None
    block_mixing: bool = False
    occupancy: dict[str, int] = field(default_factory=dict)
    batches: dict[str, int] = field(default_factory=dict)
    used_mm3: int = 0
    used_weight: int = 0
    scheduled_weight: int = 0
    scheduled_mm3: int = 0

    @classmethod
    def parse(cls, row: dict) -> Bin:
        return cls(**{
            **row,
            "shape": Shell(**row["shape"]),
            "occupancy": dict(row.get("occupancy", {})),
            "batches": dict(row.get("batches", {})),
        })

    def weight_left(self) -> int:
        return max(0, self.load - self.used_weight - self.scheduled_weight)

    def volume_left(self) -> int:
        return max(0, self.shape.volume - self.used_mm3 - self.scheduled_mm3)

    def suitable(self, shipment: Incoming) -> str | None:
        item = shipment.item
        if self.status != "open":
            return "closed"
        if shipment.area and shipment.area != self.area:
            return "area"
        if self.fixed and self.fixed != item.sku:
            return "fixed"
        if self.allowed and item.family not in self.allowed:
            return "family"
        if item.dedicated and any(sku != item.sku for sku in self.occupancy):
            return "dedicated"
        if self.block_mixing and self.batches and shipment.batch not in self.batches:
            return "lot"
        if item.temp_low is not None and (self.low is None or self.low < item.temp_low):
            return "too_cold"
        if item.temp_high is not None and (self.high is None or self.high > item.temp_high):
            return "too_warm"
        if self.weight_left() < item.gross:
            return "weight"
        if self.volume_left() < item.shape.volume:
            return "cube"
        return None

    def accept(self, shipment: Incoming, cartons: int) -> None:
        item = shipment.item
        self.used_mm3 += cartons * item.shape.volume
        self.used_weight += cartons * item.gross
        self.occupancy[item.sku] = self.occupancy.get(item.sku, 0) + cartons
        if shipment.batch:
            self.batches[shipment.batch] = self.batches.get(shipment.batch, 0) + cartons

    def describe(self) -> dict:
        return {
            "code": self.code,
            "weight_left": self.weight_left(),
            "volume_left": self.volume_left(),
            "occupancy": dict(self.occupancy),
            "batches": dict(self.batches),
        }


@dataclass(frozen=True)
class Incoming:
    item: Carton
    quantity: int
    batch: str = ""
    area: str = ""
    one_bin: bool = False
    ticket: str = ""


@dataclass(frozen=True)
class Choice:
    slot: Bin
    quantity: int
    close_to_pick: bool
    same: bool
    designated: bool

    def rank(self, needed: int) -> tuple:
        complete = self.quantity >= needed
        leftover = abs(needed - self.quantity)
        return (
            not self.designated,
            not self.same,
            not self.close_to_pick,
            not complete,
            leftover,
            self.slot.route,
            self.slot.code,
        )


class Floor:
    def __init__(self, slots: Iterable[Bin]):
        self.slots = list(slots)
        self.moves = []

    def options(self, shipment: Incoming) -> tuple[list[Choice], dict]:
        item = shipment.item
        eligible = []
        excluded = {}
        for slot in self.slots:
            reason = slot.suitable(shipment)
            if reason:
                excluded[slot.code] = reason
                continue
            pattern = best_layer(item, slot.shape, slot.weight_left())
            max_cube = slot.volume_left() // item.shape.volume
            quantity = min(pattern.capacity, max_cube)
            if not quantity:
                excluded[slot.code] = "geometry"
            elif shipment.one_bin and quantity < shipment.quantity:
                excluded[slot.code] = "split"
            else:
                eligible.append(Choice(
                    slot, quantity,
                    close_to_pick=item.pick_face == slot.pick,
                    same=item.sku in slot.occupancy,
                    designated=item.sku == slot.fixed,
                ))
        eligible.sort(key=lambda option: option.rank(shipment.quantity))
        return eligible, excluded

    def place(self, shipment: Incoming) -> dict:
        available, excluded = self.options(shipment)
        remaining = shipment.quantity
        acts = []
        for option in available:
            if not remaining:
                break
            taken = min(option.quantity, remaining)
            option.slot.accept(shipment, taken)
            record = {
                "ticket": shipment.ticket,
                "sku": shipment.item.sku,
                "batch": shipment.batch,
                "bin": option.slot.code,
                "area": option.slot.area,
                "route": option.slot.route,
                "cartons": taken,
                "weight": taken * shipment.item.gross,
            }
            self.moves.append(record)
            acts.append(record)
            remaining -= taken
        return {
            "sku": shipment.item.sku,
            "requested": shipment.quantity,
            "accepted": shipment.quantity - remaining,
            "remaining": remaining,
            "moves": acts,
            "excluded": excluded,
        }

    def report(self):
        sequence = sorted(self.moves, key=lambda move: (move["area"], move["route"], move["bin"]))
        weights = Counter()
        for move in sequence:
            weights[move["area"]] += move["weight"]
        return {
            "dispatch": sequence,
            "area_weight": dict(weights),
            "balances": [slot.describe() for slot in self.slots],
        }


def put_away(items: list[dict], slots: list[dict], arrivals: list[dict]) -> dict:
    goods = {row["sku"]: Carton.parse(row) for row in items}
    floor = Floor(Bin.parse(row) for row in slots)
    records = []
    for shipment in arrivals:
        args = dict(shipment)
        item = goods[args.pop("sku")]
        records.append(floor.place(Incoming(item=item, **args)))
    return {"arrivals": records, **floor.report()}


@dataclass(frozen=True)
class Bay:
    code: str
    trailer_max: int
    area: str
    opens: int
    closes: int
    cleanup: int = 0
    lift: bool = False


@dataclass(frozen=True)
class Appointment:
    ref: str
    earliest: int
    latest: int
    duration: int
    trailer: int
    area: str
    lift: bool = False
    urgency: int = 0

    def feasible(self, bay: Bay) -> bool:
        if self.area != bay.area:
            return False
        if self.lift and not bay.lift:
            return False
        return self.trailer <= bay.trailer_max


class Diary:
    def __init__(self, bay: Bay):
        self.bay = bay
        self.used = []

    def block(self, start: int, end: int, ref: str = ""):
        self.used.append((start, end, ref))
        self.used.sort()

    def earliest(self, visit: Appointment) -> int | None:
        if not visit.feasible(self.bay):
            return None
        start = max(visit.earliest, self.bay.opens)
        for first, last, _ in self.used:
            if start + visit.duration + self.bay.cleanup <= first:
                break
            if start < last:
                start = last
        if start > visit.latest or start + visit.duration > self.bay.closes:
            return None
        return start

    def book(self, visit: Appointment, minute: int) -> dict:
        finish = minute + visit.duration
        release = finish + self.bay.cleanup
        self.block(minute, release, visit.ref)
        return {
            "ref": visit.ref,
            "bay": self.bay.code,
            "start": minute,
            "finish": finish,
            "release": release,
            "waiting": minute - visit.earliest,
        }


def schedule_bays(
    bays: list[dict],
    visits: list[dict],
    occupied: list[dict] | None = None,
) -> dict:
    desks = {row["code"]: Diary(Bay(**row)) for row in bays}
    for closure in occupied or ():
        desks[closure["bay"]].block(closure["start"], closure["end"], closure.get("ref", ""))
    calendar = []
    backlog = []
    queue = [Appointment(**row) for row in visits]
    queue.sort(key=lambda visit: (-visit.urgency, visit.latest, visit.earliest))
    for visit in queue:
        available = []
        for code, desk in desks.items():
            minute = desk.earliest(visit)
            if minute is not None:
                excess = desk.bay.trailer_max - visit.trailer
                available.append((minute, excess, code))
        if not available:
            backlog.append(visit.ref)
            continue
        minute, _, chosen = min(available)
        calendar.append(desks[chosen].book(visit, minute))
    calendar.sort(key=lambda line: (line["start"], line["bay"]))
    return {
        "calendar": calendar,
        "backlog": backlog,
        "waiting_minutes": sum(entry["waiting"] for entry in calendar),
    }
