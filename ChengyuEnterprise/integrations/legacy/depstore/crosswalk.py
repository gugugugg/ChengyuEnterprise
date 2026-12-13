"""柜号沿革表。按原门店、柜组、营业日选择接续柜台和分摊规则。"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
import unicodedata

from foundation.abi import RegisterError
from foundation.apportion import split_counter

from .catalogue import Directory
from .daily import turnover, read_turnover


def normalized(value):
    result = unicodedata.normalize("NFKC", str(value)).strip().casefold()
    if result.isdecimal():
        return str(int(result))
    return result


@dataclass(frozen=True)
class Branch:
    previous: str
    store: str
    start: str = ""
    end: str = ""
    day_shift: int = 0
    office: str = ""
    owner: str = ""
    preserve_code: bool = False

    def accepts(self, day):
        return day >= self.start and (not self.end or day <= self.end)

    def day(self, old_day):
        initial = date.fromisoformat(old_day)
        return (initial + timedelta(days=self.day_shift)).isoformat()


@dataclass(frozen=True)
class Link:
    previous: str
    ref: str
    targets: list[dict]
    branch: str = ""
    machine: str = ""
    start: str = ""
    end: str = ""
    priority: int = 0
    caption: str = ""
    fiscal: str = ""
    aliases: list[str] = field(default_factory=list)
    current_rates: bool = False
    note: str = ""

    def accepts(self, store, machine, day):
        if self.machine and machine != self.machine:
            return False
        if self.branch and normalized(store) != normalized(self.branch):
            return False
        return day >= self.start and (not self.end or day <= self.end)

    def precedence(self):
        return bool(self.branch), bool(self.machine), self.priority, self.start

    def detail(self, selection=False):
        return {
            "ref": self.ref, "caption": self.caption, "previous": self.previous,
            "branch": self.branch, "machine": self.machine, "start": self.start, "end": self.end,
            "targets": len(self.targets), "priority": self.priority, "fiscal": self.fiscal,
            "chosen": selection, "note": self.note,
        }

    def plans(self, location: Branch, directory: Directory):
        result = []
        for destination in self.targets:
            row = dict(destination)
            if not row.get("store"):
                row["store"] = location.store
            if self.current_rates:
                term = directory.contract(row.get("contract"), row["store"])
                row.setdefault("commission_bp", term["commission_bp"])
                row.setdefault("hold_bp", term["hold_bp"])
                row["contract"] = term["code"]
            result.append(row)
        return result


class Lineage:
    def __init__(self, branches: list[dict], links: list[dict], keep_unlisted: bool):
        self.directory = Directory()
        self.locations = defaultdict(list)
        self.tables = defaultdict(dict)
        self.links = {}
        self.keep_unlisted = keep_unlisted
        for row in branches:
            branch = Branch(**row)
            self.locations[normalized(branch.previous)].append(branch)
        for name in self.locations:
            self.locations[name].sort(key=lambda card: card.start, reverse=True)
        for record in links:
            item = Link(**record)
            self.links[item.ref] = item
            for token in [item.previous, *item.aliases]:
                self.tables[normalized(token)][item.ref] = item

    def branch(self, code, day):
        for location in self.locations[normalized(code)]:
            if location.accepts(day):
                return location
        if self.keep_unlisted or code in self.directory.stores:
            return Branch(code, code, preserve_code=self.keep_unlisted)
        raise RegisterError(2, f"{day} 未登记 {code} 的承接门店")

    def match(self, store, name, machine, day):
        names = self.tables.get(normalized(name), {})
        matches = [row for row in names.values() if row.accepts(store, machine, day)]
        return sorted(matches, key=Link.precedence, reverse=True)

    def choose(self, original, key, machine, day, branch):
        matches = self.match(original, key, machine, day)
        if not matches and branch.preserve_code:
            return Link(key, "", [{"counter": key}], branch=original), []
        if not matches:
            raise RegisterError(2, f"{day} 在 {original} 未登记 {key} 的接续柜组")
        if len(matches) > 1 and matches[0].precedence() == matches[1].precedence():
            refs = "、".join(row.ref for row in matches)
            raise RegisterError(7, f"{original} 的 {key} 同时匹配 {refs}")
        return matches[0], matches[1:]

    def inquire(self, request):
        old_store = request["store"]
        code = request["counter"]
        day = request["day"]
        machine = request.get("machine", "")
        office = self.branch(old_store, day)
        link, alternatives = self.choose(old_store, code, machine, day, office)
        return {
            "original": old_store, "counter": code, "machine": machine, "day": day,
            "store": office.store, "converted": office.day(day),
            "office": office.office, "owner": office.owner, "link": link.detail(True),
            "others": [item.detail() for item in alternatives],
            "rules": link.plans(office, self.directory),
        }

    def overlaps(self):
        result = []
        pairs = set()
        for token, records in self.tables.items():
            members = list(records.values())
            for index, left in enumerate(members):
                for right in members[index + 1:]:
                    if (left.ref, right.ref) in pairs:
                        continue
                    if left.branch and right.branch and left.branch != right.branch:
                        continue
                    if left.machine and right.machine and left.machine != right.machine:
                        continue
                    if left.end and left.end < right.start or right.end and right.end < left.start:
                        continue
                    pairs.add((left.ref, right.ref))
                    ties = left.precedence() == right.precedence()
                    preferred = max([left, right], key=Link.precedence)
                    dates = [stamp for stamp in (left.end, right.end) if stamp]
                    result.append({
                        "counter": token, "first": left.ref, "second": right.ref,
                        "store": left.branch or right.branch, "machine": left.machine or right.machine,
                        "start": max(left.start, right.start), "end": min(dates, default=""),
                        "conflict": ties, "preferred": "" if ties else preferred.ref,
                    })
        return result


def link_directory(
    branches: list[dict], links: list[dict], requests: list[dict] | None = None,
    keep_unlisted: bool = False,
):
    """查找旧柜组与现柜组接续关系，显示有重叠的有效期和未完成换档的门店。"""
    catalogue = Lineage(branches, links, keep_unlisted)
    selection = []
    review = []
    selected = Counter()
    for request in requests or ():
        try:
            result = catalogue.inquire(request)
            selection.append(result)
            selected[result["link"]["ref"]] += 1
        except RegisterError as error:
            review.append({**request, "reason": str(error)})
    return {
        "selected": selection, "review": review, "overlaps": catalogue.overlaps(),
        "usage": [
            {**term.detail(), "uses": selected[ref]}
            for ref, term in catalogue.links.items()
        ],
    }


class Recode:
    def __init__(self, lineage: Lineage):
        self.lineage = lineage

    def detail(self, document, row, machine):
        office = document["store"]
        day = document["business_day"]
        counter = row["code"]
        route = self.lineage.inquire({"store": office, "counter": counter, "day": day, "machine": machine})
        divided = split_counter({**row, "store": route["store"]}, route["rules"])
        report = []
        for part in divided["parts"]:
            report.append({
                **part, "machine": machine, "source_ref": document["ref"],
                "source_row": row["serial"], "previous": counter,
                "from_store": office, "original_day": day, "business_day": route["converted"],
                "link": route["link"]["ref"], "fiscal": route["link"]["fiscal"],
                "office": route["office"], "name": route["link"]["caption"],
            })
        coverage = {
            "ref": document["ref"], "source_row": row["serial"], "previous": counter,
            "link": route["link"]["ref"], "from_store": office, "original_day": day,
            "parts": len(report), "source": divided["source"], "totals": divided["totals"],
            "covered": divided["covered"], "unassigned": divided["unassigned"],
        }
        return report, coverage

    def process(self, document, machine):
        pieces = []
        coverage = []
        rejected = []
        for row in document["rows"]:
            try:
                items, audit = self.detail(document, row, machine)
            except RegisterError as error:
                rejected.append({
                    "ref": document["ref"], "previous": row["code"],
                    "source_row": row["serial"], "net": row["net"], "reason": str(error),
                })
                continue
            pieces.extend(items)
            coverage.append(audit)
            if not audit["covered"]:
                rejected.append({
                    "ref": document["ref"], "previous": row["code"], "source_row": row["serial"],
                    "net": row["net"], "reason": "分摊表未覆盖全部原始金额", "amounts": audit["unassigned"],
                })
        return {
            "ref": document["ref"], "postings": pieces, "coverage": coverage,
            "unresolved": rejected, "complete": not rejected,
        }


def maps_to_sheets(postings, reference, edition):
    ledgers = defaultdict(list)
    for row in postings:
        key = row["store"], row["business_day"]
        ledgers[key].append(row)
    reports = []
    changes = []
    for seq, ((store, day), rows) in enumerate(sorted(ledgers.items()), 1):
        ref = f"{reference}-{seq:03d}"
        bill = turnover([{**row, "code": row["counter"]} for row in rows], day, store, edition)
        current = bill["totals"]
        old = Counter()
        for row in rows:
            old.update(
                net=row["net"], fee=row["fee"], hold=row["retention"],
                due=row["payable"], tickets=row["tickets"], cost=row["cost"],
            )
        reports.append({"ref": ref, **bill})
        changes.append({
            "ref": ref, "store": store, "business_day": day, "inputs": len(rows),
            "counters": bill["count"], "sales": current["sales"], "refunds": current["refunds"],
            "net": current["net"], "tickets": current["tickets"], "cost": current["cost"],
            "fee": current["commission"], "hold": current["retention"], "due": current["payable"],
            "sales_difference": current["net"] - old["net"],
            "cost_difference": current["cost"] - old["cost"],
            "ticket_difference": current["tickets"] - old["tickets"],
            "fee_change": current["commission"] - old["fee"],
            "hold_change": current["retention"] - old["hold"],
            "due_change": current["payable"] - old["due"],
        })
    return reports, changes


def transfer_sheet(
    reference: str, source: dict, branches: list[dict], links: list[dict],
    machine: str = "", keep_unlisted: bool = False, edition: str = "current",
):
    """单卷试转，原始表 source 可传 .dps 文本或柜台交接行。"""
    lineage = Lineage(branches, links, keep_unlisted)
    document = read_turnover(source["text"]) if "text" in source else turnover(**source)
    result = Recode(lineage).process({"ref": reference, **document}, machine)
    bills, changes = maps_to_sheets(result["postings"], reference, edition)
    return {**result, "reports": bills, "changes": changes}
