"""LP 控制台的印签程序。记录按 CRLF 分隔，文字按机头字库编码。"""

from __future__ import annotations

from collections import Counter, defaultdict
import csv
from dataclasses import dataclass
from io import StringIO

from foundation.abi import RegisterError
from foundation.symbol import read_symbol

from .device import Printer, Workshop
from .layout import Scene


@dataclass(frozen=True)
class Command:
    key: str
    fields: tuple

    @classmethod
    def parse(cls, row):
        if not row:
            raise RegisterError(4, "印签程序缺操作码")
        return cls(row[0], tuple(row[1:]))

    def put(self, writer):
        writer.writerow([self.key, *self.fields])

    def at(self, start, count, numeric=False):
        result = self.fields[start:start+count]
        if len(result) != count:
            raise RegisterError(4, f"{self.key} 需要 {start+count} 个参数")
        return tuple(int(value) for value in result) if numeric else result

    def area(self):
        x, y, w, h = self.at(1, 4, True)
        return {"name": self.fields[0], "x": x, "y": y, "w": w, "h": h, "color": self.fields[5]}


def parameters(operation):
    return tuple(operation[name] for name in ("name", "x", "y", "w", "h", "color"))


def strip_widths(rectangles):
    pieces = []
    for rect in rectangles:
        pieces.append(f"{rect['left']},{rect['width']},{rect['height']},{int(rect['guard'])}")
    return " ".join(pieces)


def unpack_widths(value):
    result = []
    for token in value.split():
        left, width, height, guard = map(int, token.split(","))
        result.append({"left": left, "width": width, "height": height, "guard": bool(guard)})
    return result


def commands(operation):
    kind = operation["op"]
    begin = parameters(operation)
    if kind == "rect":
        yield Command("FILL", begin)
    elif kind == "outline":
        yield Command("FRAME", (*begin, operation["stroke"]))
    elif kind == "text":
        yield Command("TEXT", (*begin, operation["font"], operation["weight"], operation["value"]))
    elif kind == "symbol":
        yield Command("CODE", (
            *begin, operation["format"], operation["code"], operation["unit"], operation["ratio"],
            int(operation["checked"]), strip_widths(operation["bars"]),
        ))
    else:
        raise RegisterError(3, f"未知 LP 图元 {kind}")


def decode_operation(command: Command):
    shape = command.area()
    if command.key == "FILL":
        return {"op": "rect", **shape}
    if command.key == "FRAME":
        return {"op": "outline", **shape, "stroke": int(command.fields[6])}
    if command.key == "TEXT":
        font, weight = command.at(6, 2, True)
        return {"op": "text", **shape, "font": font, "weight": weight, "value": command.fields[8]}
    if command.key == "CODE":
        symbol, content = command.at(6, 2)
        unit, ratio, verified = command.at(8, 3, True)
        return {
            "op": "symbol", **shape, "format": symbol, "code": content,
            "unit": unit, "ratio": ratio, "checked": bool(verified), "bars": unpack_widths(command.fields[11]),
        }
    raise RegisterError(3, f"打印台不识别 {command.key}")


def scan_command(shape):
    measured = []
    end = 0
    for item in shape["bars"]:
        measured.append(item["left"] - end)
        measured.append(item["width"])
        end = item["left"] + item["width"]
    measured.append(shape["w"] - end)
    result = read_symbol(
        spans=measured, format=shape["format"], unit=shape["unit"],
        ratio=shape["ratio"], check=shape["checked"],
    )
    return {
        "text": result["text"], "expected": shape["code"], "format": result["format"],
        "matches": result["text"] == shape["code"], "spans": measured,
        "sufficient": result["sufficient"], "drift": result["drift"], "unit": result["unit"],
        "check": result["check"],
    }


