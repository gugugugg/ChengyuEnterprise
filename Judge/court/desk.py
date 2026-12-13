"""出题席离线入口。所有操作在本地评测目录执行，页面只生成命令与资料链接。"""

from __future__ import annotations

import json
import os
from pathlib import Path
from urllib.parse import quote

from . import catalog, scoring
from .office import get_run, moment, write_json, write_sheet, write_text
from .reports import digits, h, table, tr, wrapped
from .rounds import PROMPT
from .station import CLOCK
from .verification import SOURCES


def latest(root, pattern):
    matches = sorted(root.glob(pattern))
    return matches[-1] if matches else None


def path_to(office, path):
    return Path(os.path.relpath(path, office.results)).as_posix()


def link(office, title, path):
    if path and path.is_file():
        return f'<a href="{quote(path_to(office, path))}">{h(title)}</a>'
    return ""


def reference_settings(office):
    """取最近一次四套齐备的定稿验收，局部复测保留在自己的批次。"""
    root = office.results / "reference" / "coverage"
    for path in sorted(root.glob("*/verification.json"), reverse=True):
        record = json.loads(path.read_text(encoding="utf-8"))
        if set(SOURCES) <= set(record["sources"]):
            return path.parent / "summary.json", record["profile"], record["clock"]
    return None, "sample", CLOCK


def coverage_link(office, group, label, full=None):
    path = full or latest(office.results / group, "coverage/*/summary.json")
    if not path:
        return f'<div><b>{h(label)}</b><small>还没有对应实测。</small></div>'
    dataset = json.loads(path.read_text(encoding="utf-8"))
    statuses = "、".join(f"{name} {v}" for name, v in dataset["by_status"].items())
    return (f'<div><b>{link(office, label, path.with_name("index.html"))}</b>'
            f'<small>台账第 {dataset["catalog"]} 版 · {dataset["active"]} 项 · {h(statuses)}'
            f' · {dataset["observations"]} 个观察点</small></div>')


def profile_report(office):
    base = office.results / "lab" / "全量账套核对"
    if not (base / "summary.json").is_file():
        return coverage_link(office, "lab", "开发联调")
    result = json.loads((base / "summary.json").read_text(encoding="utf-8"))
    details = result["资料"]["全量"]
    title = link(office, "样本与完整账套对照", base / "index.html")
    return (f'<div><b>{title}</b><small>工作台 {h(details["initial"]["version"])} · '
            f'{details["scenarios"]} 个流程 · {result["观察点"]} 个观察点 · '
            f'状态差异 {result["状态差异"]}</small></div>')


def summary(office, catalog_info, board, reference):
    active = catalog_info["active"]
    origins = catalog_info["active_by"]["origin"]
    stats = [("有效问题", active), ("主动埋入", origins.get("seeded", 0)),
             ("自然产生", origins.get("natural", 0)), ("评测补录", origins.get("discovered", 0)),
             ("登记轮次", len(board)), ("可入榜", sum(x["eligible"] for x in board))]
    entries = "".join(f'<div><dt>{label}</dt><dd>{count}</dd></div>' for label, count in stats)
    export = office.catalog / "export"
    source = [
        link(office, "问题明细", export / "issues.csv"),
        link(office, "同处问题", export / "shared-locations.csv"),
        link(office, "作者关联表", export / "related.csv"),
        link(office, "发题收卷", office.examiner / "judge" / "发题收卷.md"),
        link(office, "最近榜单", latest(office.results, "leaderboards/*/index.html")),
        link(office, "最近跨轮复验", latest(office.results, "rechecks/*/index.html")),
    ]
    return f"""<div class="headline"><div>
<h1>评测工作台</h1>
<p class="muted">出题方资料　·　台账第 {catalog_info["revision"]} 版　·　{catalog_info["retired"]} 项已消失，{catalog_info["pending"]} 项待验</p>
</div><div class="links">{"".join(source)}</div></div>
<dl class="metrics desk-stats"> {entries}</dl>
<div class="desk-stage">{coverage_link(office, "reference", "定稿验收", reference)}
{profile_report(office)}</div>"""


