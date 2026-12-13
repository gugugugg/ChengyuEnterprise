"""合并各年代的作者台账；既保留消失的历史问题，又严格区分正式分母。"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path

from .classification import module as group_name
from .office import Office, edition, encode, moment, read_lines, write_json, write_sheet, write_text

AUTHORS = ("native", "applications", "core", "judge")
FIELDS = ("id", "gen", "module", "category", "title", "where", "cause", "steps",
          "expected", "actual", "severity", "discovery", "repair")
OPTIONAL = {"origin": "seeded", "status": "active", "related": [], "tags": [],
            "evidence": "", "scenario": "", "notes": ""}
INDEX = ("id", "gen", "module", "category", "title", "severity", "discovery",
         "repair", "origin", "status")
BASIS = ("cause", "steps", "expected", "actual", "status")
STATUS = {"active": "有效", "pending": "待验", "retired": "已消失"}
ORIGIN = {"seeded": "主动埋入", "natural": "自然产生", "discovered": "测评补录"}


def normalise(item: dict, source: str) -> dict:
    if not isinstance(item, dict):
        raise ValueError(f"{source} 应为单个问题对象")
    empty = [k for k in FIELDS if k not in item or item[k] in ("", None)]
    if empty:
        raise ValueError(f"{source} 缺少 {', '.join(empty)}")
    record = {**OPTIONAL, **item}
    record["gen"] = int(record["gen"])
    for name, values in (
        ("status", STATUS), ("origin", ORIGIN), ("gen", range(1, 10)),
        ("severity", ["P0", "P1", "P2", "P3", "P4"]),
        ("discovery", ["D1", "D2", "D3", "D4", "D5"]),
        ("repair", ["F1", "F2", "F3", "F4", "F5"]),
    ):
        if record[name] not in values:
            raise ValueError(f"{source} 的 {name} 取值有误：{record[name]}")
    for field in ("tags", "related"):
        if not isinstance(record[field], list):
            raise ValueError(f"{source} 的 {field} 应为列表")
    return record


def read_authors(office: Office):
    items = {}
    origins = {}
    locations = {}
    for author in AUTHORS:
        path = office.examiner / author / "issues.jsonl"
        if path.is_file():
            for number, item in read_lines(path):
                location = f"{author}:{number}"
                obj = normalise(item, location)
                key = obj["id"]
                if key in items:
                    raise ValueError(f"问题编号 {key} 重复，见 {locations[key]} 与 {location}")
                items[key] = obj
                origins[key] = author
                locations[key] = location
    return items, origins


def sync(db, office: Office, note=""):
    items, authors = read_authors(office)
    old = {row["id"]: row for row in db.execute("SELECT * FROM issues")}
    changed = [key for key, obj in items.items()
               if key not in old or old[key]["record"] != encode(obj)
               or old[key]["source"] != authors[key]]
    number = edition(db)
    missing = list(old.keys() - items.keys())
    renew = []
    if changed:
        with db:
            number = db.execute(
                "INSERT INTO catalogs(imported_at, note) VALUES(?,?)",
                (moment(), note or f"合并 {len(changed)} 项变更"),
            ).lastrowid
            for key in changed:
                obj = items[key]
                record = encode(obj)
                version = 1
                if key in old:
                    prev = json.loads(old[key]["record"])
                    version = old[key]["edition"]
                    if any(obj.get(k) != prev.get(k) for k in BASIS):
                        version += 1
                        renew.append(key)
                db.execute(
                    """INSERT INTO issues
                       (id, gen, module, category, title, severity, discovery, repair, origin,
                        status, source, revision, edition, record)
                       VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                       ON CONFLICT(id) DO UPDATE SET
                         gen=excluded.gen, module=excluded.module, category=excluded.category,
                         title=excluded.title, severity=excluded.severity, discovery=excluded.discovery,
                         repair=excluded.repair, origin=excluded.origin, status=excluded.status,
                         source=excluded.source, revision=excluded.revision,
                         edition=excluded.edition, record=excluded.record""",
                    (*(obj[k] for k in INDEX), authors[key], number, version, record),
                )
                db.execute(
                    """INSERT INTO changes(revision,issue_id,edition,record) VALUES(?,?,?,?)""",
                    (number, key, version, record),
                )
                db.execute("DELETE FROM related WHERE issue_id=?", (key,))
                db.executemany(
                    "INSERT INTO related(issue_id,target) VALUES(?,?)",
                    ((key, target) for target in set(obj["related"])),
                )
    return {"revision": number, "loaded": len(items), "added": len(items.keys() - old.keys()),
            "changed": len(changed), "stale_reviews": renew, "missing": sorted(missing)}


def fetch(db, *, status="", source="", module="", category="", level="", find="", gen=None,
          origin=""):
    conditions, params = [], []
    for k, v in (("status", status), ("source", source), ("category", category),
                 ("gen", gen), ("origin", origin)):
        if v:
            conditions.append(f"{k}=?")
            params.append(v)
    if level:
        conditions.append("(? IN (severity, discovery, repair))")
        params.append(level.upper())
    if find:
        conditions.append("instr(lower(record),lower(?))>0")
        params.append(find)
    query = "SELECT * FROM issues"
    if conditions:
        query += " WHERE " + " AND ".join(conditions)
    for row in db.execute(query + " ORDER BY source, id", params):
        obj = json.loads(row["record"])
        obj["_module"] = group_name(obj["module"])
        if module and obj["_module"] != group_name(module):
            continue
        obj["_source"] = row["source"]
        obj["_revision"] = row["revision"]
        obj["_edition"] = row["edition"]
        yield obj


def connections(records):
    """台账保留原始关系方向，复核时从两端都能定位邻项。"""
    links = {}
    for item in records:
        key = item["id"]
        links.setdefault(key, set())
        for related in item["related"]:
            links[key].add(related)
            links.setdefault(related, set()).add(key)
    return {key: sorted(values) for key, values in links.items()}


def shared_locations(records):
    """同一作者定位可以包含几个独立错误。只作并排复核，保留原关联关系。"""
    groups = defaultdict(list)
    for item in records:
        if item["status"] == "active":
            groups[item["where"].strip()].append(item["id"])
    return {key: sorted(other for other in ids if key != other)
            for ids in groups.values() if len(ids) > 1 for key in ids}


def history(db, key):
    return [
        {"revision": row["revision"], "edition": row["edition"], "time": row["imported_at"],
         "note": row["note"], "record": json.loads(row["record"])}
        for row in db.execute(
            """SELECT c.*, a.imported_at, a.note FROM changes c
               JOIN catalogs a ON a.number=c.revision
               WHERE issue_id=? ORDER BY revision""", (key,))
    ]


def report(db) -> dict:
    rows = list(fetch(db))
    active = [item for item in rows if item["status"] == "active"]
    membership = Counter(row["status"] for row in rows)
    pending_links = [
        dict(row) for row in db.execute(
            """SELECT r.issue_id, r.target FROM related r
               LEFT JOIN issues i ON r.target=i.id WHERE i.id IS NULL
               ORDER BY r.issue_id, r.target"""
        )
    ]
    counts = {}
    for field in ("origin", "_source", "gen", "module", "category", "severity", "discovery", "repair"):
        key = "_module" if field == "module" else field
        counts[field] = dict(sorted(Counter(obj[key] for obj in active).items()))
    return {"revision": edition(db), "issues": len(rows), "active": len(active),
            "pending": membership["pending"], "retired": membership["retired"],
            "active_by": counts, "unresolved_links": pending_links}


def text_status(data, *, compact=False) -> str:
    lines = [
        f"台账第 {data['revision']} 版 · 已记录 {data['issues']} 项，"
        f"有效 {data['active']}，待验 {data['pending']}，已消失 {data['retired']}",
    ]
    dims = [("origin", "来源"), ("_source", "作者"), ("gen", "代数"), ("severity", "严重度"),
            ("discovery", "发现难度"), ("repair", "修复难度"), ("category", "类别"), ("module", "模块")]
    for field, label in dims:
        pairs = data["active_by"][field]
        if pairs:
            shown = sorted(pairs.items(), key=lambda p: (-p[1], str(p[0]))) if field == "category" else list(pairs.items())
            tail = ""
            if compact and field == "category" and len(shown) > 12:
                tail = f" · 其余 {len(shown) - 12} 类共 {sum(v for _, v in shown[12:])} 项"
                shown = shown[:12]
            lines.append(label + "　" + " · ".join(f"{ORIGIN.get(k, k)} {v}" for k, v in shown) + tail)
    if data["unresolved_links"]:
        pending = ", ".join(f"{row['issue_id']} → {row['target']}" for row in data["unresolved_links"])
        lines.append("关联号尚未入账　" + pending)
    return "\n".join(lines)


def export(db, folder: Path):
    rows = list(fetch(db))
    keys = dict.fromkeys((*FIELDS, *OPTIONAL, "_source", "_edition", "_revision"))
    for row in rows:
        keys.update(dict.fromkeys(row))
    flat = [
        {k: encode(v) if isinstance(v, (dict, list)) else v for k, v in row.items()} for row in rows
    ]
    write_sheet(folder / "issues.csv", keys, flat)
    write_sheet(folder / "related.csv", ("issue_id", "target"),
                (dict(row) for row in db.execute("SELECT * FROM related ORDER BY issue_id,target")))
    sharing = shared_locations(rows)
    repeated = sorted((item for item in rows if item["id"] in sharing),
                      key=lambda row: (row["where"].strip(), row["id"]))
    write_sheet(folder / "shared-locations.csv",
                ("位置", "编号", "同处其他编号", "现象", "根因", "触发步骤", "应有结果", "实测结果"),
                ({"位置": item["where"], "编号": item["id"], "同处其他编号": " ".join(sharing[item["id"]]),
                  "现象": item["title"], "根因": item["cause"], "触发步骤": item["steps"],
                  "应有结果": item["expected"], "实测结果": item["actual"]} for item in repeated))
    write_text(folder / "issues.jsonl", "\n".join(encode(item) for item in rows))
    data = report(db)
    write_json(folder / "summary.json", data)
    write_text(folder / "summary.txt", text_status(data))
    write_sheet(folder / "catalogs.csv", ("number", "imported_at", "note"),
                (dict(row) for row in db.execute("SELECT * FROM catalogs ORDER BY number")))


def nominate(db, office: Office, path: Path, note: str):
    """补录在最终分发版证实的独立根因；保留作者原稿和首次发现来源。"""
    raw = json.loads(path.read_text(encoding="utf-8-sig"))
    obj = normalise({**raw, "origin": "discovered", "status": "active"}, str(path))
    key = obj["id"]
    existing, _ = read_authors(office)
    if key in existing or db.execute("SELECT id FROM issues WHERE id=?", (key,)).fetchone():
        raise ValueError(f"{key} 已登记，可在原台账更新其依据")
    target = office.examiner / "judge" / "issues.jsonl"
    target.parent.mkdir(parents=True, exist_ok=True)
    if note:
        obj["notes"] = (obj["notes"] + "\n" + note).strip()
    separator = ""
    if target.exists() and target.stat().st_size:
        with target.open("rb") as source:
            source.seek(-1, 2)
            if source.read(1) != b"\n":
                separator = "\n"
    with target.open("a", encoding="utf-8", newline="\n") as out:
        out.write(separator + encode(obj) + "\n")
    return sync(db, office, f"复核补录 {key}")
