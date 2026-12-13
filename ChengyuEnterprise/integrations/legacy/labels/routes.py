"""门店换签行走路线、货架顺序和员工交接工时。"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from heapq import heappop, heappush

from foundation.sales_cube import nearest


def seconds(start: str, reference: str):
    return int((datetime.fromisoformat(start) - datetime.fromisoformat(reference)).total_seconds())


def clock(start, offset):
    return (datetime.fromisoformat(start) + timedelta(seconds=offset)).isoformat(timespec="seconds")


@dataclass(frozen=True)
class Edge:
    source: str
    destination: str
    length: int
    wait: int = 0
    lane: str = ""
    closed: bool = False
    one_way: bool = False
    freight: bool = True

    def cost(self, speed):
        return (self.length * 1000 + speed - 1) // speed + self.wait


class Floor:
    def __init__(self, connections):
        self.neighbors = defaultdict(list)
        for entry in connections:
            section = Edge(**entry)
            if section.closed:
                continue
            self.neighbors[section.source].append((section.destination, section))
            if not section.one_way:
                self.neighbors[section.destination].append((section.source, section))
        self.routes = {}

    def find(self, start, speed, cart):
        key = start, speed, cart
        if key in self.routes:
            return self.routes[key]
        paths = {start: (0, 0, [start])}
        remaining = [(0, 0, start)]
        while remaining:
            elapsed, metres, position = heappop(remaining)
            previous = paths[position]
            if previous[:2] != (elapsed, metres):
                continue
            for destination, way in self.neighbors[position]:
                if cart and not way.freight:
                    continue
                distance = metres + way.length
                arrival = elapsed + way.cost(speed)
                prior = paths.get(destination)
                if prior and (arrival, distance) >= prior[:2]:
                    continue
                paths[destination] = (arrival, distance, previous[2] + [destination])
                heappush(remaining, (arrival, distance, destination))
        self.routes[key] = paths
        return paths


@dataclass(frozen=True)
class Runner:
    name: str
    start: str
    end: str = ""
    speed: int = 1100
    cart: bool = False
    zones: list[str] = field(default_factory=list)
    daily_limit: int = 0
    available: str = ""
    through: str = ""
    front: int = 8
    check: int = 5
    remove: int = 3
    setup: int = 12
    return_home: bool = True

    def seconds(self, entry):
        count = self.setup
        for item in entry:
            if item["state"] == "installed":
                count += self.check
            elif item["state"] == "damaged":
                count += self.remove + self.front
            else:
                count += self.front
        return count


@dataclass(frozen=True)
class Stop:
    shelf: str
    zone: str
    address: str
    owner: str
    tickets: list
    due: int
    priority: int
    technician: str = ""

    def fits(self, person):
        if self.owner and self.owner != person.name:
            return False
        if self.technician and self.technician == person.name:
            return False
        if person.zones and self.zone not in person.zones:
            return False
        return True


@dataclass(frozen=True)
class Trip:
    start: str
    end: str
    travel: int
    length: int
    path: list[str]
    arrival: int
    departure: int
    finished: int
    extra: int

    def as_entry(self, day):
        return {
            "source": self.start, "destination": self.end, "path": self.path,
            "duration": self.travel, "metres": self.length, "start": clock(day, self.departure),
            "arrival": clock(day, self.arrival), "finish": clock(day, self.finished),
            "service": self.finished - self.arrival, "overdue": self.extra,
        }


class Itinerary:
    def __init__(self, person, start):
        self.person = person
        self.start_time = start
        self.begins = max(0, seconds(person.available, start)) if person.available else 0
        self.limit = seconds(person.through, start) if person.through else None
        self.now = self.begins
        self.current = person.start
        self.visits = []
        self.totals = Counter()
        self.tasks = []

    def path(self, floor, start, destination):
        options = floor.find(start, self.person.speed, self.person.cart)
        return options.get(destination)

    def home(self):
        return self.person.end or self.person.start

    def test(self, floor, order):
        if not order.fits(self.person):
            return None
        if self.person.daily_limit and self.totals["labels"] + len(order.tickets) > self.person.daily_limit:
            return None
        route = self.path(floor, self.current, order.address)
        if route is None:
            return None
        travel, length, nodes = route
        arrival = self.now + travel
        finish = arrival + self.person.seconds(order.tickets)
        overall = finish
        if self.person.return_home:
            back = self.path(floor, order.address, self.home())
            if not back:
                return None
            overall += back[0]
        if self.limit is not None and overall > self.limit:
            return None
        late = max(0, finish - order.due)
        return Trip(self.current, order.address, travel, length, nodes, arrival, self.now, finish, late)

    def go(self, walk, order):
        self.now = walk.finished
        self.current = walk.end
        self.totals.update(
            labels=len(order.tickets), travel=walk.travel, metres=walk.length, overdue=int(bool(walk.extra)),
        )
        self.visits.append({
            "sequence": len(self.visits) + 1, "clerk": self.person.name, "shelf": order.shelf,
            "zone": order.zone, "labels": len(order.tickets), "due": clock(self.start_time, order.due),
            "serials": [label["serial"] for label in order.tickets], **walk.as_entry(self.start_time),
        })
        for ticket in order.tickets:
            self.tasks.append({
                "clerk": self.person.name, "start": clock(self.start_time, walk.arrival),
                "sequence": len(self.visits), "shelf": order.shelf, "zone": order.zone,
                "serial": ticket["serial"], "sku": ticket["sku"], "name": ticket["name"],
                "price": ticket["price"], "state": ticket["state"],
                "action": "verify" if ticket["state"] == "installed" else "install",
            })

    def close(self, floor):
        ended = self.now
        route = {}
        totals = self.totals.copy()
        if self.person.return_home and self.current != self.home():
            travel, distance, path = self.path(floor, self.current, self.home())
            ended += travel
            route = {
                "destination": self.home(), "path": path, "metres": distance,
                "arrival": clock(self.start_time, ended), "duration": travel,
            }
            totals["metres"] += distance
            totals["travel"] += travel
        elapsed = ended - self.begins
        return {
            "clerk": self.person.name, "start": clock(self.start_time, self.begins),
            "finish": clock(self.start_time, ended), "duration": elapsed,
            "stops": len(self.visits), "labels": totals["labels"], "metres": totals["metres"],
            "travel": totals["travel"], "service": elapsed - totals["travel"],
            "productive_bp": nearest((elapsed - totals["travel"]) * 10000, elapsed) if elapsed else 0,
            "late_shelves": totals["overdue"], "return": route,
        }


def stops_for(walk, start, points, deadlines, priorities):
    tickets = defaultdict(list)
    for item in walk["outstanding"]:
        if item["state"] in ("damaged", "unprinted"):
            continue
        installer = item["owner"] if item["state"] == "installed" else ""
        assignment = "" if installer else item["owner"] or item["assigned"]
        key = item["shelf"], item["zone"], assignment, installer
        tickets[key].append(item)
    stops = []
    for (shelf, zone, owner, installer), cards in tickets.items():
        deadline = deadlines.get(shelf) or deadlines.get(zone)
        if deadline:
            due = seconds(deadline, start)
        else:
            due = min(seconds(entry["due"], start) for entry in cards) + 3600
        rank = priorities.get(shelf, priorities.get(zone, 0))
        location = points.get(shelf, shelf)
        stops.append(Stop(shelf, zone, location, owner, cards, due, rank, installer))
    return stops


def walk_route(
    walk: dict, start: str, connections: list[dict], workers: list[dict],
    points: dict | None = None, deadlines: dict | None = None, priorities: dict | None = None,
):
    """对待办换签先排高优先货区，再比较迟到时间、走道距离和人员完成时间。"""
    floor = Floor(connections)
    teams = [Itinerary(Runner(**row), start) for row in workers]
    pending = stops_for(walk, start, points or {}, deadlines or {}, priorities or {})
    while pending:
        proposals = []
        for i, stop in enumerate(pending):
            for index, member in enumerate(teams):
                trip = member.test(floor, stop)
                if not trip:
                    continue
                rank = (
                    -stop.priority, trip.extra, trip.finished, trip.travel,
                    stop.due, index, i,
                )
                proposals.append((rank, member, trip, i))
        if not proposals:
            break
        _, runner, trip, chosen = min(proposals, key=lambda item: item[0])
        runner.go(trip, pending.pop(chosen))
    summaries = [worker.close(floor) for worker in teams]
    return {
        "start": start, "summary": summaries,
        "metres": sum(row["metres"] for row in summaries),
        "labels": sum(row["labels"] for row in summaries),
        "visits": [value for member in teams for value in member.visits],
        "tasks": [entry for member in teams for entry in member.tasks],
        "waiting": [
            {"shelf": stop.shelf, "zone": stop.zone, "owner": stop.owner, "address": stop.address,
             "labels": len(stop.tickets), "serials": [label["serial"] for label in stop.tickets]}
            for stop in pending
        ],
    }
