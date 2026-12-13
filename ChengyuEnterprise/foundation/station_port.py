"""门店并发接单口。登记槽位、设备通知、返还处理和换班。"""

from __future__ import annotations

import ctypes as ct
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import datetime
from enum import IntEnum, IntFlag
from threading import RLock

from .abi import Record, RegisterError, Status, check, entry


class Operation(IntEnum):
    RESERVE = 1
    SEND = 2
    WAIT = 3
    NOTIFY = 4
    COMPLETE = 5
    STOP = 6
    POST = 7
    ACQUIRE = 8
    RELEASE = 9
    INSPECT = 10
    REASSIGN = 11
    RENEW = 12
    SWEEP = 13
    REWIND = 14


class Stage(IntEnum):
    FREE = 0
    PREPARED = 1
    TRANSMITTED = 2
    WAITING = 3
    NOTIFIED = 4
    FINISHED = 5
    ABORTED = 6
    BROKEN = 7
    RECORDED = 8
    EXPIRED = 9


class Notice(IntFlag):
    PENDING = 1
    TAKEN = 2
    REDELIVERED = 4
    CLOSING = 8
    PINNED = 16


class Decision(IntEnum):
    ACCEPTED = 0
    STALE = 1
    UNKNOWN = 2
    SEQUENCE = 3
    BUSY = 4
    REPEATED = 5
    ENDED = 6
    FULL = 7
    DRAINING = 8
    OWNER = 9
    MISSING = 10


class _Command(Record):
    _fields_ = [
        ("handle", ct.c_uint64),
        ("now", ct.c_int64),
        ("expiry", ct.c_int64),
        ("result", ct.c_int64),
        ("operation", ct.c_int32),
        ("ticket", ct.c_int32),
        ("worker", ct.c_int32),
        ("channel", ct.c_int32),
        ("format", ct.c_int32),
        ("status", ct.c_int32),
    ]


class _Transfer(Record):
    _fields_ = [
        ("handle", ct.c_uint64),
        ("opened", ct.c_int64),
        ("changed", ct.c_int64),
        ("expiry", ct.c_int64),
        ("result", ct.c_int64),
        ("ticket", ct.c_int32),
        ("worker", ct.c_int32),
        ("channel", ct.c_int32),
        ("stage", ct.c_int32),
        ("notices", ct.c_int32),
        ("references", ct.c_int32),
        ("attempts", ct.c_int32),
        ("outcome", ct.c_int32),
        ("decision", ct.c_int32),
        ("previous", ct.c_int32),
    ]


class _Totals(Record):
    _fields_ = [
        ("created", ct.c_uint64),
        ("released", ct.c_uint64),
        ("completed", ct.c_uint64),
        ("abandoned", ct.c_uint64),
        ("notified", ct.c_uint64),
        ("reclaimed", ct.c_uint64),
        ("rejected", ct.c_uint64),
        ("active", ct.c_int32),
        ("free_slots", ct.c_int32),
        ("peak", ct.c_int32),
        ("closing", ct.c_int32),
    ]


@dataclass(frozen=True)
class Reference:
    ticket: str
    handle: int

    @property
    def slot(self):
        return self.handle & 0xffffffff

    @property
    def generation(self):
        return self.handle >> 32

    @property
    def label(self):
        return f"{self.slot}-{self.generation}"

    @classmethod
    def from_text(cls, ticket: str, source: str):
        slot, generation = source.split("-", 1)
        return cls(ticket, (int(generation) << 32) | int(slot))


class TextIndex:
    def __init__(self):
        self._numbers = {"": 0}
        self._labels = [""]

    def key(self, label: str) -> int:
        if label not in self._numbers:
            self._numbers[label] = len(self._labels)
            self._labels.append(label)
        return self._numbers[label]

    def text(self, key: int):
        return self._labels[key]


def seconds(value: str | int) -> int:
    if isinstance(value, int):
        return value
    current = datetime.fromisoformat(value)
    return current.toordinal() * 86400 + current.hour * 3600 + current.minute * 60 + current.second


