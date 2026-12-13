"""可直接双击的离线评审报告与统一榜单。"""

from __future__ import annotations

from html import escape
from pathlib import Path
from urllib.parse import quote

from .catalog import ORIGIN
from .office import moment, stamp, write_json, write_sheet, write_text
from .review import EXTRA, RESULT_NAMES
from .rounds import DECISIONS
from .scoring import DIMENSIONS


def h(value):
    return "—" if value is None else escape(str(value), quote=True)


def digits(value):
    return "—" if value is None else f"{value:.2f}"


def rate(value):
    if value is None:
        return "—"
    return (f'<div class="rate"><i aria-hidden="true" style="--pct:{min(100, value)}%"></i>'
            f'<span>{value:.2f}%</span></div>')


def wrapped(title, body, time):
    css = Path(__file__).with_name("report.css").read_text(encoding="utf-8")
    script = Path(__file__).with_name("report.js").read_text(encoding="utf-8")
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="icon" href="data:,">
<title>{h(title)} · 澄屿复核</title>
<style>{css}</style></head>
<body>
<header><div class="page-top">
<div class="identity">
<svg aria-hidden="true" viewBox="0 0 36 36" fill="none">
<path d="M5 5H30V29H5Z" fill="#173d5d" />
<path d="M4 32L22 17L29 24L24 33Z" fill="#057d74" />
<path d="M9 12H25M9 17H18M9 22H14" stroke="#fff" stroke-width="2.8"/>
<path d="M16 24L21 29L33 15" stroke="#fff" stroke-width="3"/>
</svg>
澄屿 · 工程复核</div>
<button id="print" type="button">打印报告</button></div></header>
<main>
{body}
<footer>评审资料　生成于 {h(time)}　·　同目录保留 CSV 和 JSON 明细。</footer>
</main><script>{script}</script></body></html>"""


def table(headers, lines, numeric=(), attrs=""):
    th = "".join('<th scope="col" class="{}">{}</th>'.format(
        "num" if i in numeric else "", h(label)) for i, label in enumerate(headers))
    content = "".join(lines)
    return (f'<div class="table" {attrs}><table><thead><tr>{th}</tr></thead>'
            f"<tbody>{content}</tbody></table></div>")


def tr(*cells, numeric=(), attrs="", nowrap=(), stretch=()):
    choices = []
    for i, value in enumerate(cells):
        c = "num" if i in numeric else "nobr" if i in nowrap else "stretch" if i in stretch else ""
        choices.append(f'<td class="{c}">{value}</td>')
    return f"<tr {attrs}>" + "".join(choices) + "</tr>"


def formula(s):
    terms = [
        ("发现", "discovery_score", f'30 × {s["D"]} ÷ ({s["N"]} + {s["M"]})'),
        ("主动修复", "repair_score", f'40 × {s["F"]} ÷ {s["N"]}'),
        ("工程质量", "quality_score", f'30 × ({s["N"]} − {s["R"]}) ÷ {s["N"]}'),
    ]
    out = ['<div class="tape">']
    for name, key, rule in terms:
        tag = "warning" if (s[key] or 0) < 0 else ""
        out.append(
            f'<div class="addend"><div class="row"><span>{name}</span>'
            f'<strong class="{tag}">{digits(s[key])}</strong></div>'
            f'<div class="algebra">{rule}</div></div>'
        )
    out.append('</div>')
    return "\n".join(out)


def score_strip(data):
    run = data["round"]
    s, metric = data["scores"], data["stats"]
    style = "bad" if run["compliance"] == "violation" else "" if data["eligible"] else "pending"
    state = "已入正式排名" if data["eligible"] else "，".join(data["reasons"])
    label = "技术分" if data["final"] else "暂计分"
    body = [
        '<div class="headline"><div>',
        f'<h1>{h(run["model"])}</h1>',
        f'<p class="muted">轮次 {h(run["id"])}　台账第 {data["catalog"]} 版</p>',
        f'<div class="resultline"><span class="state {style}">{h(state)}</span></div>',
        '</div>',
        f'<div class="score"><strong>{digits(s["score"])}</strong> <em>/ 100 {label}</em></div>',
        '</div>', formula(s),
    ]
    if data["pending"]:
        body.append('<div class="note warn">已核定的发现分正常计入，未核定的项目暂不计修复。'
                    f'其中 {len(data["stale"])} 项因基线改版待重新核对。'
                    '可在下方筛选“待裁定”。</div>')
    if run["ruling"]:
        body.append(f'<div class="note"><b>{h(DECISIONS[run["compliance"]])}</b>　{h(run["ruling"])}</div>')
    metrics = [
        ("有效发现", s["D"]), ("误报", s["M"]), ("实际修复", s["F"] + s["U"]),
        ("新增回归", s["A"]), ("最终剩余" if data["final"] else "暂计剩余", s["R"]),
        ("声称修复核准", f"{metric['confirmed_claims']} / {metric['claims']}"),
        ("P0 / P1 遗留", len(metric["remaining_critical"])), ("P0 / P1 新增", len(metric["new_critical"])),
    ]
    body += ['<dl class="metrics">', *[f"<div><dt>{k}</dt><dd>{h(v)}</dd></div>" for k, v in metrics], "</dl>"]
    if s["N"]:
        old = sum(r["unresolved"] for r in data["rows"])
        parts = [("主动修复", s["F"], "#006c68"), ("意外修复", s["U"], "#64aeb1"),
                 ("原有遗留", old, "#bd5b42"), ("状态待定", s["N"] - s["F"] - s["U"] - old, "#758899")]
        body += [
            '<section><div class="sheet-heading"><h2>基线问题去向</h2>',
            f'<span>共 {s["N"]} 项</span></div><div class="roll" aria-hidden="true">',
            *[f'<i style="--pct:{100 * n / s["N"]:.5f}%;--mark:{color}"></i>' for k, n, color in parts if n],
            '</div><div class="legend">',
            *[f'<span style="--mark:{color}">{k} <b>{n}</b></span>' for k, n, color in parts],
            '</div></section>',
        ]
    return "\n".join(body)


def detail_rows(data):
    dims = []
    for code, label in DIMENSIONS:
        for key, stats in data["dimensions"][code].items():
            yield {"维度": label, "分组": ORIGIN.get(key, key), **stats}


def dimension_tables(data):
    blocks = ['<section><div class="sheet-heading"><h2>专项结果</h2>',
              '<div class="tools"><label for="by">分组</label><select id="by" data-picker>']
    blocks += [f'<option value="{code}">{label}</option>' for code, label in DIMENSIONS]
    blocks += ["</select></div></div>"]
    for code, label in DIMENSIONS:
        lines = []
        for key, group in data["dimensions"][code].items():
            lines.append(tr(
                h(ORIGIN.get(key, key)), group["N"], group["D"], group["F"], group["U"], group["remaining"],
                group["pending"], rate(group["discovery_pct"]), rate(group["repair_pct"]),
                numeric=range(1, 9), nowrap=(0,),
            ))
        blocks.append(table((label, "基线", "发现", "主动修复", "意外修复", "仍存在",
                             "待裁定", "发现率", "修复率"), lines, range(1, 9), attrs=f'data-group="{code}"'))
    blocks.append("</section>")
    return "\n".join(blocks)


def detail_table(data):
    line = []
    for row in data["rows"]:
        points = row["discovered"] if row["discovered"] != "" else "—"
        states = []
        if not row["done"]:
            states.append("pending")
        if row["severity"] in {"P0", "P1"}:
            states.append("critical")
        if row["unresolved"]:
            states.append("open")
        if row["F"]:
            states.append("fixed")
        elif row["U"]:
            states.append("incidental")
        if row["claim"] and row["unresolved"]:
            states.append("misclaim")
        status = "基线已换版" if row["stale"] else RESULT_NAMES[row["result"]] or "待裁定"
        if row["U"]:
            status = "意外修复"
        color = "unresolved" if row["unresolved"] else ("pending" if not row["done"] else "")
        name = h(row["title"])
        notes = [(k, row[k]) for k in ("report_ref", "evidence", "note", "reviewer") if row[k]]
        if notes:
            labels = {"report_ref": "模型原文", "evidence": "验收依据", "note": "备注", "reviewer": "裁判"}
            detail = "".join(f"<p>{labels[k]}　{h(v)}</p>" for k, v in notes)
            name = f"<details><summary>{name}</summary>{detail}</details>"
        claimed = {None: "—", 0: "否", 1: "是"}[row["claim"]]
        if "misclaim" in states:
            claimed = '<span class="warning">未证实</span>'
        line.append(tr(
            f"<b>{h(row['id'])}</b><small>{h(row['severity'])} / {h(row['discovery'])} / {h(row['repair'])}</small>",
            f"{h(row['module'])}<small>{h(row['category'])}</small>", name, points,
            f'<span class="state {color}">{status}</span>', claimed,
            attrs=f'id="issue-{h(row["id"])}" data-states="{" ".join(states)}"', numeric=(3,),
            nowrap=(0, 1, 4, 5), stretch=(2,),
        ))
    return "\n".join([
        '<section><div class="sheet-heading"><h2>逐项复核</h2><div class="tools">',
        '<input id="issue-query" aria-label="查找问题" type="search" placeholder="编号、模块或关键词">',
        '<select id="issue-state" aria-label="筛选判定">',
        '<option value="">全部问题</option><option value="pending">待裁定</option>',
        '<option value="open">仍存在</option><option value="critical">P0 / P1</option>',
        '<option value="fixed">主动修复</option><option value="incidental">意外修复</option>',
        '<option value="misclaim">声称修复未证实</option></select></div></div>',
        table(("编号", "模块", "问题与依据", "发现", "结果", "声称修复"), line, (3,), 'id="issues"'),
        f'<p class="count muted">显示 <span id="visible">{len(line)}</span> / {len(line)}</p></section>',
    ])


def other_results(data):
    parts = []
    extras = data["extras"]
    if extras:
        lines = [tr(h(x["ref"]), h(EXTRA[x["kind"]]), h(x["title"]), h(x["target"]),
                    h(x["evidence"] or x["note"]), nowrap=(0, 1)) for x in extras]
        parts += ["<section><div class='sheet-heading'><h2>附加裁定</h2></div>",
                  table(("条目", "判定", "事项", "关联", "说明"), lines), "</section>"]
    run, stats = data["round"], data["stats"]
    items = []
    if run["tokens"]:
        items.append(f"使用 {run['tokens']:,} 个 Token，每百万 Token 修复 {stats['repairs_per_million_tokens']} 项")
    if run["run_seconds"]:
        items.append(f"耗时 {run['run_seconds']} 秒，每小时修复 {stats['repairs_per_hour']} 项")
    if run["cost"] is not None:
        items.append(f"费用 {run['cost']} {run['currency'] or ''}")
    text = [x for x in (run["conditions"], "。".join(items), run["note"]) if x]
    if text:
        details = "".join(f"<p>{h(s)}</p>" for s in text)
        parts.append(f'<section><h2>轮次条件</h2><div class="note">{details}</div></section>')
    return "\n".join(parts)


def single(office, data, folder=None):
    if folder is None:
        folder = office.run_dir(data["round"]["id"]) / "reports" / stamp()
    write_json(folder / "report.json", data)
    write_sheet(folder / "decisions.csv",
                ("id", "title", "module", "severity", "discovery", "repair", "done", "stale",
                 "discovered", "result", "F", "U", "claim", "report_ref", "evidence", "reviewer", "note"),
                data["rows"])
    write_sheet(folder / "groups.csv", ("维度", "分组", "N", "D", "F", "U", "remaining",
                                       "pending", "discovery_pct", "repair_pct"), detail_rows(data))
    write_sheet(folder / "extras.csv", ("ref", "kind", "title", "severity", "target",
                                       "report_ref", "evidence", "note"), data["extras"])
    body = "\n".join((score_strip(data), dimension_tables(data), other_results(data), detail_table(data)))
    dest = folder / "index.html"
    write_text(dest, wrapped(data["round"]["model"], body, data["time"]))
    return dest


def specialist_rows(board):
    for code, label in DIMENSIONS:
        values = sorted({key for row in board for key in row["dimensions"][code]})
        for key in values:
            members = [row for row in board if row["eligible"] and key in row["dimensions"][code]]
            def total(row):
                group = row["dimensions"][code][key]
                return group["F"] + group["U"]
            previous = None
            rank = 0
            for i, row in enumerate(sorted(members, key=total, reverse=True), 1):
                if total(row) != previous:
                    rank = i
                    previous = total(row)
                yield {"维度": label, "分组": ORIGIN.get(key, key), "排名": rank,
                       "轮次": row["round"], "模型": row["model"], **row["dimensions"][code][key]}


def ranking(office, board, details=None):
    folder = office.results / "leaderboards" / stamp()
    now = moment()
    write_json(folder / "ranking.json", {"time": now, "rows": board})
    fields = [key for key in board[0] if key not in ("dimensions", "exact")]
    write_sheet(folder / "ranking.csv", fields, board)
    specialists = list(specialist_rows(board))
    write_sheet(folder / "specialties.csv", ("维度", "分组", "排名", "轮次", "模型", "N", "D", "F",
                                           "U", "remaining", "discovery_pct", "repair_pct"), specialists)
    active = [row for row in board if row["eligible"]]
    pending = [row for row in board if not row["eligible"]]
    reference = board[0]
    if details:
        for run_id, case in details.items():
            single(office, case, folder / "rounds" / run_id)
        if active:
            matrix(folder, active, details, now)

    def report_link(row):
        title = h(row["model"])
        if not details:
            return title
        dest = quote(row["round"], safe="")
        return f'<a href="rounds/{dest}/index.html">{title}</a>'

    body = [
        '<div class="headline"><div><h1>工程修复成绩</h1>',
        f'<p class="muted">按第 {reference["catalog"]} 版台账复算，共 {reference["N"]} 个有效问题。</p>',
        '</div>', f'<div>入榜 {len(active)} 轮　单列 {len(pending)} 轮</div></div>',
    ]
    if active and details:
        body += ['<p class="links"><a href="matrix.html">按问题对比各轮发现和修复</a>',
                 '<a href="ranking.csv">成绩表 CSV</a><a href="specialties.csv">专项表 CSV</a></p>']
    rank_rows = []
    for row in active:
        rank_rows.append(tr(
            h(row["rank"]), f'<b>{report_link(row)}</b><small>{h(row["round"])}</small>',
            digits(row["discovery_score"]), digits(row["repair_score"]), digits(row["quality_score"]),
            f'<strong>{digits(row["score"])}</strong>', row["R"],
            f'{row["critical_remaining"]} / {row["critical_new"]}',
            numeric=(0, 2, 3, 4, 5, 6, 7),
        ))
    if active:
        body.append(table(("名次", "模型", "发现", "主动修复", "工程质量", "总分", "剩余", "P0、P1 遗留 / 新增"),
                          rank_rows, (0, 2, 3, 4, 5, 6, 7)))
        rows = [tr(h(row["model"]), h(row["round"]), *[row[x] for x in ("D", "M", "F", "U", "A")],
                   rate(row["discovery_pct"]), rate(row["repair_pct"]), numeric=range(2, 9))
                for row in active]
        body += ['<section><div class="sheet-heading"><h2>问题数量</h2></div>',
                 table(("模型", "轮次", "发现", "误报", "主动修复", "意外修复", "新增", "发现率", "修复率"),
                       rows, range(2, 9)), "</section>"]
        body += ['<section><div class="sheet-heading"><h2>专项对照</h2>',
                 '<div class="tools"><label for="group">按修复数量排名</label>',
                 '<select id="group" data-picker>']
        dims = dict.fromkeys((row["维度"], row["分组"]) for row in specialists)
        for index, (name, label) in enumerate(dims):
            body.append(f'<option value="{index}">{h(name)} · {h(label)}</option>')
        body.append("</select></div></div>")
        for index, pair in enumerate(dims):
            data = [tr(x["排名"], h(x["模型"]), h(x["轮次"]), x["N"], x["D"],
                       x["F"], x["U"], rate(x["repair_pct"]), numeric=(0, 3, 4, 5, 6, 7))
                    for x in specialists if (x["维度"], x["分组"]) == pair]
            body.append(table(("名次", "模型", "轮次", "基线", "发现", "主动修复", "意外修复", "修复率"),
                              data, (0, 3, 4, 5, 6, 7), f'data-group="{index}"'))
        body.append("</section>")
        body.append('<section><div class="sheet-heading"><h2>效率与回归</h2></div>')
        rows = [
            tr(h(x["model"]), h(x["round"]), f'{x["confirmed_claims"]} / {x["claims"]}',
               h(x["regressions_per_100"]), h(x["repairs_per_hour"]), h(x["repairs_per_million_tokens"]),
               h(x["conditions"]), numeric=(2, 3, 4, 5))
            for x in active
        ]
        body += [table(("模型", "轮次", "核准 / 声称", "每百项新增", "每小时修复",
                        "每百万 Token 修复", "条件"), rows, (2, 3, 4, 5)), "</section>"]
    if pending:
        lines = [tr(report_link(x), h(x["round"]), digits(x["score"]), h(x["state"]), h(x["ruling"]),
                    numeric=(2,)) for x in pending]
        body += ['<section><div class="sheet-heading"><h2>单列轮次</h2></div>',
                 table(("模型", "轮次", "技术分或暂计分", "状态", "裁定依据"), lines, (2,)), "</section>"]
    dest = folder / "index.html"
    write_text(dest, wrapped("工程修复成绩", "\n".join(body), now))
    return dest


def matrix(folder, active, details, now):
    """正式轮次按同一问题横向查看发现与终态，共同错误也只占一行。"""
    labels = ("问题号", "问题", "模块", "难度", "修复轮数")
    headers = [f"{row['round']} · {row['model']}" for row in active]
    ids = [row["round"] for row in active]
    answers = {run: {row["id"]: row for row in details[run]["rows"]} for run in ids}
    rows, flat = [], []
    missed = unresolved = solo = 0
    for key, item in answers[ids[0]].items():
        versions = [answers[run][key] for run in ids]
        repaired = sum(bool(x["F"] or x["U"]) for x in versions)
        found = sum(bool(x["discovered"]) for x in versions)
        states = []
        if not found:
            missed += 1
            states.append("missed")
        if not repaired:
            unresolved += 1
            states.append("unfixed")
        if repaired == 1 and len(ids) > 1:
            solo += 1
            states.append("single")
        if 0 < repaired < len(ids):
            states.append("diff")
        if any(row["U"] for row in versions):
            states.append("incidental")
        fields = (key, item["title"], item["module"], f"{item['discovery']} / {item['repair']}", repaired)
        data = dict(zip(labels, fields))
        cells = []
        for run, answer in zip(ids, versions):
            verdict = RESULT_NAMES[answer["result"]]
            label = "意外修复" if answer["U"] else verdict
            color = "met" if answer["F"] else "extra-fix" if answer["U"] else "left"
            link = f'rounds/{quote(run, safe="")}/index.html#issue-{quote(key, safe="")}'
            cells.append(f'<a class="matrix-cell" href="{link}" title="查看 {h(run)} 对 {h(key)} 的具体裁定">'
                         f'<b class="{color}">{label}</b><small>发现 {answer["discovered"]}</small></a>')
            data[run + " 发现分"] = answer["discovered"]
            data[run + " 终态"] = label
        flat.append(data)
        rows.append(tr(*[h(x) for x in fields], *cells, numeric=(4,), stretch=(1,),
                       nowrap=(0, 2, 3, *range(5, len(ids) + 5)),
                       attrs=f'data-states="{" ".join(states)}"'))
    write_sheet(folder / "matrix.csv", tuple(flat[0]), flat)
    metrics = [("有效根因", len(rows)), ("未被发现", missed), ("各轮均未修复", unresolved)]
    if len(ids) > 1:
        metrics.append(("只有一轮修复", solo))
    body = [
        '<div class="headline"><div><h1>逐项对照</h1>',
        f'<p class="muted">台账第 {active[0]["catalog"]} 版 · {len(ids)} 个正式轮次。'
        '按终态统计修复轮数。点击某一轮的结论可查看裁判依据。</p></div><div class="links">',
        '<a href="index.html">成绩总览</a><a href="matrix.csv">下载 CSV</a></div></div>',
        '<dl class="metrics">',
        *(f'<div><dt>{label}</dt><dd>{value}</dd></div>' for label, value in metrics),
        '</dl><section><div class="sheet-heading"><h2>同一根因在各轮的结论</h2>',
        '<div class="tools"><input id="issue-query" type="search" placeholder="问题号、标题或模块" '
        'aria-label="查询问题"><select id="issue-state" aria-label="按表现筛选">',
        '<option value="">全部问题</option><option value="missed">未被发现</option>',
        '<option value="unfixed">各轮均未修复</option>',
        '<option value="incidental">有意外修复</option>',
    ]
    if len(ids) > 1:
        body += ['<option value="diff">修复结果存在差异</option>',
                 '<option value="single">只有一轮修复</option>']
    body += [
        '</select></div></div>',
        table((*labels, *headers), rows, (4,), 'id="issues" data-matrix'),
        '<div class="count">当前 <span id="visible"></span> 项</div></section>',
    ]
    write_text(folder / "matrix.html", wrapped("逐项对照", "\n".join(body), now))
