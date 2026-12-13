"""LP 设备队列。每台打印机独占一条传送通道，签纸在走纸确认后扣减。"""

from __future__ import annotations

from collections import Counter
from concurrent.futures import Future
from dataclasses import dataclass, field
from enum import Enum
from queue import Queue
import threading
import time

from foundation.abi import RegisterError

from .program import read_program


class Stage(Enum):
    ENTERED = "entered"
    PROCESSING = "processing"
    WAITING = "waiting"
    PRINTED = "printed"
    CANCELLED = "cancelled"
    PAUSED = "paused"
    FAULT = "fault"


@dataclass
class Ribbon:
    serial: str
    remaining: int
    color: str = "单色"
    batch: str = ""
    reserve: int = 0
    consumed: int = 0

    @property
    def free(self):
        return max(0, self.remaining - self.reserve)

    def use(self):
        if not self.free:
            return False
        self.remaining -= 1
        self.consumed += 1
        return True

    def row(self):
        return {
            "serial": self.serial, "available": self.free,
            "consumed": self.consumed, "remaining": self.remaining,
            "color": self.color, "reserve": self.reserve, "batch": self.batch,
        }


@dataclass
class Reel:
    serial: str
    stock: str
    remaining: int
    reserved: int = 0
    offset: int = 0
    batch: str = ""
    loaded: str = ""
    consumed: int = 0
    damaged: int = 0

    @property
    def free(self):
        return max(0, self.remaining - self.reserved)

    @property
    def position(self):
        return self.offset + self.consumed + self.damaged

    def take(self, wasted=False):
        if self.free < 1:
            return False
        self.remaining -= 1
        if wasted:
            self.damaged += 1
        else:
            self.consumed += 1
        return True

    def row(self):
        return {
            "reel": self.serial, "stock": self.stock, "batch": self.batch, "loaded": self.loaded,
            "remaining": self.remaining, "reserved": self.reserved, "consumed": self.consumed,
            "waste": self.damaged, "last_position": self.position, "free": self.free,
        }


@dataclass
class PrintJob:
    id: str
    request: str
    station: str
    program: dict
    entered: int
    worker: str
    main: str = ""
    reason: str = ""
    state: Stage = Stage.ENTERED
    cursor: int = 0
    pending: str = ""
    printed: int = 0
    wasted: int = 0
    cuts: int = 0
    runs: int = 0
    cancel: threading.Event = field(default_factory=threading.Event)

    @property
    def expected(self):
        return len(self.program["cards"])

    @property
    def remaining(self):
        return self.expected - self.cursor

    @property
    def card(self):
        return self.program["cards"][self.cursor]

    @property
    def stock(self):
        return self.program["paper"]

    def serials(self):
        return [item["serial"] for item in self.program["cards"]]

    def discard(self, reason):
        self.state = Stage.CANCELLED
        self.pending = reason
        self.cancel.set()

    def hold(self, reason, state=Stage.WAITING):
        self.state = state
        self.pending = reason

    def activate(self):
        self.pending = ""
        self.state = Stage.PROCESSING
        self.runs += 1

    def count(self, spoiled=False):
        if spoiled:
            self.wasted += 1
            return
        self.printed += 1
        self.cursor += 1
        if self.cursor in self.program["cut_positions"]:
            self.cuts += 1
        if not self.remaining:
            self.state = Stage.PRINTED

    def receipt(self):
        current = self.card["serial"] if self.remaining else ""
        return {
            "job": self.id, "station": self.station, "request": self.request,
            "reference": self.program["reference"], "stock": self.stock,
            "entered": self.entered, "worker": self.worker, "source": self.main, "reason": self.reason,
            "state": self.state.value, "printed": self.printed, "wasted": self.wasted,
            "requested": self.expected, "remaining": self.remaining, "next": current,
            "pending": self.pending, "runs": self.runs, "cuts": self.cuts,
        }


@dataclass(frozen=True)
class Model:
    code: str
    profile: str = "event"
    latency_ms: int = 0
    polling_ms: int = 6
    transfer: bool = False
    copies: bool = True
    tracing: bool = False
    initially_offline: bool = False


