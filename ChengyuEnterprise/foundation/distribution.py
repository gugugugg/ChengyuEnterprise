"""配送中心汇总配货。

仓库在门店要货计划合并后按供货天数分配紧缺商品，交接资金限额
优先用于陈列缺口。货车划分线路后返回可在收货台逐一核对的装箱单。
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from fractions import Fraction
from heapq import heappop, heappush
from typing import Iterable

from .abi import RegisterError
from .forecast import stock_sheet


@dataclass(frozen=True)
class Request:
    store: str
    requested: int
    pack: int
    available: int
    daily: int
    incoming: int = 0
    committed: int = 0
    minimum: int = 0
    facing: int = 0
    importance: int = 100
    urgent: bool = False
    expedite: int = 0
    stop: int = 0
    zone: str = ""

    @property
    def balance(self) -> int:
        return self.available + self.incoming - self.committed

    @property
    def boxes(self) -> int:
        return self.requested // self.pack

    @property
    def first(self) -> int:
        base = max(self.minimum, 1)
        return (base + self.pack - 1) // self.pack

    def shortfall(self, units: int) -> int:
        return max(0, self.facing - self.balance - units)

    def coverage(self, units: int) -> Fraction:
        return Fraction(self.balance + units, self.daily or 1)

    def priority(self, boxes: int):
        units = boxes * self.pack
        below_facing = self.shortfall(units) > 0
        rush = self.urgent and units < (self.expedite or self.requested)
        weighted = self.coverage(units) / self.importance
        return (
            not rush,
            not below_facing,
            weighted,
            self.stop,
            self.store,
        )


@dataclass
class Grant:
    request: Request
    issued: int = 0
    limited_by: str = ""
    first_recipient: int = 0
    last_recipient: int = 0

    @property
    def remaining(self):
        return self.request.boxes - self.issued

    @property
    def next_qty(self):
        return self.request.first if not self.issued else 1

    @property
    def reserved(self):
        return self.issued * self.request.pack

    def describe(self):
        request = self.request
        allocated = self.reserved
        return {
            "store": request.store,
            "zone": request.zone,
            "stop": request.stop,
            "before": request.balance,
            "requested": request.requested,
            "cartons": self.issued,
            "qty": allocated,
            "missing": request.requested - allocated,
            "balance": request.balance + allocated,
            "facing_gap": request.shortfall(allocated),
            "coverage_before": round(float(request.coverage(0)), 3) if request.daily else None,
            "coverage_after": round(float(request.coverage(allocated)), 3) if request.daily else None,
            "limited_by": self.limited_by,
            "first_supply": self.first_recipient,
            "last_supply": self.last_recipient,
        }


class Ration:
    def __init__(self, stock: int, reserve: int = 0, zone_limits: dict[str, int] | None = None):
        self.stock = stock
        self.reserve = reserve
        self.released = 0
        self.by_zone = Counter()
        self.limits = zone_limits or {}
        self.grants = []
        self.queue = []

    @property
    def available(self):
        return max(0, self.stock - self.reserve - self.released)

    def add(self, request: Request):
        if request.pack < 1 or request.importance < 1:
            raise RegisterError(1, "要货单需提供正的箱规与权重")
        record = Grant(request)
        key = len(self.grants)
        self.grants.append(record)
        self._schedule(key, record)

    def _schedule(self, key: int, record: Grant):
        if record.remaining < record.next_qty:
            if not record.issued and record.request.requested:
                record.limited_by = "dispatch_minimum"
            elif record.reserved < record.request.requested:
                record.limited_by = "pack"
            return
        rank = record.request.priority(record.issued)
        heappush(self.queue, (rank, key))

    def _limit(self, record: Grant, qty: int) -> str:
        if qty > self.available:
            return "warehouse"
        zone = record.request.zone
        if zone in self.limits and self.by_zone[zone] + qty > self.limits[zone]:
            return "route_limit"
        return ""

    def distribute(self):
        sequence = 0
        while self.queue:
            _, key = heappop(self.queue)
            record = self.grants[key]
            cartons = record.next_qty
            qty = cartons * record.request.pack
            record.limited_by = self._limit(record, qty)
            if record.limited_by:
                continue
            sequence += 1
            if not record.first_recipient:
                record.first_recipient = sequence
            record.last_recipient = sequence
            record.issued += cartons
            self.by_zone[record.request.zone] += qty
            self.released += qty
            self._schedule(key, record)

    def summary(self):
        rows = [grant.describe() for grant in self.grants]
        return {
            "initial": self.stock,
            "reserve": self.reserve,
            "allocated": self.released,
            "remaining": self.stock - self.released,
            "by_zone": dict(self.by_zone),
            "unfilled": sum(row["missing"] for row in rows),
            "grants": rows,
        }


def ration(
    stock: int,
    requests: list[dict],
    reserve: int = 0,
    zone_limits: dict[str, int] | None = None,
) -> dict:
    table = Ration(stock, reserve, zone_limits)
    for order in requests:
        table.add(Request(**order))
    table.distribute()
    return table.summary()


def campaign(
    as_of: str,
    warehouse: dict[str, dict],
    stores: dict[str, dict],
    requirements: list[dict],
) -> dict:
    """门店日销、采购间隔与仓库余额联合规划一批商品。"""
    cards = defaultdict(list)
    forecasts = []
    for need in requirements:
        store = need["store"]
        sku = need["sku"]
        outlet = stores[store]
        terms = {**outlet["defaults"], **need["policy"]}
        sheet = stock_sheet(as_of, need["history"], terms, detail=True)
        days = sheet["calendar"]
        period = len(days)
        demand = sheet["lead_need"] + sheet["cycle_need"]
        daily = (demand + period - 1) // period if period else 0
        forecasts.append({
            "sku": sku,
            "store": store,
            "suggested": sheet["suggested"],
            "daily": daily,
            "cover_days": sheet["cover_days"],
            "target": sheet["target"],
            "expected": sheet["expected"],
        })
        if not sheet["suggested"]:
            continue
        request = Request(
            store=store,
            requested=sheet["suggested"],
            pack=terms.get("pack_size", 1),
            available=terms["on_hand"],
            daily=daily,
            incoming=terms.get("incoming", 0),
            committed=terms.get("committed", 0),
            minimum=need.get("dispatch_min", 0),
            facing=terms.get("face_stock", 0),
            importance=outlet.get("importance", 100),
            urgent=need.get("urgent", False),
            expedite=need.get("expedite", 0),
            stop=outlet.get("stop", 0),
            zone=outlet.get("zone", ""),
        )
        cards[sku].append(request)

    releases = {}
    by_store = defaultdict(list)
    for sku, requests in cards.items():
        table = Ration(**warehouse.get(sku, {"stock": 0}))
        for request in requests:
            table.add(request)
        table.distribute()
        result = table.summary()
        releases[sku] = result
        for grant in result["grants"]:
            if not grant["qty"]:
                continue
            by_store[grant["store"]].append({
                "sku": sku,
                "need": grant["qty"],
                "cartons": grant["cartons"],
                "short": grant["missing"],
            })
    return {
        "as_of": as_of,
        "forecasts": forecasts,
        "by_sku": releases,
        "by_store": dict(by_store),
    }


@dataclass(frozen=True)
class Consignment:
    ref: str
    store: str
    stop: int
    service: int
    boxes: int
    weight: int
    cube: int
    ready: int
    deadline: int
    cold: bool = False
    route: str = ""
    priority: int = 0

    def order(self):
        return (self.stop, self.deadline, self.ready, self.store, self.ref)

    def urgency(self):
        return (-self.priority, self.deadline, -self.weight, -self.cube, self.stop)


@dataclass(frozen=True)
class Truck:
    plate: str
    weight: int
    cube: int
    available: int
    return_before: int
    load_minutes: int
    cold: bool = False
    route: str = ""
    max_stops: int = 0
    fixed_cost: int = 0
    per_minute: int = 0
    per_box: int = 0


@dataclass
class Itinerary:
    truck: Truck
    intervals: list[int]
    rows: list[Consignment] = field(default_factory=list)
    manifest: dict | None = None

    def _journey(self, origin: int, destination: int) -> int:
        low, high = sorted((origin, destination))
        return sum(self.intervals[low:high])

    def loadable(self, visit: Consignment) -> bool:
        return (not visit.cold or self.truck.cold) and (
            not self.truck.route or self.truck.route == visit.route
        )

    def proposed(self, visit: Consignment) -> dict | None:
        if not self.loadable(visit):
            return None
        route = sorted([*self.rows, visit], key=Consignment.order)
        weight = sum(item.weight for item in route)
        cube = sum(item.cube for item in route)
        if weight > self.truck.weight or cube > self.truck.cube:
            return None
        if self.truck.max_stops and len({row.store for row in route}) > self.truck.max_stops:
            return None

        arrive = max([self.truck.available, *(row.ready for row in route)])
        depart = arrive + self.truck.load_minutes
        minute = depart
        location = 0
        visits = []
        driving = 0
        steps = 0
        for delivery in route:
            transit = self._journey(location, delivery.stop)
            minute += transit
            driving += transit
            if minute > delivery.deadline:
                return None
            visits.append({
                "store": delivery.store,
                "arrival": minute,
                "finish": minute + delivery.service,
                "ref": delivery.ref,
                "boxes": delivery.boxes,
            })
            minute += delivery.service
            steps += delivery.service
            location = delivery.stop

        home = self._journey(location, 0)
        driving += home
        minute += home
        if minute > self.truck.return_before:
            return None
        boxes = sum(item.boxes for item in route)
        cost = self.truck.fixed_cost + self.truck.per_box * boxes
        cost += self.truck.per_minute * (minute - arrive)
        return {
            "plate": self.truck.plate,
            "arrive": arrive,
            "depart": depart,
            "return": minute,
            "driving": driving,
            "service": steps,
            "boxes": boxes,
            "weight": weight,
            "cube": cube,
            "visits": visits,
            "cost": cost,
        }

    def quote(self, manifest: dict):
        current = self.manifest["cost"] if self.manifest else 0
        remaining = self.truck.weight - manifest["weight"]
        return (
            manifest["cost"] - current,
            remaining,
            manifest["return"],
            self.truck.plate,
        )

    def attach(self, visit: Consignment, manifest: dict):
        self.rows.append(visit)
        self.manifest = manifest


def delivery_board(
    trucks: list[dict], orders: list[dict], intervals: list[int]
) -> dict:
    """单线往返。intervals 第一个值为仓库至首站的行车分钟数。"""
    routes = [Itinerary(Truck(**entry), intervals) for entry in trucks]
    visits = sorted((Consignment(**row) for row in orders), key=Consignment.urgency)
    unplanned = []
    for delivery in visits:
        if delivery.stop < 1 or delivery.stop > len(intervals):
            unplanned.append({"ref": delivery.ref, "reason": "no_route"})
            continue
        proposals = []
        for index, truck in enumerate(routes):
            manifest = truck.proposed(delivery)
            if manifest:
                proposals.append((truck.quote(manifest), index, manifest))
        if not proposals:
            unplanned.append({"ref": delivery.ref, "reason": "no_vehicle"})
            continue
        _, index, manifest = min(proposals)
        routes[index].attach(delivery, manifest)
    active = [truck.manifest for truck in routes if truck.manifest]
    return {
        "vehicles": active,
        "unplanned": unplanned,
        "cost": sum(item["cost"] for item in active),
        "driving": sum(item["driving"] for item in active),
        "boxes": sum(item["boxes"] for item in active),
    }
