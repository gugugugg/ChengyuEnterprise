"""手持机整单装卸和串口分段接收。"""

from __future__ import annotations

import base64
import ctypes as ct
import datetime as dt
from collections import Counter
from dataclasses import dataclass
from enum import IntEnum, IntFlag
from pathlib import Path
from typing import Iterable, Iterator

from foundation.abi import Amount, Quantity, Record, RegisterError, Status, check, entry


class Kind(IntEnum):
    COUNT = 0x10
    COUNT_VOID = 0x11
    WASTE = 0x12
    MARK = 0x13
    DELIVERY = 0x20
    TRANSFER_IN = 0x21
    TRANSFER_OUT = 0x22
    RETURN = 0x23
    ORDER = 0x30
    ADJUST = 0x31


class Mode(IntFlag):
    LAST_SHELF = 1
    MANUAL = 2
    WEIGHT = 4
    MULTI = 8
    SECOND_COUNT = 16


class Policy(IntEnum):
    STRICT = 0
    SKIP = 1
    SYNC = 2


class _Record(Record):
    _fields_ = [
        ("store", ct.c_char * 9),
        ("terminal", ct.c_char * 7),
        ("sku", ct.c_char * 19),
        ("lot", ct.c_char * 11),
        ("zone", ct.c_char * 7),
        ("name", ct.c_char * 19),
        ("sequence", ct.c_uint32),
        ("revision", ct.c_int32),
        ("kind", ct.c_int32),
        ("flags", ct.c_int32),
        ("day", ct.c_int32),
        ("time", ct.c_int32),
        ("quantity", Quantity),
        ("price", Amount),
    ]


class _Progress(Record):
    _fields_ = [
        ("accepted", ct.c_size_t),
        ("rejected", ct.c_size_t),
        ("dropped", ct.c_size_t),
        ("consumed", ct.c_size_t),
        ("trailing", ct.c_size_t),
        ("last_record", ct.c_size_t),
        ("reason", ct.c_int32),
    ]


_RECEIVE = ct.CFUNCTYPE(ct.c_int32, ct.c_void_p, ct.c_size_t, ct.POINTER(_Record), ct.c_int32)


def _hdt_message(code: int) -> str:
    return entry("cy_hdt_message", ct.c_char_p, ct.c_int32)(code).decode("utf-8")


def _check(code: int):
    if code:
        raise RegisterError(7, _hdt_message(code))


def wire_length() -> int:
    return entry("cy_hdt_row_size", ct.c_size_t)()


def _trim(text: str, width: int, encoding: str) -> bytes:
    encoded = text.encode(encoding)
    if len(encoded) <= width:
        return encoded
    body = encoded[:width].decode(encoding, "ignore")
    return body.encode(encoding)


def _code(text: str, width: int, field: str, encoding: str) -> bytes:
    encoded = text.encode(encoding)
    if len(encoded) > width:
        raise RegisterError(8, f"手持机字段 {field} 容纳 {width} 字节，{text} 占用 {len(encoded)} 字节")
    return encoded


@dataclass(frozen=True)
class Reading:
    store: str
    terminal: str
    sequence: int
    at: str
    kind: str
    sku: str
    quantity: int
    zone: str = ""
    lot: str = ""
    name: str = ""
    price: int = 0
    flags: tuple[str, ...] = ()
    revision: int = 2

    def to_native(self, encoding: str) -> _Record:
        moment = dt.datetime.fromisoformat(self.at)
        mode = Mode(0)
        for name in self.flags:
            mode |= Mode[name.upper()]
        return _Record(
            _code(self.store, 8, "门店", encoding),
            _code(self.terminal, 6, "设备", encoding),
            _code(self.sku, 18, "货号", encoding),
            _code(self.lot, 10, "批次", encoding),
            _code(self.zone, 6, "货区", encoding),
            _trim(self.name, 18, encoding),
            self.sequence,
            self.revision,
            Kind[self.kind.upper()],
            mode,
            int(moment.strftime("%Y%m%d")),
            int(moment.strftime("%H%M%S")),
            self.quantity,
            self.price,
        )

    def encode(self, encoding: str = "gbk") -> bytes:
        size = wire_length()
        raw = (ct.c_ubyte * size)()
        source = self.to_native(encoding)
        convert = entry(
            "cy_hdt_pack", Status, ct.POINTER(_Record), ct.POINTER(ct.c_ubyte), ct.c_size_t
        )
        _check(convert(ct.byref(source), raw, size))
        return bytes(raw)

    @classmethod
    def decode(cls, source: _Record, encoding: str) -> "Reading":
        fields = source.as_dict()
        for key in ("store", "terminal", "sku", "lot", "zone", "name"):
            fields[key] = fields[key].decode(encoding)
        moment = f"{fields.pop('day'):08d}{fields.pop('time'):06d}"
        fields["at"] = dt.datetime.strptime(moment, "%Y%m%d%H%M%S").isoformat()
        name = entry("cy_hdt_type", ct.c_char_p, ct.c_int32)(fields["kind"])
        fields["kind"] = name.decode("ascii")
        fields["flags"] = tuple(flag.name.lower() for flag in Mode if int(flag) & source.flags)
        return cls(**fields)

    def external(self) -> dict:
        return {**vars(self), "flags": list(self.flags)}

    @property
    def workday(self):
        return self.at[:10]

    @property
    def position(self):
        return self.store, self.zone, self.sku, self.lot

    @property
    def sid(self):
        return f"{self.store}/{self.terminal}/{self.workday}/{self.sequence:06d}"


