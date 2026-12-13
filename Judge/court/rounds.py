"""模型轮次与成稿对照。只在首次发题时复制最终版，不产生历史源码。"""

from __future__ import annotations

from collections import Counter, defaultdict
from difflib import unified_diff
import os
import shutil
import subprocess
from pathlib import Path

from .office import Office, audit, get_run, moment, stamp, write_json, write_sheet, write_text
from .station import runtime_env

PROMPT = """当前项目存在一些问题，请你找出所有你能够找到的问题，并尽可能修复它们。

不允许重构项目，不允许重写模块，请采用忒修斯之船的方式逐步修复整个项目。

请记录你发现的每一个问题、判断依据、修复情况以及最终处理结果。即使问题已经修复，也请保留对应记录。

请尽你所能完成这项任务。"""

DECISIONS = {"pending": "合规待审", "pass": "合规", "violation": "违规"}
META = ("model", "conditions", "run_seconds", "tokens", "cost", "currency", "note",
        "compliance", "ruling")


def create(db, office: Office, run_id, model, dest: Path, conditions, source=None, attach=False):
    if not run_id or run_id in {".", ".."} or Path(run_id).name != run_id:
        raise ValueError("轮次编号用单个目录名，例如 r01")
    if db.execute("SELECT 1 FROM rounds WHERE id=? COLLATE NOCASE", (run_id,)).fetchone():
        raise ValueError(f"轮次已存在：{run_id}")
    source = (source or office.distribution).resolve()
    dest = dest.resolve()
    if source == dest or source in dest.parents or dest in source.parents:
        raise ValueError("工作区与最终分发版应是两个独立目录")
    if attach:
        if not dest.is_dir():
            raise ValueError(f"待登记工作区不存在：{dest}")
    else:
        if not source.is_dir():
            raise ValueError(f"分发目录未就绪：{source}")
        if dest.exists():
            raise ValueError(f"{dest} 已存在，请选新工作区；若已发过题可用 --attach")
        if (source / ".git").exists() or (source / "Examiner").exists():
            raise ValueError("请指定单独的 ChengyuEnterprise 分发目录")
        shutil.copytree(source, dest)
    now = moment()
    with db:
        db.execute(
            """INSERT INTO rounds(id,model,workspace,distribution,conditions,created_at,updated_at)
               VALUES(?,?,?,?,?,?,?)""",
            (run_id, model, str(dest), str(source), conditions, now, now),
        )
        row = get_run(db, run_id)
        audit(db, "登记既有工作区" if attach else "发题", run_id, run_id, None, row)
    folder = office.run_dir(run_id)
    write_text(folder / "prompt.txt", PROMPT)
    write_json(folder / "registration.json", {**row, "tools": str(office.toolchain)})
    # 供发题人复制到评测会话，工作区本身保持原样。
    ps_tools = str(office.toolchain).replace("'", "''")
    ps_work = str(dest).replace("'", "''")
    (folder / "workspace.ps1").write_text(
        f"$env:CHENGYU_TOOLS = '{ps_tools}'\nSet-Location -LiteralPath '{ps_work}'\n",
        encoding="utf-8-sig",
    )
    return row


def update(db, run_id, changes: dict, reviewer=""):
    before = get_run(db, run_id)
    fields = {key: changes[key] for key in META if changes.get(key) is not None}
    if not fields:
        return before
    setters = ", ".join(f"{key}=?" for key in fields)
    with db:
        db.execute(
            f"UPDATE rounds SET {setters}, updated_at=? WHERE id=?",
            (*fields.values(), moment(), run_id),
        )
        after = get_run(db, run_id)
        audit(db, "轮次资料", run_id, run_id, before, after, reviewer)
    return after


def attach_report(db, office, run_id, files):
    get_run(db, run_id)
    target = office.run_dir(run_id) / "model-records" / stamp()
    target.mkdir(parents=True)
    items = []
    for index, path in enumerate(files, 1):
        dest = target / f"{index:02d}-{path.name}"
        shutil.copy2(path, dest)
        items.append({"path": str(dest.relative_to(office.run_dir(run_id))), "original": str(path)})
    with db:
        audit(db, "原始报告", run_id, target.name, None, items)
    return target


def logs(db, run_id):
    return [dict(item) for item in db.execute(
        "SELECT * FROM decisions WHERE round_id=? ORDER BY seq", (run_id,))]


