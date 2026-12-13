"""Drive the stand-alone department applications from a register export."""

from __future__ import annotations

import argparse
from collections import Counter
import csv
from dataclasses import dataclass
from decimal import Decimal
from io import StringIO
import json
from pathlib import Path
import subprocess
import sys

from foundation.abi import RegisterError
from tools.native.counter_files import delimited, select
from . import catalogue
from .daily import CHARSET, read_turnover
from .kit import CLIENTS, DEFAULT_DEST, Workshop


@dataclass
class ClientReply:
    name: str
    columns: list[str]
    records: list[dict]
    raw: str

    @classmethod
    def from_text(cls, name: str, content: str):
        reader = csv.DictReader(StringIO(content, newline=""), delimiter="\t")
        text_fields = {
            "code", "counter", "serial", "contract", "issued", "payment_day", "release_day",
            "area", "store", "title", "day", "office", "edition", "status", "file",
        }
        items = []
        for row in reader:
            result = {}
            for key, text in row.items():
                if key not in text_fields and text:
                    result[key] = int(text)
                else:
                    result[key] = text
            items.append(result)
        return cls(name, reader.fieldnames or [], items, content)

    def export(self):
        return {"client": self.name, "headers": self.columns, "rows": self.records}


class CounterClient:
    def __init__(self, office: Path):
        self.office = office.resolve()

    def ready(self):
        return {name: (self.office / client.executable).is_file() for name, client in CLIENTS.items()}

    def install(self, names: list[str] | None = None):
        required = set(names or CLIENTS)
        tasks = []
        if "dpday" in required:
            tasks.append("configure")
        if "dpcalendar" in required:
            tasks.append("bank-hours")
        tasks.extend(name for name in CLIENTS if name in required)
        process = Workshop(self.office)
        code = process.perform(tasks)
        if code:
            raise RegisterError(4, "以下工具还未安装成功 " + "、".join(process.failed))

    def invoke(self, name: str, data: bytes = b"", arguments=(), cwd=None, encoding="utf-8"):
        program = self.office / CLIENTS[name].executable
        if not program.is_file():
            raise RegisterError(4, f"请先安装 {name}。命令为 python -m integrations.legacy.depstore.station --install")
        result = subprocess.run(
            [str(program), *arguments], cwd=cwd or self.office, input=data, capture_output=True,
        )
        if result.returncode:
            message = result.stderr.decode(encoding, errors="replace").strip()
            raise RegisterError(7, f"{name} 无法接收本批数据。{message}")
        body = result.stdout.decode(encoding)
        return ClientReply.from_text(name, body)

    def send(self, name: str, rows):
        text = "\n".join("\t".join(str(v) for v in row) for row in rows)
        return self.invoke(name, (text + "\n").encode("utf-8"))

    def scan(self, document: dict):
        return self.invoke("dpscan", document["text"].encode(CHARSET), encoding=CHARSET)

    def inventory(self, path: Path):
        return self.invoke("dplist", cwd=path)

    def agreements(self, contract: str = ""):
        return self.invoke("dpcontract", arguments=[contract] if contract else [])

    def branches(self, region: str = ""):
        return self.invoke("dpregion", arguments=[region] if region else [])

    def register(self, rows: list[dict]):
        return self.send("dpday", (
            (row["store"], row["sales"], row.get("refunds", 0)) for row in rows
        ))

    def calculate(self, rows: list[dict]):
        return self.send("dpbill", (
            (
                row["code"], row["sales"], row["refunds"], row["cost"],
                row["commission_bp"], row["hold_bp"], row["tickets"],
            )
            for row in rows
        ))

    def schedule(self, day: str, settings: list[dict]):
        return self.send("dpcalendar", (
            (record["code"], record["contract"], day) for record in settings
        ))

    def change(self, notifications: list[dict]):
        instructions = []
        for row in notifications:
            delta = row["change_bp"]
            field = delta.to_bytes(1, "big", signed=True).hex().upper()
            instructions.append((row["code"], row["sales"], row["commission_bp"], field))
        return self.send("dpchange", instructions)

    def rent(self, requests: list[dict]):
        lines = []
        for row in requests:
            amounts = [format(Decimal(amount) / 100, ".2f") for amount in row["sales"]]
            lines.append([row["code"], row["rent_bp"], *amounts])
        return self.send("dprent", lines)


def _comparison(reference: list[dict], received: list[dict], labels, key="code", remote="code"):
    lookup = {entry[remote]: entry for entry in received}
    missing = []
    matches = 0
    for line in reference:
        code = line[key]
        current = lookup.pop(code, None)
        if current is None:
            missing.append({"code": code, "missing": "station"})
            continue
        fields = []
        for name in labels:
            if line[name] != current[name]:
                fields.append({"name": name, "expected": line[name], "station": current[name]})
        if fields:
            missing.append({"code": code, "fields": fields})
        else:
            matches += 1
    for code in lookup:
        missing.append({"code": code, "missing": "register"})
    return {"matched": matches, "differences": missing}


