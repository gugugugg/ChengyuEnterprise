"""门店后台作业。出单、称重价目表、上传和试算由本机工作线程分派。"""

from __future__ import annotations

import ctypes as ct
from collections import defaultdict
from dataclasses import dataclass, field
from enum import IntFlag
from functools import lru_cache
from threading import Lock
from typing import Callable

from .abi import Record, RegisterError, Status, check, entry
from .dispatching import Labels, Policy, Reason, _Policy, _Request, _request


class Option(IntFlag):
    QUIET = 1
    STRICT = 2
    PINNED = 4
    SHARE = 8


_STATE = {
    0: "waiting",
    1: "working",
    2: "success",
    3: "retry",
    4: "failed",
    5: "skipped",
    6: "dependency",
    7: "unavailable",
    8: "cancelled",
    9: "held",
}


class _Operator(Record):
    _fields_ = [
        ("store", ct.c_int32),
        ("desk", ct.c_int32),
        ("clerk", ct.c_int32),
        ("department", ct.c_int32),
        ("shift", ct.c_int32),
        ("window", ct.c_int32),
        ("language", ct.c_int32),
        ("account", ct.c_int32),
    ]


class _Item(Record):
    _fields_ = [
        ("rank", _Request),
        ("owner", _Operator),
        ("device", ct.c_int32),
        ("channel", ct.c_int32),
        ("flags", ct.c_int32),
        ("withdrawn", ct.c_int32),
        ("predecessor", ct.c_int32),
        ("attempts", ct.c_int32),
        ("callback", ct.c_int32),
        ("station", ct.c_int32),
    ]


class _Assignment(Record):
    _fields_ = [
        ("owner", _Operator),
        ("index", ct.c_int32),
        ("worker", ct.c_int32),
        ("attempt", ct.c_int32),
        ("dispatch", ct.c_int32),
        ("priority", ct.c_int32),
        ("device", ct.c_int32),
        ("channel", ct.c_int32),
        ("callback", ct.c_int32),
        ("handle", ct.c_int64),
    ]


class _Outcome(Record):
    _fields_ = [
        ("owner", _Operator),
        ("worker", ct.c_int32),
        ("state", ct.c_int32),
        ("status", ct.c_int32),
        ("attempts", ct.c_int32),
        ("dispatch", ct.c_int32),
        ("completed", ct.c_int32),
        ("priority", ct.c_int32),
        ("flags", ct.c_int32),
        ("callback", ct.c_int32),
        ("previous", ct.c_int32),
        ("elapsed_us", ct.c_int64),
        ("handle", ct.c_int64),
    ]


class _Machine(Record):
    _fields_ = [
        ("id", ct.c_int32),
        ("capacity", ct.c_int32),
        ("online", ct.c_int32),
        ("assigned", ct.c_int32),
    ]


class _Options(Record):
    _fields_ = [
        ("workers", ct.c_int32),
        ("default_capacity", ct.c_int32),
        ("order", _Policy),
    ]


class _Metrics(Record):
    _fields_ = [
        ("workers", ct.c_int32),
        ("ready", ct.c_int32),
        ("success", ct.c_int32),
        ("skipped", ct.c_int32),
        ("failure", ct.c_int32),
        ("postponed", ct.c_int32),
        ("peak", ct.c_int32),
        ("devices", ct.c_int32),
        ("elapsed_us", ct.c_int64),
    ]


_CALLBACK = ct.CFUNCTYPE(Status, ct.c_void_p, ct.POINTER(_Assignment))


class Directory:
    def __init__(self):
        self.stores = Labels()
        self.kinds = Labels()
        self.store_names = {}
        self.identifiers = {"": 0}
        self.values = [""]

    def take(self, code: str) -> int:
        if code not in self.identifiers:
            self.identifiers[code] = len(self.values)
            self.values.append(code)
        return self.identifiers[code]

    def name(self, number: int) -> str:
        return self.values[number]

    def operator(self, store: str, context: dict) -> _Operator:
        values = {}
        for key, ctype in _Operator._fields_:
            if key == "store":
                values[key] = self.take(store)
            else:
                values[key] = self.take(context.get(key, ""))
        return _Operator(**values)

    def describe(self, source: _Operator) -> dict:
        return {key: self.name(value) for key, value in source.as_dict().items()}


@dataclass(frozen=True)
class Machine:
    id: str
    capacity: int = 1
    online: bool = True
    assigned: int = 0

    def native(self, directory: Directory):
        return _Machine(directory.take(self.id), self.capacity, self.online, self.assigned)


