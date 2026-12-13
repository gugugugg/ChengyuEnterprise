"""把独立实测映射到台账根因，给复核人员留下未覆盖清单。"""

from __future__ import annotations

from collections import Counter, defaultdict

from . import catalog, evidence
from .office import edition, get_run, stamp, write_json, write_sheet, write_text


def state(count):
    if count["fail"]:
        return "有偏差"
    if count["error"] or count["skip"]:
        return "未测完"
    return "均符合" if count["pass"] else "未覆盖"


def coverage(db, office, *, run_id="", lab=False, batches=()):
    if run_id:
        get_run(db, run_id)
    where = evidence.root(office, run_id, reference=not lab)
    dataset = run_id or ("开发联调" if lab else "定稿")
    for name in batches:
        if not (where / name / "batch.json").is_file():
            raise ValueError(f"在 {where} 中找不到已结束的批次 {name}")
    indexed = evidence.indexed(where, include_problems=True, batches=batches)
    directory = where.parent / "coverage" / stamp()
    observed = defaultdict(list)
    for point in indexed.values():
        observed[point["id"]].append(point)

    issues = {item["id"]: item for item in catalog.fetch(db)}
    all_rows, separate = [], []
    results = Counter()
    by_author = defaultdict(Counter)
    for key, item in issues.items():
        seen = observed[key]
        counts = Counter(point["status"] for point in seen)
        status = state(counts)
        if item["status"] == "active":
            results[status] += 1
            by_author[item["_source"]][status] += 1
        all_rows.append({
            "问题号": key, "台账": catalog.STATUS[item["status"]], "实测": status,
            "作者": item["_source"], "代数": item["gen"], "模块": item["_module"],
            "标题": item["title"], "偏差": counts["fail"], "符合": counts["pass"],
            "未完成": counts["error"], "跳过": counts["skip"],
            "回放来源": "、".join(sorted({p["source"] for p in seen})),
            "实测场景": "、".join(sorted({p["scenario"] for p in seen})),
            "证据批次": "、".join(sorted({p["batch"] for p in seen})),
            "台账场景": item["scenario"], "复核方式": item["evidence"],
        })
    for point in indexed.values():
        key = point["id"]
        if key in issues and point["status"] not in ("skip", "error"):
            continue
        if not key and point["status"] == "pass":
            continue
        separate.append({
            "问题号": key, "来源": point["source"], "场景": point["scenario"],
            "观察点": point["check"], "状态": evidence.STATES[point["status"]],
            "原因": "未完成观察" if point["status"] in ("skip", "error")
                    else "编号未入账" if key else "未归因",
            "应有": evidence.display(point["expected"]), "实际": evidence.display(point["actual"]),
            "说明": point["detail"], "证据批次": point["batch"],
        })

    headers = ("问题号", "台账", "实测", "作者", "代数", "模块", "标题", "偏差",
               "符合", "未完成", "跳过", "回放来源", "实测场景", "证据批次", "台账场景", "复核方式")
    write_sheet(directory / "coverage.csv", headers, all_rows)
    write_sheet(directory / "followup.csv", ("问题号", "来源", "场景", "观察点", "状态", "原因",
                "应有", "实际", "说明", "证据批次"), separate)
    summary = {
        "dataset": dataset, "catalog": edition(db), "active": sum(results.values()),
        "observations": len(indexed), "by_status": dict(results), "by_author": dict(by_author),
        "followup": len(separate), "batches": sorted({r["batch"] for r in indexed.values()}),
    }
    write_json(directory / "summary.json", summary)
    from .coverage_page import publish
    publish(directory, summary, issues, all_rows, observed, separate)
    text = (f"{dataset} · 台账第 {summary['catalog']} 版，共 {summary['active']} 个有效根因。"
            f"有偏差 {results['有偏差']}，均符合 {results['均符合']}，未测完 {results['未测完']}，"
            f"未覆盖 {results['未覆盖']}。另有 {len(separate)} 个观察点需核对。")
    note = ["# 回放覆盖情况", "", text, "",
            "每个有效问题只计一次。任一观察点存在偏差即列为有偏差。其余问题有观察中断或跳过的列为未测完。"
            "所有已关联观察均符合时列为均符合。结果仅用于安排复核。", "",
            "| 作者 | 有偏差 | 均符合 | 未测完 | 未覆盖 |", "|---|---:|---:|---:|---:|"]
    for author, cut in by_author.items():
        note.append(f"| {author} | {cut['有偏差']} | {cut['均符合']} | "
                    f"{cut['未测完']} | {cut['未覆盖']} |")
    note += ["", "双击 [index.html](index.html) 可查阅每项判据与实测证据。"
             "在 coverage.csv 中按实测状态、作者或代数筛选。"
             "followup.csv 单列未完成、未匹配编号和未归因的偏差。", "",
             "## 本次引用的批次", ""]
    note += [f"- [{batch}](../../evidence/{batch}/summary.md)" for batch in summary["batches"]]
    write_text(directory / "summary.md", "\n".join(note))
    return directory, text