def prepare_package(
    tools: CounterClient, business_day: str, store: str, rows: list[dict],
    agreements: dict | None = None, edition: str = "classic",
    notices: list[dict] | None = None, rent: list[dict] | None = None,
    holidays: dict | None = None, areas: list[str] | None = None,
):
    contract = catalogue.contract_calendar(
        rows, business_day, store, edition, agreements, holidays,
    )
    book = contract["statement"]
    counters = book["rows"]
    sales = [{"store": store, "sales": row["sales"], "refunds": row["refunds"]} for row in counters]
    receipts = tools.scan(book)
    calculated = tools.calculate(counters)
    dates = tools.schedule(business_day, contract["payments"])
    groups = [
        tools.agreements(), tools.register(sales),
        *[tools.branches(area) for area in areas or [store]],
        receipts, calculated, dates,
    ]
    if notices:
        groups.append(tools.change(notices))
    if rent:
        groups.append(tools.rent(rent))
    checks = {
        "tape": _comparison(
            counters, receipts.records[:-1],
            ["sales", "refunds", "net", "commission", "payable"], remote="counter",
        ),
        "payable": _comparison(
            counters, calculated.records, ["net", "margin", "commission", "retention", "payable"],
        ),
        "calendar": _comparison(
            contract["payments"], dates.records, ["payment_day", "release_day"], remote="serial",
        ),
    }
    count = sum(len(sheet["differences"]) for sheet in checks.values())
    return {
        "business_day": business_day, "store": store, "department": contract,
        "workbooks": [sheet.export() for sheet in groups], "checks": checks, "attention": count,
    }


def document_totals(client: CounterClient, directory: Path):
    inventory = client.inventory(directory).records
    days = Counter()
    outstanding = []
    accepted = []
    for item in inventory:
        name = item["file"]
        path = directory / name
        if item["status"] != "ok":
            outstanding.append({"name": name, "reason": "count"})
            continue
        try:
            record = read_turnover(path.read_bytes().decode(CHARSET))
            tape = client.scan(record).records
        except (RegisterError, UnicodeError) as error:
            outstanding.append({"name": name, "reason": str(error)})
            continue
        day = record["business_day"]
        shop = record["store"]
        final = tape[-1]
        value = final["payable"]
        days[day] += value
        accepted.append({
            "file": name, "business_day": day, "store": shop,
            "net": final["net"], "commission": final["commission"], "payable": value,
            "details": len(tape) - 1, "edition": record["edition"],
        })
    return {
        "files": inventory, "ready": accepted, "review": outstanding,
        "daily": [{"day": day, "payable": value} for day, value in sorted(days.items())],
        "payable": sum(days.values()),
    }


def _save(report: dict, path: Path):
    path.mkdir(parents=True, exist_ok=True)
    (path / "安装台核对记录.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
    )
    if "department" in report:
        statement = report["department"]["statement"]
        (path / "联营日报.dps").write_bytes(statement["text"].encode(CHARSET))
        series = Counter()
        for packet in report["workbooks"]:
            name = packet["client"]
            series[name] += 1
            filename = f"{name}-{series[name]:02d}.csv"
            (path / filename).write_bytes(delimited(packet["rows"]).encode("utf-8-sig"))
    else:
        for field, label in (("ready", "已收联营单"), ("review", "待核"), ("daily", "逐日付款")):
            (path / (label + ".csv")).write_bytes(delimited(report[field]).encode("utf-8-sig"))


def main():
    parser = argparse.ArgumentParser(description="联营独立收款机的计费、排款和收表。")
    parser.add_argument("--station", type=Path, default=DEFAULT_DEST, help="独立程序目录")
    parser.add_argument("--install", action="store_true", help="安装工作台和清算程序")
    parser.add_argument("--demo", action="store_true", help="试算青禾路午茶专柜")
    parser.add_argument("--input", type=Path, help="联营柜营业清单")
    parser.add_argument("--receive", type=Path, help="按目录核收定长日报")
    parser.add_argument("--pick", default="", help="查看单独的结果字段")
    parser.add_argument("-o", "--output", type=Path, help="导出独立程序结果和对账单")
    args = parser.parse_args()
    station = CounterClient(args.station)
    try:
        if args.install:
            station.install()
        if args.receive:
            record = document_totals(station, args.receive)
        elif args.input or args.demo:
            path = args.input or Path(__file__).with_name("profiles") / "tea-shift.json"
            task = json.loads(path.read_text(encoding="utf-8-sig"))
            record = prepare_package(station, **task)
        else:
            print("联营工作台", station.office)
            for name, installed in station.ready().items():
                print(f"  {name:15} {'已就绪' if installed else '未安装'}  {CLIENTS[name].purpose}")
            print("用 --install 准备程序，--demo 试算，--receive 接收门店日报目录。")
            return 0
        if args.output:
            _save(record, args.output)
        print(json.dumps(select(record, args.pick), indent=2, ensure_ascii=False))
        return 0
    except (RegisterError, OSError, ValueError, KeyError) as error:
        print(f"交接无法完成，{error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
