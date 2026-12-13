"""一条命令对应一次人工操作。"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sqlite3
import sys

from . import catalog, evidence, replay, review, rounds, scoring
from .office import Office, get_run, stamp, write_sheet
from .scenarios import SCENARIOS
from .station import CLOCK
from .verification import SOURCES


def describe(data):
    print(json.dumps(data, ensure_ascii=False, indent=2))


def root_arg(parser):
    switch = parser.add_mutually_exclusive_group()
    switch.add_argument("--round", help="登记过的模型轮次号")
    switch.add_argument("--reference", action="store_true", help="定稿基线")
    switch.add_argument("--project", type=Path, help="工程目录，结果留在出题方的 lab")
    parser.add_argument("--label", default="", help="本次业务条件说明")
    return switch


def journey_settings(p, *, allow_local=True):
    p.add_argument("--profile", choices=("sample", "full"), default="sample")
    if allow_local:
        p.add_argument("--local-only", action="store_true", help="启动仅门店模式，供早代流程复核")
    p.add_argument("--port", type=int, default=0, help="独立启动端口，默认自动分配")
    p.add_argument("--clock", default=CLOCK, help="业务时钟起点")
    p.add_argument("--timeout", default=60.0, type=float, help="单次 HTTP 请求等待秒数")
    p.add_argument("--startup", type=int, help="等待服务就绪的秒数")


def metadata(parser):
    parser.add_argument("--model", help="参测模型名称")
    parser.add_argument("--conditions", help="工具、预算与权限条件")
    parser.add_argument("--seconds", dest="run_seconds", type=int, help="实际耗时（秒）")
    parser.add_argument("--tokens", type=int, help="实际计费 Token")
    parser.add_argument("--cost", help="实际费用")
    parser.add_argument("--currency", help="费用币种")
    parser.add_argument("--compliance", choices=rounds.DECISIONS, help="合规判定")
    parser.add_argument("--ruling", help="判定依据")
    parser.add_argument("--note", help="补充记录")
    parser.add_argument("--reviewer", default="人工")


def build(default_home):
    cmd = argparse.ArgumentParser(
        description="澄屿业务裁判工作台",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""工作顺序
  sync → verify --reference → prepare → response → verify --round → apply → meta → report → rank
  运行手册见 Judge/README.md。所有评审资料保留在出题端。""",
    )
    cmd.add_argument("--home", type=Path, default=default_home, help="含 Examiner、Results 的评测根目录")
    sub = cmd.add_subparsers(title="操作", dest="action", required=True)
    p = sub.add_parser("sync", help="合并作者台账")
    p.add_argument("--note", default="")
    p = sub.add_parser("status", help="台账总体分布")
    p.add_argument("--json", action="store_true", help="完整分类和关联记录")
    p = sub.add_parser("issues", help="按类型、模块、难度或关键字查找问题")
    p.add_argument("--status", choices=list(catalog.STATUS), default="")
    p.add_argument("--source", choices=catalog.AUTHORS, default="")
    p.add_argument("--gen", type=int, help="首次引入的代数")
    p.add_argument("--origin", choices=catalog.ORIGIN, default="", help="主动埋入、自然形成或测评补录")
    p.add_argument("--module", default="")
    p.add_argument("--category", default="")
    p.add_argument("--level", default="", help="P0、D5 或 F3 等")
    p.add_argument("--find", default="")
    p.add_argument("--full", action="store_true")
    p = sub.add_parser("history", help="问题内容的修订历史")
    p.add_argument("id")
    p = sub.add_parser("export", help="导出 CSV、JSONL 与统计摘要")
    p.add_argument("--out", type=Path)
    p = sub.add_parser("candidates", help="汇集待核补录事项，生成跨轮对照表和问题草稿")
    p.add_argument("--round", help="仅整理指定轮次")
    p = sub.add_parser("admit", help="补录已在原始定稿确认的新发现")
    p.add_argument("path", type=Path, help="单个问题对象的 JSON 文件")
    p.add_argument("--note", default="", help="复核证据及首次发现来源")
    sub.add_parser("desk", help="生成或刷新本机评测工作台，汇总台账、轮次和最近资料")
    sub.add_parser("prompt", help="输出统一提示词")
    sub.add_parser("rounds", help="列出所有轮次")
    p = sub.add_parser("prepare", help="从最终定稿发放新工作区")
    p.add_argument("id")
    p.add_argument("--model", required=True)
    p.add_argument("--workspace", type=Path, required=True, help="新的、只含本轮公开工程的目录")
    p.add_argument("--source", type=Path, help="默认 Distribution/ChengyuEnterprise")
    p.add_argument("--attach", action="store_true", help="已经独立发题，仅登记既有工作区")
    p.add_argument("--conditions", default="")
    p = sub.add_parser("meta", help="记录轮次条件、资源消耗及合规裁定")
    p.add_argument("id")
    metadata(p)
    p = sub.add_parser("response", help="保存模型原始答复及发现清单")
    p.add_argument("id")
    p.add_argument("files", nargs="+", type=Path)
    p = sub.add_parser("compare", help="对照成稿与分发版的文件增删改")
    p.add_argument("id")
    p.add_argument("--show", nargs="+", help="只在终端显示指定相对路径的文本差异")
    p = sub.add_parser("build", help="通过交卷的统一入口重建，保留编译日志")
    p.add_argument("id")
    p.add_argument("--component", choices=("Native", "Java", "Forms", "Frontend"), help="默认完整构建")
    p.add_argument("--incremental", action="store_true", help="将 -Incremental 传给交卷构建入口")
    p = sub.add_parser("rebuild-diff", help="对照交卷重建前后的两次验收结果")
    p.add_argument("id")
    p.add_argument("--before", help="前一次覆盖目录名或回放批次名")
    p.add_argument("--after", help="后一次覆盖目录名或回放批次名")
    sub.add_parser("scenarios", help="列出可执行的业务场景和分组")
    p = sub.add_parser("replay", help="按业务操作顺序回放经营活动")
    p.add_argument("cases", nargs="*", help="多个场景名或分组名；默认 lookup")
    root_arg(p)
    p.add_argument("--url", default="", help="连接已经启动的专用站点，不负责关停")
    p.add_argument("--gen", type=int, default=9, help="回放截至第几代的功能")
    journey_settings(p)
    p = sub.add_parser("verify", help="统一回放并输出本次覆盖页，轮次另附证据对照和复核表")
    p.add_argument("--blind", action="store_true", help="生成匿名复核页，保留轮次代号")
    root_arg(p)
    p.add_argument("--sources", nargs="+", choices=SOURCES, default=SOURCES, help="限定来源，默认运行全部")
    selection = p.add_mutually_exclusive_group()
    selection.add_argument("--pair", action="store_true", help="验收模型时在相同条件下重新执行定稿")
    selection.add_argument("--baseline", help="验收模型时指定定稿 coverage 的目录名")
    journey_settings(p, allow_local=False)
    p = sub.add_parser("recheck", help="按台账号执行针对性复验")
    p.add_argument("ids", nargs="+", help="一个或多个台账号")
    targets = root_arg(p)
    targets.add_argument("--rounds", nargs="+", help="同一组问题对照多个轮次，定稿统一执行一次")
    targets.add_argument("--all-rounds", action="store_true", help="复验所有已登记的轮次")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--pair", action="store_true", help="指定轮次时先重放同一范围的定稿")
    mode.add_argument("--saved", action="store_true", help="使用现有证据生成定向复核表")
    p.add_argument("--blind", action="store_true", help="按轮次号生成匿名复核页")
    p.add_argument("--related", action="store_true", help="带上与所选问题直接关联的记录")
    p.add_argument("--cross", action="store_true", help="带上定稿中已关联的跨模块经营场景")
    journey_settings(p)
    p = sub.add_parser("suite", help="运行原生、核心或前端作者套件")
    p.add_argument("suite", choices=["core", "native", "applications"])
    root_arg(p)
    p.add_argument("--url", default="", help="将现有站点地址转交作者套件")
    p.add_argument("--gen", type=int, help="作者套件的单代回放")
    p.add_argument("--only", nargs="+", help="原生或前端套件的指定问题 ID")
    p.add_argument("--story", help="核心套件的单个业务故事")
    p = sub.add_parser("collect", help="接收独立工具已输出的 JSONL 观察记录")
    p.add_argument("suite", choices=["core", "native", "applications", "journey", "additional"])
    p.add_argument("path", type=Path)
    root_arg(p)
    p = sub.add_parser("coverage", help="核对按根因去重的回放覆盖情况，默认定稿")
    group = p.add_mutually_exclusive_group()
    group.add_argument("--round", help="指定模型轮次号")
    group.add_argument("--lab", action="store_true", help="开发联调实测")
    group.add_argument("--reference", action="store_true", help="定稿实测")
    p.add_argument("--batch", nargs="+", default=[], help="只采用指定的证据批次目录名")
    p = sub.add_parser("evidence", help="导出模型与定稿的同项证据对照")
    p.add_argument("id")
    p = sub.add_parser("sheet", help="导出人工复核工作表")
    p.add_argument("--blind", action="store_true", help="生成匿名复核页，保留轮次代号")
    p.add_argument("id")
    p.add_argument("--pending", action="store_true", help="只导出未评或基线变更的项")
    p.add_argument("--module", default="", help="按模块分工时指定")
    p = sub.add_parser("apply", help="导入复核页导出的 JSON 文件或 CSV 工作表目录")
    p.add_argument("--prefer-sheet", action="store_true", help="同一条裁定存在分歧时采用本次提交")
    p.add_argument("id")
    p.add_argument("folder", type=Path)
    p.add_argument("--reviewer", default="人工")
    p = sub.add_parser("audit", help="导出人工作业与改判记录")
    p.add_argument("id")
    p = sub.add_parser("score", help="按当前台账即时计算技术分")
    p.add_argument("id")
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("report", help="输出本轮离线 HTML、JSON、CSV 报告")
    p.add_argument("id")
    sub.add_parser("rank", help="统一分母重算全部轮次与专项排名")
    return cmd


