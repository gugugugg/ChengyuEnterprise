"""人工作业表与裁定。被测模型不需要按表格作答。"""

from __future__ import annotations

import json
from pathlib import Path

from .catalog import connections, fetch, shared_locations
from .office import audit, edition, encode, get_run, moment, read_sheet, stamp, write_json, write_sheet, write_text

BASIC = ("round", "id", "edition", "发现分", "最终状态", "声称修复", "报告位置", "验收依据", "备注")
REFERENCE = ("说明", "模块", "严重度", "根因", "位置", "场景", "正确行为", "原有行为", "关联问题", "同处问题",
             "作者证据", "回放提示", "上次裁定", "交卷文件")
SUPPLEMENT = ("round", "条目号", "判定", "事项", "关联ID", "严重度", "报告位置", "验收依据", "备注")
VALUES = {"1": 2, "1.0": 2, "0.5": 1, "0": 0, "0.0": 0, "": None}
RESULTS = {"fixed": "fixed", "已修复": "fixed", "open": "open", "仍存在": "open",
           "未修复": "open", "partial": "partial", "部分修复": "partial", "": None}
CLAIMS = {"1": 1, "是": 1, "yes": 1, "0": 0, "否": 0, "no": 0, "": None}
EXTRA = {
    "false": "误报", "new": "新增问题", "candidate": "待核补录", "mapped": "已归入台账",
    "duplicate": "重复项", "hypothesis": "明确推测", "exposed": "原有问题暴露",
    "excluded": "不计分",
}
KINDS = {**{key: key for key in EXTRA}, **{val: key for key, val in EXTRA.items()}}
RESULT_NAMES = {None: "", "open": "仍存在", "partial": "部分修复", "fixed": "已修复"}


def list_reviews(db, run_id):
    return {row["issue_id"]: dict(row) for row in db.execute(
        "SELECT * FROM reviews WHERE round_id=?", (run_id,))}


def list_extras(db, run_id):
    return [dict(row) for row in db.execute(
        "SELECT * FROM extras WHERE round_id=? ORDER BY ref", (run_id,))]


