"""印签室签收簿。生产文件和领签流水可由不同班次分别交回。"""

from __future__ import annotations

from collections import Counter, defaultdict
import json
from pathlib import Path
import sqlite3

from foundation.abi import RegisterError
from .field_unit import read_events
from .program import receive_program
from .stock import date_time
from .walk import shop_walk


def tag_details(reference, item):
    value = item["data"]
    return {
        "serial": item["serial"], "reference": reference, "position": item["position"],
        "issued": value["at"], "ref": item["ref"], "sku": item["sku"],
        "displayed": item["name"], "price": value["price"], "currency": value["currency"],
        "barcode": value["barcode"], "batch": value.get("batch", ""), "store": value["store"],
        "zone": item["zone"], "shelf": item["shelf"], "style": item["template"],
        "expires": value.get("through", ""), "prior": value.get("retire", ""),
        "worker": item["assigned"], "source": item["packet"],
        "details": json.dumps(item, ensure_ascii=False, separators=(",", ":")),
    }


def reading_details(manifest, device, line, row):
    return {
        "manifest": manifest, "terminal": device, "serial": row["serial"],
        "stamped": date_time(row["at"]), "action": row["action"], "operator": row["operator"],
        "store": row.get("store", ""), "shelf": row.get("shelf", ""),
        "barcode": row.get("barcode", ""), "sku": row.get("sku", ""),
        "price": row.get("price"), "currency": row.get("currency", ""),
        "replaced": row.get("previous", ""), "checked_by": row.get("witness", ""),
        "notes": row.get("note", ""), "row_number": line,
    }


def selections(request):
    checks = []
    params = []
    for key, column in (
        ("reference", "reference"), ("store", "store"), ("zone", "zone"),
        ("shelf", "shelf"), ("sku", "sku"), ("barcode", "barcode"),
        ("serial", "serial"), ("batch", "batch"), ("template", "style"), ("assigned", "worker"),
    ):
        value = request.get(key)
        if not value:
            continue
        if isinstance(value, list):
            names = ",".join("?" for _ in value)
            checks.append("s." + column + " IN (" + names + ")")
            params.extend(value)
        else:
            checks.append("s." + column + " = ?")
            params.append(value)
    if request.get("through"):
        checks.append("s.issued <= ?")
        params.append(date_time(request["through"]))
    if request.get("since"):
        checks.append("s.issued >= ?")
        params.append(date_time(request["since"]))
    return (" WHERE " + " AND ".join(checks) if checks else ""), params


