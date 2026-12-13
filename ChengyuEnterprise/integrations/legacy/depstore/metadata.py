"""Build the merchant setup tables supplied with the counter kit."""

from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass
from datetime import time
import json
from pathlib import Path
from typing import Callable, Iterable

if __package__:
    from . import registry
else:
    import registry


HOME = Path(__file__).resolve().parent
PROFILES = HOME / "profiles"
PUBLISHED = HOME / "published"


def string(value: str):
    return json.dumps(value, ensure_ascii=False)


def branch(source: Path):
    with source.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            clock = time.fromisoformat(row["cutover"])
            yield [
                string(row["region"]), string(row["store"]), string(row["name"]),
                str(clock.hour * 60 + clock.minute), string(row["billing"]),
                str(int(row["zone"])),
            ]


def contract(source: Path):
    with source.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            numbers = [
                str(int(row[field]))
                for field in ("fee_bp", "hold_bp", "delay", "hold_days", "minimum")
            ]
            yield [string(row["code"]), string(row["title"]), *numbers]


@dataclass(frozen=True)
class Table:
    filename: str
    structure: str
    name: str
    source: str
    reader: Callable

    def content(self, profiles: Path):
        guard = "DP_HEADER_" + self.name.upper()
        statements = [
            f"#ifndef {guard}",
            f"#define {guard}",
            '#include "DPCatalog.h"',
            "",
            f"static const struct {self.structure} {self.name}[] = {{",
        ]
        for values in self.reader(profiles / self.source):
            statements.append("    {" + ", ".join(values) + "},")
        statements.extend(["};", "#endif", ""])
        return "\n".join(statements)

    def publish(self, destination: Path, profiles: Path):
        destination.mkdir(exist_ok=True, parents=True)
        path = destination / self.filename
        data = self.content(profiles).encode("utf-8")
        if not path.exists() or path.read_bytes() != data:
            path.write_bytes(data)
        return path


TABLES = {
    "regions": Table("DPRegions.h", "dp_region", "dp_regions", "regions.csv", branch),
    "contracts": Table("DPBands.h", "dp_contract", "dp_contracts", "contracts.csv", contract),
}


def compile_tables(output: Path, profiles: Path, selection: Iterable[str]):
    result = []
    for name in selection:
        if name in registry.TABLES:
            result.append(registry.publish(name, profiles, output))
        else:
            result.append(TABLES[name].publish(output, profiles))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=PUBLISHED)
    parser.add_argument("--profiles", type=Path, default=PROFILES)
    names = [*TABLES, *registry.TABLES]
    parser.add_argument("--table", choices=names, action="append")
    args = parser.parse_args()
    for path in compile_tables(args.out, args.profiles, args.table or names):
        print(path)


if __name__ == "__main__":
    main()
