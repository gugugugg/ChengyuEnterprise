"""电子秤键位设置、整机下发与价签打印。"""

from __future__ import annotations

import csv
import ctypes as ct
import io
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from typing import Iterable

from foundation.abi import Record, RegisterError, Status, check, entry
from foundation.branch_sync import Symbols
from foundation.counter import _offer
from foundation.devices import display_width, typeset
from foundation.measures import ScaleButton, ScaleFormat, Unit
from foundation.printshop import Printer
from foundation.receipt import decimal
from foundation.tariffs import PriceBook, Visit


class _Product(Record):
    _fields_ = [
        ("product", ct.c_int32),
        ("department", ct.c_int32),
        ("desired", ct.c_int32),
        ("current", ct.c_int32),
        ("locked", ct.c_int32),
        ("enabled", ct.c_int32),
        ("width", ct.c_int32),
        ("route", ct.c_int32),
        ("tickets", ct.c_int64),
    ]


class _Plan(Record):
    _fields_ = [
        ("first", ct.c_int32),
        ("last", ct.c_int32),
        ("page", ct.c_int32),
        ("row", ct.c_int32),
        ("column", ct.c_int32),
        ("result", ct.c_int32),
    ]


class _Panel(Record):
    _fields_ = [
        ("pages", ct.c_int32),
        ("rows", ct.c_int32),
        ("columns", ct.c_int32),
        ("first_key", ct.c_int32),
        ("preserve", ct.c_int32),
    ]


class _Area(Record):
    _fields_ = [
        ("department", ct.c_int32),
        ("first", ct.c_int32),
        ("last", ct.c_int32),
    ]


_OUTCOME = {
    1: "requested", 2: "retained", 3: "new", 4: "moved", 5: "full",
    6: "duplicate", 7: "offline", 8: "locked",
}


@dataclass(frozen=True)
class Area:
    department: str
    first: int
    last: int

    def prepare(self, codes: Symbols):
        return _Area(codes(self.department), self.first, self.last)


@dataclass(frozen=True)
class Keyboard:
    pages: int = 2
    rows: int = 6
    columns: int = 8
    first_key: int = 1
    preserve: bool = True
    reserved: tuple[int, ...] = ()
    sections: tuple[dict, ...] = ()
    name: str = ""
    letters: str = ""
    digits: int = 4
    encoding: str = "gbk"
    legend_width: int = 8
    legend_height: int = 2

    @property
    def native(self):
        return _Panel(self.pages, self.rows, self.columns, self.first_key, self.preserve)

    @property
    def capacity(self):
        return self.pages * self.rows * self.columns

    def legend(self, text: str, cells: int):
        columns = self.legend_width * cells
        runs = typeset(text, columns, self.encoding, keep_words=False)
        caption = [run.text for run in runs[:self.legend_height]]
        caption.extend([""] * (self.legend_height - len(caption)))
        return [
            row + " " * max(0, columns - display_width(row, self.encoding))
            for row in caption
        ]


@dataclass(frozen=True)
class Key:
    sku: str
    name: str
    plu: int
    price: int
    department: str = ""
    desired: int = -1
    current: int = -1
    locked: bool = False
    enabled: bool = True
    width: int = 1
    route: int = 0
    tickets: int = 0
    unit: str = "kg"
    tare: int = 0
    nickname: str = ""
    letters: str = ""
    format: str = "net"
    barcode: str = ""
    notices: tuple[dict, ...] = ()
    level: int = 0
    reference: str = ""
    tax_bp: int = 0

    def prepare(self, codes: Symbols):
        return _Product(
            codes(self.sku), codes(self.department), self.desired, self.current,
            self.locked, self.enabled, self.width, self.route, self.tickets,
        )

    def quote(self, at: datetime):
        rules = PriceBook(_offer(row) for row in self.notices)
        customer = Visit(at, self.price, 1000, self.level, self.tax_bp)
        return rules.quote(customer)