class Producer:
    def __init__(self, reference: str, printer: Printer):
        self.reference = reference
        self.device = printer
        self.buffer = StringIO(newline="")
        self.writer = csv.writer(self.buffer, delimiter="\t", lineterminator="\r\n")
        self.records = 0
        self.total = 0
        self.cut = 0
        self.serials = []
        self.feed = 0
        self.programs = []

    def emit(self, command):
        command.put(self.writer)
        self.records += 1

    def setup(self):
        device = self.device
        self.emit(Command("LPR2", (
            self.reference, device.code, device.model, device.encoding, device.paper,
            device.dpi, device.across, device.down, device.pitch, device.density, device.speed,
        )))

    def print_label(self, card):
        begin = self.records + 1
        self.emit(Command("SIGN", (
            card["serial"], card["ref"], card["sku"], card["template"], card["caption"],
            card["edition"], card["copy"], int(card["scene"]["reverse"]), card["scene"]["ink"],
        )))
        for operation in card["scene"]["operations"]:
            for instruction in commands(operation):
                self.emit(instruction)
        self.emit(Command("FEED", (self.device.pitch,)))
        self.feed += self.device.pitch
        self.total += 1
        self.serials.append(card["serial"])
        if self.device.cut_after and self.total % self.device.cut_after == 0:
            self.emit(Command("CUT", (self.total,)))
            self.cut += 1
        self.programs.append({
            "serial": card["serial"], "sku": card["sku"], "first": begin, "last": self.records,
            "position": self.total, "rows": self.records - begin + 1,
        })

    def finish(self):
        self.emit(Command("END", (self.total, self.feed, self.cut, self.records + 1)))
        text = self.buffer.getvalue()
        return {
            "station": self.device.code, "reference": self.reference, "encoding": self.device.encoding,
            "stock": self.device.paper, "labels": self.total, "serials": self.serials,
            "programs": self.programs, "cuts": self.cut, "travel": self.feed,
            "rows": self.records, "text": text, "bytes": len(text.encode(self.device.encoding)),
            "duration_ms": self.device.duration(self.total, self.cut),
        }


def write_programs(batch: dict, printers: list[dict] | None = None, stations: list[str] | None = None):
    """按机号输出 LP 作业文件。每条 SIGN 到 FEED 是一张独立标签。"""
    office = Workshop(printers)
    rolls = defaultdict(list)
    for card in batch["cards"]:
        if stations and card["station"] not in stations:
            continue
        rolls[card["station"]].append(card)
    files = []
    labels = 0
    volume = 0
    for station, cards in rolls.items():
        printer = office.printers[station]
        writer = Producer(batch["reference"], printer)
        writer.setup()
        for card in cards:
            writer.print_label(card)
        job = writer.finish()
        files.append(job)
        labels += job["labels"]
        volume += job["bytes"]
    return {"reference": batch["reference"], "files": files, "labels": labels, "bytes": volume}


