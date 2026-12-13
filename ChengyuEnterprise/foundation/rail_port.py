"""机房价签控制盒。加载下载器、回显签样和印字回报。"""

from __future__ import annotations

from ctypes import (
    c_int16, c_uint8, c_uint16, c_uint32, c_void_p, c_char, c_size_t, CFUNCTYPE, POINTER,
    byref,
)
from dataclasses import dataclass
from datetime import date
from enum import IntFlag
from typing import Callable, Iterable

from .abi import Amount, Rate, Status, Record, RegisterError, entry, check


PAGES = {"paper": 1, "shelf": 2, "double": 3}
MEASURES = {"piece": 0, "kg": 1, "jin": 2, "100g": 3, "pack": 4}
WORDS = {n: s for s, n in MEASURES.items()}
HEADS = {n: s for s, n in PAGES.items()}
KIND = {0: "written", 1: "invalid", 4: "incomplete", 6: "cancelled", 11: "waiting"}
OCTETS = 128
Packet = c_uint8 * OCTETS
Field = c_uint32
Switch = c_uint8
Half = c_uint16


class Marks(IntFlag):
    SPECIAL = 1
    MEMBER = 2
    PRIOR = 4
    CLEAR = 8
    OUTSIDE = 16
    PAUSED = 32
    RIGHT = 64
    CONFIRM = 128
    MEMORY = 256


def day_number(value):
    if not value:
        return 0
    if isinstance(value, date):
        value = value.isoformat()
    return int(str(value).replace("-", ""))