def key_code(sku: str, letters: str = "", digits: int = 4) -> str:
    data = sku.encode("utf-8")
    prefix = letters.encode("utf-8")
    label = ct.create_string_buffer(len(data) + len(prefix) + digits + 1)
    simplify = entry(
        "cy_short_code", Status, ct.c_char_p, ct.c_char_p, ct.c_int32,
        ct.c_char_p, ct.c_size_t,
    )
    check(simplify(data, prefix, digits, label, len(label)))
    return label.value.decode("ascii")


def _positions(board: Keyboard, keys: list[Key]) -> list[dict]:
    codes = Symbols()
    spec = board.native
    groups = [Area(**body).prepare(codes) for body in board.sections]
    active = (_Product * len(keys))(*(product.prepare(codes) for product in keys))
    windows = (_Area * len(groups))(*groups)
    locks = (ct.c_int32 * len(board.reserved))(*board.reserved)
    output = (_Plan * len(keys))()
    plan = entry(
        "cy_panel_keys", Status, ct.POINTER(_Panel), ct.POINTER(_Area), ct.c_size_t,
        ct.POINTER(ct.c_int32), ct.c_size_t, ct.POINTER(_Product), ct.c_size_t,
        ct.POINTER(_Plan),
    )
    check(plan(ct.byref(spec), windows, len(windows), locks, len(locks), active, len(keys), output))
    return [
        {**assignment.as_dict(), "status": _OUTCOME[assignment.result]}
        for assignment in output
    ]


def _preview(board: Keyboard, commands: list[dict]) -> list[dict]:
    start = board.first_key
    labels = {item["first"]: item for item in commands}
    pages = []
    for page in range(1, board.pages + 1):
        lines = []
        for row in range(1, board.rows + 1):
            body = [[] for _ in range(board.legend_height)]
            reference = []
            column = 1
            while column <= board.columns:
                label = labels.get(start)
                if label:
                    span = label["width"]
                    value = label["legend"]
                    number = str(start)
                else:
                    span = 1
                    value = "锁定" if start in board.reserved else ""
                    number = str(start)
                reference.append(number.rjust(board.legend_width * span))
                for i, part in enumerate(board.legend(value, span)):
                    body[i].append(part)
                start += span
                column += span
            lines.append("|".join(reference))
            lines.extend("|".join(content) for content in body)
        pages.append({"page": page, "rows": lines})
    return pages


def _commands(board: Keyboard, products: list[Key], at: datetime) -> dict:
    layout = _positions(board, products)
    eligible = []
    refused = []
    seen = Counter()
    aliases = defaultdict(list)
    tariff = []
    for item, placement in zip(products, layout):
        state = placement["status"]
        seen[state] += 1
        if state in {"duplicate", "offline", "locked", "full"}:
            refused.append({
                "sku": item.sku, "name": item.name, "plu": item.plu, "reason": state,
                "desired": item.desired, "current": item.current,
            })
            continue
        selection = item.quote(at)
        key = key_code(item.sku, item.letters or board.letters, board.digits)
        legend = item.nickname or item.name
        price = selection["totals"]["net"]
        row = {
            "sku": item.sku, "name": item.name, "plu": item.plu, "legend": legend,
            "width": item.width, "unit": item.unit, "tare": item.tare, "format": item.format,
            "price": price, "base_price": item.price, "short": key,
            "ticket": selection["ticket"], "department": item.department,
            "barcode": item.barcode, **placement,
        }
        aliases[key].append(item.sku)
        eligible.append(row)
        if price != item.price:
            tariff.append({
                "sku": item.sku, "was": item.price, "now": price,
                "ticket": selection["ticket"], "saving": item.price - price,
            })

    eligible.sort(key=lambda entry: entry["first"])
    collisions = [{"short": code, "skus": items} for code, items in aliases.items() if len(items) > 1]
    return {
        "name": board.name,
        "at": at.isoformat(),
        "keys": eligible,
        "occupied": sum(entry["width"] for entry in eligible),
        "capacity": board.capacity - len(board.reserved),
        "refused": refused,
        "changed": tariff,
        "short_codes": collisions,
        "counts": dict(seen),
        "preview": _preview(board, eligible),
    }


