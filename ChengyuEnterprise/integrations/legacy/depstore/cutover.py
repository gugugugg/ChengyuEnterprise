"""联营营业历史移交台账。保留接收日记和原始柜台行，按核准状态出明细。"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, replace
import json
from pathlib import Path
import sqlite3
from typing import Iterator


from .crosswalk import Lineage, Recode, maps_to_sheets
from .folder import compile_folder, receive_folder


@dataclass(frozen=True)
class Action:
    action: str
    operator: str
    day: str
    ref: str = ""
    machine: str = ""
    parcel: str = ""
    revision: int = 0
    note: str = ""
    status: str = ""
    root: str = ""


@dataclass(frozen=True)
class Decision:
    ref: str
    state: str
    root: str
    reason: str = ""
    previous: int | None = None


@dataclass(frozen=True)
class Posting:
    office: int
    machine: str
    parcel: str
    day: str
    user: str
    body: dict
    source: str = ""

    @property
    def ref(self):
        return self.body["ref"]

    @property
    def original(self):
        return self.body["original"]

    @property
    def revision(self):
        return str(self.body["revision"])

    def state(self, value, reason="", root="", previous=None):
        return Decision(self.ref, value, root or self.original or self.ref, reason, previous)

    def record(self, decision):
        summary = self.body.get("totals", {})
        return {
            "delivery_id": self.office, "seq": self.body["sequence"], "doc": self.ref,
            "root": decision.root, "replaces": self.original, "version": self.revision,
            "action": self.body["step"], "original_store": self.body.get("store", ""),
            "business_day": self.body.get("business_day", ""), "received": self.day,
            "mode": self.body["state"], "state": decision.state, "reason": decision.reason,
            "net": summary.get("net", 0), "tickets": summary.get("tickets", 0),
            "payable": summary.get("payable", 0), "record_count": self.body["records"],
            "details": json.dumps(self.body, ensure_ascii=False, separators=(",", ":")),
            "previous": decision.previous,
        }


class TransferLog:
    def __init__(self, lineage: Lineage, path: str = "", through: str = ""):
        self.database = sqlite3.connect(path or ":memory:")
        self.database.row_factory = sqlite3.Row
        self.database.executescript(Path(__file__).with_suffix(".sql").read_text(encoding="utf-8"))
        self.lineage = lineage
        self.recoder = Recode(lineage)
        self.through = through
        self.incoming = []
        self.actions = []
        self.deferred = []

    def __enter__(self):
        return self

    def __exit__(self, typ, value, trace):
        self.database.close()

    def query(self, sql, *values):
        return [dict(row) for row in self.database.execute(sql, values)]

    def one(self, sql, *values):
        row = self.database.execute(sql, values).fetchone()
        return dict(row) if row else None

    def insert(self, table: str, row: dict):
        keys = ",".join(row)
        variables = ",".join("?" for _ in row)
        sql = f"INSERT INTO {table} ({keys}) VALUES ({variables})"
        return self.database.execute(sql, tuple(row.values())).lastrowid

    def current(self, root):
        return self.one(
            """SELECT id, root, doc, state, version, action, business_day
                 FROM issue WHERE root = ? AND state IN ('posted', 'voided')
                 ORDER BY version DESC, id DESC LIMIT 1""",
            root,
        )

    def registered(self, ref):
        return self.one(
            """SELECT id, root, doc, state, version, action FROM issue
                WHERE doc = ? AND state IN ('posted', 'archived', 'voided', 'converted')
                ORDER BY version DESC, id DESC LIMIT 1""",
            ref,
        )

    def classify(self, document: Posting):
        if document.body["state"] == "rejected":
            return document.state("review", "柜台未通过该件")
        if document.body["state"] == "archived":
            return document.state("archived", "原工作台已归档")
        if document.body["state"] == "pending":
            return document.state("pending", "等待原单位确认")
        registered = self.registered(document.ref)
        if registered and registered["version"] == document.revision:
            return document.state("duplicate", "同单同次已经登记", registered["root"])
        step = document.body["step"]
        if step == "post":
            if registered:
                return document.state("review", "请将重开件标为替换", registered["root"])
            return document.state("received")
        earlier = self.registered(document.original)
        if not earlier:
            return document.state("review", "找不到原件")
        root = earlier["root"]
        active = self.current(root)
        if active is None:
            return document.state("pending", "原件等待核准", root)
        if active["version"] >= document.revision:
            return document.state("archived", "已有更高次修订", root, active["id"])
        if active["state"] == "voided" and step == "void":
            return document.state("duplicate", "原件已撤销", root)
        return document.state("received", root=root, previous=active["id"])

    def log(self, number, day, user, action, old, new, memo):
        self.insert("logbook", {
            "issue_id": number, "entry_day": day, "operator": user, "activity": action,
            "old_state": old, "new_state": new, "note": memo,
        })

    def update(self, number, state, action: Action, memo: str = ""):
        current = self.one("SELECT state FROM issue WHERE id = ?", number)
        note = memo or action.note
        self.database.execute(
            "UPDATE issue SET state = ?, reason = ? WHERE id = ?", (state, note, number),
        )
        self.log(number, action.day, action.operator, action.action, current["state"], state, note)

    def add_evidence(self, number, issue):
        self.insert("evidence", {
            "issue_id": number, "line": issue.get("source_row", 0),
            "counter": issue.get("previous", ""), "net": issue.get("net", 0),
            "note": issue["reason"],
        })

    def reset_evidence(self, number, day):
        self.database.execute(
            "UPDATE evidence SET cleared = ? WHERE issue_id = ? AND cleared = ''", (day, number),
        )

    def save_movement(self, number, row):
        data = {
            "issue_id": number, "line": row["source_row"], "part": row["index"],
            "original_counter": row["previous"], "trade_group": row["group"],
        }
        for field in (
            "link", "store", "business_day", "counter", "seller", "contract", "office",
            "commission_bp", "hold_bp", "sales", "refunds", "cost", "tickets",
            "net", "fee", "retention", "payable", "margin",
        ):
            data[field] = row[field]
        self.insert("movement", data)

    def convert(self, number, machine, body, action: Action):
        self.database.execute("DELETE FROM movement WHERE issue_id = ?", (number,))
        self.reset_evidence(number, action.day)
        if body["step"] != "void":
            result = self.recoder.process(body, machine)
            for line in result["postings"]:
                self.save_movement(number, line)
            if result["unresolved"]:
                for problem in result["unresolved"]:
                    self.add_evidence(number, problem)
                self.update(number, "review", action, result["unresolved"][0]["reason"])
                return "review"
        self.update(number, "converted", action)
        return "converted"

    def post(self, number: int, action: Action):
        row = self.one("SELECT doc, root, action, previous, state, version FROM issue WHERE id = ?", number)
        if row["state"] != "converted":
            return "尚未完成转录"
        original = self.current(row["root"])
        if original:
            if row["action"] == "post":
                return "该户已有生效原件"
            if original["version"] >= row["version"]:
                self.update(number, "archived", action, "已由后到修订替代")
                return ""
            memo = "下一次修订 " + row["doc"]
            self.update(original["id"], "archived", action, memo)
            self.database.execute("UPDATE issue SET previous = ? WHERE id = ?", (original["id"], number))
        elif row["action"] != "post":
            return "替换或作废时原件已被撤回"
        state = "voided" if row["action"] == "void" else "posted"
        self.update(number, state, action)
        return ""

    def undo(self, number: int, row, action: Action):
        if row["state"] not in ("posted", "voided"):
            return "本件未生效"
        self.update(number, "cancelled", action)
        if row["previous"]:
            prior = self.one(
                """SELECT id, doc, action FROM issue
                     WHERE root = ? AND state = 'archived'
                     ORDER BY received, id LIMIT 1""",
                row["root"],
            )
            if prior:
                state = "voided" if prior["action"] == "void" else "posted"
                self.update(prior["id"], state, action, "恢复前件 " + prior["doc"])
        return ""

    def workflow(self, row, action):
        number = row["id"]
        state = row["state"]
        if action.action == "approve":
            return self.post(number, action)
        if action.action == "undo":
            return self.undo(number, row, action)
        if action.action == "cancel":
            if state not in ("received", "converted", "review", "pending"):
                return "本件不能撤回"
            self.reset_evidence(number, action.day)
            self.update(number, "cancelled", action)
            return ""
        if action.action == "hold":
            if state != "converted":
                return "只能暂缓已转录件"
            self.update(number, "pending", action)
            return ""
        if action.action in ("correct", "release"):
            if state not in ("review", "pending", "converted"):
                return "已登记原件须用修订或作废件"
            if row["mode"] != "ready" and action.action != "release":
                return "请补入原单位确认"
            if row["action"] != "post":
                prior = self.current(row["root"])
                if not prior:
                    return "先核准原件"
            body = json.loads(row["details"])
            self.convert(number, row["station"], body, action)
            return ""
        if action.action == "note":
            self.log(number, action.day, action.operator, action.action, state, state, action.note)
            return ""
        return "不支持此项操作"

    def select_issues(self, action: Action):
        clauses = []
        args = []
        for column, value in (
            ("i.doc", action.ref), ("d.station", action.machine), ("d.reference", action.parcel),
            ("i.version", str(action.revision) if action.revision else ""),
            ("i.state", action.status), ("i.root", action.root),
        ):
            if value:
                clauses.append(column + " = ?")
                args.append(value)
        if not clauses:
            return []
        matching = " AND ".join(clauses)
        return self.query(
            f"""SELECT i.*, d.station, d.reference
                  FROM issue i JOIN delivery d ON d.id = i.delivery_id
                 WHERE {matching} ORDER BY i.id""", *args,
        )

    def operate(self, action: Action):
        if self.through and action.day > self.through:
            self.deferred.append({"ref": action.ref, "action": action.action, "day": action.day})
            return
        with self.database:
            selected = self.select_issues(action)
            if not selected:
                self.actions.append({
                    "action": action.action, "day": action.day, "ref": action.ref,
                    "operator": action.operator, "reason": "没有符合条件的交接记录",
                })
                return
            for item in selected:
                status = self.workflow(item, action)
                current = self.one("SELECT state FROM issue WHERE id = ?", item["id"])
                self.actions.append({
                    "action": action.action, "day": action.day, "operator": action.operator,
                    "ref": item["doc"], "machine": item["station"], "parcel": item["reference"],
                    "revision": int(item["version"]), "old": item["state"], "new": current["state"],
                    "reason": status, "note": action.note,
                })

    def enter(self, document: Posting, auto: bool):
        decision = self.classify(document)
        number = self.insert("issue", document.record(decision))
        self.log(number, document.day, document.user, "receive", "", decision.state, decision.reason)
        if decision.state == "review":
            self.add_evidence(number, {"reason": decision.reason})
            return
        if decision.state != "received":
            return
        request = Action("convert", document.user, document.day, document.ref)
        state = self.convert(number, document.machine, document.body, request)
        if auto and state == "converted":
            error = self.post(number, replace(request, action="approve"))
            if error:
                self.update(number, "review", request, error)
                self.add_evidence(number, {"reason": error})

    def receive(self, packet, operator, auto=False, source=""):
        machine = packet["machine"]
        parcel = packet["reference"]
        day = packet["day"]
        result = {
            "machine": machine, "parcel": parcel, "day": day, "documents": packet["items"],
            "records": packet["records"], "operator": operator, "source": source,
        }
        if self.through and day > self.through:
            self.deferred.append({**result, "action": "receive"})
            return
        if packet["review"]:
            self.incoming.append({**result, "result": "review", "notes": packet["review"]})
            return
        with self.database:
            present = self.one("SELECT id FROM delivery WHERE station = ? AND reference = ?", machine, parcel)
            if present:
                self.incoming.append({**result, "result": "duplicate"})
                return
            number = self.insert("delivery", {
                "station": machine, "reference": parcel, "delivered": day,
                "file_count": packet["items"], "record_count": packet["records"],
                "bytes": packet["bytes"], "operator": operator, "source": source,
            })
            for row in packet["documents"]:
                self.enter(Posting(number, machine, parcel, day, operator, row, source), auto)
            self.incoming.append({**result, "result": "received"})

    def reports(self):
        balances = self.query(
            """SELECT root, doc AS ref, original_store AS store, business_day, net, payable, tickets
                 FROM issue WHERE state = 'posted' ORDER BY business_day, id"""
        )
        daily = self.query("SELECT * FROM daily_totals ORDER BY business_day, store")
        original = Counter()
        converted = Counter()
        for entry in balances:
            for name in ("net", "tickets", "payable"):
                original[name] += entry[name]
        for total in daily:
            for name in ("net", "tickets", "payable"):
                converted[name] += total[name]
        checks = []
        for name, amount in original.items():
            checks.append({
                "column": name, "expected": amount, "converted": converted[name],
                "difference": converted[name] - amount,
            })
        return {
            "originals": balances, "daily": daily, "checks": checks,
            "groups": self.query("SELECT * FROM counter_bridge ORDER BY from_store, previous, store, counter"),
            "batches": self.query("SELECT * FROM delivery_status ORDER BY received, machine, parcel"),
            "postings": self.query("SELECT * FROM posted_movements ORDER BY issue_id, source_row, segment"),
            "journal": self.query(
                """SELECT d.station, d.reference AS parcel, i.doc AS ref, i.root,
                          CAST(i.version AS INTEGER) AS revision, l.event, l.entry_day, l.operator,
                          l.activity, l.old_state, l.new_state, l.note
                     FROM logbook l JOIN issue i ON i.id = l.issue_id
                     JOIN delivery d ON d.id = i.delivery_id ORDER BY l.event"""
            ),
            "documents": self.query(
                """SELECT d.station AS machine, d.reference AS parcel, i.seq, i.doc AS ref, i.root,
                          i.replaces, i.action, CAST(i.version AS INTEGER) AS revision,
                          i.business_day, i.original_store, i.received, i.mode, i.state, i.reason,
                          i.net, i.tickets, i.payable, i.record_count
                     FROM issue i JOIN delivery d ON d.id = i.delivery_id ORDER BY i.id"""
            ),
            "review": self.query(
                """SELECT d.reference AS parcel, d.station AS machine, i.doc AS ref, i.state,
                          e.line, e.counter, e.net, e.note
                     FROM evidence e JOIN issue i ON i.id = e.issue_id
                     JOIN delivery d ON d.id = i.delivery_id WHERE e.cleared = ''
                    ORDER BY d.id, i.seq, e.line"""
            ),
        }

def packets(folders: list[dict], operator: str, approve: bool) -> Iterator[tuple]:
    for source in folders:
        number = source.get("source", "")
        user = source.get("operator", operator)
        auto = source.get("approve", approve)
        if "data" in source:
            folder = receive_folder(source["data"])
        else:
            names = ("machine", "reference", "day", "documents")
            data = compile_folder(**{key: source[key] for key in names})
            folder = receive_folder(data["data"])
        yield folder, user, auto, number


def migrate_counters(
    reference: str, branches: list[dict], links: list[dict],
    folders: list[dict] | None = None, actions: list[dict] | None = None,
    operator: str = "总台", approve: bool = False, keep_unlisted: bool = False,
    edition: str = "current", through: str = "", ledger: str = "",
):
    """按日接收卷册与核准记录。未指定 ledger 时在内存中试转。"""
    catalogue = Lineage(branches, links, keep_unlisted)
    with TransferLog(catalogue, ledger, through) as desk:
        work = []
        for source in packets(folders or [], operator, approve):
            work.append((source[0]["day"], "receive", source))
        for change in actions or ():
            event = Action(**change)
            work.append((event.day, "action", event))
        for _, kind, value in sorted(work, key=lambda item: item[0]):
            if kind == "receive":
                desk.receive(*value)
            else:
                desk.operate(value)
        result = desk.reports()
        bills, changes = maps_to_sheets(result["postings"], reference, edition)
        stages = Counter(row["state"] for row in result["documents"])
        return {
            "reference": reference, "through": through, "received": desk.incoming,
            "deferred": desk.deferred, "performed": desk.actions, "stages": dict(stages),
            **result, "reports": bills, "reassessment": changes,
        }
