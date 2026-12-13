"""换签领用、现场复查与撤签记录。"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime

from foundation.sales_cube import nearest
from .stock import date_time


@dataclass(frozen=True)
class Reading:
    action: str
    serial: str
    at: str
    operator: str
    shelf: str = ""
    store: str = ""
    barcode: str = ""
    price: int | None = None
    currency: str = ""
    previous: str = ""
    note: str = ""
    title: str = ""
    sku: str = ""
    device: str = ""
    zone: str = ""
    witness: str = ""

    @property
    def minute(self):
        return date_time(self.at)

    def summary(self):
        return {
            "serial": self.serial, "action": self.action, "at": self.minute,
            "operator": self.operator, "shelf": self.shelf, "store": self.store,
            "device": self.device, "witness": self.witness, "note": self.note,
        }


def stamp_minutes(first, last):
    delta = datetime.fromisoformat(last) - datetime.fromisoformat(first)
    return int(delta.total_seconds() // 60)


@dataclass
class Ticket:
    label: dict
    printed: bool
    owner: str = ""
    claimed: str = ""
    installed: str = ""
    confirmed: str = ""
    removed: str = ""
    returned: str = ""
    damaged: str = ""
    checked_by: str = ""
    station: str = ""
    address: str = ""
    errors: list = field(default_factory=list)
    log: list = field(default_factory=list)

    @property
    def fields(self):
        return self.label["data"]

    @property
    def state(self):
        if self.damaged:
            return "damaged"
        if self.returned:
            return "returned"
        if self.removed:
            return "removed"
        if self.confirmed:
            return "verified"
        if self.installed:
            return "installed"
        if self.claimed:
            return "claimed"
        if self.printed:
            return "ready"
        return "unprinted"

    def discrepancy(self, reading: Reading):
        comparisons = (
            ("store", reading.store), ("sku", reading.sku), ("zone", reading.zone),
            ("barcode", reading.barcode), ("currency", reading.currency),
        )
        reasons = []
        for name, value in comparisons:
            if value and value != self.fields.get(name):
                reasons.append(name)
        if reading.price is not None and self.fields["price"] != reading.price:
            reasons.append("price")
        if reading.action in ("install", "verify") and self.label["shelf"]:
            if reading.shelf != self.label["shelf"]:
                reasons.append("shelf")
        if reading.action == "install" and self.fields.get("retire"):
            if reading.previous and reading.previous != self.fields["retire"]:
                reasons.append("previous")
        return reasons

    def apply(self, event, witness):
        current = self.state
        if current == "unprinted":
            return "未完成印签"
        if event.action == "claim":
            if current not in ("ready", "returned"):
                return "此签已经领用"
            self.claimed = event.minute
            self.owner = event.operator
            self.returned = ""
        elif event.action == "pass":
            if current != "claimed" or not event.witness:
                return "转交需要接手人"
            self.owner = event.witness
        elif event.action == "return":
            if current not in ("claimed", "removed"):
                return "请先撤回在架签"
            self.returned = event.minute
            self.installed = self.confirmed = self.claimed = self.removed = ""
            self.owner = self.address = ""
        elif event.action == "install":
            if current != "claimed":
                return "请先办理领用"
            self.installed = event.minute
            self.address = event.shelf
        elif event.action == "verify":
            if current not in ("installed", "verified"):
                return "现场尚未上架"
            if witness and self.owner == event.operator:
                return "请交另一名员工复核"
            self.confirmed = event.minute
            self.checked_by = event.operator
        elif event.action == "remove":
            if current not in ("installed", "verified"):
                return "此签不在货架"
            self.removed = event.minute
        elif event.action == "damage":
            self.damaged = event.minute
        else:
            return "无此操作"
        return ""

    def handle(self, reading: Reading, require_witness):
        initial = self.state
        differences = self.discrepancy(reading)
        reason = "资料不一致" if differences else self.apply(reading, require_witness)
        item = {
            **reading.summary(), "sku": self.label["sku"], "before": initial,
            "after": self.state, "accepted": not reason, "reason": reason,
            "differences": differences, "price": reading.price, "barcode": reading.barcode,
        }
        self.log.append(item)
        if reason:
            self.errors.append(item)
        return item

    def result(self, as_of, minutes):
        start = self.fields.get("effective", "") or self.fields["at"]
        end = self.fields.get("through", "")
        if len(end) == 10:
            end += "T23:59"
        issued = self.fields["at"]
        target = max(date_time(start), issued)
        checked = self.confirmed or as_of
        waiting = max(0, stamp_minutes(target, checked))
        constraints = []
        actual = self.state
        if actual in ("installed", "verified"):
            if self.installed < date_time(start):
                constraints.append("early")
            if end and as_of > date_time(end):
                constraints.append("expired")
        if actual in ("unprinted", "ready", "claimed", "installed") and waiting > minutes:
            constraints.append("overdue")
        if actual == "damaged":
            constraints.append("replace")
        if self.errors and not self.log[-1]["accepted"]:
            constraints.append("check")
        return {
            "serial": self.label["serial"], "ref": self.label["ref"], "sku": self.label["sku"],
            "name": self.label["name"], "store": self.fields["store"], "zone": self.label["zone"],
            "shelf": self.label["shelf"], "location": self.address, "price": self.fields["price"],
            "code": self.fields["barcode"], "currency": self.fields["currency"], "state": actual,
            "assigned": self.label.get("assigned", ""), "owner": self.owner,
            "station": self.station, "claimed": self.claimed, "installed": self.installed,
            "confirmed": self.confirmed, "checked_by": self.checked_by, "damaged": self.damaged,
            "returned": self.returned, "removed": self.removed, "due": target, "through": end,
            "wait_minutes": waiting, "notes": constraints, "operations": len(self.log),
            "exceptions": len(self.errors),
        }


class Walk:
    def __init__(self, run, shift, forms):
        self.cards = {}
        printed = None
        if shift is not None:
            printed = {row["serial"]: row["station"] for row in shift["printed"]}
        for item in run["labels"]:
            if forms and item["template"] not in forms:
                continue
            key = item["serial"]
            ticket = Ticket(item, printed is None or key in printed)
            ticket.station = printed.get(key, "") if printed is not None else ""
            self.cards[key] = ticket
        self.events = []
        self.rejected = []
        self.later = []
        self.replaced = []

    def scan(self, reading: Reading, witness):
        entry = self.cards.get(reading.serial)
        if not entry:
            self.rejected.append({**reading.summary(), "reason": "本批没有此签", "accepted": False})
            return
        log = entry.handle(reading, witness)
        self.events.append(log)
        if not log["accepted"]:
            self.rejected.append(log)
            return
        if reading.action == "install" and reading.previous:
            self.replaced.append({
                "previous": reading.previous, "current": reading.serial, "at": reading.minute,
                "shelf": reading.shelf, "sku": entry.label["sku"], "operator": reading.operator,
            })

    def report(self, as_of, minutes):
        entries = []
        by_staff = defaultdict(Counter)
        by_zone = defaultdict(Counter)
        pending = []
        concerns = []
        for current in self.cards.values():
            row = current.result(as_of, minutes)
            entries.append(row)
            state = row["state"]
            clerk = row["owner"] or row["assigned"] or "待分派"
            by_staff[clerk][state] += 1
            by_zone[row["zone"]][state] += 1
            if row["notes"]:
                concerns.append(row)
            if state in ("unprinted", "ready", "claimed", "installed", "damaged"):
                pending.append(row)
        return {
            "as_of": as_of, "entries": entries, "events": self.events, "alerts": concerns,
            "outstanding": pending, "rejected": self.rejected, "deferred": self.later,
            "states": dict(Counter(row["state"] for row in entries)), "retired": self.replaced,
            "zones": [{"zone": zone, **totals} for zone, totals in sorted(by_zone.items())],
            "staff": [{"clerk": person, **totals} for person, totals in sorted(by_staff.items())],
        }


def shop_walk(
    run: dict, readings: list[dict], as_of: str, shift: dict | None = None,
    witness: bool = True, minutes: int = 60, templates: list[str] | None = None,
):
    """办理领签、转交、上架、复核和换签。可选现场价签和生鲜包装签分开管理。"""
    office = Walk(run, shift, templates)
    clock = date_time(as_of)
    records = sorted((Reading(**row) for row in readings), key=lambda item: item.minute)
    for event in records:
        if event.minute > clock:
            office.later.append(event.summary())
        else:
            office.scan(event, witness)
    return office.report(clock, minutes)


def scan_prices(
    walk: dict, receipts: list[dict], tolerance: int = 0, needs_check: bool = True,
):
    """核对货架价、在架位置和收银机试扫价。允许多个陈列位共用同一商品码。"""
    tags = defaultdict(list)
    for item in walk["entries"]:
        if item["state"] == "verified" or not needs_check and item["state"] == "installed":
            tags[item["store"], item["code"]].append(item)
    seen = set()
    results = []
    status = Counter()
    for row in receipts:
        code = row["barcode"]
        matches = tags.get((row["store"], code), [])
        if row.get("shelf"):
            matches = [tag for tag in matches if tag["shelf"] == row["shelf"]]
        if row.get("serial"):
            matches = [tag for tag in matches if tag["serial"] == row["serial"]]
        issues = []
        values = {tag["price"] for tag in matches}
        chosen = matches[0] if matches else None
        difference = None
        if not matches:
            issues.append("no_label")
        elif len(values) > 1:
            issues.append("ambiguous")
        else:
            seen.update(tag["serial"] for tag in matches)
            quantity = row.get("qty_milli", 1000)
            expected = nearest(chosen["price"] * quantity, 1000)
            difference = row["amount"] - expected
            if abs(difference) > tolerance:
                issues.append("price")
            if chosen["currency"] != row.get("currency", "CNY"):
                issues.append("currency")
            if any("expired" in tag["notes"] or "early" in tag["notes"] for tag in matches):
                issues.append("time")
        state = issues[0] if issues else "matched"
        status[state] += 1
        results.append({
            "ticket": row["ref"], "store": row["store"], "barcode": code,
            "sku": chosen["sku"] if chosen else "", "serials": [tag["serial"] for tag in matches],
            "price": chosen["price"] if chosen else None, "actual": row["amount"],
            "difference": difference, "causes": issues, "state": state,
        })
    unscanned = [item for cards in tags.values() for item in cards if item["serial"] not in seen]
    return {"states": dict(status), "results": results, "unscanned": unscanned}


def retire_cards(walk: dict, as_of: str, through: str, damaged: bool = True):
    """安排班内即将结束的活动撤签、恢复基础价和坏签补领。"""
    now = date_time(as_of)
    cutoff = date_time(through)
    jobs = []
    by_time = defaultdict(Counter)
    for row in walk["entries"]:
        period = row["through"]
        if damaged and row["state"] == "damaged":
            cause = "reprint"
            action = now
        elif row["state"] in ("installed", "verified") and period and period <= cutoff:
            cause = "remove" if period < now else "restore"
            action = max(period, now)
        else:
            continue
        jobs.append({
            "action": cause, "at": action, "serial": row["serial"],
            "store": row["store"], "zone": row["zone"], "shelf": row["shelf"],
            "sku": row["sku"], "name": row["name"], "price": row["price"],
            "operator": row["owner"] or row["assigned"],
        })
        by_time[action][cause] += 1
    return {
        "as_of": now, "through": cutoff,
        "jobs": sorted(jobs, key=lambda row: (row["at"], row["zone"], row["shelf"])),
        "calendar": [{"at": key, **data} for key, data in sorted(by_time.items())],
    }
