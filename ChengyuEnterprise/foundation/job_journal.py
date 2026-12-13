"""门店回执日记账和清算端。各自使用本地数据库，收单后以回执号交接。"""

from __future__ import annotations

import json
import sqlite3
from collections import Counter, defaultdict
from contextlib import AbstractContextManager
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

from .abi import RegisterError
from .job_pool import run_jobs, _read_path
from .station_port import Port


_SQL = Path(__file__).with_name("dispatch")


def _json(value) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _plus(at: str, seconds: int):
    return (datetime.fromisoformat(at) + timedelta(seconds=seconds)).isoformat(timespec="seconds")


@dataclass(frozen=True)
class Envelope:
    terminal: str
    queue: int
    batch_key: str
    attempt: int
    ticket: str
    revision: int
    store: str
    channel: str
    route: str
    kind: str
    phase: str
    operator: str
    created: str
    dispatched: str
    amount: int
    quantity: int
    detail: str

    @property
    def id(self):
        return f"{self.batch_key}:{self.attempt}"

    @property
    def key(self):
        return f"{self.terminal}/{self.ticket}/{self.revision}"


@dataclass(frozen=True)
class Receipt:
    number: int
    emitted: str
    acknowledged: bool
    destination: str
    duplicate: bool = False
    status: int = 0

    def reference(self):
        return f"Q{self.number:09d}" if self.number else ""


class Journal(AbstractContextManager):
    def __init__(self, schema: str, connection: str = ":memory:"):
        self.db = sqlite3.connect(connection)
        self.db.row_factory = sqlite3.Row
        self.db.executescript((_SQL / schema).read_text(encoding="utf-8"))

    def first(self, query: str, *parameters):
        current = self.db.execute(query, parameters).fetchone()
        return dict(current) if current is not None else None

    def rows(self, query: str, *parameters):
        return [dict(row) for row in self.db.execute(query, parameters)]

    def __exit__(self, kind, value, traceback):
        self.db.close()


