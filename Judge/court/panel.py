"""同一组问题逐轮复验，一次公共基线，多份互相独立的复核表。"""

from __future__ import annotations

from copy import copy
from urllib.parse import quote

from . import catalog, evidence, recheck, review
from .office import edition, get_run, moment, stamp, write_json, write_sheet, write_text
from .reports import h, table, tr, wrapped


def participants(db, args):
    if args.all_rounds:
        ids = [r[0] for r in db.execute("SELECT id FROM rounds ORDER BY created_at, id")]
    else:
        ids = args.rounds or ([args.round] if args.round else [])
    if not ids:
        raise ValueError("请选择已登记的轮次，可使用 --round、--rounds 或 --all-rounds")
    return {key: get_run(db, key) for key in ids}


def paired_batches(db, office, args, jobs, ids, show):
    code = 0
    batches = {}
    for run in ["", *ids]:
        print(f"执行 {run or '定稿'}", flush=True)
        target = copy(args)
        target.pair = False
        target.reference = not run
        target.round = run
        batch_ids = []
        for batch in recheck.batches(db, office, target, jobs):
            code = max(code, show(batch))
            batch_ids.append(batch.folder.name)
        batches[run] = batch_ids
    return code, batches


def selected_data(office, run, keys, batches):
    if batches:
        data = evidence.compare(office, run, reference_batches=batches[""], model_batches=batches[run])
    else:
        data = evidence.compare(office, run)
    stories = {(x["来源"], x["场景"]) for x in data if x["问题号"] in keys}
    return [x for x in data if x["问题号"] in keys or
            (not x["问题号"] and x["对照"] == "可能回归" and (x["来源"], x["场景"]) in stories)]


def cell(sheet, item, judgment, hint):
    key = item["id"]
    if item["status"] != "active":
        return h(catalog.STATUS[item["status"]]), {}, set()
    if not review.current(judgment, item):
        judgment = {}
    found = review.number(judgment.get("half_points"))
    result = review.RESULT_NAMES[judgment.get("result")] or "待裁定"
    done = review.done(judgment)
    label = "发现 " + str(found) if found != "" else "发现待核"
    style = "met" if result == "已修复" else "left" if done else "muted"
    link = quote(sheet + "#" + key, safe="/#")
    value = (f'<a class="matrix-cell" href="{link}"><b class="{style}">{result} · {label}</b>'
             f'<small>{h(hint or "人工复验")}</small></a>')
    flags = set()
    if not done:
        flags.add("pending")
    if not hint or any(tag in hint for tag in ("缺少", "条件不同", "预期变化")):
        flags.add("uncertain")
    if "可能修复" in hint:
        flags.add("check")
    return value, {"发现分": found, "最终状态": result, "回放提示": hint}, flags


def panel_page(meta, runs, rows, incomplete):
    mode = "引用各场景最近的存档" if meta["saved"] else "定稿与各轮按同一范围重新执行"
    links = '<a href="matrix.csv">裁定表</a>'
    if meta["observations"]:
        links += '<a href="observations.csv">逐项证据</a>'
    extra = ""
    if incomplete:
        extra = '<p class="left">本次有套件执行中断，需对照批次日志查明缺失的证据。</p>'
    title = "跨轮复验" if len(runs) > 1 else "定向复验"
    head = f"""<div class="headline"><div><h1>{title}</h1>
<p class="muted">台账第 {meta["catalog"]} 版 · {len(meta["keys"])} 个问题 · {len(runs)} 轮<br>{mode}</p></div>
<div class="links">{links}</div></div>{extra}
<p>上行是导出时的人工裁定，下行是回放对照。点击单元格进入对应轮次的复核表。导入新判后可用同一组问题加 --saved 查看更新后的结果。</p>
<section><div class="sheet-heading"><h2>同一根因的复核进度</h2>
<div class="tools"><input id="issue-query" type="search" aria-label="检索问题" placeholder="问题号、标题或模块">
<select id="issue-state" aria-label="按复核进度筛选">
<option value="">全部问题</option><option value="pending">尚未评完</option>
<option value="check">回放提示可能修复</option><option value="uncertain">证据待补或需人工复验</option>
</select><span>当前 <b id="visible">{len(rows)}</b> 项</span></div></div>"""
    headers = [run if meta["blind"] else f"{run} · {info['model']}" for run, info in runs.items()]
    grid = table(("问题号", "问题与模块", *headers), rows, attrs='id="issues" data-matrix')
    return wrapped(title, head + grid + "</section>", meta["created"])


def execute(db, office, args, selected, jobs, show):
    runs = participants(db, args)
    code, batches = 0, {}
    if not args.saved and jobs:
        code, batches = paired_batches(db, office, args, jobs, runs, show)
    folder = office.results / "rechecks" / stamp()
    meta = {"created": moment(), "catalog": edition(db), "keys": selected, "blind": args.blind,
            "saved": not bool(batches), "rounds": {}, "reference_executions": batches.get("", [])}
    totals, trace, sheets = {}, [], {}
    for run in runs:
        data = selected_data(office, run, selected, batches)
        trace.extend({"轮次": run, **entry} for entry in data)
        material = evidence.review_material(office, run, compared=data)
        sheet, count = review.export(db, office, run, targets=selected, blind=args.blind, **material)
        path = (sheet / "review.html").relative_to(office.results).as_posix()
        meta["rounds"][run] = {"sheet": path, "active": count, "executions": batches.get(run, []),
                               "reference": sorted({r["基线批次"] for r in data if r["基线批次"]}),
                               "submission": sorted({r["模型批次"] for r in data if r["模型批次"]})}
        sheets[run] = "../../" + path
        totals[run] = (review.list_reviews(db, run), material["hints"])
    items = {x["id"]: x for x in catalog.fetch(db) if x["id"] in selected}
    flat, rows = [], []
    for key in selected:
        item = items[key]
        record = {"问题号": key, "模块": item["_module"], "问题": item["title"],
                  "台账状态": catalog.STATUS[item["status"]]}
        cells, state = [], set()
        for run, (judgments, hints) in totals.items():
            value, fields, flags = cell(sheets[run], item, judgments.get(key), hints.get(key, ""))
            cells.append(value)
            record.update({run + " " + k: v for k, v in fields.items()})
            state.update(flags)
        label = h(item["title"]) + "<br><small>" + h(item["_module"]) + "</small>"
        rows.append(tr(h(key), label, *cells, nowrap=(0,), stretch=(1,),
                       attrs=f'data-states="{" ".join(sorted(state))}"'))
        flat.append(record)
    meta["observations"] = len(trace)
    fields = dict.fromkeys(name for row in flat for name in row)
    write_sheet(folder / "matrix.csv", fields, flat)
    if trace:
        write_sheet(folder / "observations.csv", trace[0].keys(), trace)
    write_json(folder / "summary.json", meta)
    write_text(folder / "index.html", panel_page(meta, runs, rows, code))
    print(folder / "index.html", f"{len(runs)} 轮，{len(selected)} 个问题，{len(trace)} 处观察", sep="\n")
    return code