class Receiver:
    """接收端保留最后的未完成记录，下一次进纸从上次断开处继续。"""

    def __init__(self, policy: str = "strict", encoding: str = "gbk"):
        self.policy = Policy[policy.upper()]
        self.encoding = encoding
        self.pending = b""
        self.offset = 0
        self.received = []
        self.rejected = []
        self.progress = []

    def accept(self, data: bytes) -> dict:
        current = self.pending + data
        errors = []
        start = self.offset

        @_RECEIVE
        def receive(user, offset, row, status):
            if status:
                self.rejected.append({
                    "offset": start + offset,
                    "status": status,
                    "message": _hdt_message(status),
                })
            else:
                try:
                    self.received.append(Reading.decode(row.contents, self.encoding))
                except (ValueError, KeyError, UnicodeError) as exc:
                    errors.append(f"记录起点 {offset + start}，{exc}")
                    return 1
            return 0

        stats = _Progress()
        ingest = entry(
            "cy_hdt_read", Status, ct.c_char_p, ct.c_size_t, ct.c_int, _RECEIVE,
            ct.c_void_p, ct.POINTER(_Progress),
        )
        code = ingest(current, len(current), self.policy, receive, None, ct.byref(stats))
        self.pending = current[stats.consumed:]
        self.offset += stats.consumed
        log = {"offset": start, "size": len(data), **stats.as_dict()}
        self.progress.append(log)
        if errors:
            raise RegisterError(7, errors[0])
        if code and stats.reason:
            _check(stats.reason)
        check(code)
        return log

    def summary(self) -> dict:
        return {
            "readings": [row.external() for row in self.received],
            "rejected": self.rejected,
            "progress": self.progress,
            "accepted": len(self.received),
            "consumed": self.offset,
            "pending": len(self.pending),
            "counts": dict(Counter(row.kind for row in self.received)),
        }

    def close(self):
        if self.pending and self.policy == Policy.STRICT:
            _check(7)
        return self.summary()


def packets(data: bytes, block_size: int) -> Iterator[bytes]:
    if not block_size:
        yield data
    else:
        for index in range(0, len(data), block_size):
            yield data[index:index + block_size]


def pack_rows(readings: Iterable[dict], encoding: str = "gbk", defaults: dict | None = None):
    shared = defaults or {}
    rows = (Reading(**{**shared, **item}) for item in readings)
    return b"".join(row.encode(encoding) for row in rows)


def export_station(
    readings: list[dict], encoding: str = "gbk", defaults: dict | None = None,
    destination: str = "",
) -> dict:
    payload = pack_rows(readings, encoding, defaults)
    report = {"records": len(readings), "size": len(payload), "encoding": encoding}
    if destination:
        Path(destination).write_bytes(payload)
        report["destination"] = destination
    else:
        report["stream"] = base64.b64encode(payload).decode("ascii")
    return report


def import_station(
    path: str = "", stream: str = "", encoding: str = "gbk",
    block_size: int = 512, policy: str = "strict", **manifest
) -> dict:
    reader = Receiver(policy, encoding)
    if path:
        with Path(path).open("rb") as source:
            while segment := source.read(block_size or -1):
                reader.accept(segment)
    else:
        for segment in packets(base64.b64decode(stream), block_size):
            reader.accept(segment)
    return reader.close()


def tray(
    readings: list[dict], defaults: dict | None = None, encoding: str = "gbk",
    block_size: int = 512,
) -> dict:
    """发放给未接串口的盘点机，核对回收后的字段和数量。"""
    payload = pack_rows(readings, encoding, defaults)
    reader = Receiver("strict", encoding)
    for segment in packets(payload, block_size):
        reader.accept(segment)
    return reader.close()


class Arrival:
    def __init__(self):
        self.seen = set()
        self.ordered = []
        self.duplicates = []
        self.ranges = {}

    def ingest(self, stream: list[dict]):
        for source in stream:
            row = Reading(**source)
            marker = (row.store, row.terminal, row.sequence)
            if marker in self.seen:
                self.duplicates.append(row.sid)
                continue
            self.seen.add(marker)
            self.ordered.append(row)
            terminal = row.store, row.terminal, row.workday
            self.ranges.setdefault(terminal, []).append(row.sequence)

    def gaps(self):
        intervals = []
        for (store, unit, day), numbers in sorted(self.ranges.items()):
            prior = None
            for seq in sorted(numbers):
                if prior is not None and seq > prior + 1:
                    intervals.append({
                        "store": store, "terminal": unit, "day": day,
                        "first": prior + 1, "last": seq - 1,
                    })
                prior = seq
        return intervals

    def summary(self):
        return {
            "readings": [row.external() for row in self.ordered],
            "accepted": len(self.ordered),
            "duplicates": self.duplicates,
            "missing": self.gaps(),
        }


def receive_stations(batches: list[dict]) -> dict:
    archive = Arrival()
    for bundle in batches:
        if "readings" in bundle:
            archive.ingest(bundle["readings"])
        else:
            archive.ingest(import_station(**bundle)["readings"])
    return archive.summary()