def plan_keys(
    at: str, products: list[dict], keyboard: dict | None = None,
    history: list[dict] | None = None, current: list[dict] | None = None,
) -> dict:
    """生成分区键盘、电子秤单价及可打印的键帽图。"""
    clock = datetime.fromisoformat(at)
    ticket_count = Counter()
    latest = {entry["sku"]: entry["first"] for entry in current or []}
    for record in history or []:
        if record.get("at", "") > at or record.get("void", False):
            continue
        ticket_count[record["sku"]] += record.get("count", 1)
    board = Keyboard(**(keyboard or {}))
    entries = []
    for source in products:
        sku = source["sku"]
        values = {
            "current": latest.get(sku, -1),
            "tickets": ticket_count[sku],
            **source,
        }
        entries.append(Key(**values))
    return _commands(board, entries, clock)


def _book(table: list[dict]):
    return {row["first"]: row for row in table}


def _same(before: dict, after: dict) -> bool:
    for field in ("sku", "plu", "price", "unit", "tare", "format", "width", "legend", "short"):
        if before.get(field) != after.get(field):
            return False
    return True


def patch_keys(before: list[dict], after: list[dict], full: bool = False) -> dict:
    prior = _book(before)
    active = _book(after)
    remove = []
    write = []
    keep = []
    for number, row in prior.items():
        new = active.get(number)
        if not new or new["sku"] != row["sku"] or new["width"] < row["width"]:
            remove.append({"key": number, "sku": row["sku"], "span": row["width"]})
    for number, row in active.items():
        if not full and number in prior and _same(prior[number], row):
            keep.append(row["sku"])
        else:
            write.append(row)
    return {
        "erase": sorted(remove, key=lambda row: row["key"]),
        "write": sorted(write, key=lambda row: row["first"]),
        "kept": keep, "commands": len(remove) + len(write),
    }


def key_file(
    keys: list[dict], encoding: str = "gbk", decimal_places: int = 2,
    include_heading: bool = True,
):
    """老机为制表符分栏，金额可按分和元两种格式下发。"""
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, delimiter="\t", lineterminator="\r\n")
    if include_heading:
        writer.writerow((
            "键", "货号", "PLU", "品名", "计价单位", "单价", "皮重", "标签", "简码", "显示",
        ))
    for row in keys:
        price = row["price"]
        text = decimal(price, decimal_places) if decimal_places else str(price)
        writer.writerow((
            row["first"], row["sku"], str(row["plu"]).rjust(5, "0"),
            row["name"], row["unit"], text, row["tare"],
            int(ScaleFormat[row["format"].upper()]), row["short"], row["legend"],
        ))
    payload = buffer.getvalue().encode(encoding, "replace")
    return {
        "encoding": encoding,
        "count": len(keys),
        "text": payload.decode(encoding),
        "bytes": len(payload),
        "price_field": "cent" if not decimal_places else "yuan",
    }


def compare_keys(reference: list[dict], collected: list[dict]) -> dict:
    """对照门市实机回传，列出漏装、串键和未生效价格。"""
    expected = _book(reference)
    actual = _book(collected)
    differences = []
    correct = 0
    for position in sorted(set(expected) | set(actual)):
        old = expected.get(position)
        current = actual.get(position)
        if not old:
            differences.append({
                "key": position, "reason": "extra", "sku": current["sku"],
            })
        elif not current:
            differences.append({
                "key": position, "reason": "missing", "sku": old["sku"],
            })
        elif old["sku"] != current["sku"]:
            differences.append({
                "key": position, "reason": "product", "sku": old["sku"], "actual": current["sku"],
            })
        elif _same(old, current):
            correct += 1
        else:
            changes = []
            for name in ("plu", "price", "unit", "tare", "format", "width", "legend", "short"):
                if old.get(name) != current.get(name):
                    changes.append({"name": name, "expected": old.get(name), "actual": current.get(name)})
            differences.append({
                "key": position, "reason": "setting", "sku": old["sku"], "changes": changes,
            })
    return {
        "matched": correct,
        "differences": differences,
        "retry": patch_keys(collected, reference),
    }


