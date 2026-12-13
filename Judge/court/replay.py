"""按真实用户旅程启动、回放和收集证据。"""

from __future__ import annotations

import subprocess
import sys
import traceback
from pathlib import Path

from .evidence import Batch
from .office import get_run
from .scenarios import SCENARIOS, Visit
from .station import Station, runtime_env
from . import supply, accounts, customer, branches, handovers, interstore, fulfillment, commerce, jobs, delivery, shopper, regional, money, sales_reports, joint, filing, publishing, concourse, rails, timeclock, workbooks, receiving, briefing, merchandise


def select(names, gen=9):
    names = [s.strip() for chunk in names for s in chunk.split(",") if s.strip()]
    if not names:
        names = ["lookup"]
    valid = set(SCENARIOS) | {s.group for s in SCENARIOS.values()} | {"all"}
    unknown = set(names) - valid
    if unknown:
        raise ValueError("没有这些场景或分组：" + "、".join(sorted(unknown)))
    result = [s for s in SCENARIOS.values() if s.generation <= gen
              and ("all" in names or s.name in names or s.group in names)]
    if not result:
        raise ValueError("该代没有所选场景")
    # 旧报价会占去当日下一张线上单号。其他线上订单先完成，再做跨日结算。
    stages = {"basket-update": 1, "suspended-refund": 2, "refill-closed-month": 3, "daily-register": 4}
    return sorted(result, key=lambda case: (stages.get(case.name, 0), case.generation))


def project_dir(db, office, args):
    if args.round:
        return Path(get_run(db, args.round)["workspace"])
    if args.reference:
        return office.distribution
    if args.project:
        return args.project
    return None


def run_set(db, office, args):
    tests = select(args.cases, args.gen)
    project = project_dir(db, office, args)
    if not project and not args.url:
        raise ValueError("请选择 --reference、--round、--project 或已在运行的 --url")
    batch = Batch(office, "journey", run_id=args.round, reference=args.reference, label=args.label)
    batch.meta.update({"scenarios": [test.name for test in tests], "profile": args.profile,
                       "project": str(project or ""), "clock": args.clock, "local_only": args.local_only})
    station = Station(office, batch.folder, project=project, url=args.url, profile=args.profile,
                      port=args.port, clock=args.clock, timeout=args.timeout, startup=args.startup,
                      local_only=args.local_only,
                      development=bool(args.project) and project.resolve() != office.distribution.resolve())
    batch.meta["toolchain"] = station.env["CHENGYU_TOOLS"]
    batch.meta["url"] = station.url
    batch.meta["managed"] = station.managed
    batch.meta["startups"] = station.startups
    if station.managed:
        print(f"{station.profile} 账套启动，进度见 {batch.folder / 'station-output.log'}", flush=True)
    try:
        status = station.begin()
        if station.managed:
            print(f"站点就绪，开站 {station.startups[0]['seconds']} 秒，共 {len(tests)} 个经营场景", flush=True)
        batch.meta["initial"] = {"company": status["company"], "version": status["version"],
                                 "business_date": status["business_date"]}
        resume = False
        for index, test in enumerate(tests, 1):
            if resume:
                print(f"上项中断，现场已保留。下一项 {test.name} 使用新账套。", flush=True)
                station.shutdown()
                station.data = batch.folder / f"business-data-{index:02}"
                station.clock = args.clock
                batch.meta.setdefault("new_data_at", {})[test.name] = station.data.name
                station.begin()
                resume = False
            if index == 1 or test.generation != tests[index - 2].generation:
                print(f"[{index}/{len(tests)}] {test.title}", flush=True)
            if test.controlled and not station.managed:
                batch.add({"scenario": test.name, "status": "skip",
                           "detail": "该场景需要自行启动并切换同一站点"})
                continue
            visit = Visit(station, test, batch.add)
            try:
                test.exercise(visit)
            except Exception as e:
                batch.error(test.name, f"{type(e).__name__} {e}")
                append_trace(batch)
                # 已开班、未交班的交易会让后续柜台全部报错。保留现场，换用独立账套继续。
                resume = station.managed
    except Exception as e:
        batch.error("站点启动", str(e))
        append_trace(batch)
    finally:
        try:
            station.shutdown()
        except Exception as e:
            batch.error("站点关闭", str(e))
            append_trace(batch)
        batch.finish()
    return batch


def append_trace(batch):
    with (batch.folder / "replay.log").open("a", encoding="utf-8") as log:
        traceback.print_exc(file=log)


def external(db, office, args):
    project = project_dir(db, office, args)
    if not project:
        raise ValueError("请指定 --reference、--round 或 --project")
    driver = office.examiner / args.suite / "replay.py"
    batch = Batch(office, args.suite, run_id=args.round, reference=args.reference, label=args.label)
    target = batch.folder / "author.jsonl"
    cmd = [sys.executable, "-B", str(driver), "--project", str(project.resolve()),
           "--jsonl", str(target)]
    if args.url:
        cmd += ["--base-url", args.url]
    if args.options:
        cmd += args.options
    batch.meta.update({"command": cmd, "project": str(project)})
    env = runtime_env(office, development=bool(args.project) and project.resolve() != office.distribution.resolve())
    batch.meta["toolchain"] = env["CHENGYU_TOOLS"]
    env["TMP"] = env["TEMP"] = env["TMPDIR"] = str(batch.folder)
    env["CHENGYU_REPLAY_ROOT"] = str(batch.folder / "author-data")
    print(f"{args.suite} 回放进度见 {batch.folder / 'runner.log'}", flush=True)
    with (batch.folder / "runner.log").open("w", encoding="utf-8") as log:
        job = subprocess.run(cmd, cwd=batch.folder, env=env,
                             stdout=log, stderr=subprocess.STDOUT,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    batch.meta.update({"exit_code": job.returncode})
    if target.is_file():
        batch.import_lines(target)
    if not batch.rows or job.returncode not in (0, 1):
        batch.error(args.suite, f"套件退出码 {job.returncode}，见 runner.log")
    return batch.finish()


def collect(db, office, args):
    if args.round:
        get_run(db, args.round)
    batch = Batch(office, args.suite, run_id=args.round, reference=args.reference, label=args.label)
    batch.meta.update({"original": str(args.path.resolve())})
    batch.import_lines(args.path)
    return batch.finish()