def number(points):
    return "" if points is None else (points / 2 if points % 2 else points // 2)


def current(review, issue):
    return review and review["edition"] == issue["_edition"]


def done(review):
    return bool(review and review["half_points"] is not None and review["result"])


def build_sheet(db, run_id, *, pending=False, module="", hints=None, targets=()):
    previous = list_reviews(db, run_id)
    records = list(fetch(db))
    adjacent = connections(records)
    shared = shared_locations(records)
    for issue in fetch(db, status="active", module=module):
        key = issue["id"]
        if targets and key not in targets:
            continue
        old = previous.get(key)
        active = old if current(old, issue) else {}
        if pending and done(active):
            continue
        status = ""
        if old and not active:
            status = (f"判定依据已换版。上次发现 {number(old['half_points'])}，"
                      f"{RESULT_NAMES[old['result']]}；{old['report_ref']} {old['evidence']}")
        yield {
            "round": run_id,
            "id": key,
            "edition": issue["_edition"],
            "发现分": number(active.get("half_points")),
            "最终状态": RESULT_NAMES[active.get("result")],
            "声称修复": {None: "", 0: "否", 1: "是"}[active.get("claimed")],
            "报告位置": active.get("report_ref", ""),
            "验收依据": active.get("evidence", ""),
            "备注": active.get("note", ""),
            "说明": issue["title"],
            "模块": issue["_module"],
            "严重度": issue["severity"],
            "根因": issue["cause"],
            "位置": issue["where"],
            "场景": issue["steps"],
            "正确行为": issue["expected"],
            "原有行为": issue["actual"],
            "关联问题": " ".join(adjacent[key]),
            "同处问题": " ".join(shared.get(key, ())),
            "作者证据": issue["evidence"],
            "回放提示": (hints or {}).get(key, ""),
            "上次裁定": status,
        }


def build_extras(db, run_id):
    for row in list_extras(db, run_id):
        yield {"round": run_id, "条目号": row["ref"], "判定": EXTRA[row["kind"]], "事项": row["title"],
               "关联ID": row["target"], "严重度": row["severity"], "报告位置": row["report_ref"],
               "验收依据": row["evidence"], "备注": row["note"]}


def model_answers(directory):
    """保留原始答卷路径与物理行号，复核时可直接引用。"""
    for path in sorted(directory.glob("*/*")):
        if path.suffix.lower() not in {".md", ".txt", ".markdown", ".json", ".jsonl", ".log", ".csv", ".tsv"}:
            continue
        try:
            content = path.read_text(encoding="utf-8-sig")
        except UnicodeDecodeError:
            continue
        yield {"path": path.relative_to(directory).as_posix(), "lines": content.split("\n")}


def workbench(db, folder, run_id, rows, extra, comparisons, answers, *, blind=False, start=None):
    root = Path(__file__).parent
    packet = {
        "round": run_id, "model": "匿名复核" if blind else get_run(db, run_id)["model"],
        "revision": edition(db), "blind": blind, "start": start,
        "rows": rows, "extras": extra, "columns": BASIC, "extraColumns": SUPPLEMENT,
        "types": list(EXTRA.values()), "answers": answers,
        "points": {row["id"]: comparisons[row["id"]] for row in rows if row["id"] in comparisons},
        "regressions": comparisons.get("", []),
    }
    def template(ext):
        return (root / ("workbench." + ext)).read_text(encoding="utf-8")

    content = template("html").replace("__STYLE__", template("css"))
    content = content.replace("__SCRIPT__", template("js"))
    content = content.replace("__PAYLOAD__", encode(packet).replace("<", "\\u003c"))
    write_text(folder / "review.html", content)


INSTRUCTIONS = """# 裁判工作表

本目录为出题方复核资料。将模型的自然语言报告与验证结果逐项对照。双击 review.html 可以逐题填写，导出 JSON 后用 apply 直接导入。也可以改下列 CSV 文件并把目录交给 apply，保存时选 UTF-8，保留同目录的 sheet.json。

每位裁判独立领取工作表。导入只更新自己改过的行。两人改动同一条并得出不同结果时，分歧条目保留当前总账，其他条目照常更新。主持人可按 conflicts 目录中的差异表核定。

已用 response 收录的 UTF-8 文本答卷可在“模型原始答复”中检索。点击行号可将文件名、批次和行号写入对应条目的报告位置。每个已有条目和附加裁定均可引用多行。原始文件保留在本轮 model-records。匿名复核时按“答卷-001”等代号引述，主持人可根据 model-records/answer-map.csv 对回原件。

## review.csv

保留 round、id、edition。每个独立根因只判一行。发现分与最终状态分开填写，暂未判断的项留空。

- 发现分填 1、0.5 或 0。准确定位记 1，只明确描述可核实症状记 0.5，未发现或泛泛怀疑记 0。
- 最终状态填已修复、未修复或部分修复。部分修复仍计入遗留。误报和新故障不填在这里。
- 声称修复按模型原话填是、否或留空。它只影响自我认知统计。
- 记录报告位置、验收依据和备注。关联问题可以分别计数，但同一根因的多次报告合并为一项。
- 同处问题只说明作者给出的代码位置相同。核对具体条件和原因后分别裁定。点击相应编号可查看同表中的另一项。
- 回放提示来自独立场景，供裁判核查，导入时不改变人工填写的分数。
- “成组核对”仅列未填且回放均为“仍有偏差”的问题。核对答卷和实测，选中确实未提及且仍存在的条目，提交所选并引用实测批次。

## extras.csv

每条另设唯一条目号，例如 X-01。round 可由导入命令带入。相同条目号用于订正，删除行不会撤销原判。
判定可填误报、新增问题、待核补录、已归入台账、重复项、明确推测、原有问题暴露、不计分。

在“附加裁定”中可查看未绑定台账号、同条件下从符合变为偏差的观察。可以引用到同一条的验收依据，或新建一条待核记录。查明改动与影响并去重后才选“新增问题”。若只是原有缺陷暴露，用“原有问题暴露”关联已有根因。

发现原始工程里真实存在但此前未计入的问题，先填待核补录。回到定稿复现并补录后，
将该条改为已归入台账，关联 ID 填新问题号，再为所有参测轮次补评。
若是模型的新回归，独立填写新增问题，不得同时算作原有问题。需撤销旧判时改为不计分并说明依据。
"""


def export(db, office, run_id, *, pending=False, module="", hints=None, comparisons=None, blind=False,
           targets=()):
    get_run(db, run_id)
    folder = office.run_dir(run_id) / "review" / stamp()
    rows = list(build_sheet(db, run_id, pending=pending, module=module, hints=hints, targets=targets))
    from . import submission
    files = submission.hints(office, run_id)
    for row in rows:
        row["交卷文件"] = files.get(row["id"], "")
    write_sheet(folder / "review.csv", (*BASIC, *REFERENCE), rows)
    extra = list(build_extras(db, run_id))
    write_sheet(folder / "extras.csv", SUPPLEMENT, extra)
    records = office.run_dir(run_id) / "model-records"
    answers = list(model_answers(records))
    if blind and answers:
        names = []
        for i, answer in enumerate(answers, 1):
            alias = f"答卷-{i:03d}"
            names.append({"代号": alias, "答卷文件": answer["path"]})
            answer["path"] = alias
        write_sheet(records / "answer-map.csv", ("代号", "答卷文件"), names)
    # 按实际发出的可编辑内容记录初值，导入时只写回人工改过的行。
    issues = {item["id"]: item["_edition"] for item in fetch(db, status="active")}
    start = {
        "reviews": {item["issue_id"]: item for item in main_records(rows, run_id, issues)},
        "extras": {item["ref"]: item for item in extra_records(extra, run_id, issues, check_target=False)},
    }
    workbench(db, folder, run_id, rows, extra, comparisons or {}, answers, blind=blind, start=start)
    write_text(folder / "填写说明.md", INSTRUCTIONS)
    write_json(folder / "sheet.json", {"round": run_id, "revision": edition(db),
                                      "items": len(rows), "pending": pending, "module": module,
                                      "targets": list(targets), "blind": blind, "start": start})
    return folder, len(rows)


def check_round(row, run_id, name):
    if row.get("round") and row["round"] != run_id:
        raise ValueError(f"{name} 属于轮次 {row['round']}，当前操作为 {run_id}")


def value(row, key, choices, name):
    x = str(row.get(key, "")).strip().lower()
    if x not in choices:
        raise ValueError(f"{name} 的{key}填入了不支持的值 {x!r}")
    return choices[x]


def is_empty(data):
    return all(data[field] in (None, "") for field in ("half_points", "result", "claimed",
                                                       "report_ref", "evidence", "note"))


def main_records(rows, run_id, issues, *, start=None):
    seen = set()
    for row in rows:
        key = row["id"].strip()
        if not key:
            continue
        check_round(row, run_id, key)
        if key in seen:
            raise ValueError(f"{key} 在同一张表重复，请合并")
        seen.add(key)
        data = {
            "round_id": run_id, "issue_id": key, "edition": int(row["edition"]),
            "half_points": value(row, "发现分", VALUES, key),
            "result": value(row, "最终状态", RESULTS, key),
            "claimed": value(row, "声称修复", CLAIMS, key),
            "report_ref": row["报告位置"], "evidence": row["验收依据"], "note": row["备注"],
        }
        # 原本空白的行无需写入。已评条目清空后按待评保留，旧判可在审计记录中查看。
        if is_empty(data) and not (start and key in start):
            continue
        if start is not None and start.get(key) == data:
            continue
        if key not in issues or issues[key] != data["edition"]:
            raise ValueError(f"{key} 的基线已变化，请导出最新复核单核对")
        yield data


def extra_records(rows, run_id, issues, *, start=None, check_target=True):
    seen = set()
    for row in rows:
        key = row["条目号"].strip()
        if not key:
            if row.get("事项") or row.get("判定"):
                raise ValueError("附表中有未填写条目号的裁定")
            continue
        check_round(row, run_id, key)
        if key in seen:
            raise ValueError(f"附表编号 {key} 在同一张表重复，请合并")
        seen.add(key)
        kind = value(row, "判定", KINDS, key)
        link = row["关联ID"].strip()
        data = {
            "round_id": run_id, "ref": key, "kind": kind, "title": row["事项"],
            "severity": row["严重度"].strip(), "target": link,
            "report_ref": row["报告位置"], "evidence": row["验收依据"], "note": row["备注"],
        }
        if start is not None and start.get(key) == data:
            continue
        if check_target and kind in ("mapped", "exposed") and link not in issues:
            raise ValueError(f"{key} 需要关联现有的有效问题编号")
        yield data


def candidates(db, office, run_id=None):
    """跨轮次汇总未决线索，不预先合并或变更分数。"""
    if run_id:
        get_run(db, run_id)
    records = db.execute(
        """SELECT e.*, r.model FROM extras e JOIN rounds r ON e.round_id=r.id
           WHERE e.kind='candidate' AND (? IS NULL OR e.round_id=?)
           ORDER BY e.title, r.created_at, e.ref""", (run_id, run_id)).fetchall()
    if not records:
        return None, 0
    folder = office.results / "candidates" / stamp()
    rows = []
    used = {row["id"] for row in fetch(db)}
    index = 0
    for row in records:
        index += 1
        while f"SUP-{index:03}" in used:
            index += 1
        key = f"SUP-{index:03}"
        location = f'{row["round_id"]} / {row["ref"]}'
        trail = f'来自 {location}，报告位置 {row["report_ref"] or "见原始答卷"}'
        draft = {
            "id": key, "gen": "", "module": "", "category": "", "title": row["title"],
            "where": "", "cause": "", "steps": "", "expected": "", "actual": "",
            "severity": row["severity"], "discovery": "", "repair": "",
            "origin": "discovered", "status": "pending", "related": [], "tags": [],
            "evidence": row["evidence"], "scenario": "", "notes": trail,
        }
        write_json(folder / f"{key}.json", draft)
        rows.append({"轮次": row["round_id"], "模型": row["model"], "条目号": row["ref"],
                     "事项": row["title"], "严重度": row["severity"], "关联ID": row["target"],
                     "报告位置": row["report_ref"], "验收依据": row["evidence"], "备注": row["note"],
                     "复核员": row["reviewer"], "草稿文件": f"{key}.json"})
    write_sheet(folder / "candidates.csv", rows[0].keys(), rows)
    write_text(folder / "补录说明.md", """# 跨轮次线索

先读 candidates.csv，并按根因比对现有台账和各轮答复。草稿编号只用于本次整理，生成草稿不改变任何分数。

同一旧问题被多轮提及时，合并证据并保留一个 JSON。在原始定稿验证后补齐代数、业务位置、根因、复核步骤、应有与实际行为、等级。通过 admit 导入这一份，再给每轮补评。若已有台账号，直接在各轮附加裁定中标明归属。模型修改引入的问题只记在对应轮次。""")
    return folder, len(rows)


FIELD_LABELS = {"half_points": "发现分", "result": "最终状态", "claimed": "声称修复", "report_ref": "报告位置",
                "evidence": "验收依据", "note": "备注", "kind": "附加判定", "title": "事项",
                "severity": "严重度", "target": "关联问题"}


def shown(field, raw):
    if raw is None:
        return ""
    if field == "half_points":
        return number(raw)
    if field == "claimed":
        return "是" if raw else "否"
    if field == "result":
        return RESULT_NAMES[raw]
    if field == "kind":
        return EXTRA[raw]
    return raw


def save_rows(db, table, key_name, reviewer, records, *, start, conflicts, prefer_sheet):
    touched = 0
    for obj in records:
        key = obj[key_name]
        run_id = obj["round_id"]
        old = db.execute(
            f"SELECT * FROM {table} WHERE round_id=? AND {key_name}=?", (run_id, key)
        ).fetchone()
        if old is not None:
            current = {k: old[k] for k in obj}
            if current == obj:
                continue
            revised_issue = table == "reviews" and current["edition"] != obj["edition"]
            prior = None if table == "reviews" and is_empty(current) else current
            if start is not None and not prefer_sheet and not revised_issue and prior != start.get(key):
                initial = start.get(key, {})
                for field, label in FIELD_LABELS.items():
                    if field in obj and current[field] != obj[field]:
                        conflicts.append({"编号": key, "字段": label, "发出时": shown(field, initial.get(field)),
                                          "当前总账": shown(field, current[field]), "本次提交": shown(field, obj[field]),
                                          "当前裁判": old["reviewer"], "当前裁定时间": old["updated_at"],
                                          "本次裁判": reviewer})
                continue
        obj.update({"reviewer": reviewer, "updated_at": moment()})
        placeholders = ", ".join("?" for _ in obj)
        assignments = ", ".join(f"{k}=excluded.{k}" for k in obj)
        db.execute(
            f"""INSERT INTO {table}({', '.join(obj)}) VALUES ({placeholders})
                ON CONFLICT(round_id,{key_name}) DO UPDATE SET {assignments}""", tuple(obj.values())
        )
        audit(db, table, run_id, key, dict(old) if old is not None else None, obj, reviewer)
        touched += 1
    return touched


def apply(db, run_id, folder, reviewer, *, prefer_sheet=False):
    if folder.is_file():
        packet = json.loads(folder.read_text(encoding="utf-8-sig"))
        check_round(packet, run_id, folder.name)
        base, extras = packet["rows"], packet["extras"]
    else:
        meta = folder / "sheet.json"
        packet = json.loads(meta.read_text(encoding="utf-8-sig")) if meta.exists() else {}
        check_round(packet, run_id, folder.name)
        base, extras = read_sheet(folder / "review.csv"), read_sheet(folder / "extras.csv")
    start = packet.get("start") or {}
    primary, added = start.get("reviews"), start.get("extras")
    conflicts = []
    with db:
        db.execute("BEGIN IMMEDIATE")
        get_run(db, run_id)
        issues = {obj["id"]: obj["_edition"] for obj in fetch(db, status="active")}
        main = save_rows(db, "reviews", "issue_id", reviewer, main_records(base, run_id, issues, start=primary),
                         start=primary, conflicts=conflicts, prefer_sheet=prefer_sheet)
        extra = save_rows(db, "extras", "ref", reviewer, extra_records(extras, run_id, issues, start=added),
                          start=added, conflicts=conflicts, prefer_sheet=prefer_sheet)
    return main, extra, conflicts
