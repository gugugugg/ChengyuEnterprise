"""夜班传输中心。排班、路由、运行回执及报表归档。"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Iterable

from integrations.legacy import tape

from .abi import RegisterError
from .job_journal import Export, ReceiptBoard, Relay, StationBook, statement_packet
from .job_pool import Job
from .station_port import Port, station_report
from .work_calendar import Order, plan_window, schedule_sheet


def _fields(cls, source: dict):
    return {name: value for name, value in source.items() if name in cls.__annotations__}


def _time(stamp: str):
    return datetime.fromisoformat(stamp)


def _elapsed(first: str, last: str):
    return (_time(last) - _time(first)) // timedelta(seconds=1)


def _quantile(values: list[int], numerator: int, denominator: int = 100):
    if not values:
        return 0
    index = (len(values) * numerator + denominator - 1) // denominator
    return sorted(values)[max(0, index - 1)]


def _measure(values: list[int]):
    return {
        "count": len(values),
        "minimum": min(values, default=0),
        "average": sum(values) // len(values) if values else 0,
        "median": _quantile(values, 50),
        "p90": _quantile(values, 90),
        "p95": _quantile(values, 95),
        "maximum": max(values, default=0),
    }


@dataclass(frozen=True)
class Cutoff:
    name: str
    starts: str
    ends: str
    terminal: str
    counter: str
    paper: str
    workers: int
    capacity: int
    exchanges: bool
    printer: dict | None


class TransferDay:
    def __init__(
        self, schedule: Cutoff, jobs: list[dict], stations: list[dict],
        devices: list[dict], routes: list[dict], changes: list[dict],
        policy: dict, override: dict | None,
    ):
        self.shift = schedule
        self.stations = stations
        self.devices = devices
        self.routes = routes
        self.changes = changes
        self.policy = policy
        self.override = override or {}
        self.jobs = {}
        self.exports = {}
        self.orders = []
        self.review = []
        self.desk = {}
        for seq, source in enumerate(jobs, 1):
            item = {"seq": seq, **source}
            key = item["id"]
            if key in self.jobs:
                raise RegisterError(9, f"作业号 {key} 已经在夜班队列")
            self.jobs[key] = _fields(Job, item)
            self.orders.append(_fields(Order, item))
            if "export" in item:
                fields = {"job": key, "ticket": key, "kind": item["kind"], **item["export"]}
                self.exports[key] = _fields(Export, fields)

    def plan(self):
        return plan_window(
            self.shift.starts, self.shift.ends, self.orders, self.stations,
            self.devices, self.policy, self.changes,
        )

    def register(self, relay: Relay):
        for route in self.routes:
            relay.act("listen", **{"at": self.shift.starts, **route})

    def request(self, plan: dict):
        self.desk = {row["id"]: row for row in plan["jobs"]}
        requests = []
        exports = []
        assigned = set(plan["sequence"])
        for seq, key in enumerate(plan["sequence"], 1):
            source = dict(self.jobs[key])
            detail = self.desk[key]
            context = {"desk": detail["operator"], **source.pop("context", {})}
            previous = source.get("previous")
            if isinstance(previous, (tuple, list)):
                previous = previous[-1] if previous else ""
            if previous and previous not in assigned:
                self.review.append({"id": key, "reason": "missing_input", "previous": previous})
                continue
            requests.append({
                **source, "seq": seq, "priority": detail["effective"],
                "previous": previous or "", "context": context, "age": 0,
            })
            if key in self.exports:
                exports.append(self.exports[key])
        for key in plan["pending"]:
            reason = self.desk[key]["note"] or "unplanned"
            self.review.append({"id": key, "reason": reason})
        return requests, exports

    def operate(self, plan: dict):
        requests, exports = self.request(plan)
        active = [
            {
                "id": machine["name"],
                "capacity": machine.get("capacity", 1),
                "online": machine.get("online", True),
            }
            for machine in self.devices
        ]
        till = StationBook(self.shift.terminal)
        with till, ReceiptBoard() as host, Port(self.shift.capacity) as slots:
            relay = Relay(till, host, slots)
            self.register(relay)
            result = relay.act(
                "batch", at=self.shift.ends, batch=self.shift.name,
                jobs=requests, machines=active, workers=self.shift.workers, exports=exports,
                **self.override,
            )
            for omission in result["omitted"]:
                self.review.append({"id": omission["job"], "reason": omission["reason"]})
            if self.shift.exchanges:
                for document in result["created"]:
                    relay.act(
                        "transfer", at=self.shift.ends, ticket=document["ticket"],
                        revision=document["revision"],
                    )
                destinations = {
                    item["destination"] for item in host.report()["routes"] if item["active"]
                }
                for target in sorted(destinations):
                    relay.act("collect", destination=target, at=self.shift.ends)
            return relay.report()

    def reconcile(self, summary: dict):
        file = tape.from_board(self.shift.paper, self.shift.ends, self.shift.counter, summary)
        check = tape.reconcile_tape(
            summary["local"]["documents"], file["text"], self.shift.terminal, file["encoding"],
        )
        return {"file": file, "review": check}

    def run(self):
        schedule = self.plan()
        relay = self.operate(schedule)
        signed = self.reconcile(relay)
        printer = self.shift.printer
        branch = self.shift.terminal
        reference = self.shift.name
        forms = {
            "staff": schedule_sheet(schedule, reference, branch, printer),
            "settlement": statement_packet(relay, reference, printer),
        }
        return {
            "name": self.shift.name, "schedule": schedule,
            "relay": relay, "tape": signed, "copies": forms,
            "review": self.review, "jobs": job_totals([relay]),
            "operator_summary": staffing_report(schedule, relay),
        }


def overnight(
    name: str, starts: str, ends: str, terminal: str, counter: str,
    jobs: list[dict], stations: list[dict], routes: list[dict] | None = None,
    devices: list[dict] | None = None, policy: dict | None = None,
    changes: list[dict] | None = None, workers: int = 3, capacity: int = 6,
    exchanges: bool = True, printer: dict | None = None, paper: str = "",
    override: dict | None = None,
):
    """先按夜间可用机时排产，然后将当班能完成的作业送入本机执行。"""
    cutoff = Cutoff(
        name, starts, ends, terminal, counter, paper or name, workers, capacity, exchanges, printer,
    )
    desk = TransferDay(
        cutoff, jobs, stations, devices or [], routes or [], changes or [], policy or {}, override,
    )
    return desk.run()


def job_totals(shifts: list[dict]):
    by_store = defaultdict(Counter)
    by_kind = defaultdict(list)
    channel = defaultdict(list)
    duration = []
    pending = []
    retry = []
    completion = []
    errors = []
    registries = []
    posted = 0
    for report in shifts:
        terminal = report["terminal"]
        registries.append(report["ports"])
        for job in report["local"]["jobs"]:
            store = by_store[job["store"]]
            store["requests"] += 1
            store[job["status"]] += 1
            if job["started"]:
                store["elapsed_us"] += job["elapsed_us"]
                duration.append(job["elapsed_us"])
                by_kind[job["kind"]].append(job["elapsed_us"])
            if job["status"] in ("held", "unavailable", "dependency"):
                pending.append({
                    "terminal": terminal, "id": job["id"], "batch": job["batch"],
                    "store": job["store"], "status": job["status"], "kind": job["kind"],
                })
        for failure in report["local"]["errors"]:
            errors.append({"terminal": terminal, **failure})
        for item in report["local"]["queue"]:
            if item["attempts"] > 1:
                retry.append({
                    "terminal": terminal,
                    "ticket": item["ticket"],
                    "revision": item["revision"],
                    "attempts": item["attempts"],
                    "last": item["dispatched"],
                })
            if item["stage"] == "posted":
                posted += 1
                latency = _elapsed(item["created"], item["confirmed"])
                completion.append(latency)
                channel[item["channel"]].append(latency)
    return {
        "stations": station_report(registries),
        "processing_us": _measure(duration),
        "delivery_seconds": _measure(completion),
        "by_store": [{"store": key, **data} for key, data in sorted(by_store.items())],
        "processing_by_kind": [
            {"kind": key, **_measure(data)} for key, data in sorted(by_kind.items())
        ],
        "delivery_by_channel": [
            {"channel": key, **_measure(data)} for key, data in sorted(channel.items())
        ],
        "posted": posted,
        "pending": pending,
        "repeated": retry,
        "errors": errors,
    }


def staffing_report(plan: dict, relay: dict):
    estimated = {row["id"]: row for row in plan["jobs"]}
    stations = {station["name"]: station for station in plan["stations"]}
    groups = defaultdict(Counter)
    by_job = []
    for result in relay["local"]["jobs"]:
        item = estimated.get(result["id"])
        if item is None:
            continue
        name = item["operator"] or "unassigned"
        clerk = groups[name]
        clerk["handled"] += 1
        clerk["expected_seconds"] += item["duration"]
        clerk["setup_seconds"] += item["changeover"]
        clerk["wait_seconds"] += item["waited"]
        clerk["delayed_seconds"] += item["delay"]
        clerk["run_us"] += result["elapsed_us"]
        if result["status"] == "success":
            clerk["completed"] += 1
        else:
            clerk["incomplete"] += 1
        by_job.append({
            "id": result["id"], "station": name, "estimated": item["duration"],
            "waited": item["waited"], "delay": item["delay"], "outcome": result["status"],
            "worker": result["worker"], "elapsed_us": result["elapsed_us"],
        })
    totals = []
    for key, group in sorted(groups.items()):
        station = stations.get(key, {})
        totals.append({
            "station": key, **group,
            "labor_cost": station.get("labor_cost", 0),
            "capacity_seconds": station.get("capacity_seconds", 0),
            "idle_seconds": station.get("idle_seconds", 0),
        })
    return {"operators": totals, "detail": by_job}


@dataclass(frozen=True)
class Target:
    kind: str
    seconds: int
    goal_bp: int = 9500
    channel: str = ""
    store: str = ""
    cost_per_late: int = 0

    def covers(self, job: dict):
        if self.kind and self.kind != job["kind"]:
            return False
        if self.store and self.store != job["store_id"]:
            return False
        return True


def service_level(plans: list[dict], targets: list[dict]):
    """按实际排班结果复核承诺完成时间。"""
    measurements = []
    delays = []
    for source in targets:
        contract = Target(**source)
        expected = 0
        actual = 0
        samples = []
        for run_index, plan in enumerate(plans, 1):
            for job in plan["jobs"]:
                if not contract.covers(job) or job["state"] == "cancelled":
                    continue
                expected += 1
                duration = job["waited"] + job["duration"] + job["changeover"]
                if job["state"] == "done":
                    samples.append(duration)
                if job["state"] == "done" and duration <= contract.seconds:
                    actual += 1
                else:
                    delays.append({
                        "period": run_index, "store": job["store_id"], "kind": job["kind"],
                        "id": job["id"], "limit": contract.seconds, "observed": duration,
                        "state": job["state"], "late": max(0, duration - contract.seconds),
                    })
        ratio = (actual * 10000 + expected // 2) // expected if expected else None
        measurements.append({
            "kind": contract.kind, "store": contract.store, "limit": contract.seconds,
            "total": expected, "met": actual, "level_bp": ratio, "goal_bp": contract.goal_bp,
            "achieved": None if ratio is None else ratio >= contract.goal_bp,
            "penalty": (expected - actual) * contract.cost_per_late, "seconds": _measure(samples),
        })
    return {
        "contracts": measurements, "late": delays,
        "total_penalty": sum(item["penalty"] for item in measurements),
    }


def predict_duration(
    plans: list[dict], adjustments: list[dict] | None = None,
    default_setup: int = 0, rounding: int = 5,
):
    """按同类设备最近各班的实际耗时给下一轮机时申请建议。"""
    observed = defaultdict(list)
    setup = defaultdict(list)
    for plan in plans:
        for event in plan["jobs"]:
            if event["state"] != "done":
                continue
            key = event["kind"], event["device"]
            observed[key].append(event["duration"])
            setup[key].append(event["changeover"])
    for change in adjustments or ():
        key = change["kind"], change.get("device", "")
        observed[key].append(change["seconds"])
        if "setup" in change:
            setup[key].append(change["setup"])
    estimates = []
    for (kind, device), seconds in sorted(observed.items()):
        data = _measure(seconds)
        setup_data = [time for time in setup[kind, device] if time]
        proposal = -(-data["p90"] // rounding) * rounding
        estimates.append({
            "kind": kind, "device": device, "observed": data,
            "seconds": proposal,
            "changeover": _quantile(setup_data, 50) if setup_data else default_setup,
        })
    return {"estimates": estimates}


def grouped_windows(
    starts: str, ends: str, plans: list[dict], interval: int = 900, group: str = "operator"
):
    """把排班明细拆到各时段，供班组查看拥挤时点。"""
    begin = _time(starts)
    finish = _time(ends)
    blocks = defaultdict(Counter)
    labels = set()
    if interval <= 0:
        raise RegisterError(1, "请输入正数秒作为统计时段")
    for plan in plans:
        for job in plan["jobs"]:
            if job["state"] != "done":
                continue
            key = job[group]
            labels.add(key)
            first = max(begin, _time(job["starts"]))
            last = min(finish, _time(job["ends"]))
            current = first
            while current < last:
                index = (current - begin) // timedelta(seconds=interval)
                cut = min(last, begin + timedelta(seconds=(index + 1) * interval))
                bucket = blocks[index, key]
                bucket["seconds"] += (cut - current) // timedelta(seconds=1)
                bucket["jobs"] += 1
                if current == first:
                    bucket["started"] += 1
                if cut == last:
                    bucket["completed"] += 1
                current = cut
    output = []
    for (index, key), values in sorted(blocks.items()):
        first = begin + timedelta(seconds=interval * index)
        last = min(finish, first + timedelta(seconds=interval))
        output.append({
            "group": key, "begins": first.isoformat(), "ends": last.isoformat(), **values,
        })
    return {"groups": sorted(labels), "segments": output}
