"""门店作业队列的优先级和并行上限。"""

from __future__ import annotations

import ctypes as ct
from collections import Counter
from dataclasses import dataclass
from enum import IntFlag
from typing import Iterable

from .abi import Record, Status, entry, check


class Reason(IntFlag):
    ESCALATED = 1
    AGED = 2
    DEADLINE = 4
    RETRY = 8
    PAUSED = 16
    YIELDED = 32
    STORE_LIMIT = 64
    LANE_LIMIT = 128


class _Request(Record):
    _fields_ = [
        ("sequence", ct.c_int64),
        ("elapsed", ct.c_int64),
        ("remaining", ct.c_int64),
        ("priority", ct.c_int32),
        ("store", ct.c_int32),
        ("kind", ct.c_int32),
        ("retries", ct.c_int32),
        ("pausing", ct.c_int32),
        ("manual", ct.c_int32),
    ]


class _Policy(Record):
    _fields_ = [
        ("seconds_per_level", ct.c_int64),
        ("due_soon", ct.c_int64),
        ("store_run", ct.c_int32),
        ("kind_run", ct.c_int32),
        ("retry_levels", ct.c_int32),
        ("maximum", ct.c_int32),
    ]


class _Lane(Record):
    _fields_ = [
        ("store", ct.c_int32),
        ("kind", ct.c_int32),
        ("running", ct.c_int32),
        ("capacity", ct.c_int32),
    ]


class _Rank(Record):
    _fields_ = [
        ("index", ct.c_size_t),
        ("priority", ct.c_int32),
        ("levels", ct.c_int32),
        ("flags", ct.c_int32),
        ("lane", ct.c_int32),
        ("position", ct.c_int32),
        ("selected", ct.c_int32),
    ]


class Labels:
    def __init__(self):
        self.identities = {}

    def key(self, code: str):
        if code is None or code == "*":
            return 0
        return self.identities.setdefault(code, 1 + len(self.identities))


@dataclass(frozen=True)
class Policy:
    seconds_per_level: int = 300
    due_soon: int = 0
    store_run: int = 0
    kind_run: int = 0
    retry_levels: int = 0
    maximum: int = 0

    def native(self):
        return _Policy(
            self.seconds_per_level, self.due_soon, self.store_run, self.kind_run,
            self.retry_levels, self.maximum,
        )


@dataclass(frozen=True)
class Lane:
    capacity: int
    store_id: str = "*"
    kind: str = "*"
    running: int = 0
    name: str = ""

    def native(self, stores: Labels, kinds: Labels):
        return _Lane(
            stores.key(self.store_id), kinds.key(self.kind), self.running, self.capacity
        )


def _request(source: dict, stores: Labels, kinds: Labels):
    remaining = source.get("remaining")
    return _Request(
        source["seq"], source.get("age", 0),
        remaining if remaining is not None else 2**63 - 1,
        source["priority"], stores.key(source.get("store_id", "")),
        kinds.key(source.get("kind", "")), source.get("retries", 0),
        bool(source.get("paused", False)), source.get("manual", 0),
    )


def _native(rows: list[dict], policy: Policy, lanes: list[Lane]):
    stores, kinds = Labels(), Labels()
    batch = (_Request * len(rows))(*(_request(row, stores, kinds) for row in rows))
    resources = (_Lane * len(lanes))(*(lane.native(stores, kinds) for lane in lanes))
    order = (_Rank * len(rows))()
    mode = policy.native()
    prioritize = entry(
        "cy_task_order", Status, ct.POINTER(_Request), ct.c_size_t,
        ct.POINTER(_Policy), ct.POINTER(_Lane), ct.c_size_t, ct.POINTER(_Rank),
    )
    check(prioritize(batch, len(batch), ct.byref(mode), resources, len(lanes), order))
    return order


def task_order(rows: list[dict]) -> list[str]:
    """9 级优先，等待满 5 分钟升一级，生效级别相同按收单序号先后。"""
    return [rows[item.index]["id"] for item in _native(rows, Policy(), [])]


def dispatch_batch(
    rows: list[dict], policy: dict | None = None, lanes: list[dict] | None = None,
):
    settings = Policy(**(policy or {}))
    resources = [Lane(**item) for item in lanes or ()]
    schedule = _native(rows, settings, resources)
    ranking = []
    accepted = []
    backlog = []
    occupancy = Counter()
    for item in schedule:
        row = rows[item.index]
        group = resources[item.lane - 1] if item.lane else None
        detail = {
            "id": row["id"],
            "store_id": row.get("store_id", ""),
            "kind": row.get("kind", ""),
            "seq": row["seq"],
            "base": row["priority"],
            "priority": item.priority,
            "age": row.get("age", 0),
            "levels": item.levels,
            "reasons": [reason.name.lower() for reason in Reason if item.flags & reason],
            "position": item.position,
            "lane": group.name if group else "",
            "accepted": bool(item.selected),
        }
        ranking.append(detail)
        if item.selected:
            accepted.append(row["id"])
            occupancy[row.get("store_id", "")] += 1
        else:
            backlog.append(row["id"])
    return {
        "ranking": ranking,
        "accepted": accepted,
        "backlog": backlog,
        "by_store": dict(occupancy),
    }
