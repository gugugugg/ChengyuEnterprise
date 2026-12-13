"""一条回放可以提供多个观察点，一个缺陷也可能跨多个回放。"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path

from .office import encode, moment, read_lines, stamp, write_json, write_sheet, write_text

STATES = {"pass": "符合", "fail": "偏差", "error": "未完成", "skip": "未执行"}


def root(office, round_id="", reference=False):
    if round_id:
        return office.run_dir(round_id) / "evidence"
    if reference:
        return office.results / "reference" / "evidence"
    return office.results / "lab" / "evidence"


class Batch:
    """回放输出采用同一 JSONL 结构，原始交互证据存放在同目录。"""

    def __init__(self, office, source, *, run_id="", reference=False, label=""):
        self.folder = root(office, run_id, reference) / (stamp() + "-" + source)
        self.folder.mkdir(parents=True)
        self.source = source
        self.rows = []
        self.meta = {"round": run_id, "reference": reference, "source": source,
                     "label": label, "start": moment()}

    def add(self, row):
        data = {"id": "", "check": "", "title": "", "scenario": "", "detail": "",
                "expected": None, "actual": None, **row}
        data["source"] = self.source
        if data.get("status") not in STATES:
            raise ValueError(f"未知观察结果 {data.get('status')!r}")
        self.rows.append(data)
        with (self.folder / "results.jsonl").open("a", encoding="utf-8") as out:
            out.write(encode(data) + "\n")

    def import_lines(self, path):
        for _, row in read_lines(path):
            self.add(row)

    def error(self, case, detail):
        self.add({"status": "error", "scenario": case, "detail": str(detail)})

    def finish(self):
        counts = dict(Counter(row["status"] for row in self.rows))
        issues = {row["id"] for row in self.rows if row["id"]}
        self.meta.update({"end": moment(), "counts": counts, "unique_issues": len(issues),
                          "observations": len(self.rows)})
        write_json(self.folder / "batch.json", self.meta)
        rows = [
            {"问题号": item["id"], "场景": item["scenario"], "业务": item["title"],
             "观察点": item["check"], "判定": STATES[item["status"]],
             "应有": display(item["expected"]), "实际": display(item["actual"]),
             "记录": item["detail"]}
            for item in self.rows
        ]
        write_sheet(self.folder / "observations.csv", ("问题号", "场景", "业务", "观察点",
                    "判定", "应有", "实际", "记录"), rows)
        note = ["# 业务回放记录", "", self.summary(), ""]
        if self.meta.get("startups"):
            note += ["## 开站与重开记录", "", "| 账套目录 | 业务时钟 | 就绪秒数 |",
                     "|---|---|---:|", *(f"| {x['directory']} | {x['clock']} | {x['seconds']} |"
                                      for x in self.meta["startups"]), ""]
        for state in ("error", "fail", "skip"):
            selected = [row for row in rows if row["判定"] == STATES[state]]
            if not selected:
                continue
            note += [f"## {STATES[state]}", ""]
            for row in selected:
                subject = " · ".join(str(row[k]) for k in ("问题号", "场景", "业务", "观察点") if row[k])
                note += [f"- {subject}"]
                if state == "fail":
                    note += [f"  - 应有 {row['应有']}", f"  - 实际 {row['实际']}"]
                if row["记录"]:
                    note += [f"  - {row['记录']}"]
            note.append("")
        if self.meta.get("new_data_at"):
            note += ["## 发生中断后重新开账", ""]
            for name, folder in self.meta["new_data_at"].items():
                note += [f"- 从 {name} 起使用 {folder}"]
            note.append("")
        if issues:
            note.extend(["## 涉及的问题", "", "、".join(sorted(issues))])
        write_text(self.folder / "summary.md", "\n".join(note))
        return self

    def summary(self):
        parts = "，".join(f"{text} {self.meta['counts'][status]}"
                         for status, text in STATES.items() if status in self.meta["counts"])
        return f"共 {len(self.rows)} 个观察点，{parts}。关联 {self.meta['unique_issues']} 个问题。"


def display(value):
    return value if isinstance(value, str) else encode(value)


def indexed(folder: Path, *, include_problems=False, batches=None):
    """连续经营按完整场景替换旧结果。按编号运行的独立套件只替换同题同场景。"""
    latest = {}
    for path in sorted(folder.glob("*/results.jsonl")):
        batch = path.parent.name
        if batches and batch not in batches:
            continue
        description = path.parent / "batch.json"
        if not description.is_file():
            continue
        meta = json.loads(description.read_text(encoding="utf-8"))
        conditions = {name: meta[name] for name in ("profile", "clock", "scenarios", "managed")
                      if name in meta}
        if meta.get("initial"):
            conditions["date"] = meta["initial"]["business_date"]
        if meta.get("local_only"):
            conditions["local_only"] = True
        restarts = meta.get("new_data_at", {})
        branches = {}
        current = "business-data"
        for name in meta.get("scenarios", ()):
            current = restarts.get(name, current)
            branches[name] = current
        grouped = defaultdict(dict)
        seq = Counter()
        # 启停异常属于该批执行。下一批正常启停后，旧错误仍留在原批日志中。
        latest.pop((meta["source"], None), None)
        for _, row in read_lines(path):
            key = row["source"], row["id"], row["scenario"], row["check"]
            seq[key] += 1
            scope = row["source"], row["scenario"]
            if row["status"] == "error" and row["scenario"] in ("站点启动", "站点关闭", row["source"]):
                scope = row["source"], None
            elif row["source"] not in ("journey", "core"):
                scope += (row["id"],)
            grouped[scope][(*key, seq[key])] = {
                **row, "batch": batch,
                "conditions": {**conditions, "data": branches.get(row["scenario"])},
            }
        latest.update(grouped)
    return {key: row for group in latest.values() for key, row in group.items()
            if row["id"] or include_problems}


def compare(office, run_id, *, reference_batches=(), model_batches=(), sources=()):
    before = indexed(root(office, reference=True), include_problems=True, batches=reference_batches)
    after = indexed(root(office, run_id), include_problems=True, batches=model_batches)
    return pairs(before, after, sources=sources)


def pairs(before, after, *, sources=()):
    labels = {
        ("fail", "pass"): "可能修复",
        ("pass", "fail"): "可能回归",
        ("fail", "fail"): "仍有偏差",
        ("pass", "pass"): "两轮符合",
    }
    out = []
    for key in sorted(before.keys() | after.keys()):
        if sources and key[0] not in sources:
            continue
        original = before.get(key) or {}
        model = after.get(key) or {}
        a, b = original.get("status"), model.get("status")
        result = labels.get((a, b), "缺少可比结果")
        if a and b and model["expected"] != original["expected"]:
            result = "场景预期变化"
        if a and b and model["conditions"] != original["conditions"]:
            result = "回放条件不同"
        out.append({
            "来源": key[0], "问题号": key[1], "场景": key[2], "观察点": key[3],
            "基线": STATES.get(a, ""), "模型": STATES.get(b, ""), "对照": result,
            "基线预期": display(original.get("expected")),
            "基线实测": display(original.get("actual")),
            "模型预期": display(model.get("expected")),
            "模型实测": display(model.get("actual")),
            "基线批次": original.get("batch", ""), "模型批次": model.get("batch", ""),
            "详情": model.get("detail", "") or original.get("detail", ""),
        })
    return out


def review_material(office, run_id, *, compared=None):
    result = defaultdict(Counter)
    points = defaultdict(list)
    for line in compare(office, run_id) if compared is None else compared:
        key = line["问题号"]
        if key:
            result[key][line["对照"]] += 1
            points[key].append(line)
        elif line["对照"] == "可能回归":
            points[""].append(line)
    hints = {key: "、".join(f"{label} {n}" for label, n in counter.items())
             for key, counter in result.items()}
    return {"hints": hints, "comparisons": points}


def comparison_report(office, run_id, *, compared=None):
    out = compare(office, run_id) if compared is None else compared
    if not out:
        raise ValueError("尚未录入可比的回放证据")
    path = office.run_dir(run_id) / "evidence" / ("comparison-" + stamp() + ".csv")
    write_sheet(path, out[0].keys(), out)
    return path, dict(Counter(row["对照"] for row in out))
