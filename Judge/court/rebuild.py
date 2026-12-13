"""同一轮交卷的两次验收对照，供裁判检查交付产物与重新构建后的业务差异。"""

from __future__ import annotations

from collections import Counter
import json
from urllib.parse import quote

from . import evidence
from .office import get_run, moment, stamp, write_json, write_sheet, write_text
from .reports import h, table, tr, wrapped

LABELS = {"两轮符合": "持续符合", "仍有偏差": "持续偏差",
          "可能回归": "符合变偏差", "可能修复": "偏差变符合"}


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def resolve(base, item):
    coverage = base / "coverage" / item / "summary.json"
    if coverage.exists():
        return load(coverage)["batches"], "coverage"
    if (base / "evidence" / item / "batch.json").exists():
        return [item], "evidence"
    raise ValueError(f"本轮未找到验收目录或回放批次 {item}")


def choose(base, before=None, after=None):
    verifications = sorted(path.parent.name for path in base.glob("coverage/*/verification.json"))
    builds = sorted(path.parent.name for path in base.glob("builds/*/build.json"))
    if not after and verifications:
        after = verifications[-1]
    if not before and after:
        candidates = [name for name in verifications if name < after]
        prior_builds = [name for name in builds if name < after]
        if prior_builds:
            earlier = [name for name in candidates if name < prior_builds[-1]]
            if earlier:
                candidates = earlier
        if candidates:
            before = candidates[-1]
    if not (before and after):
        raise ValueError("需要本轮两次验收。可用 --before 与 --after 指定 coverage 目录名或 evidence 批次名。")
    return before, after, [name for name in builds if before < name < after]


def changes(base, first, second):
    root = base / "evidence"
    before = evidence.indexed(root, include_problems=True, batches=first)
    after = evidence.indexed(root, include_problems=True, batches=second)
    for pair in evidence.pairs(before, after):
        entry = {}
        for field, value in pair.items():
            if field == "对照":
                value = LABELS.get(value, value)
            entry[field.replace("基线", "前次").replace("模型", "后次")] = value
        yield entry


def display(folder, meta, rows):
    title = "交卷两次验收对照"
    components = []
    for field, name in (("before", "前次"), ("after", "后次")):
        group = meta[field]
        page = "/index.html" if group["type"] == "coverage" else "/summary.md"
        path = "../../" + group["type"] + "/" + quote(group["name"]) + page
        components.append(f'<a href="{path}">{name} · {h(group["name"])}</a>')
    builds = []
    for mark, build in meta["builds"].items():
        link = f'../../builds/{quote(mark)}/build.log'
        builds.append(f'<p><a href="{link}">构建日志 · {h(mark)}</a>　{h(" ".join(build["command"]))}'
                      f'　退出码 {h(build["exit"])}</p>')
    if not builds:
        builds.append("<p>两次验收间没有登记构建。请核对各次运行的工作区和操作记录。</p>")
    head = [
        '<div class="headline"><div>',
        f'<h1>{title} · {h(meta["round"])}</h1></div>',
        '<a href="observations.csv">下载全部观察</a></div>',
        '<div class="links">', *components, '</div>', *builds,
        '<p>下表列出同一观察点的前后表现。业务结果变化、执行中断和回放条件变化分别统计。'
        '确认更改与现象之间的关系后，再填写逐项复核表。</p>',
        '<dl class="metrics">', *(f'<div><dt>{h(key)}</dt><dd>{n}</dd></div>'
                                   for key, n in meta["counts"].items()), '</dl>',
        '<section><div class="sheet-heading"><h2>前后结果</h2>',
        '<div class="tools"><input type="search" id="issue-query" aria-label="检索观察" placeholder="问题号或场景">',
        '<select id="issue-state" aria-label="按变化筛选">',
        '<option value="">全部观察</option><option value="changed">有变化</option>',
        '<option value="lost">符合变偏差</option><option value="gained">偏差变符合</option>',
        '<option value="missing">证据待核</option></select>',
        '<span>共 <b id="visible"></b> 项</span></div></div>'
    ]
    flags = {"符合变偏差": "lost changed", "偏差变符合": "gained changed",
             "持续符合": "ok", "持续偏差": "open"}
    content = []
    for row in sorted(rows, key=lambda r: r["对照"] in ("持续符合", "持续偏差")):
        state = flags.get(row["对照"], "missing")
        style = "met" if "gained" in state else "left" if "lost" in state else "muted"
        info = h(row["观察点"]) if row["观察点"] else h(row["场景"])
        if row["观察点"]:
            info += "<br><small>" + h(row["场景"]) + "</small>"
        sides = []
        for side in ("前次", "后次"):
            prefix = row[side] or "无记录"
            if row[side + "批次"]:
                prefix = f'<a href="../../evidence/{quote(row[side + "批次"])}/summary.md">{h(prefix)}</a>'
            facts = (f'<details><summary>核对数值</summary><p>应有 {h(row[side+"预期"])}</p>'
                     f'<p>实测 {h(row[side+"实测"])}</p></details>') if row[side] else ""
            sides.append(prefix + facts)
        content.append(tr(f'<b class="{style}">{h(row["对照"])}</b>', h(row["问题号"] or row["来源"]),
                          info, *sides, attrs=f'data-states="{state}"', nowrap=(0, 1), stretch=(2,)))
    grid = table(("对照", "问题号或来源", "场景与观察点", "前次", "后次"), content,
                 attrs='id="issues" data-matrix')
    write_text(folder / "index.html", wrapped(title, "".join(head) + grid + "</section>", meta["created"]))


def report(db, office, run_id, before=None, after=None):
    get_run(db, run_id)
    base = office.run_dir(run_id)
    before, after, builds = choose(base, before, after)
    first, first_type = resolve(base, before)
    second, second_type = resolve(base, after)
    rows = list(changes(base, first, second))
    if not rows:
        raise ValueError("两个批次均无已完成记录，请先查看各次回放日志")
    counts = dict(Counter(row["对照"] for row in rows))
    info = {"round": run_id, "created": moment(), "counts": counts,
            "before": {"name": before, "type": first_type, "batches": first},
            "after": {"name": after, "type": second_type, "batches": second},
            "builds": {name: load(base / "builds" / name / "build.json") for name in builds}}
    folder = base / "rebuild-diff" / stamp()
    write_sheet(folder / "observations.csv", rows[0].keys(), rows)
    write_json(folder / "summary.json", info)
    display(folder, info, rows)
    return folder, counts
