"""联营柜迁移作业台。制卷、开卷、转录、签收和移交。"""

from __future__ import annotations

import argparse
import base64
import json
from pathlib import Path
import sys
import sqlite3

from foundation.abi import RegisterError
from tools.native.counter_files import delimited, select
from .cutover import migrate_counters
from .folder import Folder, compile_folder, local_folder
from .migration_report import activation_forms


DEFAULT_BOOK = Path(__file__).resolve().parents[3] / "tools/native/examples/transfer-round.json"
FILTER = ("reference", "branches", "links", "keep_unlisted", "edition")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def dump(result, choice):
    value = select(result, choice) if choice else result
    print(json.dumps(value, ensure_ascii=False, indent=2))


def make_roll(args):
    if args.directory:
        data = local_folder(
            str(args.directory), args.machine, args.reference, args.day,
            station=args.station, selection=args.select,
        )
    else:
        source = read_json(args.input)
        document = source["folders"][args.index - 1] if "folders" in source else source
        data = compile_folder(
            document["machine"], document["reference"], document["day"], document["documents"],
        )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(base64.b64decode(data.pop("data")))
    return {"path": str(args.output), **data}


def read_roll(args):
    container = Folder.open(args.file.read_bytes())
    if not args.output and not args.details:
        return container.list()
    result = container.unpack(args.select, originals=bool(args.output))
    if args.output:
        args.output.mkdir(parents=True, exist_ok=True)
        for item in result["documents"]:
            if "text" not in item:
                continue
            filename = f"{item['sequence']:04d}.dps"
            data = item.pop("text").encode("gb18030")
            (args.output / filename).write_bytes(data)
            item["file"] = filename
        contents = [
            {key: value for key, value in item.items() if key not in ("totals", "rows")}
            for item in result["documents"]
        ]
        (args.output / "移交目录.csv").write_bytes(delimited(contents).encode("utf-8-sig"))
    return result


def settings(args):
    params = read_json(args.book)
    options = {name: params[name] for name in FILTER if name in params}
    if args.label:
        options["reference"] = args.label
    options["ledger"] = str(args.ledger)
    if args.through:
        options["through"] = args.through
    return options


def import_rolls(args):
    options = settings(args)
    packets = []
    for path in args.files:
        raw = path.read_bytes()
        packets.append({"source": path.name, "data": base64.b64encode(raw).decode("ascii")})
    args.ledger.parent.mkdir(parents=True, exist_ok=True)
    return migrate_counters(**options, folders=packets, operator=args.clerk, approve=args.approve)


def change_entries(args):
    options = settings(args)
    if args.actions:
        values = read_json(args.actions)
        journal = values["actions"] if isinstance(values, dict) else values
    else:
        journal = [{
            "action": args.action, "operator": args.clerk, "day": args.day,
            "ref": args.ref, "revision": args.revision, "machine": args.machine,
            "parcel": args.parcel, "note": args.note, "status": args.status,
        }]
    return migrate_counters(**options, actions=journal)


def print_output(report, directory):
    directory.mkdir(parents=True, exist_ok=True)
    documents = []
    for number, item in enumerate(report["reports"], 1):
        name = f"柜组{number:04d}.dps"
        (directory / name).write_bytes(item["text"].encode(item["encoding"]))
        documents.append({
            "文件": name, "单号": item["ref"], "门店": item["store"], "营业日": item["business_day"],
            "行数": item["count"], "净销分": item["totals"]["net"],
        })
    for filename, rows in (
        ("交接目录", documents), ("移交明细", report["postings"]), ("原单", report["documents"]),
        ("待复核", report["review"]), ("核对", report["checks"]), ("动作", report["journal"]),
        ("批次", report["batches"]), ("计费调整", report["reassessment"]),
    ):
        if rows:
            (directory / (filename + ".csv")).write_bytes(delimited(rows).encode("utf-8-sig"))
    pages = []
    for sheet in activation_forms(report)["forms"]:
        for page in sheet["pages"]:
            pages.append("\r\n".join(page["rows"]) + "\r\n")
    if pages:
        (directory / "联营柜接续明细.prn").write_bytes("\f".join(pages).encode("gb18030"))
    return documents


