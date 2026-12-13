"""Build the optional DPStore settlement station and exchange utilities."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
import os
import shlex
import subprocess
import sys

if __package__:
    from . import archive, installer, metadata
else:
    import archive
    import installer
    import metadata


HOME = Path(__file__).resolve().parent
DEFAULT_DEST = archive.DEFAULT_OUT / "station"
BASELINE = HOME / "lib" / "libdpbill.a"


@dataclass(frozen=True)
class Client:
    name: str
    source: str
    purpose: str
    dialect: str = "c++98"
    objects: tuple[str, ...] = ()
    settlement: bool = False

    @property
    def compiler(self):
        return "gcc" if self.source.endswith(".c") else "g++"

    @property
    def executable(self):
        return self.name + ".exe"


CLIENTS = {
    tool.name: tool
    for tool in (
        Client("dpbill", "dpbill.cpp", "单柜扣点、留存与应付试算", settlement=True),
        Client("dpscan", "dpscan.c", "核对定长日报", "c89", ("fixed", "totals")),
        Client("dpcalendar", "paydays.cpp", "合同付款日历"),
        Client("dpcontract", "contracts.cpp", "合同和留存档案"),
        Client("dpregion", "regions.cpp", "区域门店常用档"),
        Client("dpday", "daily.cpp", "柜组当日收款汇总", settlement=True),
        Client("dpchange", "adjust.cpp", "终端临时扣点通知", settlement=True),
        Client("dprent", "rent.cpp", "联营商场租金估计", "c++11"),
        Client("dplist", "manifest.cpp", "列出移交目录中的日报", ""),
    )
}


class Workshop:
    def __init__(
        self, destination: Path, library: Path = BASELINE, published: Path = metadata.PUBLISHED,
        region: str = "", speed: bool = False, extra: tuple[str, ...] = (),
    ):
        self.output = destination.resolve()
        self.output.mkdir(exist_ok=True, parents=True)
        self.forms = self.output / "include"
        self.forms.mkdir(exist_ok=True)
        self.library = library.resolve()
        self.published = published.resolve()
        self.region = region
        self.speed = speed
        self.extra = extra
        self.failed = []
        self.products = []

    def install(self):
        return installer.controllers(metadata.PROFILES, self.forms, self.region)

    def calendar(self):
        return installer.holiday_book(metadata.PROFILES, self.forms)

    def offices(self):
        return metadata.compile_tables(self.forms, Path("profiles"), ["regions"])[0]

    def dictionary(self):
        return metadata.compile_tables(self.published, metadata.PROFILES, ["columns", "headings"])

    def compile(self, name: str):
        tool = CLIENTS[name]
        output = self.output / tool.executable
        args = [archive.command(tool.compiler), "-Wall", "-Wextra", "-static", "-fexec-charset=UTF-8"]
        settings = "CXXFLAGS" if tool.compiler == "g++" else "CFLAGS"
        args.extend(shlex.split(os.environ.get(settings, "")))
        if tool.dialect:
            args.append("-std=" + tool.dialect)
        args.extend(("-Iinclude", "-I" + str(self.forms), "-I" + str(self.published)))
        args.append("-Ofast" if self.speed else "-O2")
        args.extend(self.extra)
        args.append("clients/" + tool.source)
        args.extend("src/" + key + ".c" for key in tool.objects)
        if tool.settlement:
            args.append(str(self.library))
        args.extend(["-o", str(output)])
        subprocess.run(args, cwd=HOME, check=True)
        return output

    def work(self, task: str):
        special = {
            "configure": self.install,
            "bank-hours": self.calendar,
            "store-table": self.offices,
            "headings": self.dictionary,
        }
        try:
            generated = special[task]() if task in special else self.compile(task)
        except (subprocess.CalledProcessError, OSError) as error:
            if isinstance(error, OSError):
                print(error, file=sys.stderr)
            self.failed.append(task)
            return
        products = generated if isinstance(generated, list) else [generated]
        for item in products:
            print("  installed", item, flush=True)
            self.products.append(item)

    def perform(self, targets: list[str]):
        complete = set()
        for target in targets:
            for part in GROUPS.get(target, (target,)):
                if part not in complete:
                    self.work(part)
                    complete.add(part)
        if self.failed:
            print("  incomplete", ", ".join(self.failed), file=sys.stderr)
            return 1
        return 0


GROUPS = {
    "exchange": ("dpscan", "dpbill", "dpcontract"),
    "calendar": ("dpcalendar", "bank-hours"),
    "controller": ("configure", "dpday"),
    "offices": ("store-table", "dpregion"),
    "charges": ("dpchange", "dprent"),
    "station": ("configure", "dpday", "dpscan", "dpbill", "dpcontract", "dpchange",
                "dprent", "dpcalendar", "bank-hours", "dplist"),
}


def list_tools():
    print("DPStore  柜组交接程序")
    for name, tool in CLIENTS.items():
        print(f"  {name:16} {tool.purpose}")
    print()
    for name, contents in GROUPS.items():
        print(f"  {name:16} {' '.join(contents)}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("targets", nargs="*", help="client names or station groups")
    parser.add_argument("--out", type=Path, default=DEFAULT_DEST)
    parser.add_argument("--library", type=Path, default=BASELINE)
    parser.add_argument("--published", type=Path, default=metadata.PUBLISHED)
    parser.add_argument("--region", default="")
    parser.add_argument("--speed", action="store_true", help="use the batch station optimization settings")
    args = parser.parse_args()
    if not args.targets:
        list_tools()
        return 0
    available = set(CLIENTS) | set(GROUPS) | {"configure", "bank-hours", "store-table", "headings"}
    for target in args.targets:
        if target not in available:
            parser.error("unknown utility: " + target)
    shop = Workshop(args.out, args.library, args.published, args.region, args.speed)
    return shop.perform(args.targets)


if __name__ == "__main__":
    raise SystemExit(main())
