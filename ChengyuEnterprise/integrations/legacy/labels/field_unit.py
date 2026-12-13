"""手持巡架终端和领签册。"""

from __future__ import annotations

import csv
from dataclasses import asdict, dataclass
from io import StringIO

from foundation.abi import RegisterError

from .walk import Reading


ACTIONS = {
    "claim": "领用",
    "pass": "转交",
    "install": "上架",
    "verify": "复核",
    "remove": "撤签",
    "return": "交还",
    "damage": "破损",
}


@dataclass(frozen=True)
class Field:
    name: str
    heading: str

    def encode(self, row):
        value = row.get(self.name)
        if self.name == "action":
            return ACTIONS.get(value, value)
        return "" if value is None else str(value)

    def decode(self, data):
        value = data.get(self.heading, data.get(self.name, ""))
        if self.name == "price":
            return int(value) if value is not None and value != "" else None
        if self.name == "action":
            return next((code for code, label in ACTIONS.items() if label == value), value)
        return value or ""


FIELDS = (
    Field("serial", "签号"), Field("at", "扫描时间"), Field("operator", "经办人"),
    Field("action", "操作"), Field("store", "门店"), Field("shelf", "货架"),
    Field("barcode", "条码"), Field("sku", "货号"), Field("price", "核对价"),
    Field("currency", "币种"), Field("previous", "已撤签号"),
    Field("witness", "交接人"), Field("note", "附注"),
)


def field_file(
    terminal: str, manifest: str, events: list[dict], encoding: str = "gb18030",
):
    """编制巡架机的换签和复核批单，允许领用和上架事件同批收回。"""
    buffer = StringIO(newline="")
    writer = csv.writer(buffer, delimiter="\t", lineterminator="\r\n")
    writer.writerow(["LYD2", terminal, manifest, encoding])
    writer.writerow([entry.heading for entry in FIELDS])
    serials = set()
    for record in events:
        item = Reading(**record)
        serials.add(item.serial)
        values = asdict(item)
        writer.writerow([entry.encode(values) for entry in FIELDS])
    writer.writerow(["END", len(events), len(serials)])
    text = buffer.getvalue()
    return {
        "manifest": manifest, "terminal": terminal, "count": len(events), "serials": len(serials),
        "bytes": len(text.encode(encoding)), "encoding": encoding, "text": text,
    }


def read_events(text: str):
    """读入巡架机表格。复核总操作数及涉及的独立签号。"""
    reader = csv.reader(StringIO(text.lstrip("\ufeff"), newline=""), delimiter="\t")
    head = next(reader, [])
    if len(head) < 4 or head[0] != "LYD2":
        raise RegisterError(3, "这份交接记录不属于巡架手持机")
    columns = next(reader, [])
    events = []
    tags = set()
    for row in reader:
        if not row:
            continue
        if row[0] == "END" and len(row) == 3:
            if int(row[1]) != len(events) or int(row[2]) != len(tags):
                raise RegisterError(7, "手持机所列操作数或签号数与明细不符")
            return {
                "terminal": head[1], "manifest": head[2], "encoding": head[3],
                "events": events, "tags": len(tags), "count": len(events),
            }
        raw = dict(zip(columns, row))
        event = {entry.name: entry.decode(raw) for entry in FIELDS}
        event["device"] = head[1]
        events.append(event)
        tags.add(event["serial"])
    raise RegisterError(4, "巡架机只发回部分行，请核对尾注")


def from_bytes(payload: bytes, encoding: str = ""):
    header = payload.partition(b"\n")[0].rstrip(b"\r").split(b"\t")
    if len(header) != 4:
        raise RegisterError(4, "巡架记录的卷头不完整")
    codec = encoding or header[3].decode("ascii")
    return read_events(payload.decode(codec))


def field_import(text: str, terminal: str, manifest: str, delimiter: str = ","):
    """用终端字段名或中文表头接收电子表格，编成整册手持机回执。"""
    reader = csv.DictReader(StringIO(text.lstrip("\ufeff"), newline=""), delimiter=delimiter)
    work = []
    for row in reader:
        values = {entry.name: entry.decode(row) for entry in FIELDS}
        work.append(values)
    return field_file(terminal, manifest, work)


def tasks_for(
    run: dict, station: str = "", templates: list | None = None, include_price: bool = True,
):
    """生成带签号、位置和核对价的现场清单。可改为盲核模式。"""
    assignments = []
    for item in run["labels"]:
        if templates and item["template"] not in templates:
            continue
        if station and item["station"] and item["station"] != station:
            continue
        values = item["data"]
        assignments.append({
            "serial": item["serial"], "store": values["store"], "zone": item["zone"],
            "shelf": item["shelf"], "sku": item["sku"], "name": item["name"],
            "barcode": values["barcode"], "price": values["price"] if include_price else None,
            "previous": values.get("retire", ""), "assigned": item["assigned"],
            "expires": values.get("through", ""), "currency": values["currency"],
        })
    return {"reference": run["reference"], "assignments": assignments, "count": len(assignments)}
