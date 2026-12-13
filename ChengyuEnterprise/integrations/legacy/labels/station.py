"""LP 签纸工作站。接收印签室文件、回读签样和交接巡架记录。"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sqlite3
import sys

from foundation.abi import RegisterError
from tools.native.counter_files import delimited, select

from .counter import SignBook, active_cards
from .field_unit import field_import, from_bytes, read_events
from .program import receive_program
from .proof import page_proofs, proof_book, proof
from .stock import replacement
from .workshop import label_shift


def read_object(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def save_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def save_table(directory, stem, rows, fields=None):
    path = directory / (stem + ".csv")
    labels = fields.split() if fields else None
    path.write_bytes(delimited(rows, fields=labels).encode("utf-8-sig"))
    return {"file": path.name, "rows": len(rows)}


def show(value, pick):
    print(json.dumps(select(value, pick) if pick else value, ensure_ascii=False, indent=2))


def incoming(args):
    source = args.source
    if source.is_dir():
        source = source / "业务全表.json"
    report = read_object(source)
    if "sources" in report:
        report = label_shift(**report)
    args.book.parent.mkdir(parents=True, exist_ok=True)
    with SignBook(str(args.book)) as book:
        entry = book.dispatch(report, args.operator, args.note)
        files = []
        if args.fields:
            args.fields.mkdir(parents=True, exist_ok=True)
            serial = entry["dispatch"]["reference"]
            signs = book.balance({"reference": serial})
            rows = []
            for item in signs:
                if item["template"] in args.template:
                    rows.append({
                        "serial": item["serial"], "store": item["store"], "shelf": item["shelf"],
                        "sku": item["sku"], "name": item["name"], "barcode": item["barcode"],
                        "price": item["price"] if not args.blind else "", "currency": item["currency"],
                        "action": "", "at": "", "operator": item["assigned"], "previous": "",
                        "witness": "", "note": "",
                    })
            files.append(save_table(
                args.fields, "巡架工作表", rows,
                "serial=签号 at=扫描时间 operator=经办人 action=操作 store=门店 shelf=货架 "
                "barcode=条码 sku=货号 name=商品 price=核对价 currency=币种 previous=已撤签号 witness=交接人 note=附注",
            ))
            for number, program in enumerate(book.files(serial), 1):
                filename = f"印签{number:02d}.lpr"
                (args.fields / filename).write_bytes(program["content"])
                files.append({"file": filename, "station": program["station"], "rows": program["records"]})
    result = {**entry, "output": files}
    return result


def receive_actions(args):
    with SignBook(str(args.book)) as book:
        received = []
        for path in args.files:
            kind = path.suffix.lower()
            if kind == ".lyd":
                sheet = from_bytes(path.read_bytes(), args.encoding or "")
            elif kind == ".csv":
                file = field_import(
                    path.read_text(encoding=args.encoding or "utf-8-sig"),
                    args.terminal, path.stem,
                )
                sheet = read_events(file["text"])
            else:
                content = read_object(path)
                sheet = read_events(content["text"]) if "text" in content else content
            received.append(book.receive(sheet))
        inventory = book.inventory()
        return {"received": received, "unfiled": inventory["unfiled"], "uploads": inventory["uploads"]}


def to_terminal(args):
    package = field_import(
        args.csv.read_text(encoding=args.encoding), args.terminal, args.manifest,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(package.pop("text").encode(package["encoding"]))
    return {**package, "file": str(args.output)}


def inspection(args):
    with SignBook(str(args.book)) as book:
        return book.inventory()


def trace(args):
    with SignBook(str(args.book)) as book:
        return book.trace(args.serial)


def selection(args):
    names = ("store", "reference", "zone", "shelf", "barcode", "sku", "template", "assigned")
    return {key: getattr(args, key) for key in names if getattr(args, key)}


def on_floor(args):
    with SignBook(str(args.book)) as book:
        current = book.status(args.at, selection(args), not args.self_check)
        active = active_cards(current)
        result = {"status": current, "active": active}
        if args.output:
            args.output.mkdir(parents=True, exist_ok=True)
            tables = []
            for name, entries in (
                ("在架签", active["cards"]), ("在架异价", active["conflicts"]),
                ("打印核对", current["printing"]), ("待办", current["outstanding"]),
                ("现场未通过", current["rejected"]), ("撤下旧签", current["retired"]),
                ("操作记录", current["events"]), ("现场提醒", current["alerts"]),
            ):
                if entries:
                    tables.append(save_table(args.output, name, entries))
            result["tables"] = tables
        return result


def reprint(args):
    with SignBook(str(args.book)) as book:
        batch, issued = book.production({"reference": args.reference})
        damaged = []
        for request in args.range or ():
            start, _, stop = request.partition("-")
            damaged.append({"first": int(start), "last": int(stop or start)})
        selected = list(args.serial or [])
        if args.waste:
            selected.extend(item["serial"] for item in issued["waste"])
        if args.outstanding:
            present = {item["serial"] for item in issued["printed"]}
            selected.extend(item["serial"] for item in batch["labels"] if item["serial"] not in present)
        labels = replacement(batch, args.number, selected, args.order, damaged, args.reason)
    from .device import assign_stations
    from .layout import render_batch
    from .program import write_programs

    plan = assign_stations(labels)
    visuals = render_batch(labels, plan)
    programs = write_programs(visuals)
    pages = page_proofs(visuals, title="补印 " + args.number)
    output = args.output
    output.mkdir(parents=True, exist_ok=True)
    for index, packet in enumerate(programs["files"], 1):
        filename = "补印" + str(index).zfill(2) + ".lpr"
        (output / filename).write_bytes(packet["text"].encode(packet["encoding"]))
    if pages["sheets"]:
        (output / "补打印样.html").write_text(proof_book(pages)["html"], encoding="utf-8")
    save_json(output / "补印申请.json", labels)
    return {
        "number": args.number, "requested": labels["total"], "printed_files": len(programs["files"]),
        "unknown": labels["unknown"], "attention": visuals["attention"], "plan": plan,
    }


def visualize(args):
    if args.file:
        program = receive_program(args.file.read_bytes(), args.encoding or "")
    else:
        if not args.book or not args.book.is_file() or not args.reference or not args.station:
            raise ValueError("请指定已有的登记簿、分发号和机号")
        with SignBook(str(args.book)) as store:
            program = store.program(args.reference, args.station)
    if args.output:
        args.output.mkdir(parents=True, exist_ok=True)
        selected = args.serial
        report = page_proofs(
            program, {"monochrome": args.monochrome}, selected=selected,
            title=args.title or program["station"] + "  印签核样",
        )
        sample = proof_book(report)
        (args.output / "机头核样.html").write_text(sample["html"], encoding="utf-8")
        if args.separate:
            for index, card in enumerate(program["cards"], 1):
                if selected and card["serial"] not in selected:
                    continue
                sheet = proof(card, args.monochrome)
                filename = f"单张{index:03d}.svg"
                (args.output / filename).write_text(sheet["svg"], encoding="utf-8")
        save_table(args.output, "实读明细", [
            {
                "serial": card["serial"], "sku": card["sku"], "title": card["caption"],
                "value": card.get("barcode", {}).get("text", ""),
                "ok": card.get("barcode", {}).get("matches", False),
            }
            for card in program["cards"]
        ], "serial=签号 sku=货号 title=商品 value=实读码 ok=条码一致")
    overview = {key: value for key, value in program.items() if key != "cards"}
    return {"summary": overview, "cards": program["cards"]}


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True)
    with_book = argparse.ArgumentParser(add_help=False)
    with_book.add_argument("book", type=Path, help="签收簿路径")
    book = commands.add_parser("receive", parents=[with_book], help="接收印签班交接目录或工作表")
    book.set_defaults(handler=incoming, field="")
    book.add_argument("source", type=Path, help="交接目录、业务全表或印签输入文件")
    book.add_argument("--operator", required=True, help="收件员")
    book.add_argument("--note", default="", help="交接摘要")
    book.add_argument("--fields", type=Path, help="导出巡架工作表和机头文件")
    book.add_argument("--template", nargs="+", default=["shelf", "special"], help="现场领用的标签种类")
    book.add_argument("--blind", action="store_true", help="核对单不预填售价")
    unit = commands.add_parser("encode", help="将货区签回的电子表格制成巡架记录")
    unit.set_defaults(handler=to_terminal, field="")
    unit.add_argument("csv", type=Path, help="中文或英文字段表格")
    unit.add_argument("--terminal", required=True, help="机号")
    unit.add_argument("--manifest", required=True, help="签收班号")
    unit.add_argument("--encoding", default="utf-8-sig", help="输入表格编码")
    unit.add_argument("-o", "--output", required=True, type=Path, help="LYD 输出路径")
    upload = commands.add_parser("upload", parents=[with_book], help="接收手持机记录")
    upload.set_defaults(handler=receive_actions, field="received")
    upload.add_argument("files", nargs="+", type=Path, help="巡架机 LYD、回单 JSON 或 CSV")
    upload.add_argument("--terminal", default="机房", help="表格来源机号")
    upload.add_argument("--encoding", help="手持机表格编码")
    inventory = commands.add_parser("list", parents=[with_book], help="列已签收工作批和未到的领签单")
    inventory.set_defaults(handler=inspection, field="")
    lookup = commands.add_parser("trace", parents=[with_book], help="查看单签打印、扫码和替换记录")
    lookup.set_defaults(handler=trace, field="")
    lookup.add_argument("serial", help="印制时的签号")
    walk = commands.add_parser("status", parents=[with_book], help="查看某时刻的架签状态")
    walk.set_defaults(handler=on_floor, field="status.states")
    walk.add_argument("--at", required=True, help="盘架时刻")
    for key, text in (
        ("store", "店号"), ("zone", "区域"), ("shelf", "货架"), ("barcode", "商品码"),
        ("sku", "货号"), ("template", "模板"), ("assigned", "领签员"), ("reference", "分发号"),
    ):
        walk.add_argument("--" + key, nargs="+", help=text)
    walk.add_argument("--self-check", action="store_true", help="接受单人复核的班组")
    walk.add_argument("-o", "--output", type=Path, help="导出在架、待办和复核表")
    recover = commands.add_parser("reprint", parents=[with_book], help="保留原签号，另开补印单")
    recover.set_defaults(handler=reprint, field="")
    recover.add_argument("reference", help="原分发号")
    recover.add_argument("--number", required=True, help="补印申请号")
    recover.add_argument("--serial", nargs="+", help="补印签号")
    recover.add_argument("--order", nargs="+", help="原申请号")
    recover.add_argument("--range", nargs="+", help="起止序号，形如 4-6")
    recover.add_argument("--reason", default="补印", help="补印原因")
    recover.add_argument("--waste", action="store_true", help="含发生过破损的标签")
    recover.add_argument("--outstanding", action="store_true", help="含未印出的申请")
    recover.add_argument("-o", "--output", type=Path, required=True, help="存放补印程序")
    example = commands.add_parser("proof", help="从机头文件还原印样")
    example.set_defaults(handler=visualize, field="summary")
    choose = example.add_mutually_exclusive_group(required=True)
    choose.add_argument("--book", type=Path, help="签收簿路径")
    choose.add_argument("--file", type=Path, help="LP 文件")
    example.add_argument("--reference", help="分发号")
    example.add_argument("--station", help="机号")
    example.add_argument("--encoding", help="设备字库编码")
    example.add_argument("--serial", nargs="+", help="单独提取的签号")
    example.add_argument("--title", help="印样标题")
    example.add_argument("--monochrome", action="store_true", help="单色签纸")
    example.add_argument("--separate", action="store_true", help="同时输出单签 SVG")
    example.add_argument("-o", "--output", type=Path, help="核样目录")
    for command in (book, unit, upload, inventory, walk, lookup, recover, example):
        command.add_argument("--pick", help="选择要显示的结果字段")
    args = parser.parse_args()
    if args.handler in (inspection, trace, reprint, on_floor, receive_actions) and not args.book.is_file():
        parser.error("该签收簿还没有入账，先用 receive 接收生产回单")
    return args


def main():
    args = arguments()
    try:
        result = args.handler(args)
        show(result, args.pick if args.pick is not None else args.field)
        return 0
    except (RegisterError, KeyError, TypeError, IndexError, ValueError, sqlite3.Error, OSError) as error:
        print(f"印签室无法办理本次交接。{error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