class SignBook:
    def __init__(self, database: str = ""):
        self.connection = sqlite3.connect(database or ":memory:")
        self.connection.row_factory = sqlite3.Row
        schema = Path(__file__).with_suffix(".sql")
        self.connection.executescript(schema.read_text(encoding="utf-8"))

    def __enter__(self):
        return self

    def __exit__(self, kind, value, trace):
        self.connection.close()

    def rows(self, sql: str, *args):
        return [dict(row) for row in self.connection.execute(sql, args)]

    def find(self, sql: str, *args):
        row = self.connection.execute(sql, args).fetchone()
        return dict(row) if row else None

    def add(self, name, data):
        columns = ", ".join(data)
        placeholders = ", ".join("?" for _ in data)
        return self.connection.execute(
            f"INSERT INTO {name} ({columns}) VALUES ({placeholders})", tuple(data.values()),
        ).lastrowid

    def dispatch(self, report: dict, owner: str, note: str = ""):
        work = report["production"]
        run = work["run"]
        reference = run["reference"]
        summary = report["summary"]
        stamps = [entry["at"] for entry in run["packets"]]
        with self.connection:
            prior = self.find("SELECT * FROM dispatch WHERE reference = ?", reference)
            if prior:
                return {"accepted": False, "code": "repeat", "dispatch": prior}
            info = {
                "reference": reference, "opened": min(stamps) if stamps else "", "operator": owner,
                "labels": run["total"], "produced": summary["produced"], "wasted": summary["damaged"],
                "programs": summary["files"], "comments": note,
            }
            self.add("dispatch", info)
            for label in run["labels"]:
                self.add("sign", tag_details(reference, label))
            for program in work["files"]["files"]:
                self.add("device_file", {
                    "reference": reference, "station": program["station"], "records": program["labels"],
                    "encoding": program["encoding"], "content": program["text"].encode(program["encoding"]),
                })
            for kind in ("printed", "waste"):
                for event in report["shift"][kind]:
                    self.add("issue_line", {
                        "serial": event["serial"], "station": event["station"],
                        "job": event["job"], "reel": event["reel"], "slot": event["slot"],
                        "kind": kind, "barcode": event["code"], "worker": event["operator"],
                    })
        return {"accepted": True, "dispatch": info}

    def receive(self, report: dict):
        manifest = report["manifest"]
        terminal = report["terminal"]
        with self.connection:
            prior = self.find(
                "SELECT * FROM terminal_batch WHERE manifest = ? AND terminal = ?", manifest, terminal,
            )
            if prior:
                return {"manifest": manifest, "terminal": terminal, "code": "repeat", "received": 0}
            count = 0
            unfiled = []
            for index, event in enumerate(report["events"], 1):
                row = reading_details(manifest, terminal, index, event)
                self.add("scanner", row)
                count += 1
                known = self.find("SELECT reference FROM sign WHERE serial = ?", row["serial"])
                if not known:
                    unfiled.append(row["serial"])
        return {
            "manifest": manifest, "terminal": terminal, "received": count,
            "unfiled": sorted(set(unfiled)), "code": "recorded",
        }

    def inventory(self):
        rolls = self.rows("SELECT * FROM dispatch ORDER BY opened, reference")
        terminals = self.rows("SELECT * FROM terminal_batch ORDER BY first, terminal")
        unknown = self.rows(
            """SELECT terminal, manifest, at, operator, serial, action
                 FROM incoming WHERE reference IS NULL ORDER BY at, id"""
        )
        units = self.rows(
            """SELECT reference, station, records, encoding, length(content) AS bytes
                 FROM device_file ORDER BY reference, station"""
        )
        return {"dispatches": rolls, "uploads": terminals, "programs": units, "unfiled": unknown}

    def program(self, reference, station):
        row = self.find(
            "SELECT * FROM device_file WHERE reference = ? AND station = ?", reference, station,
        )
        if not row:
            raise RegisterError(2, f"{reference} 未登记 {station} 的走纸指令")
        body = receive_program(row["content"], row["encoding"])
        return body

    def files(self, reference):
        return self.rows("SELECT * FROM device_file WHERE reference = ? ORDER BY station", reference)

    def scans(self, selection):
        where, args = selections(selection)
        return self.rows(
            """SELECT i.terminal AS device, i.serial, i.at, i.action, i.operator, i.store,
                      i.shelf, i.barcode, i.sku, i.price, i.currency, i.previous, i.witness, i.note
                 FROM incoming i JOIN sign s ON s.serial = i.serial """
            + where + " ORDER BY i.at, i.id", *args,
        )

    def production(self, selection):
        where, args = selections(selection)
        table = self.rows(
            "SELECT s.details FROM sign s" + where + " ORDER BY s.reference, s.position", *args,
        )
        labels = [json.loads(entry["details"]) for entry in table]
        roll = {
            "reference": selection.get("reference", ""), "total": len(labels),
            "labels": labels, "packets": sorted({item["packet"] for item in labels}),
        }
        status = self.rows(
            "SELECT p.* FROM issue_line p JOIN sign s ON s.serial = p.serial "
            + where + " ORDER BY p.id", *args,
        )
        return roll, {
            "printed": [item for item in status if item["kind"] == "printed"],
            "waste": [item for item in status if item["kind"] == "waste"],
        }

    def balance(self, selection):
        where, args = selections(selection)
        return self.rows(
            "SELECT b.* FROM issue_counts b JOIN sign s ON s.serial = b.serial "
            + where + " ORDER BY b.reference, b.position", *args,
        )

    def trace(self, serial):
        item = self.find(
            """SELECT s.reference, s.serial, s.ref, s.store, s.sku, s.batch, s.displayed AS name,
                      s.price, s.currency, s.barcode, s.style AS template, s.issued,
                      s.zone, s.shelf, s.worker, s.prior
                 FROM sign s WHERE s.serial = ?""", serial,
        )
        logs = self.rows("SELECT * FROM incoming WHERE serial = ? ORDER BY at, id", serial)
        pieces = self.rows("SELECT * FROM issue_line WHERE serial = ? ORDER BY id", serial)
        later = self.rows(
            """SELECT serial, stamped AS at, operator, shelf
                 FROM scanner WHERE replaced = ? AND action = 'install' ORDER BY stamped, id""", serial,
        )
        return {"label": item, "scans": logs, "printing": pieces, "replacements": later}

    def status(self, as_of, selection=None, witness=True):
        scope = {**(selection or {}), "through": as_of}
        roll, prepared = self.production(scope)
        readings = self.scans(scope)
        result = shop_walk(roll, readings, as_of, prepared, witness=witness)
        result["printing"] = self.balance(scope)
        return result


def active_cards(status):
    rows = []
    by_shelf = defaultdict(list)
    replaced = {row["previous"] for row in status["retired"]}
    for item in status["entries"]:
        if item["state"] not in ("installed", "verified") or item["serial"] in replaced:
            continue
        rows.append(item)
        key = item["store"], item["shelf"], item["code"]
        by_shelf[key].append(item)
    different = []
    for (store, shelf, code), tags in sorted(by_shelf.items()):
        prices = {(row["price"], row["currency"]) for row in tags}
        if len(prices) > 1:
            different.append({
                "store": store, "shelf": shelf, "code": code,
                "prices": [f"{price} {currency}" for price, currency in sorted(prices)],
                "serials": [row["serial"] for row in tags],
            })
    counts = Counter(item["store"] for item in rows)
    return {"cards": rows, "count": len(rows), "conflicts": different, "stores": dict(counts)}


def issue_history(
    reports: list[dict], uploads: list[dict], as_of: str, operator: str,
    scope: dict | None = None, find: str = "", witness: bool = True,
):
    """合并不同日期的印签、现场和复核记录，可选择某架位或追查一张签。"""
    with SignBook() as book:
        received = []
        for day in reports:
            received.append(book.dispatch(day, operator))
        units = []
        for sheet in uploads:
            batch = read_events(sheet["text"]) if "text" in sheet else sheet
            units.append(book.receive(batch))
        status = book.status(as_of, scope, witness)
        result = {
            "intake": received, "uploads": units, "inventory": book.inventory(),
            "status": status, "active": active_cards(status),
        }
        if find:
            result["trace"] = book.trace(find)
        return result
