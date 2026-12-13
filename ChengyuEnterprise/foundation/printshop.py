"""门店针式套打、热敏联和部门汇总。"""

from __future__ import annotations

from collections import Counter, defaultdict, deque
from dataclasses import dataclass, field
from datetime import datetime
from typing import Iterable

from .abi import RegisterError
from .devices import display_width, typeset
from .receipt import Roll, decimal


@dataclass(frozen=True)
class Printer:
    name: str = "front"
    columns: int = 42
    rows: int = 0
    encoding: str = "gbk"
    margin_left: int = 0
    margin_right: int = 0
    feed: int = 3
    perforation: int = 0
    header_gap: int = 0
    model: str = "till"
    tab: int = 8
    keep_words: bool = True

    @property
    def width(self):
        return self.columns - self.margin_left - self.margin_right

    def fit(self, text: str, align: str = "left", indent: int = 0):
        parts = typeset(
            str(text), self.width, self.encoding, indent=indent,
            tab=self.tab, keep_words=self.keep_words,
        )
        lines = []
        for part in parts:
            room = max(0, self.width - part.columns)
            padding = room if align == "right" else room // 2 if align == "center" else 0
            lines.append(" " * padding + part.text)
        return lines

    def pair(self, title: str, value: str, fill: str = " "):
        first = self.fit(str(title))
        last = self.fit(str(value), "right")
        if len(first) == 1 and len(last) == 1:
            line = first[0]
            tail = last[0].lstrip()
            available = self.width - display_width(line + tail, self.encoding)
            if available > 0:
                return [line + fill * available + tail]
        return [*first, *last]

    def rule(self, character: str = "-"):
        cells = display_width(character, self.encoding)
        return character * (self.width // max(1, cells))

    def emit(self, rows: list[str]):
        prefix = " " * self.margin_left
        return [prefix + line if line else "" for line in rows]


@dataclass(frozen=True)
class Field:
    name: str
    label: str
    width: int
    align: str = "left"
    format: str = "text"
    aggregate: str = ""
    show_zero: bool = True

    def text(self, value):
        if value is None or value == "":
            return ""
        if value == 0 and not self.show_zero:
            return ""
        if self.format == "money":
            return decimal(value)
        if self.format == "quantity":
            return decimal(value, 3, True)
        if self.format == "percent":
            return decimal(value, 2, True) + "%"
        if self.format == "date":
            return datetime.fromisoformat(value).strftime("%m-%d")
        if self.format == "time":
            return datetime.fromisoformat(value).strftime("%H:%M")
        if self.format == "integer":
            return str(int(value))
        return str(value)

    def fitted(self, text: str, codec: str, center: bool = False) -> list[str]:
        cells = typeset(text, self.width, codec, keep_words=False)
        lines = []
        for chunk in cells:
            missing = max(0, self.width - chunk.columns)
            if center or self.align == "center":
                begin = missing // 2
            elif self.align == "right":
                begin = missing
            else:
                begin = 0
            lines.append(" " * begin + chunk.text + " " * (missing - begin))
        return lines


class Grid:
    def __init__(self, fields: list[Field], encoding: str, gap: int = 1):
        self.fields = fields
        self.codec = encoding
        self.separator = " " * gap

    @property
    def width(self):
        size = sum(col.width for col in self.fields)
        return size + len(self.separator) * (len(self.fields) - 1)

    def _compose(self, columns: list[list[str]]) -> list[str]:
        height = max(len(lines) for lines in columns)
        result = []
        for i in range(height):
            text = []
            for col, lines in zip(self.fields, columns):
                text.append(lines[i] if i < len(lines) else " " * col.width)
            result.append(self.separator.join(text).rstrip())
        return result

    def heading(self):
        return self._compose([col.fitted(col.label, self.codec, True) for col in self.fields])

    def cells(self, row: dict):
        lines = []
        for col in self.fields:
            value = row.get(col.name)
            text = col.text(value)
            lines.append(col.fitted(text, self.codec))
        return self._compose(lines)

    def totals(self, rows: list[dict]):
        output = {}
        for col in self.fields:
            if not col.aggregate:
                continue
            source = [
                row[col.name] for row in rows
                if row.get(col.name) is not None and row.get(col.name) != ""
            ]
            if col.aggregate == "sum":
                output[col.name] = sum(source)
            elif col.aggregate == "last" and source:
                output[col.name] = source[-1]
            elif col.aggregate == "count":
                output[col.name] = len(source)
            elif col.aggregate == "distinct":
                output[col.name] = len(set(source))
        return output

    def footer(self, caption: str, summary: dict):
        if not summary:
            return []
        label = self.fields[0]
        if label.name in summary or label.format != "text":
            return [caption, *self.cells(summary)]
        return self.cells({label.name: caption, **summary})


@dataclass
class Bundle:
    body: list[str]
    fields: dict
    reference: str = ""


@dataclass
class Page:
    number: int
    bundles: list[Bundle] = field(default_factory=list)

    @property
    def height(self):
        return sum(len(block.body) for block in self.bundles)

    @property
    def rows(self):
        return [line for block in self.bundles for line in block.body]

    @property
    def values(self):
        return [block.fields for block in self.bundles]


class Form:
    def __init__(
        self, device: Printer, title: str, reference: str, grid: Grid, *,
        branch: str = "", issued: str = "", carry: bool = False,
        footer: list[str] | None = None, copy: str = "",
    ):
        self.device = device
        self.title = title
        self.reference = reference
        self.branch = branch
        self.issued = issued
        self.copy = copy
        self.grid = grid
        self.carry = carry
        self.notes = footer or []
        if grid.width > self.device.width:
            raise RegisterError(8, f"明细占 {grid.width} 列，当前打印机可用 {device.width} 列")

    def heading(self, page: int, count: int):
        device = self.device
        body = [""] * device.header_gap
        body.extend(device.fit(self.title, "center"))
        if self.branch or self.copy:
            body.extend(device.pair(self.branch, self.copy))
        body.extend(device.pair(self.reference, f"第{page}/{count}页"))
        if self.issued:
            body.extend(device.fit(self.issued))
        body.append(device.rule("="))
        body.extend(self.grid.heading())
        body.append(device.rule())
        return body

    def footer(self, page: Page, previous: list[dict], final: bool):
        body = [self.device.rule()]
        rows = page.values
        if self.carry and not final:
            body.extend(self.grid.footer("本页", self.grid.totals(rows)))
            body.extend(self.grid.footer("过次页", self.grid.totals(previous + rows)))
        elif final:
            body.extend(self.grid.footer("合计", self.grid.totals(previous + rows)))
            for note in self.notes:
                body.extend(self.device.fit(note))
        else:
            body.extend(self.grid.footer("本页", self.grid.totals(rows)))
        return body

    def as_bundle(self, source: dict):
        body = self.grid.cells(source)
        for note in source.get("_notes", ()):
            body.extend(self.device.fit("  " + note, indent=2))
        return Bundle(body, source, source.get("_ref", ""))

    def paginate(self, items: list[dict]):
        pages = [Page(1)]
        paper = self.device
        if not paper.rows:
            pages[0].bundles = [self.as_bundle(row) for row in items]
            return pages
        prior = []
        for line, source in enumerate(items, 1):
            card = self.as_bundle(source)
            current = pages[-1]
            current.bundles.append(card)
            heading = len(self.heading(current.number, current.number))
            carried = self.grid.footer("承前页", self.grid.totals(prior)) if prior and self.carry else []
            footer = self.footer(current, prior, line == len(items))
            height = heading + len(carried) + current.height + len(footer) + paper.perforation
            if height <= paper.rows:
                continue
            current.bundles.pop()
            if not current.bundles:
                raise RegisterError(8, f"第 {line} 条记录无法装入当前单据，请调整页长")
            prior.extend(current.values)
            pages.append(Page(current.number + 1, [card]))
        return pages

    def render(self, items: list[dict]) -> list[dict]:
        pages = self.paginate(items)
        documents = []
        previous = []
        for page in pages:
            heading = self.heading(page.number, len(pages))
            if previous and self.carry:
                heading.extend(self.grid.footer("承前页", self.grid.totals(previous)))
            footer = self.footer(page, previous, page.number == len(pages))
            body = [*heading, *page.rows, *footer]
            before_feed = len(body)
            if self.device.rows:
                body.extend([""] * max(0, self.device.rows - before_feed))
            else:
                body.extend([""] * self.device.feed)
            printed = self.device.emit(body)
            documents.append({
                "reference": self.reference,
                "copy": self.copy, "page": page.number, "pages": len(pages),
                "rows": printed, "printed": before_feed, "feed": len(body) - before_feed,
                "details": [block.reference for block in page.bundles if block.reference],
                "total": self.grid.totals(page.values),
                "bytes": len(("\r\n".join(printed) + "\r\n").encode(self.device.encoding)),
            })
            previous.extend(page.values)
        return documents


def stationery(
    title: str, reference: str, fields: list[dict], rows: list[dict],
    printer: dict | None = None, copies: list[str] | None = None,
    gap: int = 1, **options,
) -> dict:
    device = Printer(**(printer or {}))
    grid = Grid([Field(**field) for field in fields], device.encoding, gap)
    output = []
    for sheet in copies or [""]:
        form = Form(device, title, reference, grid, copy=sheet, **options)
        output.extend(form.render(rows))
    return {
        "printer": device.name, "model": device.model, "paper": device.columns,
        "pages": output, "totals": grid.totals(rows),
        "lines": sum(len(doc["rows"]) for doc in output),
        "bytes": sum(doc["bytes"] for doc in output),
    }


def count_sheet(
    report: dict, printer: dict | None = None, blind: bool = False,
    detailed: bool = False, copies: list[str] | None = None,
):
    columns = [
        {"name": "sku", "label": "货号", "width": 12},
        {"name": "name", "label": "商品", "width": 16},
        {"name": "lot", "label": "批次", "width": 8},
    ]
    for name, label in (("projected", "账面"), ("counted", "盘数"), ("adjustment", "差异")):
        if name == "counted" or not blind:
            columns.append({
                "name": name, "label": label, "width": 10, "align": "right",
                "format": "quantity", "aggregate": "sum" if not blind else "",
            })
    groups = defaultdict(list)
    for row in report["items"]:
        item = {**row}
        if blind:
            item.pop("counted", None)
        elif detailed and row.get("reasons"):
            item["_notes"] = ["待确认 " + "、".join(row["reasons"])]
        groups[row["store"], row["zone"]].append(item)
    device = printer or {"columns": 80, "rows": 32, "model": "matrix"}
    output = []
    for (store, area), items in groups.items():
        output.append(stationery(
            "货架盘点表" if blind else "盘点差异复核表",
            report["sheet"], columns, items, device, copies,
            branch=f"{store} · {area}", issued=report["as_of"],
            footer=["盘点人 __________    复核人 __________"],
        ))
    return output


def stock_sheet(
    branch_result: dict, reference: str, printer: dict | None = None, split_store: bool = True,
):
    fields = [
        {"name": "ref", "label": "单号", "width": 14},
        {"name": "at", "label": "登记", "width": 5, "format": "time"},
        {"name": "kind", "label": "类型", "width": 10},
        {"name": "sku", "label": "货号", "width": 12},
        {"name": "inventory", "label": "数量", "width": 10, "align": "right",
         "format": "quantity", "aggregate": "sum"},
        {"name": "value", "label": "成本金额", "width": 12, "align": "right",
         "format": "money", "aggregate": "sum"},
    ]
    groups = defaultdict(list)
    for row in branch_result["journal"]:
        store = row["store"] if split_store else "门店汇总"
        detail = {**row, "_ref": row["ref"]}
        if row["review"]:
            detail["_notes"] = ["待审核 " + row["state"]]
        groups[store].append(detail)
    return [
        stationery(
            "库存流水核对表", reference, fields, rows,
            printer or {"columns": 80, "rows": 36, "model": "matrix"},
            branch=store, carry=True, footer=["库管员 __________    复核人 __________"],
        )
        for store, rows in sorted(groups.items())
    ]


@dataclass
class Order:
    ref: str
    document: dict
    device: Printer
    source: str
    cursor: int = 0
    paper: int = 0
    retries: int = 0
    state: str = "waiting"
    reason: str = ""
    copy: int = 1
    completed: list[int] = field(default_factory=list)

    @property
    def pages(self):
        return self.document["pages"]

    @property
    def pending(self):
        return len(self.pages) - self.cursor

    def current(self):
        return self.pages[self.cursor]

    def sent(self):
        self.paper += len(self.current()["rows"])
        self.state = "sent"

    def confirm(self):
        self.completed.append(self.cursor + 1)
        self.cursor += 1
        self.reason = ""
        self.state = "waiting" if self.pending else "complete"

    def retry(self):
        self.retries += 1
        self.reason = ""
        self.state = "waiting"

    def summary(self):
        return {
            "ref": self.ref, "source": self.source,
            "device": self.device.name, "state": self.state, "reason": self.reason,
            "copy": self.copy, "completed": self.completed,
            "pages": len(self.pages), "remaining": self.pending,
            "retries": self.retries, "paper": self.paper,
        }


class DeskQueue:
    def __init__(self, printers: list[Printer]):
        self.devices = {device.name: device for device in printers}
        self.orders = {}
        self.running = {}
        self.pending = defaultdict(deque)
        self.offline = set()
        self.events = []
        self.printed = []
        self.reprints = Counter()

    def submit(self, ref: str, printer: str, document: dict, source: str = "", copy: int = 1):
        if ref in self.orders:
            raise RegisterError(9, "重复打印作业号")
        device = self.devices[printer]
        order = Order(ref, document, device, source or ref, copy=copy)
        self.orders[ref] = order
        self.pending[printer].append(ref)
        return order

    def form(self, ref: str, printer: str, **fields):
        device = self.devices[printer]
        job = stationery(printer=vars(device), **fields)
        return self.submit(ref, printer, job)

    def register(self, ref: str, printer: str, receipt: dict, compact: bool = False):
        device = self.devices[printer]
        roll = Roll(device.width, compact=compact)
        lines = []
        for content in roll.sale(receipt):
            lines.extend(device.fit(content))
        lines.extend([""] * device.feed)
        invoice = {
            "pages": [{"rows": device.emit(lines), "copy": "顾客联", "page": 1}],
            "printer": device.name,
        }
        return self.submit(ref, printer, invoice, receipt["id"])

    def reprint(self, original: str, ref: str, printer: str = "", pages: list[int] | None = None):
        prior = self.orders[original]
        device = self.devices[printer] if printer else prior.device
        document = {"pages": [], "printer": device.name}
        self.reprints[prior.source] += 1
        copy = 1 + self.reprints[prior.source]
        for number, page in enumerate(prior.pages, 1):
            if pages and number not in pages:
                continue
            body = device.fit(f"补印 {copy - 1} · 原编号 {prior.source}")
            for line in page["rows"]:
                body.extend(device.fit(line))
            document["pages"].append({**page, "rows": body, "copy": "补印"})
        if not document["pages"]:
            raise RegisterError(2, "所选页不存在")
        return self.submit(ref, device.name, document, prior.source, copy)

    def next_page(self, printer: str):
        if printer in self.offline or printer in self.running:
            return None
        queue = self.pending[printer]
        while queue:
            ref = queue.popleft()
            job = self.orders[ref]
            if job.state != "waiting":
                continue
            job.sent()
            self.running[printer] = job
            return job
        return None

    def reply(self, printer: str, state: str, reason: str = ""):
        job = self.running.pop(printer)
        if state == "ok":
            self.printed.append({
                "ref": job.ref, "source": job.source, "device": printer,
                "copy": job.copy, "page": job.cursor + 1,
                "lines": job.current()["rows"],
            })
            job.confirm()
            if job.pending:
                self.pending[printer].appendleft(job.ref)
        else:
            job.reason = reason or state
            job.state = "held"
        return job

    def restart(self, ref: str):
        job = self.orders[ref]
        if job.state != "held":
            raise RegisterError(6, "只有暂停的作业可以恢复")
        job.retry()
        self.pending[job.device.name].appendleft(ref)
        return job

    def set_online(self, printer: str, online: bool):
        if online:
            self.offline.discard(printer)
        else:
            self.offline.add(printer)

    def cancel(self, ref: str, reason: str):
        job = self.orders[ref]
        if job.state in {"waiting", "held"}:
            job.state = "cancelled"
            job.reason = reason
        return job

    def flush(self, printer: str):
        busy = self.running.get(printer)
        if busy:
            self.reply(printer, "ok")
        while self.next_page(printer):
            self.reply(printer, "ok")

    def act(self, action: str, at: str = "", **options):
        commands = {
            "submit": self.submit, "register": self.register, "form": self.form,
            "reprint": self.reprint, "next": self.next_page, "reply": self.reply,
            "restart": self.restart, "online": self.set_online, "cancel": self.cancel,
            "flush": self.flush,
        }
        order = commands[action](**options)
        self.events.append({
            "at": at, "action": action, "ref": order.ref if order else "",
            "state": order.state if order else "",
            "device": order.device.name if order else options.get("printer", ""),
        })

    def summary(self):
        return {
            "jobs": [order.summary() for order in self.orders.values()],
            "devices": [
                {
                    "name": device.name, "online": device.name not in self.offline,
                    "current": self.running[device.name].ref if device.name in self.running else "",
                    "queued": [
                        key for key in self.pending[device.name] if self.orders[key].state == "waiting"
                    ],
                }
                for device in self.devices.values()
            ],
            "events": self.events,
            "confirmed": self.printed,
            "sheets": len(self.printed),
        }


def print_queue(printers: list[dict], events: list[dict]):
    desk = DeskQueue([Printer(**row) for row in printers])
    for event in events:
        desk.act(**event)
    return desk.summary()