class StationBook(Journal):
    def __init__(self, terminal: str, connection: str = ":memory:"):
        super().__init__("station.sql", connection)
        self.terminal = terminal

    def record_batch(self, batch: str, at: str, group: dict):
        metrics = group["metrics"]
        with self.db:
            self.db.execute(
                "INSERT INTO run_batch VALUES(?,?,?,?,?,?,?,?)",
                (batch, at, metrics["workers"], len(group["jobs"]), metrics["success"],
                 metrics["failure"], metrics["postponed"], metrics["elapsed_us"]),
            )
            for position, job in enumerate(group["jobs"], 1):
                self.db.execute(
                    "INSERT INTO run_job VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (batch, position, job["id"], job["store_id"], job["kind"], job["callback"],
                     _json(job["owner"]), job["state"], job["status"], job["worker"],
                     str(job["handle"]), job["dispatch"], job["finished"], job["elapsed_us"]),
                )
            for problem in group["faults"]:
                self.db.execute(
                    "INSERT INTO work_notice(batch,ticket,kind,code,detail) VALUES(?,?,?,?,?)",
                    (batch, problem["id"], "worker", problem["status"], problem["message"]),
                )

    def last_document(self, ticket: str):
        return self.first(
            "SELECT * FROM document WHERE ticket=? ORDER BY revision DESC LIMIT 1",
            ticket,
        )

    def read_document(self, ticket: str, revision: int):
        return self.first(
            "SELECT * FROM document WHERE ticket=? AND revision=?",
            ticket, revision,
        )

    def submit(
        self, ticket: str, store: str, kind: str, route: str, at: str,
        amount: int = 0, quantity: int = 0, channel: str = "day",
        operator: str = "", detail: dict | list | None = None,
        batch: str | None = None, job: str | None = None, phase: str = "posted",
    ) -> dict:
        prior = self.last_document(ticket)
        if prior is not None:
            if prior["store"] != store:
                raise RegisterError(7, "单据归属门店与前一版不符")
            revision = prior["revision"] + 1
        else:
            revision = 1
        batch_key = f"{self.terminal}/{ticket}/{revision}"
        with self.db:
            self.db.execute(
                """
                INSERT INTO document(
                    ticket,revision,store,route,kind,phase,stamp,batch,job,operator,
                    amount,quantity,detail
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (ticket, revision, store, route, kind, phase, at, batch, job, operator,
                 amount, quantity, _json(detail)),
            )
            cursor = self.db.execute(
                """
                INSERT INTO outgoing(ticket,revision,channel,stage,created,batch_key)
                VALUES(?,?,?,'queued',?,?)
                """,
                (ticket, revision, channel, at, batch_key),
            )
        return {
            "queue": cursor.lastrowid,
            "ticket": ticket,
            "revision": revision,
            "amount": amount,
            "quantity": quantity,
            "phase": phase,
        }

    def adjust(
        self, ticket: str, at: str, operator: str, phase: str = "adjusted",
        amount: int = 0, quantity: int = 0, reason: str = "",
    ):
        prior = self.last_document(ticket)
        if not prior:
            raise RegisterError(2, "未找到原始单据")
        if phase == "void":
            net = self.first(
                "SELECT SUM(amount) AS amount, SUM(quantity) AS quantity FROM document WHERE ticket=?",
                ticket,
            )
            amount = -net["amount"]
            quantity = -net["quantity"]
        channel = self.first(
            "SELECT channel FROM outgoing WHERE ticket=? AND revision=?",
            ticket, prior["revision"],
        )["channel"]
        return self.submit(
            ticket=ticket, store=prior["store"], kind=prior["kind"],
            route=prior["route"], channel=channel, at=at, operator=operator,
            phase=phase, amount=amount, quantity=quantity,
            detail={"reason": reason, "prior": prior["revision"]},
        )

    def outstanding(self, at: str, channel: str = "") -> list[dict]:
        return self.rows(
            """
            SELECT * FROM waiting_for_receipt
            WHERE created <= ? AND (retry_at IS NULL OR retry_at <= ?)
              AND (channel = ? OR ? = '')
            ORDER BY serial
            """,
            at, at, channel, channel,
        )

    def dispatch(
        self, ticket: str, at: str, revision: int | None = None, retry_seconds: int = 60
    ) -> Envelope:
        record = self.first(
            """
            SELECT q.*, d.store,d.route,d.kind,d.phase,d.operator,d.amount,d.quantity,d.detail
            FROM outgoing AS q JOIN document AS d
              ON d.ticket=q.ticket AND d.revision=q.revision
            WHERE q.ticket=? AND (? IS NULL OR q.revision=?) AND q.stage<>'posted'
            ORDER BY q.revision LIMIT 1
            """,
            ticket, revision, revision,
        )
        if record is None:
            raise RegisterError(2, f"没有待传的单据 {ticket}")
        attempt = record["attempts"] + 1
        queue = record["serial"]
        with self.db:
            self.db.execute(
                """
                UPDATE outgoing SET attempts=?, stage='sent', dispatched=?, retry_at=?
                WHERE serial=?
                """,
                (attempt, at, _plus(at, retry_seconds), queue),
            )
            self.db.execute(
                "INSERT INTO dispatch_attempt(queue_id,number,assigned) VALUES(?,?,?)",
                (queue, attempt, at),
            )
        return Envelope(
            terminal=self.terminal, queue=queue, batch_key=record["batch_key"],
            attempt=attempt, ticket=ticket, revision=record["revision"],
            store=record["store"], channel=record["channel"], route=record["route"],
            kind=record["kind"], phase=record["phase"], operator=record["operator"],
            created=record["created"], dispatched=at,
            amount=record["amount"], quantity=record["quantity"], detail=record["detail"],
        )

    def confirm(self, parcel: Envelope, response: Receipt, at: str) -> dict:
        ok = response.acknowledged and response.status == 0
        with self.db:
            self.db.execute(
                """
                UPDATE dispatch_attempt SET returned=?,status=?,receipt=?
                WHERE queue_id=? AND number=?
                """,
                (at, response.status, response.reference(), parcel.queue, parcel.attempt),
            )
            if ok:
                self.db.execute(
                    "UPDATE outgoing SET stage='posted',confirmed=?,retry_at=NULL WHERE serial=?",
                    (at, parcel.queue),
                )
        return {
            "ticket": parcel.ticket, "revision": parcel.revision,
            "accepted": ok, "receipt": response.reference(), "at": at,
        }

    def report(self):
        return {
            "runs": self.rows("SELECT * FROM run_batch ORDER BY stamp,batch"),
            "jobs": self.rows("SELECT * FROM run_job ORDER BY batch,ordinal"),
            "errors": self.rows("SELECT * FROM work_notice ORDER BY sequence"),
            "documents": self.rows("SELECT * FROM document ORDER BY stamp,ticket,revision"),
            "queue": self.rows("SELECT * FROM outgoing ORDER BY serial"),
            "attempts": self.rows("SELECT * FROM dispatch_attempt ORDER BY serial"),
            "pending": self.rows("SELECT * FROM waiting_for_receipt ORDER BY serial"),
            "statement": self.rows("SELECT * FROM expected_settlement ORDER BY store,ticket"),
        }


class ReceiptBoard(Journal):
    def __init__(self, connection: str = ":memory:"):
        super().__init__("clearing.sql", connection)

    def listen(
        self, store: str, route: str, destination: str, at: str, active: bool = True,
    ):
        with self.db:
            self.db.execute(
                """
                INSERT INTO listener(store,route,destination,registered,active) VALUES(?,?,?,?,?)
                ON CONFLICT(store,route) DO UPDATE SET
                    destination=excluded.destination,registered=excluded.registered,active=excluded.active
                """,
                (store, route, destination, at, active),
            )

    def destination(self, store: str, route: str):
        subscriber = self.first(
            """
            SELECT destination FROM listener
            WHERE active=1 AND route=? ORDER BY registered DESC LIMIT 1
            """,
            route,
        )
        return subscriber["destination"] if subscriber else f"{store}/{route}"

    def deposit(self, delivery: Envelope, at: str) -> Receipt:
        prior = self.first(
            "SELECT * FROM receipt WHERE terminal=? AND envelope=?",
            delivery.terminal, delivery.id,
        )
        if prior:
            return Receipt(prior["number"], prior["accepted"], True, prior["destination"], True)
        target = self.destination(delivery.store, delivery.route)
        with self.db:
            result = self.db.execute(
                """
                INSERT INTO receipt(
                    terminal,envelope,ticket,revision,created,accepted,store,route,destination,
                    kind,phase,amount,quantity,operator
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (delivery.terminal, delivery.id, delivery.ticket, delivery.revision, delivery.created,
                 at, delivery.store, delivery.route, target, delivery.kind, delivery.phase,
                 delivery.amount, delivery.quantity, delivery.operator),
            )
            number = result.lastrowid
            self.db.execute(
                "INSERT INTO notice(number,destination,body) VALUES(?,?,?)",
                (number, target, delivery.detail),
            )
            self.db.execute(
                """
                INSERT INTO current_state(store,ticket,revision,receipt,phase,effective)
                VALUES(?,?,?,?,?,?)
                ON CONFLICT(store,ticket) DO UPDATE SET
                    revision=excluded.revision,receipt=excluded.receipt,
                    phase=excluded.phase,effective=excluded.effective
                """,
                (delivery.store, delivery.ticket, delivery.revision, number, delivery.phase, at),
            )
        return Receipt(number, at, True, target)

    def notifications(self, destination: str, at: str, count: int = -1):
        selected = self.rows(
            """
            SELECT n.number,n.body,r.ticket,r.store,r.kind,r.phase,r.amount,r.quantity,r.revision
            FROM notice AS n JOIN receipt AS r ON n.number=r.number
            WHERE n.destination=? AND n.ack IS NULL LIMIT ?
            """,
            destination, count,
        )
        with self.db:
            self.db.executemany(
                "UPDATE notice SET dispatched=? WHERE number=?",
                [(at, item["number"]) for item in selected],
            )
        return [{"body": json.loads(row.pop("body")), **row} for row in selected]

    def receive(self, destination: str, numbers: list[int], at: str):
        with self.db:
            cursor = self.db.executemany(
                """
                UPDATE notice SET ack=? WHERE number=? AND destination=? AND dispatched IS NOT NULL
                """,
                [(at, number, destination) for number in numbers],
            )
        return cursor.rowcount

    def propose(self, receipt: int, at: str, agent: str, reason: str):
        with self.db:
            current = self.db.execute(
                "INSERT INTO correction(original,agent,created,reason) VALUES(?,?,?,?)",
                (receipt, agent, at, reason),
            )
        return current.lastrowid

    def approve(self, proposal: int, at: str, agent: str):
        prior = self.first("SELECT * FROM correction WHERE number=?", proposal)
        if not prior:
            raise RegisterError(2, "查无待复核更正单")
        if prior["posted"]:
            return prior
        with self.db:
            self.db.execute(
                "UPDATE correction SET approved=?, posted=? WHERE number=?",
                (agent, at, proposal),
            )
            record = self.first("SELECT * FROM receipt WHERE number=?", prior["original"])
            current = self.first(
                """
                SELECT * FROM accepted_rows WHERE store=? AND ticket=?
                ORDER BY revision DESC,number DESC LIMIT 1
                """,
                record["store"], record["ticket"],
            )
            if current:
                self.db.execute(
                    """
                    UPDATE current_state SET revision=?,receipt=?,phase=?,effective=?
                    WHERE store=? AND ticket=?
                    """,
                    (current["revision"], current["number"], current["phase"], at,
                     current["store"], current["ticket"]),
                )
            else:
                self.db.execute(
                    "DELETE FROM current_state WHERE store=? AND ticket=?",
                    (record["store"], record["ticket"]),
                )
        return self.first("SELECT * FROM correction WHERE number=?", proposal)

    def report(self):
        return {
            "routes": self.rows("SELECT * FROM listener ORDER BY store,route"),
            "receipts": self.rows("SELECT * FROM receipt ORDER BY number"),
            "deliveries": self.rows("SELECT * FROM notice ORDER BY number"),
            "current": self.rows("SELECT * FROM current_state ORDER BY store,ticket"),
            "review": self.rows("SELECT * FROM correction ORDER BY number"),
            "channels": self.rows("SELECT * FROM channel_settlement ORDER BY store,destination,kind"),
            "statement": self.rows("SELECT * FROM ledger ORDER BY store,ticket"),
        }

@dataclass(frozen=True)
class Export:
    job: str
    ticket: str
    kind: str
    route: str = ""
    channel: str = "day"
    amount: str = ""
    quantity: str = ""
    operator: str = ""
    phase: str = "posted"

    def record(self, batch: str, at: str, detail: dict, value):
        cost = int(_read_path(value, self.amount)) if self.amount else 0
        units = int(_read_path(value, self.quantity)) if self.quantity else 0
        return {
            "ticket": self.ticket, "store": detail["store_id"], "kind": self.kind,
            "route": self.route or detail["callback"], "at": at,
            "amount": cost, "quantity": units, "channel": self.channel,
            "operator": self.operator or detail["owner"]["clerk"], "detail": value,
            "batch": batch, "job": self.job, "phase": self.phase,
        }


def compare_books(local: dict, remote: dict):
    expected = {(item["store"], item["ticket"]): item for item in local["statement"]}
    posted = {(item["store"], item["ticket"]): item for item in remote["statement"]}
    state = {(item["store"], item["ticket"]): item for item in remote["current"]}
    active = {
        (row["store"], row["ticket"]): row["phase"]
        for row in sorted(local["documents"], key=lambda row: row["revision"])
    }
    outstanding = Counter()
    discrepancies = []
    summary = defaultdict(Counter)
    for row in local["pending"]:
        outstanding[row["store"], row["ticket"]] += 1
    ledger = []
    for key in sorted(set(expected) | set(posted)):
        a = expected.get(key, {})
        b = posted.get(key, {})
        visible = state.get(key, {})
        reasons = []
        amount = b.get("amount", 0) - a.get("amount", 0)
        quantity = b.get("quantity", 0) - a.get("quantity", 0)
        if not a:
            reasons.append("no_document")
        if not b:
            reasons.append("no_receipt")
        if outstanding[key]:
            reasons.append("awaiting")
        if amount:
            reasons.append("amount")
        if quantity:
            reasons.append("quantity")
        if a.get("changes") != b.get("changes"):
            reasons.append("lines")
        if a.get("revision") != visible.get("revision") or active.get(key) != visible.get("phase"):
            reasons.append("state")
        entry = {
            "store": key[0], "ticket": key[1],
            "local_amount": a.get("amount", 0),
            "remote_amount": b.get("amount", 0),
            "difference": amount,
            "quantity_difference": quantity,
            "local_revision": a.get("revision"),
            "visible_revision": visible.get("revision"),
            "local_phase": active.get(key),
            "remote_phase": visible.get("phase"),
            "outstanding": outstanding[key], "reasons": reasons,
        }
        ledger.append(entry)
        if reasons:
            discrepancies.append(entry)
        totals = summary[key[0]]
        totals["tickets"] += 1
        totals["review"] += int(bool(reasons))
        totals["outstanding"] += outstanding[key]
        totals["local_amount"] += a.get("amount", 0)
        totals["remote_amount"] += b.get("amount", 0)
        totals["difference"] += amount
    return {
        "settlement": [{"store": store, **row} for store, row in sorted(summary.items())],
        "lines": ledger,
        "differences": discrepancies,
        "matched": len(ledger) - len(discrepancies),
    }


class Relay:
    def __init__(self, station: StationBook, board: ReceiptBoard, port: Port):
        self.station = station
        self.board = board
        self.port = port
        self.sent = {}
        self.responses = {}
        self.events = []
        self.cuts = []
        self.runs = []
        self.inbox = []

    def execute(
        self, batch: str, at: str, jobs: list[dict],
        exports: list[dict], **settings,
    ):
        report = run_jobs(jobs, **settings)
        self.station.record_batch(batch, at, report)
        details = {row["id"]: row for row in report["jobs"]}
        values = {
            row["id"]: row["value"]
            for receipts in report["receipts"].values() for row in receipts
        }
        created = []
        omitted = []
        for source in exports:
            line = Export(**source)
            record = details[line.job]
            if record["state"] != "success" or line.job not in values:
                omitted.append({"job": line.job, "reason": record["state"]})
                continue
            body = line.record(batch, at, record, values[line.job])
            created.append(self.station.submit(**body))
        self.runs.append({"batch": batch, **report})
        return {"batch": batch, "created": created, "omitted": omitted}

    def dispatch(
        self, ticket: str, at: str, revision: int | None = None, packet: str = "",
        retry_seconds: int = 60, worker: str = "front",
    ) -> dict:
        parcel = self.station.dispatch(ticket, at, revision, retry_seconds)
        key = packet or parcel.id
        self.port.reserve(key, at, parcel.channel, retry_seconds)
        self.port.act("send", key, at, worker=worker)
        self.port.act("wait", key, at)
        self.sent[key] = parcel
        return {
            "packet": key,
            "ticket": ticket,
            "revision": parcel.revision,
            "attempt": parcel.attempt,
            "queue": parcel.queue,
        }

    def deposit(self, packet: str, at: str):
        parcel = self.sent[packet]
        response = self.board.deposit(parcel, at)
        self.responses[packet] = response
        return {"packet": packet, "receipt": response.reference(), **asdict(response)}

    def confirm(self, packet: str, at: str):
        parcel = self.sent[packet]
        response = self.responses[packet]
        self.port.act("notify", packet, at, result=response.number)
        action = self.port.act("complete", packet, at, result=response.number, status=response.status)
        if not action["accepted"]:
            return {"ticket": parcel.ticket, "accepted": False, "reason": action["decision"]}
        result = self.station.confirm(parcel, response, at)
        self.port.act("post", packet, at)
        self.port.act("release", packet, at)
        return result

    def transfer(
        self, ticket: str, at: str, revision: int | None = None,
        confirm: bool = True, **options,
    ):
        request = self.dispatch(ticket, at, revision, **options)
        response = self.deposit(request["packet"], at)
        result = {"dispatch": request, "deposit": response}
        if confirm:
            result["confirmation"] = self.confirm(request["packet"], at)
        return result

    def sweep(self, at: str):
        expiration = self.port.act("sweep", at=at)
        report = self.port.snapshot()
        expired = []
        for job in report["active"]:
            if job["state"] != "expired":
                continue
            ticket = job["ticket"]
            self.port.act("release", ticket, at)
            expired.append(ticket)
        return {"released": expired, "expired": expiration["result"]}

    def resend(self, at: str, channel: str = "", **options):
        released = self.sweep(at)
        outstanding = self.station.outstanding(at, channel)
        resubmitted = []
        for item in outstanding:
            resubmitted.append(self.transfer(item["ticket"], at, item["revision"], **options))
        return {"sweep": released, "transfers": resubmitted}

    def collect(self, at: str, destination: str, count: int = -1, confirm: bool = True):
        notices = self.board.notifications(destination, at, count)
        numbers = [row["number"] for row in notices]
        if confirm and numbers:
            self.board.receive(destination, numbers, at)
        self.inbox.append({
            "destination": destination, "at": at, "confirmed": confirm,
            "notices": notices,
        })
        return {"destination": destination, "receipts": numbers}

    def snapshot(self, at: str, label: str):
        current = compare_books(self.station.report(), self.board.report())
        self.cuts.append({"at": at, "label": label, **current})
        return {"label": label, "matched": current["matched"]}

    def act(self, action: str, at: str, **options):
        available = {
            "listen": self.board.listen,
            "batch": self.execute,
            "record": self.station.submit,
            "adjust": self.station.adjust,
            "dispatch": self.dispatch,
            "deposit": self.deposit,
            "confirm": self.confirm,
            "transfer": self.transfer,
            "resend": self.resend,
            "sweep": self.sweep,
            "collect": self.collect,
            "receive": self.board.receive,
            "propose": self.board.propose,
            "approve": self.board.approve,
            "snapshot": self.snapshot,
        }
        result = available[action](at=at, **options)
        self.events.append({"at": at, "action": action, "result": result})
        return result

    def report(self):
        till = self.station.report()
        host = self.board.report()
        return {
            "terminal": self.station.terminal, "events": self.events,
            "batches": self.runs, "ports": self.port.snapshot(),
            "local": till, "host": host,
            "reconciliation": compare_books(till, host),
            "checkpoints": self.cuts,
            "inbox": self.inbox,
        }


def relay_day(
    terminal: str, events: list[dict], capacity: int = 8,
    journal: str = ":memory:", clearing: str = ":memory:",
) -> dict:
    with StationBook(terminal, journal) as till, ReceiptBoard(clearing) as host, Port(capacity) as dock:
        exchange = Relay(till, host, dock)
        for event in events:
            exchange.act(**event)
        return exchange.report()


def statement_packet(summary: dict, reference: str, printer: dict | None = None):
    from .printshop import stationery
    entries = []
    for row in summary["reconciliation"]["lines"]:
        detail = {"_ref": row["ticket"], **row}
        if row["reasons"]:
            detail["_notes"] = ["待复核 " + "、".join(row["reasons"])]
        entries.append(detail)
    columns = [
        {"name": "ticket", "label": "单号", "width": 14},
        {"name": "store", "label": "门店", "width": 9},
        {"name": "local_amount", "label": "门店金额", "width": 12, "align": "right",
         "format": "money", "aggregate": "sum"},
        {"name": "remote_amount", "label": "清算金额", "width": 12, "align": "right",
         "format": "money", "aggregate": "sum"},
        {"name": "difference", "label": "差额", "width": 12, "align": "right",
         "format": "money", "aggregate": "sum"},
        {"name": "remote_phase", "label": "处理", "width": 10},
    ]
    return stationery(
        "日包交接表", reference, columns, entries, printer or {"columns": 80, "rows": 40},
        branch=summary["terminal"], carry=True,
        footer=["交班员 __________    复核人 __________"],
    )