class Interpreter:
    def __init__(self):
        self.setup = {}
        self.active = None
        self.cards = []
        self.path = 0
        self.cuts = []
        self.claims = {}
        self.count = 0
        self.notes = []

    def start(self, instruction):
        reference, station, model, encoding, paper = instruction.at(0, 5)
        dpi, width, height, pitch, density, speed = instruction.at(5, 6, True)
        self.setup = {
            "reference": reference, "station": station, "model": model, "encoding": encoding,
            "paper": paper, "dpi": dpi, "width": width, "height": height, "pitch": pitch,
            "density": density, "speed": speed,
        }

    def begin_card(self, instruction):
        if self.active:
            raise RegisterError(4, "上一张印签还未走纸")
        serial, ref, sku, template, name = instruction.at(0, 5)
        edition, copy, reverse = instruction.at(5, 3, True)
        page = Scene(
            self.setup["dpi"], self.setup["width"], self.setup["height"],
            instruction.fields[8], bool(reverse),
        )
        self.active = {
            "serial": serial, "ref": ref, "sku": sku, "template": template,
            "caption": name, "edition": edition, "copy": copy, "scene": page.export(),
            "station": self.setup["station"], "stock": self.setup["paper"],
            "first": self.count, "index": len(self.cards) + 1,
        }

    def draw(self, instruction):
        piece = decode_operation(instruction)
        scene = self.active["scene"]
        scene["operations"].append(piece)
        if piece["op"] == "symbol":
            try:
                symbol = scan_command(piece)
            except RegisterError as error:
                self.warning("条纹不能正确识读，" + str(error))
                return
            self.active["barcode"] = symbol
            if not symbol["matches"]:
                self.warning("实读与标注号码不符")
            if not symbol["sufficient"]:
                self.warning("空白区不足")

    def warning(self, reason):
        self.notes.append({"serial": self.active["serial"], "row": self.count, "reason": reason})

    def feed(self, instruction):
        steps = int(instruction.fields[0])
        if steps != self.setup["pitch"]:
            self.warning("走纸长度与纸档不一致")
        if "barcode" not in self.active:
            self.warning("未获得有效的读码记录")
        self.active.update(last=self.count, steps=steps)
        self.cards.append(self.active)
        self.active = None
        self.path += steps

    def receive(self, row):
        self.count += 1
        command = Command.parse(row)
        if self.claims:
            raise RegisterError(7, "打印文件尾注之后仍有操作")
        if command.key == "LPR2" and self.count == 1:
            self.start(command)
            return
        if not self.setup:
            raise RegisterError(4, "打印文件未指定机型")
        if command.key == "END":
            labels, travel, cuts, rows = command.at(0, 4, True)
            self.claims = {"labels": labels, "travel": travel, "cuts": cuts, "rows": rows}
        elif command.key == "SIGN":
            self.begin_card(command)
        elif command.key == "CUT":
            self.cuts.append(int(command.fields[0]))
        elif not self.active:
            raise RegisterError(4, f"第 {self.count} 行未指明签号")
        elif command.key == "FEED":
            self.feed(command)
        else:
            self.draw(command)

    def close(self):
        balance = {
            "labels": len(self.cards), "travel": self.path, "cuts": len(self.cuts), "rows": self.count,
        }
        if self.active or not self.claims:
            raise RegisterError(4, "尚未接收完整程序")
        if self.claims != balance:
            raise RegisterError(7, "发签数量或走纸合计不一致")
        by_template = Counter(item["template"] for item in self.cards)
        return {
            **self.setup, **balance, "groups": dict(by_template),
            "cut_positions": self.cuts, "cards": self.cards, "issues": self.notes,
        }


def read_program(text: str):
    """读回 LP 印签文件。用实际下发的条纹位置重新识读条码并核对张数。"""
    engine = Interpreter()
    for row in csv.reader(StringIO(text, newline=""), delimiter="\t"):
        engine.receive(row)
    return engine.close()


def receive_program(data: bytes, encoding: str = ""):
    first = data.partition(b"\r\n")[0]
    settings = first.split(b"\t")
    if len(settings) < 5 or settings[0] != b"LPR2":
        raise RegisterError(4, "缺 LP 文件头")
    codec = encoding or settings[4].decode("ascii")
    return read_program(data.decode(codec))


def program_checks(files: list[dict], run: dict):
    """核对换签单、实际下发的图元和打印机纸档信息。"""
    expected = {row["serial"]: row for row in run["labels"]}
    issues = []
    entries = []
    seen = set()
    summary = Counter()
    for source in files:
        converted = read_program(source["text"])
        station = converted["station"]
        issues.extend({"station": station, **item} for item in converted["issues"])
        for card in converted["cards"]:
            item = expected.get(card["serial"])
            tags = []
            label = card["serial"]
            if item is None:
                tags.append("extra")
            else:
                if item["sku"] != card["sku"]:
                    tags.append("sku")
                if card.get("barcode", {}).get("text") != item["data"]["barcode"]:
                    tags.append("barcode")
                if item["template"] != card["template"]:
                    tags.append("template")
            if label in seen:
                tags.append("repeat")
            seen.add(label)
            entries.append({
                "serial": label, "station": station, "sku": card["sku"],
                "template": card["template"], "matches": not tags, "causes": tags,
            })
            summary["labels"] += 1
            summary["accepted"] += int(not tags)
    missing = sorted(set(expected) - seen)
    return {
        "reference": run["reference"], "count": summary["labels"], "accepted": summary["accepted"],
        "missing": missing, "issues": issues, "entries": entries, "expected": len(expected),
    }
