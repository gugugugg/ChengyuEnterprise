"""批量营业日报卷册。把单柜交接记录按工作站的登记顺序打包。"""

from __future__ import annotations

import base64
from collections import Counter
import ctypes as ct
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from foundation.abi import Record, RegisterError, Status, check, entry

from .daily import CHARSET, _text, read_turnover, turnover


HEAD = 64
BLOCK = 80
STATIONS = ("", "counter", "hub")
STEPS = ("", "post", "replace", "void")
RESULTS = ("ready", "pending", "rejected", "archived")
Number = ct.c_uint32
Small = ct.c_int32
Buffer = ct.POINTER(ct.c_ubyte)


class _Cover(Record):
    _fields_ = [
        ("machine", ct.c_char * 17),
        ("reference", ct.c_char * 25),
        ("date", ct.c_char * 9),
        ("items", Number),
        ("bytes", Number),
        ("records", Number),
    ]

    def card(self):
        return {
            "machine": self.machine.decode(CHARSET), "reference": self.reference.decode(CHARSET),
            "day": datetime.strptime(self.date.decode("ascii"), "%Y%m%d").date().isoformat(),
            "items": self.items, "records": self.records, "bytes": self.bytes,
        }


class _Card(Record):
    _fields_ = [
        ("ref", ct.c_char * 25), ("original", ct.c_char * 25),
        ("sequence", Number), ("revision", Number),
        ("offset", Number), ("bytes", Number), ("records", Number),
        ("station", Small), ("status", Small), ("step", Small), ("response", Small),
    ]

    def export(self):
        return {
            "ref": self.ref.decode(CHARSET), "original": self.original.decode(CHARSET),
            "sequence": self.sequence, "revision": self.revision,
            "offset": self.offset, "bytes": self.bytes, "records": self.records,
            "station": STATIONS[self.station], "status": self.status,
            "step": STEPS[self.step], "state": RESULTS[self.response],
        }


@dataclass(frozen=True)
class Document:
    ref: str
    source: dict | str | None = None
    station: str = "counter"
    status: int | None = None
    step: str = "post"
    original: str = ""
    revision: int = 1

    def document(self):
        if self.source is None:
            if self.step == "void":
                return None
            raise RegisterError(4, f"{self.ref} 缺柜组日报")
        if isinstance(self.source, str):
            return read_turnover(self.source)
        if "text" in self.source:
            return read_turnover(self.source["text"])
        return turnover(**self.source)

    def encode(self):
        packet = self.document()
        request = _Card()
        request.ref = _text(self.ref, 24)
        request.original = _text(self.original, 24)
        request.step = STEPS.index(self.step)
        request.station = STATIONS.index(self.station)
        request.revision = self.revision
        if self.status is not None:
            request.status = self.status
        else:
            request.status = 1 if self.station == "counter" else 0
        raw = b""
        if packet:
            raw = packet["text"].encode(CHARSET)
            request.bytes = len(raw)
            request.records = packet["count"]
        return request, raw