def actual_day(day):
    if not day:
        return None
    return "%04d-%02d-%02d" % (day // 10000, day // 100 % 100, day % 100)


def lettering(text, length):
    return (text or "").encode("gb18030", "replace")[:length - 1].split(b"\0")[0]


def caption(blob):
    return blob.decode("gb18030", "replace").strip()


def header(row):
    flags = Marks(row.get("marks", 0))
    for name in ("special", "member", "prior", "clear", "outside", "paused", "right", "confirm", "memory"):
        if row.get(name):
            flags |= Marks[name.upper()]
    return int(flags)


def info_flags(flags):
    return [mark.name.lower() for mark in Marks if flags & mark]


class Label(Record):
    _fields_ = [
        ("price", Amount), ("reference", Amount), ("additional", Amount),
        ("package_milli", Rate), ("item_number", Field), ("first_day", Field), ("last_day", Field),
        ("printing", Field), ("address", Half), ("marks", Half), ("face", Switch),
        ("unit", Switch), ("decimals", Switch), ("tint", Switch),
        ("stock", c_char * 20), ("title", c_char * 48), ("tail", c_char * 36), ("money", c_char * 4)
    ]

    @classmethod
    def typeset(cls, row):
        currency = row.get("currency", "CNY")
        return cls(
            int(row["price"]), int(row.get("reference") or 0), int(row.get("additional") or 0),
            int(row.get("package_milli", 1000)), int(row.get("item_number") or 0),
            day_number(row.get("first_day")), day_number(row.get("last_day")),
            int(row.get("printing", 1)), int(row["address"]), header(row),
            PAGES[row.get("face", "shelf")], MEASURES[row.get("unit", "piece")],
            0 if currency == "JPY" else 2, int(row.get("tint", 0)),
            lettering(row["sku"], 20), lettering(row.get("title"), 48),
            lettering(row.get("tail"), 36), currency.encode("ascii"),
        )

    def wire(self):
        image = Packet()
        pack = entry("cy_sg_record", Status, POINTER(Label), POINTER(c_uint8))
        check(pack(byref(self), image))
        return bytes(image)

    @classmethod
    def read(cls, raw):
        unpack = entry("cy_sg_read", Status, POINTER(c_uint8), POINTER(Label))
        label = cls()
        check(unpack(Packet.from_buffer_copy(raw), byref(label)))
        return label

    def values(self):
        return dict(
            price=self.price, reference=self.reference, additional=self.additional,
            package_milli=self.package_milli, item_number=self.item_number,
            first_day=actual_day(self.first_day), last_day=actual_day(self.last_day),
            printing=self.printing, address=self.address, marks=self.marks, flags=info_flags(self.marks),
            face=HEADS[self.face], unit=WORDS[self.unit], tint=self.tint, sku=caption(self.stock),
            title=caption(self.title), tail=caption(self.tail), currency=caption(self.money)
        )


class Screen(Record):
    _fields_ = [
        ("amount", Amount), ("crossed", Amount), ("alternate", Amount),
        ("serial", Field), ("item_number", Field), ("printing", Field), ("day", Field),
        ("address", Half), ("marks", Half), ("visible", Switch), ("unit", Switch),
        ("ink", Switch), ("columns", Switch), ("figure", c_char * 16), ("other", c_char * 16),
        ("legend", c_char * 48), ("tail", c_char * 36), ("stock", c_char * 20),
        ("money", c_char * 4)
    ]

    def values(self):
        return {
            "price": self.amount, "crossed": self.crossed, "alternate": self.alternate,
            "serial": self.serial, "number": self.item_number, "printing": self.printing,
            "day": actual_day(self.day), "address": self.address, "marks": self.marks,
            "visible": bool(self.visible), "unit": WORDS[self.unit],
            "ink": self.ink, "columns": self.columns, "figure": caption(self.figure),
            "other": caption(self.other), "title": caption(self.legend), "tail": caption(self.tail),
            "sku": caption(self.stock), "currency": caption(self.money),
        }


class Settings(Record):
    _fields_ = [
        ("day", Field), ("channel", Field), ("bundle", Field), ("workers", Field),
        ("trace", Field), ("palette", Field), ("copies", Field)
    ]


class Statistics(Record):
    _fields_ = [
        ("pages", Field), ("changed", Field), ("waits", Field), ("greatest", Field),
        ("retired", Field), ("ribbon", Field), ("strip", Field), ("emitted", Field)
    ]


class Notice(Record):
    _fields_ = [
        ("input", Field), ("outlet", Field), ("position", Field), ("page", Field),
        ("print_id", Field), ("air", Field), ("address", c_int16), ("row", Half),
        ("status", Status), ("image", Screen)
    ]

    def receipt(self):
        return dict(
            source=self.input, aisle=self.outlet, position=self.position, page=self.page,
            printing=self.print_id, channel=self.air, address=self.address, row=self.row,
            state=KIND.get(self.status, "rejected"), image=self.image.values()
        )


Listener = CFUNCTYPE(Status, POINTER(Notice), c_void_p)


@dataclass(frozen=True)
class Panel:
    channel: int = 1
    bundle: int = 4
    workers: int = 2
    trace: bool = False
    palette: int = 0
    copies: int = 1

    def controls(self, day):
        return Settings(day_number(day), self.channel, self.bundle, self.workers, int(self.trace),
                        self.palette, self.copies)


def proof(row, day):
    model = Label.typeset(row)
    print_one = entry("cy_sg_proof", Status, POINTER(Label), Field, POINTER(Screen))
    out = Screen()
    check(print_one(byref(model), day_number(day), byref(out)))
    return out.values()


def export_strip(rows):
    return b"".join(Label.typeset(row).wire() for row in rows)


def import_strip(content):
    if len(content) % OCTETS:
        raise RegisterError(4, "末张机读价签不完整")
    for index in range(0, len(content), OCTETS):
        yield Label.read(content[index:index + OCTETS]).values()


def compose(items):
    labels = [Label.typeset(row) for row in items]
    return (Label * len(labels))(*labels)


def locations(items, day):
    labels = compose(items)
    size = len(labels)
    records = (Notice * size)()
    catalog = entry("cy_sg_positions", c_size_t, POINTER(Label), c_size_t, Field, POINTER(Notice))
    used = catalog(labels, size, day_number(day), records)
    return [records[n].receipt() for n in range(used)]


def write(items: Iterable[dict], day: str, panel: Panel, on_ack: Callable | None = None):
    labels = compose(items)
    state = panel.controls(day)
    total = Statistics()
    arrivals = []
    errors = []

    @Listener
    def arrived(current, unused):
        try:
            slip = current.contents.receipt()
            arrivals.append(slip)
            if on_ack:
                on_ack(slip)
            return current.contents.status
        except Exception as error:
            errors.append(error)
            return 4

    broadcast = entry(
        "cy_sg_frame", Status, POINTER(Label), c_size_t, POINTER(Settings),
        Listener, c_void_p, POINTER(Statistics)
    )
    check(broadcast(labels, len(labels), byref(state), arrived, None, byref(total)))
    if errors:
        raise errors[0]
    return {"receipts": sorted(arrivals, key=lambda r: r["source"]), "meter": total.as_dict()}