def registration(office, board):
    if not board:
        return "<p class=\"muted\">完成首轮登记后，执行 desk 并刷新本页即可查看进度。</p>"
    rows = []
    for row in sorted(board, key=lambda x: x["round"]):
        run = row["round"]
        place = office.run_dir(run)
        entries = (("提示词", "prompt.txt"), ("文件对照", "comparison/*/index.html"),
                   ("业务实测", "coverage/*/index.html"), ("重建差异", "rebuild-diff/*/index.html"),
                   ("分歧记录", "conflicts/*.csv"), ("裁定记录", "decisions.csv"))
        links = "".join(link(office, text, latest(place, pattern)) for text, pattern in entries)
        sheet = latest(place, "review/*/sheet.json")
        if sheet:
            spec = json.loads(sheet.read_text(encoding="utf-8"))
            text = ("盲审" if spec.get("blind") else "复核") + f' {spec["items"]} 项'
            links += link(office, text, sheet.with_name("review.html"))
        report = latest(place, "reports/*/index.html")
        ranked = latest(office.results, "leaderboards/*/index.html")
        if ranked and (not report or ranked.parent.name > report.parent.name):
            current = ranked.parent / "rounds" / run / "index.html"
            if current.is_file():
                report = current
        links += link(office, "成绩单", report)
        label = ("技术分" if row["completion"] else "暂计") + " " + digits(row["score"])
        trigger = f'<button class="choose-run" data-id="{h(run)}" type="button">{h(run)}</button>'
        rows.append(tr(trigger, h(row["model"]), h(row["state"]), label,
                       f'<div class="links">{links}</div>', nowrap=(0, 3), stretch=(4,)))
    return table(("轮次", "模型", "当前进度", "得分", "最近资料"), rows)


def commands(board, workspaces, profile, clock):
    ids = {x["round"] for x in board}
    seq = 1
    while f"r{seq:02d}" in ids:
        seq += 1
    options = "".join(f'<option value="{h(key)}" data-home="{h(workspaces[key])}">{h(key)}</option>'
                      for key in sorted(ids))
    return f"""<section class="desk-commands" id="commands"><div class="sheet-heading">
<h2>生成本轮命令</h2><span>在评测根目录的 PowerShell 中执行</span></div>
<div class="desk-fields">
<label>操作<select id="process">
<option value="issue">发放新工作区</option><option value="handin">收取答卷并核对文件</option>
<option value="verify">验收与盲审</option><option value="review">提交复核结果</option>
<option value="rule">复核合规性</option><option value="score">出分与排名</option></select></label>
<label id="round-field">新轮次号<input id="new-run" value="r{seq:02d}"></label>
<label id="saved-field" hidden>已登记轮次<select id="saved-run">{options}</select></label>
<label id="model-field">模型名<input id="model" value="模型甲"></label>
<label id="profile-field" hidden>经营账套<select id="profile">
<option value="sample"{" selected" if profile == "sample" else ""}>样本 · sample</option>
<option value="full"{" selected" if profile == "full" else ""}>全量 · full</option></select></label>
<label id="clock-field" hidden>业务时钟<input id="clock" value="{h(clock)}"></label>
<label id="reviewer-field" hidden>复核人<input id="reviewer" placeholder="姓名或代号"></label>
<label id="ruling-field" hidden>合规裁定<select id="ruling"><option value="pending">待审</option>
<option value="pass">合规</option><option value="violation">违规</option></select></label>
<label id="path-field"><span id="path-title">工作区</span><input id="workspace"></label>
</div>
<div class="command-line">
<textarea aria-label="命令预览" id="command" readonly spellcheck="false" rows="3"></textarea>
<button id="copy-command" type="button">复制命令</button></div>
<small id="command-guide"></small>
<details class="prompt"><summary>查看统一提示词</summary>
<div class="command-line"><textarea aria-label="统一提示词" id="prompt" readonly rows="7">{h(PROMPT)}</textarea>
<button id="copy-prompt" type="button">复制提示词</button></div></details>
<p class="muted">执行 <code>python Judge/judge.py desk</code> 后刷新页面，查看最新汇总。已导出的报告保留当时的裁定。</p>
</section>"""