@dataclass(frozen=True)
class Job:
    id: str
    kind: str
    store_id: str
    seq: int
    payload: dict = field(default_factory=dict)
    context: dict = field(default_factory=dict)
    priority: int = 5
    age: int = 0
    remaining: int | None = None
    retries: int = 0
    paused: bool = False
    manual: int = 0
    device: str = ""
    channel: str = "counter"
    callback: str = ""
    cancelled: bool = False
    previous: str = ""
    strict: bool = True
    quiet: bool = False
    station: int = 0
    attempts: int = 1
    links: dict[str, str] = field(default_factory=dict)
    result_key: str = ""

    def prepare(self, directory: Directory, ordinals: dict[str, int]) -> _Item:
        flags = Option(0)
        if self.quiet:
            flags |= Option.QUIET
        if self.strict:
            flags |= Option.STRICT
        if self.station:
            flags |= Option.PINNED
        if self.previous and self.previous not in ordinals:
            raise RegisterError(2, f"{self.id} 的前置单据 {self.previous} 不在当前批次")
        dependency = ordinals[self.previous] + 1 if self.previous else 0
        return _Item(
            _request(vars(self), directory.stores, directory.kinds),
            directory.operator(self.store_id, self.context),
            directory.take(self.device), directory.take(self.channel),
            int(flags), self.cancelled, dependency, self.attempts,
            directory.take(self.callback or self.id), self.station,
        )


def _read_path(source, path: str):
    current = source
    if path:
        for item in path.split("."):
            if isinstance(current, (list, tuple)):
                current = current[int(item)]
            else:
                current = current[item]
    return current


def _read(context: dict, previous: dict | list | None, spec: str):
    head, _, path = spec.partition(".")
    if head == "previous":
        return _read_path(previous, path)
    if head == "owner":
        return _read_path(context, path)
    raise RegisterError(3, f"接单字段来源未定义 {head}")


def _cashier_slip(receipt: dict, printer: dict | None = None):
    from .printshop import Printer
    from .receipt import Roll
    device = Printer(**(printer or {}))
    rows = Roll(device.width).sale(receipt)
    pieces = []
    for text in rows:
        pieces.extend(device.fit(text))
    return {
        "printer": device.name, "ref": receipt["id"],
        "lines": device.emit(pieces),
    }


def _list_cards(lines: list[dict], owner: str, store: str, shift: str = ""):
    count = len(lines)
    available = sum(item["amount"] for item in lines if item.get("approved", False))
    total = sum(item["amount"] for item in lines)
    return {
        "owner": owner, "store": store, "shift": shift, "vouchers": count,
        "total": total, "approved": available, "pending": total - available,
    }


@lru_cache(maxsize=1)
def handlers() -> dict[str, Callable]:
    from integrations.legacy import handheld, priceboard
    from . import branch_sync, bridge, card_archive, club_counter, devices, printshop, stock
    from . import aftercare, coupons, forecast, freight, member, shelf_count
    from . import cash_fx, forex, foreign_tender, fx_reports
    return {
        "rate-board": forex.market_board,
        "fx-batch": forex.market_batch,
        "fx-post": foreign_tender.currency_shift,
        "fx-slip": fx_reports.fx_slip,
        "float": cash_fx.cash_profile,
        "cashier": _cashier_slip,
        "voucher-list": _list_cards,
        "paper": devices.paper_preview,
        "form": printshop.stationery,
        "stock-sheet": printshop.stock_sheet,
        "count-sheet": printshop.count_sheet,
        "stock-post": branch_sync.post_stock,
        "branch-day": branch_sync.import_day,
        "stock-join": branch_sync.join_balances,
        "shelf-count": shelf_count.count_session,
        "shelf-day": shelf_count.count_and_post,
        "barcodes": priceboard.key_rollout,
        "shelf-labels": priceboard.shelf_labels,
        "device-tray": handheld.tray,
        "weigh": priceboard.weigh_samples,
        "release": stock.release,
        "wave": stock.dispatch_wave,
        "forecast": forecast.stock_sheet,
        "allocate": freight.allocate,
        "charge": bridge.basket,
        "member-offer": member.member_offer,
        "card-transfer": card_archive.migrate_cards,
        "club-shift": club_counter.club_shift,
        "coupons": coupons.coupon_book,
        "aftercare": aftercare.aftercare,
    }