def inspect_entries(args):
    report = migrate_counters(**settings(args))
    if args.output:
        report["files"] = print_output(report, args.output)
    return report


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    tasks = parser.add_subparsers(required=True)
    prepare = tasks.add_parser("pack", help="将单据或门店日报目录制成一份卷册")
    prepare.set_defaults(handler=make_roll, field="index")
    source = prepare.add_mutually_exclusive_group(required=True)
    source.add_argument("--input", type=Path, help="制卷工作表或完整交接批次")
    source.add_argument("--directory", type=Path, help="营业日报目录，文件名为原单号")
    prepare.add_argument("--index", type=int, default=1, help="从交接批次选择第几卷")
    prepare.add_argument("--machine", default="", help="制卷单位机号")
    prepare.add_argument("--reference", default="", help="卷册号")
    prepare.add_argument("--day", default="", help="制卷日期")
    prepare.add_argument("--station", choices=["counter", "hub"], default="counter")
    prepare.add_argument("--select", nargs="+", help="制卷时选择的文件名")
    prepare.add_argument("-o", "--output", type=Path, required=True, help="DPB 文件名")
    examine = tasks.add_parser("open", help="开卷查看明细或取回原单")
    examine.set_defaults(handler=read_roll, field="")
    examine.add_argument("file", type=Path)
    examine.add_argument("--select", nargs="+", help="要取回的原单号")
    examine.add_argument("--details", action="store_true", help="逐一解开柜台内页")
    examine.add_argument("-o", "--output", type=Path, help="存放原始日报")
    shared = argparse.ArgumentParser(add_help=False)
    shared.add_argument("ledger", type=Path, help="本机登记簿文件")
    shared.add_argument("--book", type=Path, default=DEFAULT_BOOK, help="门店和柜号对照表")
    shared.add_argument("--label", default="", help="发单批次号")
    shared.add_argument("--through", default="", help="本次操作截止日")
    accept = tasks.add_parser("receive", parents=[shared], help="接收卷册并登记")
    accept.set_defaults(handler=import_rolls, field="received")
    accept.add_argument("files", type=Path, nargs="+", help="一份或多份卷册")
    accept.add_argument("--clerk", required=True, help="经办人")
    accept.add_argument("--approve", action="store_true", help="完成转录即签收")
    change = tasks.add_parser("apply", parents=[shared], help="核准、暂缓、解冻和退回原件")
    change.set_defaults(handler=change_entries, field="performed")
    source = change.add_mutually_exclusive_group(required=True)
    source.add_argument("--actions", type=Path, help="动作清单或联合交接表")
    source.add_argument(
        "--action", choices=["approve", "hold", "release", "cancel", "correct", "undo", "note"],
    )
    change.add_argument("--day", default="", help="操作日期")
    change.add_argument("--clerk", default="", help="操作人")
    change.add_argument("--ref", default="", help="原单号码")
    change.add_argument("--revision", type=int, default=0, help="修订号")
    change.add_argument("--machine", default="", help="机号")
    change.add_argument("--parcel", default="", help="卷号")
    change.add_argument("--status", default="", help="选择当前状态")
    change.add_argument("--note", default="", help="核准意见")
    report = tasks.add_parser("list", parents=[shared], help="查看已登记批次并输出新柜日报")
    report.set_defaults(handler=inspect_entries, field="batches")
    report.add_argument("-o", "--output", type=Path, help="接续明细和日报目录")
    for task in (prepare, examine, accept, change, report):
        task.add_argument("--pick", help="输出指定字段")
    options = parser.parse_args()
    if options.handler == make_roll and options.directory:
        if not options.machine or not options.reference or not options.day:
            prepare.error("按目录制卷时请填写 --machine、--reference 和 --day")
    if options.handler in (inspect_entries, change_entries) and not options.ledger.is_file():
        parser.error("请先用 receive 登记这份卷册")
    if options.handler == change_entries and options.action and (not options.clerk or not options.day):
        change.error("单笔核准请填写 --day 和 --clerk")
    return options


def main():
    args = arguments()
    try:
        result = args.handler(args)
        dump(result, args.field if args.pick is None else args.pick)
        return 0
    except (ValueError, RegisterError, OSError, KeyError, IndexError, sqlite3.Error) as error:
        print(f"交接台未受理本批记录。{error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
