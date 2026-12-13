"""出题人使用的台账目录。每个根因就近展开原始依据和实测结果。"""

from __future__ import annotations

from urllib.parse import quote

from . import catalog, evidence
from .office import moment, write_text
from .reports import h, table, tr, wrapped


AUTHOR = {"core": "门店与集团", "native": "原生适配", "applications": "应用界面",
          "judge": "经营复核", "journey": "经营回放", "supplement": "评测补录"}
BUCKETS = {"有偏差": "#245d77", "均符合": "#178575", "未测完": "#c77a19", "未覆盖": "#a7b8c4"}
STYLES = {"有偏差": "bad", "均符合": "", "未测完": "pending", "未覆盖": "unknown"}


def batch_ref(batch, label):
    uri = "../../evidence/" + quote(batch, safe="") + "/summary.md"
    return f'<a href="{uri}" target="_blank" title="{h(batch)}">{h(label)}</a>'


def selector(field, title, choices):
    items = "".join(f'<option value="{h(value)}">{h(value)}</option>' for value in choices)
    return f'<select data-find="{field}" aria-label="{h(title)}"><option value="">{h(title)}</option>{items}</select>'


def detail(item, rows, adjacent):
    links = [
        f'<button type="button" data-go="{h(other)}">{h(other)}</button>'
        for other in adjacent
    ]
    sections = [
        ("业务位置", item["where"]), ("原因", item["cause"]), ("复核操作", item["steps"]),
        ("预期", item["expected"]), ("原始现场", item["actual"]), ("作者证据", item["evidence"]),
        ("说明", item["notes"]),
    ]
    facts = "".join(f'<dt>{label}</dt><dd>{h(value)}</dd>' for label, value in sections if value)
    extras = " · ".join([item["category"], item["discovery"], item["repair"],
                         catalog.ORIGIN[item["origin"]], *item["tags"]])
    if links:
        facts += '<dt>相互关联</dt><dd>' + " ".join(links) + '</dd>'
    points = []
    for point in rows:
        title = " · ".join(value for value in [
            evidence.STATES[point["status"]], AUTHOR.get(point["source"], point["source"]),
            point["scenario"], point["check"],
        ] if value)
        expected, actual = (h(evidence.display(point[k])) for k in ("expected", "actual"))
        note = f'<small>{h(point["detail"])}</small>' if point["detail"] else ""
        conditions = point["conditions"]
        info = " · ".join(x for x in [conditions.get("profile"), conditions.get("date"),
                                       "仅门店" if conditions.get("local_only") else ""] if x)
        points.append(f'<div class="observation">{batch_ref(point["batch"], title)}'
                      f'<small>应有 {expected}　　实测 {actual}</small>{note}'
                      f'<small>{h(point["batch"])}　{h(info)}</small></div>')
    return (f'<details><summary>{h(item["title"])}</summary><small>{h(extras)}</small>'
            f'<dl class="basis">{facts}</dl>{"".join(points)}</details>')


def followup(items):
    if not items:
        return ""
    rows = []
    for entry in items:
        context = [entry["问题号"], entry["场景"], entry["观察点"]]
        heading = " · ".join(part for part in context if part) or entry["来源"]
        evidence_cell = (f'<details><summary>{h(heading)}</summary><p>{h(entry["说明"])}</p>'
                         f'<p>应有 {h(entry["应有"])}　实测 {h(entry["实际"])}</p></details>')
        rows.append(tr(h(entry["原因"]), evidence_cell, batch_ref(entry["证据批次"], "查看批次"),
                       nowrap=(0, 2), stretch=(1,)))
    return ('<section id="followup"><div class="sheet-heading"><h2>需要核对的观察点</h2>'
            '<a href="followup.csv">核对清单 CSV</a></div>' +
            table(("类型", "观察点与详情", "原始记录"), rows) + "</section>")


def publish(directory, summary, issues, data, observed, separate):
    counts, n = summary["by_status"], summary["active"]
    lines = []
    linked = catalog.connections(issues.values())
    for entry in data:
        key = entry["问题号"]
        item = issues[key]
        state = entry["实测"]
        name = AUTHOR.get(entry["作者"], entry["作者"])
        words = {"state": state, "status": entry["台账"], "author": name, "module": entry["模块"],
                 "generation": f'第{entry["代数"]}代', "level": item["severity"]}
        markup = " ".join(f'data-{field}="{h(value)}"' for field, value in words.items())
        badge = f'<span class="state {STYLES[state]}">{state}</span>'
        caption = (f'<b>{h(key)}</b><small>{h(item["severity"])} · {h(entry["台账"])}</small>')
        scope = f'{h(entry["模块"])}<small>第{entry["代数"]}代 · {h(name)}</small>'
        lines.append(tr(caption, scope, detail(item, observed[key], linked[key]), badge,
                        str(entry["偏差"]), str(entry["符合"]), attrs=f'id="ref-{h(key)}" {markup}',
                        nowrap=(0, 1, 3), numeric=(4, 5), stretch=(2,)))
    filters = [
        selector("state", "实测情况", BUCKETS), selector("module", "业务模块", sorted({r["模块"] for r in data})),
        selector("generation", "代数", [f"第{x}代" for x in sorted({r["代数"] for r in data})]),
        selector("author", "台账来源", sorted({AUTHOR.get(r["作者"], r["作者"]) for r in data})),
        selector("level", "严重度", sorted({item["severity"] for item in issues.values()})),
        selector("status", "全部状态", catalog.STATUS.values()),
    ]
    bars, labels = [], []
    for name, color in BUCKETS.items():
        count = counts.get(name, 0)
        percent = count / n * 100 if n else 0
        bars.append(f'<i style="--mark:{color};--pct:{percent:.4f}%"></i>')
        labels.append(f'<span style="--mark:{color}">{name} <b>{count}</b></span>')
    needs = (f'<a href="#followup">{len(separate)} 个观察点待核对</a>' if separate
             else "未出现未归因的偏差或执行中断")
    title = f'{summary["dataset"]} · 回放覆盖'
    body = f"""
<div class="headline">
  <div><h1>{h(title)}</h1>
    <p class="muted">台账第 {summary["catalog"]} 版 · {summary["observations"]} 个观察点 · {len(summary["batches"])} 个批次</p>
  </div>
  <div class="score"><strong>{n}</strong><small>有效根因</small></div>
</div>
<div class="roll" aria-hidden="true">{"".join(bars)}</div><div class="legend">{"".join(labels)}</div>
<div class="note"><p>同一根因下，任何一项观察偏离预期即列为有偏差。展开标题可以核对各次实测。{needs}。</p></div>
<section id="inventory">
  <div class="sheet-heading"><h2>根因台账 · <span id="visible-count"></span> 项</h2>
    <div class="tools"><a href="summary.md">批次说明</a><a href="coverage.csv">覆盖表 CSV</a></div>
  </div>
  <div class="tools filters">
    <input id="inventory-query" type="search" aria-label="检索根因" placeholder="编号、现象、代码位置或场景">
    {"".join(filters)}<button type="button" id="clear-inventory">重置</button>
  </div>
  {table(("编号", "模块与来源", "问题与实测证据", "实测情况", "偏差", "符合"), lines, numeric=(4, 5))}
  <p id="no-matches" class="note" hidden>没有匹配的根因。清空搜索词或修改其他条件后重试。</p>
</section>
{followup(separate)}
"""
    write_text(directory / "index.html", wrapped(title, body, moment()))