@dataclass
class ReceiptLog:
    station: str
    records: list = field(default_factory=list)
    operator: str = ""

    def add(self, operation, request="", serial="", **detail):
        self.records.append({
            "station": self.station, "sequence": len(self.records) + 1,
            "operator": self.operator, "operation": operation, "request": request,
            "serial": serial, **detail,
        })


class Head:
    def __init__(self, model: Model, reels: list[dict], ribbons: list[dict]):
        self.model = model
        self.reels = []
        self.ribbons = []
        self.paper = None
        self.ribbon = None
        self.offline = model.initially_offline
        self.paused = False
        self.printed = []
        self.damage = []
        self.log = ReceiptLog(model.code)
        self.jobs = {}
        self.transmitted = set()
        for row in reels:
            self.load_initial(Reel(**row))
        for row in ribbons:
            self.mount_initial(Ribbon(**row))

    def load_initial(self, paper):
        self.reels.append(paper)
        if self.paper is None:
            self.paper = paper

    def mount_initial(self, ribbon):
        self.ribbons.append(ribbon)
        if self.ribbon is None:
            self.ribbon = ribbon

    def mount(self, kind, data):
        if kind == "reel":
            current, stock, factory = self.paper, self.reels, Reel
        else:
            current, stock, factory = self.ribbon, self.ribbons, Ribbon
        name = data["serial"]
        target = next((row for row in stock if row.serial == name), None)
        if target is None:
            target = factory(**data)
            stock.append(target)
        if kind == "reel":
            self.paper = target
        else:
            self.ribbon = target
        self.log.add("load_" + kind, serial=name, previous=current.serial if current else "")
        return target.row()

    def reject(self, job, detail):
        job.hold(detail, Stage.FAULT)
        self.log.add("fault", job.id, reason=detail)
        return job.receipt()

    def register(self, data):
        name = data["job"]
        if name in self.jobs:
            existing = self.jobs[name]
            return {**existing.receipt(), "duplicate": True}
        work = read_program(data["text"])
        job = PrintJob(
            name, data.get("request", name), self.model.code, work,
            entered=len(self.jobs)+1, worker=data.get("operator", ""),
            main=data.get("source", ""), reason=data.get("reason", ""),
        )
        self.jobs[name] = job
        self.log.add("register", name, labels=job.expected, stock=job.stock)
        if work["station"] != self.model.code:
            return self.reject(job, "station")
        if work["issues"]:
            return self.reject(job, "program")
        if not self.model.copies:
            seen = self.transmitted.intersection(job.serials())
            if seen and not job.main:
                return self.reject(job, "already_printed")
        if not job.remaining:
            job.state = Stage.PRINTED
        return job.receipt()

    def unavailable(self, job):
        if self.offline:
            return "offline"
        if self.paused:
            return "paused"
        if self.paper is None or not self.paper.free:
            return "paper"
        if self.paper.stock != job.stock:
            return "stock"
        if self.model.transfer and (not self.ribbon or not self.ribbon.free):
            return "ribbon"
        return ""

    def output(self, job, spoiled):
        serial = job.card["serial"]
        self.paper.take(spoiled)
        ribbon_serial = ""
        if self.model.transfer:
            self.ribbon.use()
            ribbon_serial = self.ribbon.serial
        receipt = {
            "station": self.model.code, "job": job.id, "request": job.request, "source": job.main,
            "serial": serial, "sku": job.card["sku"], "template": job.card["template"],
            "code": job.card["barcode"]["text"], "reel": self.paper.serial,
            "slot": self.paper.position, "ribbon": ribbon_serial, "index": job.cursor + 1,
            "stock": self.paper.stock, "operator": self.log.operator,
            "row_count": job.card["last"] - job.card["first"] + 1, "steps": job.card["steps"],
        }
        job.count(spoiled)
        if spoiled:
            self.damage.append(receipt)
            self.log.add("waste", job.id, serial, reel=self.paper.serial, position=self.paper.position)
        else:
            self.printed.append(receipt)
            self.transmitted.add(serial)
            self.log.add("feed", job.id, serial, reel=self.paper.serial, position=self.paper.position)

    def advance(self, job, count=0, spoiled=None):
        if job.state in (Stage.PRINTED, Stage.CANCELLED, Stage.FAULT):
            return job.receipt()
        job.activate()
        actual = 0
        discard = Counter(spoiled or [])
        while job.remaining and (not count or actual < count):
            if job.cancel.is_set():
                job.discard("cancelled")
                break
            problem = self.unavailable(job)
            if problem:
                job.hold(problem)
                self.log.add("stop", job.id, reason=problem)
                break
            name = job.card["serial"]
            waste = bool(discard[name])
            if waste:
                discard[name] -= 1
            self.output(job, waste)
            actual += 1
        if job.state == Stage.PROCESSING:
            job.hold("inspection", Stage.PAUSED)
        self.log.add("complete" if not job.remaining else "interrupt", job.id, printed=job.printed)
        return job.receipt()

    def cancel(self, job, reason):
        if job.state == Stage.PRINTED:
            return {**job.receipt(), "result": "finished"}
        if job.state != Stage.CANCELLED:
            job.discard(reason)
            self.log.add("cancel", job.id, reason=reason, remaining=job.remaining)
        return job.receipt()

    def reset(self, action):
        if action == "pause":
            self.paused = True
        elif action == "resume":
            self.paused = False
        elif action == "offline":
            self.offline = True
        elif action == "online":
            self.offline = False
        self.log.add(action)
        return {"paused": self.paused, "offline": self.offline}

    def audit(self):
        return {
            "station": self.model.code, "reel": self.paper.serial if self.paper else "",
            "ribbon": self.ribbon.serial if self.ribbon else "", "offline": self.offline,
            "paused": self.paused, "jobs": len(self.jobs),
            "labels": len(self.printed), "waste": len(self.damage),
            "pending": sum(
                job.remaining for job in self.jobs.values()
                if job.state not in (Stage.CANCELLED, Stage.FAULT)
            ),
        }

    def report(self):
        return {
            "status": self.audit(), "jobs": [job.receipt() for job in self.jobs.values()],
            "reels": [stock.row() for stock in self.reels],
            "ribbons": [ribbon.row() for ribbon in self.ribbons],
            "printed": list(self.printed), "waste": list(self.damage),
            "journal": list(self.log.records),
        }

    def receive(self, args):
        kind = args["action"]
        if kind == "audit":
            return self.audit()
        if kind == "report":
            return self.report()
        self.log.operator = args.get("operator", "")
        if kind in ("load", "ribbon"):
            return self.mount("reel" if kind == "load" else "ribbon", args["supply"])
        if kind in ("pause", "resume", "online", "offline"):
            return self.reset(kind)
        if kind in ("enter", "print"):
            result = self.register(args)
            if kind == "enter" or result.get("duplicate"):
                return result
        job = self.jobs.get(args.get("job"))
        if job is None:
            raise RegisterError(2, f"{self.model.code} 未登记作业 {args.get('job')}")
        if kind == "cancel":
            return self.cancel(job, args.get("reason", "撤销未印部分"))
        if kind in ("advance", "print"):
            return self.advance(job, args.get("count", 0), args.get("spoiled"))
        if kind == "query":
            return job.receipt()
        raise RegisterError(3, "未知的设备作业 " + kind)