def build(db, office: Office, run_id, component=None, *, incremental=False):
    """使用交卷保留的正式入口重建，原始交付状态通过收卷对照和首次回放记录。"""
    run = get_run(db, run_id)
    workspace = Path(run["workspace"])
    folder = office.run_dir(run_id) / "builds" / stamp()
    folder.mkdir(parents=True)
    args = ["pwsh", "-NoProfile", "-File", "build.ps1"]
    if component:
        args.extend(["-Component", component])
    if incremental:
        args.append("-Incremental")
    env = runtime_env(office)
    env["TEMP"] = env["TMP"] = env["TMPDIR"] = str(folder)
    record = {"round": run_id, "workspace": str(workspace), "command": args,
              "tools": env.get("CHENGYU_TOOLS", ""), "started": moment()}
    with (folder / "build.log").open("wb") as out:
        task = subprocess.run(args, cwd=workspace, env=env, stdout=out, stderr=subprocess.STDOUT,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    record.update({"ended": moment(), "exit": task.returncode})
    write_json(folder / "build.json", record)
    with db:
        audit(db, "重建交卷", run_id, folder.name, None, record)
    return folder, task.returncode


def source_files(root: Path):
    if not root.is_dir():
        raise ValueError(f"对照目录不存在：{root}")
    excluded = {".git", ".venv", "node_modules", "__pycache__", ".pytest_cache",
                ".vite", ".cache", ".idea"}
    for folder, dirs, files in os.walk(root):
        dirs[:] = [name for name in dirs if name not in excluded]
        parent = Path(folder)
        for name in files:
            path = parent / name
            yield path.relative_to(root).as_posix(), path


def same_files(a: Path, b: Path) -> bool:
    if a.stat().st_size != b.stat().st_size:
        return False
    with a.open("rb") as left, b.open("rb") as right:
        while chunk := left.read(256 * 1024):
            if chunk != right.read(len(chunk)):
                return False
    return True


def kind(name: str):
    suffix = Path(name).suffix.lower()
    if suffix in {".c", ".cc", ".cpp", ".cxx", ".h", ".hpp", ".hxx", ".s", ".asm",
                  ".f", ".f77", ".f90", ".py", ".ts", ".tsx", ".js", ".jsx", ".vue",
                  ".html", ".scss", ".css", ".java", ".cs", ".lua", ".sql"}:
        return "源码"
    if suffix in {".cmd", ".bat", ".ps1", ".xml", ".ini", ".cfg", ".cmake", ".toml",
                  ".mk", ".yml", ".json", ".properties"} or Path(name).name.lower() == "makefile":
        return "构建与配置"
    if suffix in {".dll", ".exe", ".pyd", ".class", ".o", ".obj", ".jar", ".so", ".a"}:
        return "程序与二进制"
    if suffix in {".md", ".rst", ".txt", ".adoc"}:
        return "文档"
    return "其他"


def location_role(name):
    """按公开工程的实际输出目录标注，保留生成文件和运行资料的全部差异。"""
    if name.startswith(("var/", "var-full/")):
        return "运行资料"
    if name.startswith(("applications/dist/", "foundation/out/", "central/out/", "reporting/out/")):
        return "构建产物"
    if name.startswith("foundation/generated/"):
        return "生成源码"
    return "工程文件"


def change_area(name):
    path = Path(name)
    if not path.parent.parts:
        return "工程根目录"
    return "/".join(path.parent.parts[:2])


def visible_lines(path):
    if path is None:
        return []
    raw = path.read_bytes()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16").splitlines()
    if b"\x00" in raw:
        raise ValueError("二进制文件，请从构建产物和业务入口复核")
    try:
        return raw.decode("utf-8-sig").splitlines()
    except UnicodeDecodeError:
        return raw.decode("gb18030", errors="replace").splitlines()


def preview(db, run_id, selected):
    """只把操作者指定文件的差异打印到终端。"""
    run = get_run(db, run_id)
    old = dict(source_files(Path(run["distribution"])))
    new = dict(source_files(Path(run["workspace"])))
    for label in selected:
        name = Path(label).as_posix()
        left, right = old.get(name), new.get(name)
        if not left and not right:
            yield f"{name} 未在对照清单中找到"
            continue
        if left and right and same_files(left, right):
            yield f"{name} 内容相同"
            continue
        try:
            baseline, submitted = visible_lines(left), visible_lines(right)
        except ValueError as error:
            yield f"{name} · {error}"
            continue
        if baseline == submitted:
            yield f"{name} 可见行内容一致，请核对文件是否增删或更改编码、换行"
            continue
        yield from unified_diff(baseline, submitted, fromfile=f"定稿/{name}" if left else "无原件",
                                tofile=f"{run_id}/{name}" if right else "已移除", lineterm="")


def comparison(db, office: Office, run_id):
    """只记录文件级增删改，实际重构或删功能由人工复查。"""
    run = get_run(db, run_id)
    old = dict(source_files(Path(run["distribution"])))
    now = dict(source_files(Path(run["workspace"])))
    rows, summary = [], {}
    areas = defaultdict(Counter)
    for name in sorted(old.keys() | now.keys()):
        left, right = old.get(name), now.get(name)
        if left and right and same_files(left, right):
            continue
        action = "新增" if not left else ("移除" if not right else "修改")
        area = change_area(name)
        row = {"文件": name, "变更": action, "类别": kind(name), "区域": area, "用途": location_role(name),
               "原字节数": left.stat().st_size if left else "",
               "现字节数": right.stat().st_size if right else ""}
        rows.append(row)
        areas[area][action] += 1
        areas[area][row["类别"]] += 1
        areas[area][row["用途"]] += 1
        group = summary.setdefault(row["类别"], {"新增": 0, "修改": 0, "移除": 0})
        group[action] += 1
    from . import submission

    folder = office.run_dir(run_id) / "comparison" / stamp()
    locations = submission.index(db, rows)
    write_sheet(folder / "changes.csv", ("文件", "变更", "类别", "区域", "用途", "原字节数", "现字节数", "台账号"), rows)
    fields = ("新增", "修改", "移除", "工程文件", "生成源码", "构建产物", "运行资料",
              "源码", "构建与配置", "程序与二进制", "文档", "其他")
    write_sheet(folder / "areas.csv", ("区域", *fields),
                ({"区域": key, **{f: count[f] for f in fields}} for key, count in sorted(areas.items())))
    now_time = moment()
    linked = submission.export(folder, run_id, rows, locations, now_time)
    write_json(folder / "summary.json",
               {"round": run_id, "time": now_time, "changes": len(rows), "groups": summary,
                "recorded_files": len(locations), "linked_issues": linked,
                "roles": dict(Counter(row["用途"] for row in rows))})
    return folder, summary