class Group:
    """每组任务借用本机工作线程，所有回执在本组关闭前归还。"""

    def __init__(self, tasks: list[Job], machines: list[Machine], settings: _Options):
        self.directory = Directory()
        self.tasks = tasks
        self.ordinals = {job.id: index for index, job in enumerate(tasks)}
        if len(self.ordinals) != len(tasks):
            raise RegisterError(9, "作业号在同批次内重复")
        self.machines = machines
        self.options = settings
        self.results = {}
        self.errors = {}
        self.lock = Lock()
        self.started = []
        self.events = []
        self.operations = handlers()

    def _prepare(self, job: Job, owner: dict):
        payload = dict(job.payload)
        if job.links:
            with self.lock:
                previous = self.results.get(job.previous)
            for field, source in job.links.items():
                payload[field] = _read(owner, previous, source)
        return payload

    def work(self, transfer: _Assignment):
        task = self.tasks[transfer.index]
        owner = self.directory.describe(transfer.owner)
        route = self.directory.name(transfer.callback)
        ticket = {
            "id": task.id, "worker": transfer.worker, "device": task.device,
            "handle": transfer.handle, "attempt": transfer.attempt,
            "dispatch": transfer.dispatch, "callback": route, "owner": owner,
        }
        with self.lock:
            self.started.append(ticket)
        try:
            if task.kind not in self.operations:
                raise RegisterError(3, f"设备作业类型未登记 {task.kind}")
            inputs = self._prepare(task, owner)
            answer = self.operations[task.kind](**inputs)
            value = _read_path(answer, task.result_key)
            with self.lock:
                self.results[task.id] = value
                self.events.append({**ticket, "status": 0})
            return 0
        except Exception as exc:
            code = exc.code if isinstance(exc, RegisterError) else 7
            message = str(exc)
            with self.lock:
                self.events.append({**ticket, "status": code})
                self.errors.setdefault(task.id, []).append({
                    "attempt": transfer.attempt,
                    "status": code, "message": message,
                })
            return code

    def report(self, reply, metadata: _Metrics):
        detail = []
        responses = defaultdict(list)
        faults = []
        for job, result in zip(self.tasks, reply):
            callback = self.directory.name(result.callback)
            value = self.results.get(job.id)
            row = {
                "id": job.id, "kind": job.kind, "store_id": job.store_id,
                "previous": job.previous, "callback": callback, "channel": job.channel,
                "device": job.device, "owner": self.directory.describe(result.owner),
                "worker": result.worker, "handle": result.handle,
                "dispatch": result.dispatch, "finished": result.completed,
                "attempts": result.attempts, "state": _STATE[result.state],
                "priority": result.priority, "status": result.status,
                "reasons": [flag.name.lower() for flag in Reason if result.flags & flag],
                "elapsed_us": result.elapsed_us,
            }
            if result.status:
                errors = self.errors.get(job.id, [])
                row["messages"] = errors
                faults.extend({"id": job.id, **message} for message in errors)
            if not job.quiet:
                responses[callback].append({"id": job.id, "state": row["state"], "value": value})
            detail.append(row)
        return {
            "metrics": metadata.as_dict(),
            "jobs": detail,
            "receipts": dict(responses),
            "faults": faults,
            "dispatched": [row["id"] for row in sorted(self.started, key=lambda e: e["dispatch"])],
            "completed": [
                row["id"] for row in sorted(detail, key=lambda e: e["finished"]) if row["attempts"]
            ],
        }

    def run(self):
        requests = (_Item * len(self.tasks))(
            *(task.prepare(self.directory, self.ordinals) for task in self.tasks)
        )
        machines = (_Machine * len(self.machines))(
            *(machine.native(self.directory) for machine in self.machines)
        )
        reply = (_Outcome * len(self.tasks))()
        metrics = _Metrics()

        @_CALLBACK
        def process(target, ticket):
            return self.work(ticket.contents)

        execute = entry(
            "cy_run_group", Status, ct.POINTER(_Item), ct.c_size_t,
            ct.POINTER(_Machine), ct.c_size_t, ct.POINTER(_Options),
            _CALLBACK, ct.c_void_p, ct.POINTER(_Outcome), ct.POINTER(_Metrics),
        )
        check(execute(
            requests, len(requests), machines, len(machines), ct.byref(self.options),
            process, None, reply, ct.byref(metrics),
        ))
        return self.report(reply, metrics)


def run_jobs(
    jobs: list[dict], machines: list[dict] | None = None, workers: int = 3,
    default_capacity: int = 1, policy: dict | None = None,
) -> dict:
    tasks = [Job(**{"seq": index, **source}) for index, source in enumerate(jobs, 1)]
    equipment = [Machine(**item) for item in machines or ()]
    mode = _Options(workers, default_capacity, Policy(**(policy or {})).native())
    return Group(tasks, equipment, mode).run()
