"""门店旧账接续回单、总额核对和现场签收联。"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta

from foundation.printshop import stationery
from foundation.sales_cube import nearest

from .cutover import migrate_counters
from .ledger import vendor_orders


def effective_documents(report: dict):
    return [doc for doc in report["documents"] if doc["state"] == "posted"]


def with_dates(first, last, weekdays, closed, exceptions):
    current = date.fromisoformat(first)
    end = date.fromisoformat(last)
    while current <= end:
        token = current.isoformat()
        if token in exceptions or current.weekday() in weekdays and token not in closed:
            yield token
        current += timedelta(days=1)


@dataclass(frozen=True)
class Control:
    store: str
    day: str
    net: int
    tickets: int | None = None
    payable: int | None = None
    documents: int | None = None
    signed: str = ""
    reference: str = ""
    note: str = ""

    def compare(self, posted: Counter, tolerance: int):
        result = {}
        flags = []
        for name in ("net", "tickets", "payable", "documents"):
            expected = getattr(self, name)
            if expected is None:
                continue
            difference = posted[name] - expected
            result[name] = posted[name]
            result["reported_" + name] = expected
            result[name + "_difference"] = difference
            permitted = tolerance if name in ("net", "payable") else 0
            if abs(difference) > permitted:
                flags.append(name)
        if not posted["documents"]:
            status = "missing"
        elif flags:
            status = "different"
        else:
            status = "matched"
        return {
            "store": self.store, "day": self.day, "reference": self.reference,
            "state": status, "columns": flags, **result, "signed": self.signed, "note": self.note,
        }


def register_control(report: dict, controls: list[dict], tolerance: int = 0):
    """以旧门店和原营业日核对现行有效原票，不将替换前的旧版本再计入。"""
    observed = defaultdict(Counter)
    for doc in effective_documents(report):
        key = doc["original_store"], doc["business_day"]
        observed[key].update(net=doc["net"], tickets=doc["tickets"], payable=doc["payable"], documents=1)
    entries = []
    for control in controls:
        sheet = Control(**control)
        actual = observed.pop((sheet.store, sheet.day), Counter())
        entries.append(sheet.compare(actual, tolerance))
    for (store, day), amounts in sorted(observed.items()):
        entries.append({
            "store": store, "day": day, "reference": "", "state": "unlisted",
            "columns": [], **amounts, "signed": "", "note": "",
        })
    summaries = defaultdict(Counter)
    for row in entries:
        totals = summaries[row["store"]]
        totals[row["state"]] += 1
        totals["reported"] += row.get("reported_net", 0)
        totals["observed"] += row.get("net", 0)
        totals["difference"] += row.get("net", 0) - row.get("reported_net", 0)
    return {
        "entries": sorted(entries, key=lambda row: (row["store"], row["day"])),
        "counts": dict(Counter(item["state"] for item in entries)),
        "stores": [{"store": store, **amounts} for store, amounts in sorted(summaries.items())],
    }


@dataclass(frozen=True)
class FilingPlan:
    store: str
    first: str
    through: str
    per_day: int = 1
    weekdays: list = field(default_factory=lambda: list(range(7)))
    closed: list[str] = field(default_factory=list)
    extra: list[str] = field(default_factory=list)
    manager: str = ""
    terms: int = 1

    def expected(self):
        for day in with_dates(self.first, self.through, self.weekdays, self.closed, self.extra):
            due = date.fromisoformat(day) + timedelta(days=self.terms)
            yield day, due.isoformat()


def completeness(report: dict, commitments: list[dict], as_of: str):
    """按原门店营业计划查看日报缺失、未核准及迟报的天数。"""
    index = defaultdict(list)
    for doc in report["documents"]:
        if doc["original_store"] and doc["business_day"] and doc["received"] <= as_of:
            index[doc["original_store"], doc["business_day"]].append(doc)
    details = []
    follow_up = []
    by_store = []
    for item in commitments:
        plan = FilingPlan(**item)
        sums = Counter()
        for day, due in plan.expected():
            if day > as_of:
                continue
            received = index[plan.store, day]
            posted = [row for row in received if row["state"] == "posted"]
            review = [row for row in received if row["state"] in ("converted", "pending", "review")]
            last = max((row["received"] for row in posted), default="")
            recent = date.fromisoformat(last or as_of)
            delay = max(0, (recent - date.fromisoformat(due)).days)
            current = len(posted)
            count = max(0, plan.per_day - current)
            if not count:
                state = "late" if delay else "complete"
            elif review:
                state = "review"
            elif as_of <= due:
                state = "open"
            elif current:
                state = "partial"
            else:
                state = "missing"
            row = {
                "store": plan.store, "day": day, "manager": plan.manager, "due": due,
                "expected": plan.per_day, "received": len(received), "posted": current,
                "waiting": len(review), "left": count, "last": last, "delay": delay,
                "state": state, "references": [record["ref"] for record in posted],
            }
            details.append(row)
            sums[state] += 1
            sums["expected"] += plan.per_day
            sums["accepted"] += min(plan.per_day, current)
            sums["short"] += count
            sums["days"] += 1
            if count and state != "open":
                follow_up.append(row)
        coverage = nearest(10000 * sums["accepted"], sums["expected"]) if sums["expected"] else 0
        by_store.append({
            "store": plan.store, "manager": plan.manager,
            "first": plan.first, "through": plan.through, **sums, "coverage_bp": coverage,
        })
    return {
        "as_of": as_of, "days": details, "stores": by_store,
        "follow_up": sorted(follow_up, key=lambda row: (-row["delay"], row["store"], row["day"])),
    }


def carry_accounts(report: dict, sellers: list[dict], agreements: list[dict], as_of: str,
                   calendar: dict | None = None, paid: list[dict] | None = None):
    """按新合同立账，另将原商场已付款按凭据和柜组分配成承前数。"""
    from foundation.disbursement import apply_payments

    sheets = [{"ref": item["ref"], "text": item["text"]} for item in report["reports"]]
    orders = vendor_orders(sellers, agreements, sheets, as_of, calendar=calendar)
    lookup = defaultdict(list)
    for item in orders["orders"]:
        lookup[item["seller"], item["store"], item["counter"], item["kind"]].append(item)
    applied = []
    review = []
    for receipt in sorted(paid or (), key=lambda row: row["day"]):
        key = receipt["seller"], receipt["store"], receipt["counter"], receipt.get("kind", "goods")
        candidates = lookup[key]
        balance = receipt["amount"]
        for item in sorted(candidates, key=lambda row: (row["due"], row["issued"], row["ref"])):
            if item["issued"] > receipt["day"] or item["currency"] != receipt.get("currency", "CNY"):
                continue
            if item["stopped"] or receipt.get("source") and receipt["source"] != item["source"]:
                continue
            available = item["amount"] - item["carried"] - item["frozen"]
            take = min(balance, available)
            if take:
                item["carried"] += take
                balance -= take
                applied.append({
                    "receipt": receipt["ref"], "day": receipt["day"], "seller": item["seller"],
                    "order": item["ref"], "amount": take, "currency": item["currency"],
                    "balance": item["amount"] - item["carried"],
                })
            if not balance:
                break
        if balance:
            review.append({**receipt, "unassigned": balance})
    statement = apply_payments(orders["orders"], [], as_of)
    return {
        "as_of": as_of, "opening": orders["orders"], "unallocated": review, "applied": applied,
        "exceptions": orders["rejected"], "balances": statement["sellers"],
        "debts": orders["debits"], "postings": statement["items"],
    }


def activation_forms(
    report: dict, printer: dict | None = None, copies: list[str] | None = None,
):
    """按承接门店汇出柜组接续表。每份联次保留旧柜号与新柜号。"""
    by_store = defaultdict(list)
    for line in report["groups"]:
        by_store[line["store"]].append(line)
    slips = []
    for store, rows in sorted(by_store.items()):
        fields = [
            {"name": "from_store", "label": "原店", "width": 8},
            {"name": "previous", "label": "原柜", "width": 12},
            {"name": "counter", "label": "接续柜组", "width": 12},
            {"name": "tickets", "label": "票数", "width": 6, "align": "right", "aggregate": "sum"},
        ]
        for column, label in (("net", "净销售"), ("fee", "原扣点"), ("payable", "原应付")):
            fields.append({
                "name": column, "label": label, "width": 12, "align": "right",
                "format": "money", "aggregate": "sum",
            })
        item = stationery(
            "联营柜接续明细", report["reference"], fields, rows,
            branch=store, issued=report["through"], carry=True,
            printer=printer or {"name": "交接室", "columns": 88, "rows": 38},
            copies=copies or ["原单位", "承接单位"],
            footer=["移交经办                         承接经办                   日期"],
        )
        slips.append({"store": store, **item})
    return {"forms": slips, "count": len(slips), "pages": sum(len(item["pages"]) for item in slips)}


def transfer_round(
    reference: str, through: str, branches: list[dict], links: list[dict],
    folders: list[dict], controls: list[dict], commitments: list[dict],
    actions: list[dict] | None = None, operator: str = "总台", approve: bool = False,
    keep_unlisted: bool = False, edition: str = "current", tolerance: int = 0,
    merchant: dict | None = None, paperwork: dict | None = None,
):
    """成套接收联营柜卷册，生成有效日报、旧单核对、催补清单和商户承前余额。"""
    report = migrate_counters(
        reference, branches, links, folders, actions, operator, approve,
        keep_unlisted, edition, through,
    )
    controls = register_control(report, controls, tolerance)
    status = completeness(report, commitments, through)
    forms = activation_forms(report, **paperwork or {})
    result = {
        "reference": reference, "through": through, "report": report,
        "control": controls, "status": status, "print": forms,
    }
    if merchant:
        result["carried"] = carry_accounts(report, **merchant)
    return result
