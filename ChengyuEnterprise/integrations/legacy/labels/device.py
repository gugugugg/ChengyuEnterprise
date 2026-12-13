"""货区打印机、纸张、感应间隙和走纸校准。"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from decimal import Decimal, ROUND_HALF_UP
import json
from pathlib import Path
from statistics import median

from foundation.abi import RegisterError
from foundation.sales_cube import nearest


WORKSHOP = Path(__file__).with_name("profiles") / "workshop.json"


def dots(mm, dpi):
    length = Decimal(str(mm))
    return int((length * Decimal(dpi) / Decimal("25.4")).to_integral_value(rounding=ROUND_HALF_UP))


def measure(pixels, dpi):
    return nearest(pixels * 25400, dpi)


@dataclass(frozen=True)
class Printer:
    code: str
    name: str
    model: str
    dpi: int
    width: float
    height: float
    gap: float
    speed: int
    encoding: str
    module: int
    density: int
    forms: list[str]
    paper: str
    shift_x: int = 0
    shift_y: int = 0
    advance: int = 0
    reverse: bool = False
    warmup: int = 180
    cut_after: int = 0
    delay_cut: int = 250
    pause: int = 0
    weight: int = 1
    online: bool = True
    stations: list[str] = field(default_factory=list)

    @property
    def across(self):
        return dots(self.width, self.dpi)

    @property
    def down(self):
        return dots(self.height, self.dpi)

    @property
    def pitch(self):
        return dots(self.height + self.gap, self.dpi) + self.advance

    def duration(self, count, cuts=0, cold=True):
        millimetres = measure(self.pitch * count, self.dpi)
        feed = nearest(millimetres, self.speed)
        return feed + (self.warmup if cold and count else 0) + self.delay_cut * cuts + count * self.pause

    def allows(self, order):
        if not self.online or order["template"] not in self.forms:
            return False
        sign = order.get("station", "")
        return not sign or sign in self.stations or sign == self.code

    def grid(self):
        return {
            "code": self.code, "name": self.name, "stock": self.paper, "dpi": self.dpi,
            "across": self.across, "down": self.down, "gap": self.pitch - self.down,
            "pitch": self.pitch, "module": self.module, "density": self.density,
            "one_ms": self.duration(1), "hundred_ms": self.duration(100),
            "metres_per_100": round(measure(100 * self.pitch, self.dpi) / 1_000_000, 3),
        }


@dataclass(frozen=True)
class Layout:
    code: str
    label: str
    width: float
    height: float
    color: str = "#162b49"
    title: str = ""
    rotate: bool = False
    border: bool = False
    safe: float = 1.5
    edition: int = 1

    def fits(self, printer):
        return self.width <= printer.width and self.height <= printer.height


class Workshop:
    def __init__(self, printers=None, templates=None, company=""):
        file = json.loads(WORKSHOP.read_text(encoding="utf-8"))
        self.company = company or file["company"]
        self.models = file["device_names"]
        self.printers = {}
        self.templates = {}
        for row in file["printers"] if printers is None else printers:
            device = Printer(**row)
            self.printers[device.code] = device
        for card in file["templates"] if templates is None else templates:
            layout = Layout(**card)
            self.templates[layout.code] = layout

    def select(self, order):
        layout = self.templates[order["template"]]
        return [
            printer for printer in self.printers.values()
            if printer.allows(order) and layout.fits(printer)
        ]

    def profile(self, station, template):
        device = self.printers[station]
        layout = self.templates[template]
        if not layout.fits(device):
            raise RegisterError(8, f"{device.name} 未装 {layout.width}×{layout.height} mm 纸")
        return device, layout


def station_cards(printers: list[dict] | None = None, templates: list[dict] | None = None):
    """查看签条机装纸、纸速、点阵和当前能承接的版式。"""
    shop = Workshop(printers, templates)
    forms = []
    for code, template in shop.templates.items():
        devices = shop.select({"template": code})
        forms.append({
            **asdict(template), "stations": [item.code for item in devices],
            "stock": [item.paper for item in devices],
        })
    return {
        "company": shop.company, "forms": forms,
        "profiles": [asdict(item) for item in shop.printers.values()],
        "devices": [
            {**item.grid(), "type": shop.models.get(item.model, item.model), "online": item.online}
            for item in shop.printers.values()
        ],
    }


def calibration(
    station: str, samples: list[dict], printers: list[dict] | None = None,
    adjust_pitch: bool = True, x: float = 5, y: float = 5,
):
    """以连续试打签上的十字标记为基准，分开测量横移、首张纵移和累计走纸量。"""
    device = Workshop(printers).printers[station]
    readings = []
    offsets = []
    for item in sorted(samples, key=lambda row: row["number"]):
        current = {
            "number": item["number"], "left": item["left"], "top": item["top"],
            "x": dots(item["left"], device.dpi) - dots(x, device.dpi),
            "y": dots(item["top"], device.dpi) - dots(y, device.dpi),
        }
        if readings:
            distance = item["number"] - readings[-1]["number"]
            if distance:
                offsets.append((current["y"] - readings[-1]["y"]) / distance)
        readings.append(current)
    slope = median(offsets) if offsets else 0
    advance = round(slope) if adjust_pitch else 0
    right = round(median(item["x"] for item in readings))
    bottom = round(median(item["y"] - (item["number"] - 1) * advance for item in readings))
    for item in readings:
        item["remaining_x"] = item["x"] - right
        item["remaining_y"] = item["y"] - bottom - (item["number"] - 1) * advance
    settings = asdict(device)
    settings.update(
        shift_x=device.shift_x - right, shift_y=device.shift_y - bottom,
        advance=device.advance - advance,
    )
    return {
        "station": station, "target": {"left": x, "top": y}, "readings": readings,
        "step_per_label": slope, "shift_x": -right, "shift_y": -bottom, "advance": -advance,
        "updated": settings, "preview": Printer(**settings).grid(),
    }


@dataclass
class Delivery:
    printer: Printer
    remaining: int | None
    reserved: int = 0
    cards: list = field(default_factory=list)
    groups: Counter = field(default_factory=Counter)
    switches: int = 0
    previous: str = ""

    def free(self):
        if self.remaining is None:
            return None
        return max(0, self.remaining - self.reserved - len(self.cards))

    def cost(self, job, preferences):
        change = self.previous and self.previous != job["template"]
        load = self.printer.duration(len(self.cards) + 1)
        penalty = self.switches + int(bool(change))
        priority = preferences.get(job["template"], [])
        preference = priority.index(self.printer.code) if self.printer.code in priority else len(priority)
        return preference, nearest(load, self.printer.weight), penalty, self.printer.code

    def add(self, label):
        if self.previous and self.previous != label["template"]:
            self.switches += 1
        self.previous = label["template"]
        self.cards.append(label)
        self.groups[self.previous] += 1

    def dispatch(self):
        device = self.printer
        count = len(self.cards)
        if device.cut_after:
            cuts = (count + device.cut_after - 1) // device.cut_after
        else:
            cuts = 0
        return {
            "station": device.code, "printer": device.name, "stock": device.paper,
            "labels": count, "remaining": self.free(), "reserved": self.reserved,
            "millimetres": round(measure(device.pitch * count, device.dpi) / 1000, 2),
            "time_ms": device.duration(count, cuts), "cuts": cuts,
            "switches": self.switches, "groups": dict(self.groups),
        }


def assign_stations(
    run: dict, printers: list[dict] | None = None, templates: list[dict] | None = None,
    inventory: list[dict] | None = None, preferences: dict | None = None, keep_order: bool = True,
):
    """按机型、纸张、岗位和剩余卷数安排生产，允许将同类任务分给几台设备。"""
    shop = Workshop(printers, templates)
    inventory = {row["station"]: row for row in inventory or ()}
    desks = {}
    for code, printer in shop.printers.items():
        stock = inventory.get(code, {})
        desks[code] = Delivery(printer, stock.get("available"), stock.get("reserve", 0))
    waiting = []
    planned = []
    previous = {}
    for item in run["labels"]:
        stations = shop.select(item)
        choices = []
        for printer in stations:
            tray = desks[printer.code]
            if tray.free() != 0:
                choices.append(tray)
        if not choices:
            waiting.append({
                "serial": item["serial"], "ref": item["ref"], "sku": item["sku"],
                "station": item.get("station", ""), "template": item["template"],
                "reason": "paper" if stations else "device",
            })
            continue
        preferred = previous.get(item["ref"])
        if keep_order and preferred and any(line.printer.code == preferred for line in choices):
            selected = desks[preferred]
        else:
            selected = min(choices, key=lambda tray: tray.cost(item, preferences or {}))
        selected.add(item)
        previous[item["ref"]] = selected.printer.code
        planned.append({
            "serial": item["serial"], "ref": item["ref"], "sku": item["sku"],
            "template": item["template"], "position": item["position"],
            "station": selected.printer.code, "stock": selected.printer.paper, "index": len(selected.cards),
        })
    assignments = [tray.dispatch() for tray in desks.values() if tray.cards]
    stock = defaultdict(Counter)
    for item in assignments:
        values = stock[item["stock"]]
        values["labels"] += item["labels"]
        values["stations"] += 1
        values["length"] += item["millimetres"]
    return {
        "reference": run["reference"], "plan": planned, "waiting": waiting,
        "assigned": len(planned), "unassigned": len(waiting), "machines": assignments,
        "time_ms": max((item["time_ms"] for item in assignments), default=0),
        "paper": [
            {"stock": name, "labels": row["labels"], "stations": row["stations"],
             "millimetres": round(row["length"], 2)}
            for name, row in sorted(stock.items())
        ],
    }