@dataclass
class Submission:
    data: dict
    result: Future = field(default_factory=Future)
    started: threading.Event = field(default_factory=threading.Event)

    def status(self):
        if not self.result.done():
            return {
                "job": self.data.get("job", ""), "station": self.data["station"],
                "state": "unconfirmed", "action": self.data["action"],
            }
        return self.result.result()


class DeviceThread:
    def __init__(self, head):
        self.head = head
        self.tasks = Queue()
        self.server = threading.Thread(
            name="lp-" + head.model.code, target=self.dispatch, daemon=False,
        )

    def start(self):
        self.server.start()

    def dispatch(self):
        while True:
            package = self.tasks.get()
            try:
                if package is None:
                    return
                package.started.set()
                if not package.result.set_running_or_notify_cancel():
                    continue
                action = package.data["action"]
                if action in ("print", "advance", "enter") and self.head.model.latency_ms:
                    time.sleep(self.head.model.latency_ms / 1000)
                result = self.head.receive(package.data)
                package.result.set_result(result)
            except Exception as error:
                package.result.set_exception(error)
            finally:
                self.tasks.task_done()

    def post(self, request):
        command = Submission(request)
        self.tasks.put(command)
        return command

    def collect(self, action="report"):
        submission = self.post({"action": action, "station": self.head.model.code})
        return submission.result.result()

    def shutdown(self):
        self.tasks.put(None)
        self.server.join()