class Port(AbstractContextManager):
    """句柄以槽位号和轮次组成，门店编号与接单口按进程登记。"""

    def __init__(self, capacity: int):
        self.capacity = capacity
        self._guard = RLock()
        self._labels = TextIndex()
        self._events = []
        self._registry = ct.c_uint64()
        self._keys = {}
        start = entry("cy_dock_open", Status, ct.c_int32, ct.POINTER(ct.c_uint64))
        check(start(capacity, ct.byref(self._registry)))

    def _reference(self, ticket: str, token: str | int = "") -> Reference:
        if not token:
            return self._keys.get(ticket, Reference(ticket, 0))
        return Reference.from_text(ticket, token) if isinstance(token, str) else Reference(ticket, token)

    def format_row(self, row: _Transfer) -> dict:
        ticket = self._labels.text(row.ticket)
        ref = Reference(ticket, row.handle)
        status = Decision(row.decision)
        return {
            "token": ref.label if row.handle else "",
            "slot": ref.slot,
            "generation": ref.generation,
            "ticket": ticket,
            "opened": row.opened,
            "changed": row.changed,
            "expiry": row.expiry,
            "result": row.result,
            "worker": self._labels.text(row.worker),
            "channel": self._labels.text(row.channel),
            "state": Stage(row.stage).name.lower(),
            "notices": [flag.name.lower() for flag in Notice if row.notices & flag],
            "references": row.references,
            "attempts": row.attempts,
            "status": row.outcome,
            "decision": status.name.lower(),
            "accepted": status == Decision.ACCEPTED,
            "previous": Stage(row.previous).name.lower(),
        }

    def act(
        self, action: str, ticket: str = "", at: str | int = 0, worker: str = "",
        channel: str = "", token: str | int = "", result: int = 0, status: int = 0,
        format: int = 2, ttl: int = 0, alias: str = "",
    ) -> dict:
        moment = seconds(at)
        operation = Operation[action.upper()]
        with self._guard:
            target = self._reference(ticket, token)
            command = _Command(
                target.handle, moment, moment + ttl if ttl else 0, result, operation,
                self._labels.key(ticket), self._labels.key(worker), self._labels.key(channel),
                format, status,
            )
            record = _Transfer()
            invoke = entry(
                "cy_dock_execute", Status, ct.c_uint64,
                ct.POINTER(_Command), ct.POINTER(_Transfer),
            )
            check(invoke(self._registry, ct.byref(command), ct.byref(record)))
            if record.decision == Decision.ACCEPTED and operation == Operation.RESERVE:
                ref = Reference(ticket, record.handle)
                self._keys[ticket] = ref
                if alias:
                    self._keys[alias] = ref
            view = self.format_row(record)
            event = {
                "action": action, "requested": ticket, "at": at,
                "format": format, **view,
            }
            self._events.append(event)
            return event

    def reserve(self, ticket: str, at: str | int, channel: str, ttl: int = 0) -> Reference:
        event = self.act("reserve", ticket=ticket, at=at, channel=channel, ttl=ttl)
        if not event["accepted"]:
            raise RegisterError(8, f"接单口不能接收 {ticket}，{event['decision']}")
        return self._keys[ticket]

    def inspect(self, ticket: str, at: str | int = 0):
        return self.act("inspect", ticket, at)

    def snapshot(self) -> dict:
        with self._guard:
            state = _Totals()
            records = (_Transfer * self.capacity)()
            count = ct.c_size_t()
            read = entry(
                "cy_dock_read", Status, ct.c_uint64,
                ct.POINTER(_Transfer), ct.c_size_t, ct.POINTER(ct.c_size_t), ct.POINTER(_Totals),
            )
            check(read(
                self._registry, records, self.capacity, ct.byref(count), ct.byref(state)
            ))
            items = [self.format_row(record) for record in records[:count.value]]
            return {
                "capacity": self.capacity,
                "totals": state.as_dict(),
                "active": items,
                "history": list(self._events),
            }

    def close(self, drain: bool = False):
        with self._guard:
            if not self._registry.value:
                return True
            close = entry("cy_dock_close", Status, ct.c_uint64, ct.c_int32)
            status = close(self._registry, drain)
            if status == 11:
                return False
            check(status)
            self._registry.value = 0
            return True

    def __exit__(self, exc_type, exc, traceback):
        self.close()


def station_trace(events: list[dict], capacity: int = 8, through: str | int | None = None) -> dict:
    """逐项登记交接日志，包括超时回收、换班和补发。"""
    last = seconds(through) if through is not None else None
    with Port(capacity) as dock:
        for event in events:
            if last is not None and seconds(event.get("at", 0)) > last:
                continue
            dock.act(**event)
        return dock.snapshot()


def station_report(traces: list[dict]) -> dict:
    occupancy = []
    failures = []
    releases = []
    counts = {}
    timeline = []
    for number, trace in enumerate(traces, 1):
        summary = trace["totals"]
        occupancy.append({
            "port": number,
            "capacity": trace["capacity"],
            "peak": summary["peak"],
            "active": summary["active"],
            "rejected": summary["rejected"],
            "expired": summary["reclaimed"],
        })
        for event in trace["history"]:
            key = event["channel"] or event["worker"]
            group = counts.setdefault(key, {
                "transmitted": 0, "settled": 0, "cancelled": 0, "rejected": 0,
                "volume": 0, "failed": 0,
            })
            if not event["accepted"]:
                group["rejected"] += 1
                failures.append({
                    "port": number, "at": event["at"], "action": event["action"],
                    "ticket": event["requested"], "reason": event["decision"],
                })
            elif event["action"] == "send":
                group["transmitted"] += 1
            elif event["action"] == "complete":
                group["settled"] += 1
                if event["status"]:
                    group["failed"] += 1
                else:
                    group["volume"] += event["result"]
            elif event["action"] == "stop":
                group["cancelled"] += 1
            elif event["action"] == "release" and not event["references"]:
                releases.append({
                    "port": number, "ticket": event["ticket"], "channel": key,
                    "duration": event["changed"] - event["opened"],
                    "attempts": event["attempts"],
                })
        for row in trace["active"]:
            timeline.append({
                "port": number, "channel": row["channel"], "ticket": row["ticket"],
                "worker": row["worker"], "state": row["state"], "token": row["token"],
                "since": row["changed"], "expiry": row["expiry"],
            })
    return {
        "occupancy": occupancy,
        "pending": sorted(timeline, key=lambda row: row["since"]),
        "channels": counts,
        "rejected": failures,
        "leases": releases,
    }
