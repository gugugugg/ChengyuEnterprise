"""Build the local Win64 cashier engine."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = Path("out")
OBJECTS = OUT / "objects"
TARGET = OUT / "chengyu.dll"
HANDHELD = Path("../integrations/legacy/hdt")
STATION_LIB = OUT / "libstation.a"
SHOP = Path("../integrations/legacy/depstore")
SHOP_ARCHIVE = SHOP / "lib" / "libdpbill.a"
UNITS = {
    "c89": [
        "runtime/status.c",
        "film/jacket.c",
        "rail/sigo.c",
        "register/barcode.c",
        "register/measure.c",
        "register/weigh.c",
        "reports/department.c",
    ],
    "c99": [
        "supply/forecast.c",
        "supply/bid.c",
        "supply/release.c",
        "supply/count.c",
        "accounts/counter.c",
        "accounts/calendar.c",
        "loyalty/retail.c",
        "reports/parcel.c",
        "film/totals.c",
        "rail/dial.c",
    ],
    "c11": [
        "terminal/receipt.c",
        "terminal/symbol.c",
        "terminal/branch.c",
        "terminal/handheld.c",
        "dispatch/priority.c",
        "dispatch/context.c",
        "dispatch/cell.c",
        "exchange/rates.c",
        "exchange/clock.c",
        "exchange/cash.c",
    ],
    "f77": [
        "supply/demand.f",
        "exchange/float.f",
    ],
    "c++98": [
        "register/charge.cpp",
        "register/tariff.cpp",
        "register/drawer.cpp",
        "accounts/returns.cpp",
        "accounts/commission.cpp",
        "reports/directory.cpp",
        "film/layout.cpp",
    ],
    "c++11": [
        "loyalty/campaign.cpp",
        "loyalty/import.cpp",
        "terminal/postbox.cpp",
        "terminal/inventory.cpp",
        "terminal/keycode.cpp",
        "reports/movement.cpp",
    ],
    "c++17": [
        "dispatch/order.cpp",
        "film/projector.cpp",
        "rail/receiver.cpp",
        "dispatch/pool.cpp",
        "dispatch/port.cpp",
        "exchange/market.cpp",
        "exchange/slices.cpp",
        "reports/summary.cpp",
        "reports/performance.cpp",
        "reports/settle.cpp",
    ],
    "lua-c": [
        str(src.relative_to(ROOT)) for src in sorted((ROOT / "vendor/lua-5.1.5/src").glob("*.c"))
        if src.name not in {"linit.c", "liolib.c", "loadlib.c", "loslib.c", "ldblib.c"}
    ],
    "tinyxml": [
        "vendor/tinyxml/tinystr.cpp",
        "vendor/tinyxml/tinyxml.cpp",
        "vendor/tinyxml/tinyxmlparser.cpp",
        "vendor/tinyxml/tinyxmlerror.cpp",
    ],
    "assembler-with-cpp": [
        "runtime/ratio.S",
    ],
}


def compiler(name: str) -> str:
    requested = os.getenv("CY_GCC_HOME")
    if requested:
        home = Path(requested)
        binary_dir = home if home.name.lower() == "bin" else home / "bin"
        return str(binary_dir / f"{name}.exe")
    return shutil.which(name) or name


def invoke(command: list[str]) -> None:
    subprocess.run(command, cwd=ROOT, check=True)


def python27() -> str | None:
    configured = os.environ.get("CY_PYTHON27")
    if configured:
        return configured
    for name in ("CHENGYU_TOOLS", "CY_TOOLCHAIN"):
        if os.getenv(name):
            candidate = Path(os.environ[name]) / "python27" / "python.exe"
            if candidate.is_file():
                return str(candidate)
    candidate = ROOT.parent.parent / "Toolchain" / "python27" / "python.exe"
    return str(candidate) if candidate.is_file() else shutil.which("python2")


def make_rules(force: bool) -> None:
    generated = ROOT / "generated" / "retail_book.h"
    if force or not generated.exists():
        interpreter = python27()
        if not interpreter:
            raise SystemExit("Please set CY_PYTHON27 for the rule compiler.")
        invoke([interpreter, "-B", "rules/compile.py"])


def archive_station(force: bool, optimize: str) -> str:
    directory = OBJECTS / "station"
    directory.mkdir(parents=True, exist_ok=True)
    members = []
    header = (HANDHELD / "station.h").stat().st_mtime_ns
    for name in ("packed", "station"):
        source = HANDHELD / (name + ".c")
        obj = directory / (name + ".o")
        latest = max(header, source.stat().st_mtime_ns, Path(__file__).stat().st_mtime_ns)
        if force or not obj.exists() or latest > obj.stat().st_mtime_ns:
            invoke([compiler("gcc"), "-std=c89", optimize, "-Wall", "-Wextra",
                    "-c", str(source), "-o", str(obj)])
        members.append(str(obj))
    if not STATION_LIB.exists() or any(
        Path(member).stat().st_mtime_ns > STATION_LIB.stat().st_mtime_ns for member in members
    ):
        invoke([compiler("ar"), "rcs", str(STATION_LIB), *members])
    return str(STATION_LIB)


def counter_library(force: bool, optimize: str) -> list[str]:
    folder = OBJECTS / "depstore"
    folder.mkdir(exist_ok=True, parents=True)
    headers = max(p.stat().st_mtime_ns for p in (SHOP / "include").glob("*.h"))
    objects = []
    for name in ("fixed", "totals", "billing"):
        source = SHOP / "src" / (name + ".c")
        obj = folder / (name + ".o")
        stamp = max(headers, source.stat().st_mtime_ns, Path(__file__).stat().st_mtime_ns)
        if force or not obj.exists() or obj.stat().st_mtime_ns < stamp:
            contract = ["-DDP_FUNCTION=dp_bill_current"] if name == "billing" else []
            invoke([compiler("gcc"), "-std=c89", "-Wall", "-Wextra", optimize, *contract,
                    "-I" + str(SHOP / "include"), "-c", str(source), "-o", str(obj)])
        objects.append(str(obj))
    objects.append(str(SHOP_ARCHIVE))
    return objects


def compile_all(force: bool, optimize: str) -> list[str]:
    objects = []
    commands = []
    headers_mtime = max(p.stat().st_mtime_ns for p in Path("include").rglob("*.h"))
    headers_mtime = max(headers_mtime, (HANDHELD / "station.h").stat().st_mtime_ns,
                        Path("dispatch/cell.h").stat().st_mtime_ns,
                        (SHOP / "include" / "DPStore.h").stat().st_mtime_ns)
    for dialect, sources in UNITS.items():
        for source in sources:
            path = Path(source)
            obj = (OBJECTS / path).with_suffix(".o")
            objects.append(str(obj))
            obj.parent.mkdir(parents=True, exist_ok=True)
            if not force and obj.exists():
                latest = max(headers_mtime, path.stat().st_mtime_ns, Path(__file__).stat().st_mtime_ns)
                if path.parent == Path("film") and path.suffix == ".cpp":
                    latest = max(latest, Path("film/layout.hpp").stat().st_mtime_ns)
                if path.name == "directory.cpp":
                    tables = [*(SHOP / "published").glob("*.h"), SHOP / "include" / "DPCatalog.h"]
                    latest = max(latest, max(table.stat().st_mtime_ns for table in tables))
                if path.name == "retail.c":
                    latest = max(latest, Path("generated/retail_book.h").stat().st_mtime_ns)
                if obj.stat().st_mtime_ns >= latest:
                    continue

            executable = compiler("g++" if dialect.startswith("c++") else "gcc")
            includes = ["-Iinclude", "-Igenerated", "-Ivendor/lua-5.1.5/src", "-Ivendor/tinyxml"]
            includes.append("-I" + str(HANDHELD))
            includes.append("-I" + str(SHOP / "include"))
            if path.name == "directory.cpp":
                includes += ["-I" + str(SHOP / "published"), "-fexec-charset=UTF-8"]
            arguments = [*includes, "-DCY_EXPORTS", optimize, "-Wall", "-Wextra"]
            if dialect == "c++11":
                arguments.append("-DTIXML_USE_STL")
            if dialect == "lua-c":
                arguments = ["-std=gnu99", optimize]
            elif dialect == "tinyxml":
                executable = compiler("g++")
                arguments = ["-std=c++98", "-DTIXML_USE_STL", optimize]
            elif dialect == "f77":
                executable = compiler("gfortran")
                arguments = ["-std=legacy", "-ffixed-form", optimize, "-Wall"]
            elif dialect == "assembler-with-cpp":
                arguments += ["-x", dialect]
            else:
                arguments.append(f"-std={dialect}")
            commands.append([executable, *arguments, "-c", source, "-o", str(obj)])
    if commands:
        print(f"  compile {len(commands)} translation units", flush=True)
        with ThreadPoolExecutor(max_workers=int(os.getenv("CY_JOBS", "5"))) as pool:
            list(pool.map(invoke, commands))
    objects.append(archive_station(force, optimize))
    objects.extend(counter_library(force, optimize))
    return objects


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rebuild", action="store_true", help="compile all translation units")
    parser.add_argument("--debug", action="store_true", help="turn off optimization")
    parser.add_argument("--rules", action="store_true", help="rebuild floor price book with Python 2")
    args = parser.parse_args()

    os.chdir(ROOT)
    make_rules(args.rules)
    objects = compile_all(args.rebuild or args.debug, "-Og" if args.debug else "-O2")
    if not TARGET.exists() or any(Path(p).stat().st_mtime_ns > TARGET.stat().st_mtime_ns for p in objects):
        invoke([
            compiler("g++"), "-shared", "-static", "-static-libgcc", "-static-libstdc++",
            *objects, "-lgfortran", "-lquadmath", "-o", str(TARGET),
        ])
    print(TARGET.resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