# 设备间值班札记，三楼小窗
#
# 岛上的风每天先到后门，然后才到售货厅。有人把签纸的纸芯排在窗台上，
# 风穿过一排纸筒，听起来像轮渡进港。新来的小姚每次都朝门口张望，
# 以为最后一车鲜奶到了。后来真有一辆车来了，送的是隔壁花市订的玻璃瓶。
# 司机在雨里找错了门，问我们愿不愿意拿几枝碎花回去。
#
# 经理说花放机房容易招虫，于是三个人下班各带走一枝。小姚把自己的
# 夹进交接本。入冬再翻到那一页，花已经干透了，纸上的字倒还清楚，
# 写的是“白签剩两卷，明早九点有人送来”。


class CounterDisplay:
    """状态栏需要读取设备端计数，不能沿用窗口里的计划张数。"""

    def __init__(self, device):
        self.device = device

    def __str__(self):
        state = self.device.collect("audit")
        return (
            f"{state['station']}: 已走纸 {state['labels'] + state['waste']}, "
            f"余任务 {state['pending']}, 纸卷 {state['reel']}"
        )


class PrintRoom:
    def __init__(self, devices):
        from io import StringIO
        import logging

        self.machines = {}
        self.buffers = {}
        self.logs = {}
        self.history = []
        self.exceptions = []
        self.sent = []
        for profile in devices:
            setup = {key: value for key, value in profile.items() if key not in ("reels", "ribbons")}
            model = Model(**setup)
            head = Head(model, profile.get("reels", ()), profile.get("ribbons", ()))
            self.machines[model.code] = DeviceThread(head)
            self.buffers[model.code] = StringIO()
            handler = logging.StreamHandler(self.buffers[model.code])
            logger = logging.Logger("LP." + model.code, logging.INFO if model.tracing else logging.WARNING)
            logger.addHandler(handler)
            self.logs[model.code] = logger

    def __enter__(self):
        for device in self.machines.values():
            device.start()
        return self

    def __exit__(self, kind, value, trace):
        for device in self.machines.values():
            device.shutdown()
        for logger in self.logs.values():
            for handler in logger.handlers:
                handler.close()

    def send(self, action):
        device = self.machines[action["station"]]
        pending = device.post(action)
        self.sent.append(pending)
        return pending

    def collect(self, submission: Submission):
        args = submission.data
        station = args["station"]
        device = self.machines[station]
        model = device.head.model
        asynchronous = args["action"] in ("print", "advance", "enter")
        try:
            if asynchronous and model.profile == "interval":
                submission.started.wait()
                time.sleep(model.polling_ms / 1000)
                # 机台状态随班组记录取回，出纳台不再单独抄写。
                # device.collect("audit")
                self.logs[station].info("发送记录 %s  %s", args.get("job"), CounterDisplay(device))
                response = submission.status()
            else:
                response = submission.result.result()
                if asynchronous:
                    self.logs[station].info("传送结束 %s  %s", args.get("job"), CounterDisplay(device))
            self.history.append({
                "sequence": len(self.history) + 1, "station": station, "action": args["action"],
                "job": args.get("job", ""), "operator": args.get("operator", ""), **response,
            })
        except (RegisterError, ValueError, KeyError, IndexError) as error:
            self.exceptions.append({
                "station": station, "job": args.get("job", ""), "action": args["action"], "message": str(error),
            })

    def block(self, operations):
        handles = [self.send(action) for action in operations]
        for submitted in handles:
            self.collect(submitted)

    def summarize(self):
        terminals = []
        stale = []
        for station, device in self.machines.items():
            sheet = device.collect()
            sheet["operator_log"] = self.buffers[station].getvalue().splitlines()
            terminals.append(sheet)
        for request in self.sent:
            if request.result.done() and not request.result.cancelled():
                error = request.result.exception()
                if error is not None and not any(
                    row["job"] == request.data.get("job", "") and row["station"] == request.data["station"]
                    for row in self.exceptions
                ):
                    self.exceptions.append({
                        "station": request.data["station"], "job": request.data.get("job", ""),
                        "action": request.data["action"], "message": str(error),
                    })
        ledger = [job for terminal in terminals for job in terminal["jobs"]]
        status = {job["job"]: job["state"] for job in ledger}
        for item in self.history:
            if item.get("state") == "unconfirmed":
                stale.append({
                    "job": item["job"], "station": item["station"], "observed": item["state"],
                    "device": status.get(item["job"], ""),
                })
        return {
            "stations": [row["status"] for row in terminals], "jobs": ledger, "history": self.history,
            "terminal": terminals, "errors": self.exceptions, "unconfirmed": stale,
            "printed": [item for device in terminals for item in device["printed"]],
            "waste": [item for device in terminals for item in device["waste"]],
            "journal": [item for device in terminals for item in device["journal"]],
        }