class Folder:
    def __init__(self, cover: _Cover, index, data: bytes):
        self.cover = cover
        self.index = index
        self.data = data

    @classmethod
    def create(cls, machine, reference, day, documents):
        header = _Cover(
            _text(machine, 16), _text(reference, 24),
            date.fromisoformat(day).strftime("%Y%m%d").encode("ascii"),
        )
        records = []
        content = []
        for doc in documents:
            card, raw = doc.encode()
            records.append(card)
            content.append(raw)
        index = (_Card * len(records))(*records)
        size = HEAD + BLOCK * len(index)
        buffer = (ct.c_ubyte * size)()
        writer = entry(
            "cy_folder_save", Status, ct.POINTER(_Cover), ct.POINTER(_Card), ct.c_size_t,
            Buffer, ct.c_size_t,
        )
        check(writer(ct.byref(header), index, len(index), buffer, size))
        return cls(header, index, b"".join([bytes(buffer), *content]))

    @classmethod
    def open(cls, data: bytes):
        loader = entry(
            "cy_folder_open", Status, ct.c_char_p, ct.c_size_t, ct.POINTER(_Cover),
            ct.POINTER(_Card), ct.c_size_t,
        )
        header = _Cover()
        check(loader(data, len(data), ct.byref(header), None, 0))
        index = (_Card * header.items)()
        check(loader(data, len(data), ct.byref(header), index, len(index)))
        return cls(header, index, data)

    def list(self):
        states = Counter()
        groups = []
        for card in self.index:
            row = card.export()
            states[row["state"]] += 1
            groups.append(row)
        return {**self.cover.card(), "states": dict(states), "index": groups}

    def payload(self):
        return {**self.list(), "data": base64.b64encode(self.data).decode("ascii")}

    def read(self, card: _Card):
        if not card.bytes and card.step == STEPS.index("void"):
            return None
        begin = card.offset
        end = begin + card.bytes
        book = read_turnover(self.data[begin:end].decode(CHARSET))
        if book["count"] != card.records:
            raise RegisterError(7, f"{card.ref.decode(CHARSET)} 与卷册所列柜组数不一致")
        return book

    def unpack(self, include: list[str] | None = None, originals: bool = False):
        records = []
        review = []
        totals = Counter()
        states = Counter()
        for card in self.index:
            heading = card.export()
            states[heading["state"]] += 1
            if include and heading["ref"] not in include:
                continue
            try:
                contents = self.read(card)
            except (RegisterError, ValueError, UnicodeError) as exc:
                review.append({**heading, "reason": str(exc)})
                continue
            record = {**heading}
            if contents:
                for name in ("store", "business_day", "edition", "rows", "totals"):
                    record[name] = contents[name]
                if originals:
                    record["text"] = contents["text"]
                if heading["state"] == "ready":
                    totals.update(contents["totals"])
            records.append(record)
        return {
            **self.cover.card(), "documents": records, "review": review,
            "states": dict(states), "control": dict(totals),
        }


def compile_folder(machine: str, reference: str, day: str, documents: list[dict]):
    """将日报、替换件和作废通知合为 DPB 文件，data 为原始文件的 Base64 文本。"""
    source = (Document(**row) for row in documents)
    return Folder.create(machine, reference, day, source).payload()


def receive_folder(data: str, include: list[str] | None = None, originals: bool = False):
    """核对卷册总长度和日报实收笔数。留存原始日报时选择 originals。"""
    return Folder.open(base64.b64decode(data)).unpack(include, originals)


def local_folder(
    directory: str, machine: str, reference: str, day: str, station: str = "counter",
    selection: list[str] | None = None,
):
    location = Path(directory)
    forms = []
    for source in sorted(location.glob("*.dps")):
        if selection and source.name not in selection:
            continue
        text = source.read_bytes().decode(CHARSET)
        forms.append(Document(source.stem, text, station))
    return Folder.create(machine, reference, day, forms).payload()


def concatenate_folders(
    folders: list[dict], reference: str, machine: str, day: str,
    states: list[str] | None = None, qualify: bool = False,
):
    """多机卷册合订。装订时保留编号、修订次序和原始状态。"""
    included = []
    omitted = []
    documents = []
    for index, source in enumerate(folders, 1):
        parcel = Folder.open(base64.b64decode(source["data"]))
        name = parcel.cover.card()["reference"]
        prefix = f"{index:02d}-" if qualify else ""
        for card in parcel.index:
            row = card.export()
            item = {
                "from": name, "original_ref": row["ref"], "state": row["state"],
                "revision": row["revision"], "sequence": row["sequence"],
            }
            if states and row["state"] not in states:
                omitted.append(item)
                continue
            ref = prefix + row["ref"]
            prior = prefix + row["original"] if row["original"] else ""
            record = parcel.read(card)
            documents.append(Document(
                ref, record, row["station"], row["status"], row["step"], prior, row["revision"],
            ))
            included.append({**item, "ref": ref, "line": len(documents)})
    result = Folder.create(machine, reference, day, documents)
    return {**result.payload(), "sources": included, "omitted": omitted}