def weigh_samples(keys: list[dict], samples: list[dict]) -> dict:
    """试称、贴标、扫码并将含皮毛重与结算金额放入同一张抽样表。"""
    index = _book(keys)
    weighed = []
    total = Counter()
    for sample in samples:
        source = index[sample["key"]]
        button = ScaleButton(
            source["plu"], Unit[source["unit"].upper()], source["price"], source["tare"],
        )
        label = button.weigh(sample["grams"], ScaleFormat[source["format"].upper()])
        reading = button.scan(label)
        weighed.append({
            "sku": source["sku"],
            "name": source["name"],
            "price": source["price"],
            "unit": source["unit"],
            "key": source["first"],
            "gross_grams": sample["grams"],
            "label": label,
            "quantity": reading["quantity"],
            "grams": reading["grams"],
            "amount": reading["amount"],
            "tare": reading["tare"],
        })
        total["gross_grams"] += sample["grams"]
        total["grams"] += reading["grams"]
        total["amount"] += reading["amount"]
    return {"samples": weighed, "totals": dict(total)}


def key_rollout(
    at: str, products: list[dict], keyboard: dict | None = None,
    history: list[dict] | None = None, current: list[dict] | None = None,
    samples: list[dict] | None = None,
):
    plan = plan_keys(at, products, keyboard, history, current)
    commands = patch_keys(current or [], plan["keys"])
    table = key_file(commands["write"], encoding=(keyboard or {}).get("encoding", "gbk"))
    return {
        "plan": plan, "commands": commands, "sheet": table,
        "samples": weigh_samples(plan["keys"], samples or []),
    }


@dataclass(frozen=True)
class Tag:
    sku: str
    name: str
    price: int
    unit: str
    shelf: str = ""
    zone: str = ""
    serial: str = ""
    barcode: str = ""
    origin: str = ""
    grade: str = ""
    specification: str = ""
    base_price: int = 0
    ticket: str = ""
    begins: str = ""
    ends: str = ""
    notes: tuple[str, ...] = ()
    copies: int = 1

    def fields(self):
        before = decimal(self.base_price) if self.base_price and self.base_price != self.price else ""
        return {
            "price": f"￥{decimal(self.price)} / {self.unit}",
            "was": f"原价 {before}" if before else "",
            "period": " 至 ".join(part for part in (self.begins, self.ends) if part),
            "attributes": "  ".join(part for part in (self.origin, self.grade, self.specification) if part),
            "code": self.barcode or self.sku,
        }

    def build(self, device: Printer):
        values = self.fields()
        captions = device.fit(self.name, "center")
        if values["attributes"]:
            captions.extend(device.fit(values["attributes"], "center"))
        captions.append(device.rule())
        captions.extend(device.fit(values["price"], "center"))
        if values["was"] or self.ticket:
            captions.extend(device.pair(values["was"], str(self.ticket)))
        if values["period"]:
            captions.extend(device.fit(values["period"], "center"))
        for note in self.notes:
            captions.extend(device.fit(note))
        captions.append(device.rule())
        captions.extend(device.pair(values["code"], self.shelf))
        return device.emit(captions)


def shelf_labels(
    products: list[dict], printer: dict | None = None, per_row: int = 1,
    horizontal_space: int = 2, order: str = "route",
):
    device = Printer(**(printer or {"columns": 24, "rows": 10}))
    items = []
    for source in products:
        tag = Tag(**source)
        for number in range(tag.copies):
            items.append((tag, number + 1))
    if order == "route":
        items.sort(key=lambda item: (item[0].zone, item[0].shelf, item[0].sku, item[1]))
    result = []
    for offset in range(0, len(items), per_row):
        group = items[offset:offset + per_row]
        rendered = [item.build(device) for item, _ in group]
        height = max(device.rows, max(len(lines) for lines in rendered))
        paper = []
        for n in range(height):
            cards = []
            for lines in rendered:
                text = lines[n] if n < len(lines) else ""
                cards.append(text + " " * max(0, device.columns - display_width(text, device.encoding)))
            paper.append((" " * horizontal_space).join(cards))
        result.append({
            "tags": [
                {"sku": item.sku, "serial": item.serial, "copy": copy, "shelf": item.shelf}
                for item, copy in group
            ],
            "lines": paper,
            "oversize": bool(device.rows and device.rows < height),
        })
    return {"labels": len(items), "slips": result, "lines": sum(len(row["lines"]) for row in result)}