def batch_message(batch):
    print(batch.folder)
    print(batch.summary())
    if batch.meta["counts"].get("error"):
        for row in batch.rows:
            if row["status"] == "error":
                print(row["scenario"], row["detail"] or row["actual"])
        return 1
    return 0


def run(db, office, a):
    action = a.action
    if action == "sync":
        info = catalog.sync(db, office, a.note)
        print(f"本次新增 {info['added']} 项，合计变更 {info['changed']} 项")
        if info["missing"]:
            print("源文件已缺少下列编号，保留原判，请核实退役状态", " ".join(info["missing"]))
        if info["stale_reviews"]:
            print("如下问题的判定依据有变动，按新口径复核", " ".join(info["stale_reviews"]))
        print(catalog.text_status(catalog.report(db), compact=True))
    elif action == "desk":
        from . import desk
        print(desk.export(db, office))
    elif action == "status":
        state = catalog.report(db)
        if a.json:
            describe(state)
        else:
            print(catalog.text_status(state, compact=True))
    elif action == "issues":
        chosen = list(catalog.fetch(db, status=a.status, source=a.source, module=a.module,
                                    category=a.category, level=a.level, find=a.find,
                                    gen=a.gen, origin=a.origin))
        if a.full:
            describe(chosen)
        else:
            for x in chosen:
                print(x["id"], x["severity"], x["discovery"], x["repair"],
                      catalog.STATUS[x["status"]], x["module"], x["title"])
            print(f"共 {len(chosen)} 项")
    elif action == "history":
        describe(catalog.history(db, a.id))
    elif action == "export":
        dest = a.out or office.catalog / "export"
        catalog.export(db, dest)
        print(dest)
    elif action == "candidates":
        folder, count = review.candidates(db, office, a.round)
        if count:
            print(folder / "candidates.csv", f"共 {count} 条待核补录", sep="\n")
        else:
            print("当前没有待核补录事项")
    elif action == "admit":
        describe(catalog.nominate(db, office, a.path, a.note))
    elif action == "rounds":
        for row in db.execute("SELECT id,model,workspace,compliance FROM rounds ORDER BY created_at,id"):
            print(row["id"], row["model"], rounds.DECISIONS[row["compliance"]], row["workspace"])
    elif action == "prepare":
        run = rounds.create(db, office, a.id, a.model, a.workspace, a.conditions,
                            source=a.source, attach=a.attach)
        print(run["workspace"], office.run_dir(a.id) / "prompt.txt",
              office.run_dir(a.id) / "workspace.ps1", sep="\n")
    elif action == "meta":
        describe(rounds.update(db, a.id, vars(a), a.reviewer))
    elif action == "response":
        print(rounds.attach_report(db, office, a.id, a.files))
    elif action == "compare":
        if a.show:
            for line in rounds.preview(db, a.id, a.show):
                print(line)
            return 0
        folder, summary = rounds.comparison(db, office, a.id)
        print(folder / "index.html")
        describe(summary)
    elif action == "rebuild-diff":
        from . import rebuild
        folder, counts = rebuild.report(db, office, a.id, before=a.before, after=a.after)
        print(folder / "index.html")
        describe(counts)
    elif action == "build":
        folder, code = rounds.build(db, office, a.id, a.component, incremental=a.incremental)
        print(folder / "build.log")
        print("构建完成" if code == 0 else f"构建退出码 {code}")
        return int(code != 0)
    elif action in {"replay", "suite", "collect"}:
        if action == "replay":
            batch = replay.run_set(db, office, a)
        elif action == "suite":
            a.options = []
            if a.gen is not None:
                a.options.extend(["--generation" if a.suite == "native" else "--gen", str(a.gen)])
            if a.only:
                a.options.extend(["--id", *a.only])
            if a.story:
                a.options.extend(["--story", a.story])
            batch = replay.external(db, office, a)
        else:
            batch = replay.collect(db, office, a)
        return batch_message(batch)
    elif action == "verify":
        from .verification import execute
        return execute(db, office, a, batch_message)
    elif action == "recheck":
        from . import recheck
        selected, manual, jobs = recheck.plan(db, office, a)
        print("复核对象", "、".join(selected))
        for item in manual:
            print("人工复核", item["id"], item["title"], item["steps"], item["expected"], sep="\n")
        if a.all_rounds or a.rounds or a.saved or (a.blind and a.round):
            from . import panel
            return panel.execute(db, office, a, selected, jobs, batch_message)
        code = 0
        for batch in recheck.batches(db, office, a, jobs):
            code = max(code, batch_message(batch))
        if a.pair and a.round and jobs:
            path, summary = evidence.comparison_report(office, a.round)
            print(path)
            describe(summary)
        return code
    elif action == "coverage":
        from .coverage import coverage
        folder, summary = coverage(db, office, run_id=a.round, lab=a.lab, batches=a.batch)
        print(folder, summary, sep="\n")
    elif action == "evidence":
        get_run(db, a.id)
        path, summary = evidence.comparison_report(office, a.id)
        print(path)
        describe(summary)
    elif action == "sheet":
        folder, count = review.export(db, office, a.id, pending=a.pending, module=a.module, blind=a.blind,
                                      **evidence.review_material(office, a.id))
        print(folder)
        print(f"共 {count} 项")
    elif action == "apply":
        main, extra, conflicts = review.apply(db, a.id, a.folder, a.reviewer, prefer_sheet=a.prefer_sheet)
        print(f"复核表更新 {main} 项，附表更新 {extra} 项")
        if conflicts:
            path = office.run_dir(a.id) / "conflicts" / (stamp() + ".csv")
            write_sheet(path, conflicts[0].keys(), conflicts)
            print(f"另有 {len({r['编号'] for r in conflicts})} 项裁定存在分歧，已保留当前总账。")
            print("核对差异后用新复核表改判，或用 --prefer-sheet 采纳本次提交中的全部分歧项。")
            print(path)
        print(scoring.headline(scoring.summarize(db, a.id)))
    elif action == "audit":
        get_run(db, a.id)
        path = office.run_dir(a.id) / "decisions.csv"
        keys = ("seq", "time", "action", "round_id", "subject", "reviewer", "before_json", "after_json")
        write_sheet(path, keys, rounds.logs(db, a.id))
        print(path)
    elif action == "score":
        data = scoring.summarize(db, a.id)
        if a.json:
            describe(data)
        else:
            print(scoring.headline(data))
    elif action == "report":
        from .reports import single
        data = scoring.summarize(db, a.id)
        print(scoring.headline(data))
        print(single(office, data))
    elif action == "rank":
        from .reports import ranking
        details = {}
        board = scoring.ranking(db, details)
        for row in board:
            print(row["rank"] or "—", row["round"], row["model"], row["score"], row["state"])
        if board:
            print(ranking(office, board, details))
        else:
            print("尚未登记参测轮次")
    return 0


def main(default_home, argv=None):
    parser = build(default_home)
    a = parser.parse_args(argv)
    if a.action == "prompt":
        print(rounds.PROMPT)
        return 0
    if a.action == "scenarios":
        for item in sorted(SCENARIOS.values(), key=lambda case: case.generation):
            print(f"{item.name:<23} {item.group:<12} 第{item.generation}代  {item.title}")
        return 0
    office = Office(a.home.resolve())
    db = office.connect()
    try:
        return run(db, office, a)
    except (ValueError, OSError, sqlite3.Error, KeyError) as error:
        print(f"操作未完成。{error}", file=sys.stderr)
        return 2
    finally:
        db.close()
