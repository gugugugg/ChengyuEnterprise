"""统一执行验收。每次报告都绑定实际产生的批次，避免混入早先的单项复查。"""

from __future__ import annotations

from copy import copy
import json

from . import coverage, evidence, replay, review
from .office import edition, moment, write_json

SOURCES = ("journey", "core", "native", "applications")


def baseline(office, args):
    base = evidence.root(office, reference=True).parent / "coverage"
    if args.baseline:
        summary = json.loads((base / args.baseline / "summary.json").read_text(encoding="utf-8"))
        return args.baseline, summary["batches"]
    for path in sorted(base.glob("*/verification.json"), reverse=True):
        record = json.loads(path.read_text(encoding="utf-8"))
        if set(args.sources) <= set(record["sources"]) and (
                "journey" not in args.sources or
                (record["clock"], record["profile"]) == (args.clock, args.profile)):
            return path.parent.name, [record["sources"][item] for item in args.sources]
    return "", []


def execute(db, office, args, show):
    request = copy(args)
    request.url = ""
    request.options = []
    request.gen = 9
    request.cases = ["all"]
    request.local_only = False
    targets = [request]
    if args.round and args.pair:
        original = copy(request)
        original.round = ""
        original.reference = True
        targets.insert(0, original)
    code = 0
    selected = list(dict.fromkeys(args.sources))
    for req in targets:
        record = {"started": moment(), "catalog": edition(db), "sources": {}, "round": req.round,
                  "clock": req.clock, "profile": req.profile, "label": req.label}
        prefix = req.round or ("定稿" if req.reference else "开发联调")
        for step, source in enumerate(selected, 1):
            print(f"{prefix} · {step}/{len(selected)} · {source}", flush=True)
            if source == "journey":
                batch = replay.run_set(db, office, req)
            else:
                req.suite = source
                batch = replay.external(db, office, req)
            code = max(code, show(batch))
            record["sources"][source] = batch.folder.name
        ids = list(record["sources"].values())
        folder, summary = coverage.coverage(db, office, run_id=req.round, lab=bool(req.project), batches=ids)
        print(folder / "index.html", summary, sep="\n", flush=True)
        if req.reference:
            label, baseline_ids = folder.name, ids
        if req.round:
            if not args.pair:
                label, baseline_ids = baseline(office, args)
            print("对照定稿", label or "各场景最近的定稿实测")
            data = evidence.compare(office, req.round, reference_batches=baseline_ids,
                                    model_batches=ids, sources=selected)
            path, detail = evidence.comparison_report(office, req.round, compared=data)
            material = evidence.review_material(office, req.round, compared=data)
            sheet, count = review.export(db, office, req.round, blind=args.blind, **material)
            record.update({"reference": label, "reference_batches": sorted(
                {line["基线批次"] for line in data if line["基线批次"]}),
                "review": sheet.name, "comparison": path.name})
            print(path, "、".join(f"{key} {qty}" for key, qty in detail.items()), sep="\n")
            print(sheet / "review.html", f"共 {count} 项待复核或已留裁定", sep="\n")
        record["finished"] = moment()
        write_json(folder / "verification.json", record)
    return code