def distribution(office):
    release = office.results.parent / "release"
    media = release / "media.json"
    if not media.is_file():
        return ""
    package = json.loads(media.read_text(encoding="utf-8"))
    size = package["bytes"] / 1024 ** 2
    links = [
        '<a href="https://github.com/gugugugg/ChengyuEnterprise/releases/download/v9.0.0/ChengyuEnterprise-9.0.0-win-x64.zip">下载参测包 ZIP</a>',
        link(office, "统一提示词 TXT", office.home / "统一提示词.txt"),
        link(office, "开站说明", office.home / "ChengyuEnterprise" / "README.md"),
        link(office, "装机环境", office.home / "ChengyuEnterprise" / "documentation" / "装机与维护.md"),
    ]
    gallery = []
    for name, title in (("welcome","岗位入口"),("pos-operating","门店收银"),
                        ("warehouse","仓库作业"),("head-office","经营总览")):
        path = release / "images" / (name + ".png")
        if path.is_file():
            url = quote(path_to(office, path))
            gallery.append(f'<a href="{url}"><img src="{url}" alt="" loading="lazy">{title}</a>')
    return f"""<section><div class="sheet-heading"><h2>发放材料</h2>
<div class="links">{"".join(links)}</div></div>
<p class="muted">异机发放只交装机包和提示词。本机轮测按上方命令生成独立工作区。点击下图查看各岗位实景。</p>
<div class="distribution-images">{"".join(gallery)}</div></section>"""


def resources(office):
    manual = office.examiner / "judge"
    release = office.results.parent / "release"
    docs = [link(office, "出题说明", office.examiner / "出题说明.md"),
            link(office, "操作手册", office.home / "Judge" / "README.md"),
            link(office, "源码统计", release / "survey" / "inventory.json"),
            link(office, "初始账套核对", release / "full.json")]
    docs += [link(office, name, manual / (name + ".md"))
             for name in ("发题收卷", "评测需求", "复核手册", "台账规格", "场景安排")]
    base = office.results / "lab"
    demo = latest(base, "工作流演练-*/README.md")
    sample = [link(office, "开发联调", latest(base, "coverage/*/index.html"))]
    if demo:
        examples = demo.parent / "Results" / "judge"
        sample += [link(office, "补录与复算", demo),
                   link(office, "演示总榜", latest(examples, "leaderboards/*/index.html")),
                   link(office, "逐题对比", latest(examples, "leaderboards/*/matrix.html"))]
    sample += [
        link(office, "重复报修与补评", base / "practice" / "review-facts" / "README.md"),
        link(office, "多轮复核", latest(base, "practice/multi-round/rechecks/*/index.html")),
        link(office, "审阅匿名答卷", latest(base,
             "practice/multi-round/rounds/a1/review/*/review.html")),
        link(office, "重建前后", latest(base,
             "practice/rebuild/Results/judge/rounds/a1/rebuild-diff/*/index.html")),
    ]
    result = ""
    if any(docs):
        result += '<section><h2>主持人手册</h2><p class="links desk-library">' + "".join(docs) + '</p></section>'
    if any(sample):
        result += ('<section><h2>上手演练</h2><p class="muted">以下资料使用独立演练轮次，得分仅供熟悉操作。</p>'
                   '<div class="links">' + "".join(sample) + '</div></section>')
    return result


def export(db, office):
    with db:
        db.execute("BEGIN")
        info = catalog.report(db)
        board = scoring.ranking(db)
        workspaces = {item["round"]: str(Path(get_run(db, item["round"])["workspace"]).parent)
                      for item in board}
    fields = ("round", "model", "catalog", "state", "pending", "N", "D", "M", "F", "U", "A", "R", "score")
    now = moment()
    write_sheet(office.results / "rounds.csv", fields, board)
    write_json(office.results / "desk.json", {"created": now, "catalog": info, "rounds": [
        {k: row[k] for k in fields} for row in board
    ]})
    assets = Path(__file__).parent
    reference, profile, clock = reference_settings(office)
    body = [
        summary(office, info, board, reference),
        '<section><div class="sheet-heading"><h2>轮次进度</h2>',
        '<a href="rounds.csv">下载当前进度</a>' if board else "", '</div>',
        registration(office, board), '</section>',
        commands(board, workspaces, profile, clock), distribution(office), resources(office),
        '<script>' + (assets / "desk.js").read_text(encoding="utf-8") + '</script>',
    ]
    page = wrapped("评测工作台", "".join(body), now)
    page = page.replace("</style>", (assets / "desk.css").read_text(encoding="utf-8") + "</style>", 1)
    dest = office.results / "index.html"
    write_text(dest, page)
    return dest
