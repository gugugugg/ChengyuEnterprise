"""门店交接窗口。一次执行指定岗位的清单、留存联和设备文件。"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from foundation.abi import RegisterError
from tools.native import counter_files
from tools.native.__main__ import GROUPS
from tools.native.samples import Workbook
from . import handheld, tape
from .handover import Batch, POSITIONS

JOBS = {key: fn for group in GROUPS.values() for key, (fn, _) in group.items()}


def open_station(code: str, incoming: dict) -> Batch:
    position = POSITIONS[code]
    result = JOBS[position.job](**incoming)
    return Batch(position, incoming, result).handover()


def read_file(path: Path, encoding: str = ""):
    kind = path.suffix.lower()
    if kind == ".lyd":
        from .labels.field_unit import from_bytes
        return from_bytes(path.read_bytes(), encoding)
    if kind == ".lpr":
        from .labels.program import receive_program
        return receive_program(path.read_bytes(), encoding)
    if kind in (".html", ".svg"):
        return {"file": path.name, "text": path.read_text(encoding=encoding or "utf-8-sig")}
    if kind == ".dpb":
        from .depstore.folder import Folder
        return Folder.open(path.read_bytes()).unpack()
    if kind == ".bfi":
        from .depstore.bank_roll import read_requests
        return read_requests(path.read_bytes().decode(encoding or "gb18030"))
    if kind == ".dps":
        from .depstore import read_turnover
        return read_turnover(path.read_bytes().decode(encoding or "gb18030"))
    if kind == ".hdt":
        return handheld.import_station(path=str(path), encoding=encoding or "gbk")
    if kind == ".lx":
        codec = encoding or "gbk"
        return tape.read_tape(path.read_bytes().decode(codec), encoding=codec)
    if kind == ".prn":
        pages = path.read_text(encoding=encoding or "gb18030").split("\f")
        return {"copies": len(pages), "pages": [page.splitlines() for page in pages]}
    if kind in (".tab", ".csv"):
        import csv
        codec = encoding or ("gbk" if kind == ".tab" else "utf-8-sig")
        separator = "\t" if kind == ".tab" else ","
        with path.open(newline="", encoding=codec) as source:
            return list(csv.DictReader(source, delimiter=separator))
    return json.loads(path.read_text(encoding=encoding or "utf-8-sig"))


def instructions():
    for code, desk in POSITIONS.items():
        print(f"  {code:13} {desk.name:8} {desk.job:18} tools/native/{desk.guide}")
    print()
    print("  python -m integrations.legacy.operator count --demo -o data/交班/盘点")
    print("  python -m integrations.legacy.operator --read data/交班/盘点/盘点机01.hdt")


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("desk", choices=list(POSITIONS), nargs="?", help="要办理交接的岗位")
    parser.add_argument("input", type=Path, nargs="?", help="岗位作业 JSON，可传 - 从标准输入读")
    parser.add_argument("-o", "--directory", type=Path, help="保存清单和单据的目录，省略则只预览清单")
    parser.add_argument("--read", type=Path, help="读取收到的文件，例如 lx 纸带、hdt 记录或清单")
    parser.add_argument("--encoding", help="接收文件的文字编码")
    parser.add_argument("--pick", default="", help="从接收的单据或签收目录取字段")
    parser.add_argument("--json", action="store_true", help="以 JSON 显示签收目录")
    samples = parser.add_mutually_exclusive_group()
    samples.add_argument("--sample", action="store_true", help="将本岗位的输入模板输出到终端")
    samples.add_argument("--demo", action="store_true", help="使用手册附带的作业数据")
    return parser.parse_args()


def print_data(data, choice):
    selected = counter_files.select(data, choice)
    sys.stdout.write(counter_files.encode(selected, "json"))


def main() -> int:
    args = arguments()
    try:
        if args.read:
            print_data(read_file(args.read, args.encoding or ""), args.pick)
            return 0
        if not args.desk:
            instructions()
            return 0
        desk = POSITIONS[args.desk]
        if args.demo or args.sample:
            data = Workbook(JOBS).data(desk.job)
        elif args.input is None:
            print(f"提供输入文件或使用 --demo。填写说明见 tools/native/{desk.guide}")
            return 2
        elif str(args.input) == "-":
            data = json.load(sys.stdin)
        else:
            data = json.loads(args.input.read_text(encoding="utf-8-sig"))
        if args.sample:
            print_data(data, args.pick)
            return 0
        counter = open_station(args.desk, data)
        record = counter.save(args.directory) if args.directory else counter.manifest()
        if args.json or args.pick:
            print_data(record, args.pick)
        else:
            print(desk.name, args.directory.resolve() if args.directory else "交接预览")
            print()
            for item in record["files"]:
                print(f"  {item['count']:5}  {item['bytes']:8} 字节  "
                      f"{item['filename']:18} {item['recipient']}")
        return 0
    except RegisterError as error:
        print(f"柜台状态 {error.code}，{error}", file=sys.stderr)
        return 1
    except (OSError, KeyError, ValueError, TypeError) as error:
        print(f"无法办理交接，{error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
