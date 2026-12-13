"""按台账号选择作者回放，并可同时取出关联经营场景。"""

from __future__ import annotations

from collections import defaultdict
from copy import copy

from . import catalog, evidence, replay
from .scenarios import SCENARIOS


def plan(db, office, args):
    rows = {r["id"]: r for r in catalog.fetch(db)}
    requested = {x.strip().upper() for name in args.ids for x in name.split(",") if x.strip()}
    missing = requested - rows.keys()
    if missing:
        raise ValueError(f"请先核对或同步以下台账号 {'、'.join(sorted(missing))}")
    selected = set(requested)
    if args.related:
        for key, item in rows.items():
            if key in requested:
                selected.update(target for target in item["related"] if target in rows)
            elif requested.intersection(item["related"]):
                selected.add(key)

    groups = defaultdict(set)
    manual = []
    for key in sorted(selected):
        item = rows[key]
        source = item["_source"]
        scenario = item["scenario"]
        if source == "judge":
            cases = [name.strip() for name in scenario.split(",") if name.strip()]
            if cases and all(name in SCENARIOS for name in cases):
                groups["journey"].update(cases)
            else:
                manual.append(item)
        elif source == "core" and scenario:
            groups["core"].add(scenario)
        elif source in {"applications", "native"}:
            groups[source].add(key)
        else:
            manual.append(item)
    if args.cross:
        baseline = evidence.root(office, reference=not args.project)
        for row in evidence.indexed(baseline).values():
            if row["source"] == "journey" and row["id"] in selected and row["scenario"] in SCENARIOS:
                groups["journey"].add(row["scenario"])

    jobs = []
    for story in sorted(groups["core"]):
        jobs.append(("core", ["--story", story]))
    for source in ("native", "applications"):
        if groups[source]:
            jobs.append((source, ["--id", *sorted(groups[source])]))
    if groups["journey"]:
        jobs.append(("journey", sorted(groups["journey"])))
    return sorted(selected), manual, jobs


def batches(db, office, args, jobs):
    if not args.project and not args.round and not args.reference:
        raise ValueError("请选择 --reference、--round 或 --project")
    targets = [args]
    if args.pair and args.round:
        baseline = copy(args)
        baseline.reference = True
        baseline.round = ""
        targets.insert(0, baseline)
    for target in targets:
        req = copy(target)
        req.url = ""
        for source, values in jobs:
            if source == "journey":
                req.cases = values
                req.gen = 9
                yield replay.run_set(db, office, req)
            else:
                req.suite = source
                req.options = values
                yield replay.external(db, office, req)