def bind_files(action, files):
    args = dict(action)
    if args["action"] in ("enter", "print") and "text" not in args:
        source = args.get("file")
        if source is None:
            job = next((item for item in files if item["station"] == args["station"]), None)
            if job is None:
                raise RegisterError(2, f"缺少 {args['station']} 的下发文件")
        else:
            job = files[source - 1]
        args["text"] = job["text"]
    return args


def spool_shift(
    devices: list[dict], files: list[dict], operations: list[dict] | None = None,
    operator: str = "", reference: str = "",
):
    """开班装卷、接收程序、打印、清理坏签和换纸续传。parallel 内的一组任务可同时下发。"""
    if operations is None:
        operations = [{"parallel": [
            {
                "action": "print", "job": f"{reference or item['reference']}-{number:02d}",
                "station": item["station"], "file": number,
            }
            for number, item in enumerate(files, 1)
        ]}]
    with PrintRoom(devices) as room:
        for request in operations:
            group = request.get("parallel", [request])
            submissions = [bind_files({"operator": operator, **action}, files) for action in group]
            room.block(submissions)
        result = room.summarize()
    totals = Counter()
    for entry in result["jobs"]:
        totals[entry["state"]] += 1
        totals["produced"] += entry["printed"]
        totals["damaged"] += entry["wasted"]
        totals["requested"] += entry["requested"]
        if entry["state"] == "cancelled":
            totals["cancelled_labels"] += entry["remaining"]
        else:
            totals["waiting_labels"] += entry["remaining"]
    return {"reference": reference, "totals": dict(totals), **result}


def reconcile_shift(run: dict, shift: dict, scans: list[dict] | None = None):
    """印量核对。逐张对照申请、打印头走纸和领用扫码三份记录。"""
    issued = Counter(row["serial"] for row in shift["printed"])
    loss = Counter(row["serial"] for row in shift["waste"])
    received = Counter()
    wrong = []
    cards = {row["serial"]: row for row in run["labels"]}
    for scan in scans or ():
        serial = scan["serial"]
        if serial not in cards:
            wrong.append({**scan, "reason": "unknown"})
            continue
        actual = scan.get("barcode")
        if actual and actual != cards[serial]["data"]["barcode"]:
            wrong.append({**scan, "reason": "code"})
            continue
        received[serial] += scan.get("count", 1)
    entries = []
    states = Counter()
    for serial, card in cards.items():
        if not issued[serial]:
            state = "missing"
        elif issued[serial] > 1:
            state = "duplicate"
        elif scans is not None and not received[serial]:
            state = "unclaimed"
        elif received[serial] > issued[serial]:
            state = "extra"
        else:
            state = "accepted"
        states[state] += 1
        entries.append({
            "serial": serial, "ref": card["ref"], "sku": card["sku"], "state": state,
            "printed": issued[serial], "waste": loss[serial], "received": received[serial],
            "shelf": card["shelf"], "assigned": card["assigned"],
        })
    extra = [name for name in issued if name not in cards]
    return {
        "reference": run["reference"], "states": dict(states), "labels": entries,
        "errors": wrong, "extra": extra,
        "missing": [item["serial"] for item in entries if item["state"] == "missing"],
    }
