"""门店送审样与激光打印拼版。输出实物尺寸的矢量图。"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from html import escape
from xml.etree import ElementTree as ET

from foundation.abi import RegisterError
from .device import measure


INK = {
    "primary": "#151919",
    "white": "#ffffff",
}


def number(n):
    return f"{n:.5f}".rstrip("0").rstrip(".") or "0"


def element(parent, name, **attrs):
    fields = {key.replace("_", "-"): str(value) for key, value in attrs.items()}
    return ET.SubElement(parent, name, fields)


def rectangle(node, area, color, outline=False):
    fields = {"x": area["x"], "y": area["y"], "width": area["w"], "height": area["h"]}
    if outline:
        element(node, "rect", **fields, fill="none", stroke=color, stroke_width=area["stroke"])
    else:
        element(node, "rect", **fields, fill=color)


def lines(node, symbol):
    group = element(
        node, "g", transform=f"translate({symbol['x']} {symbol['y']})", fill="#000",
        shape_rendering="crispEdges",
    )
    element(group, "title").text = symbol["code"]
    path = []
    for bar in symbol["bars"]:
        start, width, height = bar["left"], bar["width"], bar["height"]
        path.append(f"M{start} 0h{width}v{height}h-{width}Z")
    element(group, "path", d="".join(path))


def lettering(node, command, ink):
    baseline = round(command["y"] + command["font"] * 0.845)
    caption = element(
        node, "text", x=command["x"], y=baseline, fill=ink,
        font_size=command["font"], font_weight=command["weight"],
        font_family="Microsoft YaHei, Noto Sans CJK SC, Arial, sans-serif",
        textLength=command["w"], lengthAdjust="spacingAndGlyphs",
    )
    caption.text = command["value"]


def paint(parent, card, monochrome):
    scene = card["scene"]
    ink = INK["primary"] if monochrome else scene["ink"]
    palette = {**INK, "accent": ink}
    drawing = element(parent, "g")
    if scene["reverse"]:
        drawing.set("transform", f"translate({scene['width']} {scene['height']}) rotate(180)")
    element(drawing, "title").text = card["serial"] + " " + card["caption"]
    element(drawing, "rect", x=0, y=0, width=scene["width"], height=scene["height"], fill="#fff")
    for command in scene["operations"]:
        color = palette[command["color"]]
        op = command["op"]
        if op == "rect":
            rectangle(drawing, command, color)
        elif op == "outline":
            rectangle(drawing, command, color, True)
        elif op == "text":
            lettering(drawing, command, color)
        elif op == "symbol":
            lines(drawing, command)


def svg(width, height, across, down):
    return ET.Element("svg", {
        "xmlns": "http://www.w3.org/2000/svg", "width": number(width) + "mm",
        "height": number(height) + "mm", "viewBox": f"0 0 {across} {down}",
    })


def proof(card: dict, monochrome: bool = False):
    """按实际走纸方向预览一张标签。"""
    scene = card["scene"]
    width = measure(scene["width"], scene["dpi"]) / 1000
    height = measure(scene["height"], scene["dpi"]) / 1000
    root = svg(width, height, scene["width"], scene["height"])
    paint(root, card, monochrome)
    return {
        "serial": card["serial"], "station": card["station"],
        "width": width, "height": height, "svg": ET.tostring(root, encoding="unicode"),
    }


@dataclass(frozen=True)
class Paper:
    width: float = 210
    height: float = 297
    top: float = 12
    left: float = 9
    right: float = 9
    bottom: float = 12
    h_gap: float = 3
    v_gap: float = 4
    rotate: bool = True
    trim: bool = True
    legend: bool = True
    keep_sequence: bool = True
    monochrome: bool = False

    @property
    def across(self):
        return self.width - self.left - self.right

    @property
    def down(self):
        return self.height - self.top - self.bottom


@dataclass(frozen=True)
class Slip:
    card: dict
    x: float
    y: float
    rotated: bool = False

    @property
    def width(self):
        page = self.card["scene"]
        pixels = page["height"] if self.rotated else page["width"]
        return measure(pixels, page["dpi"]) / 1000

    @property
    def height(self):
        page = self.card["scene"]
        pixels = page["width"] if self.rotated else page["height"]
        return measure(pixels, page["dpi"]) / 1000

    def portrait(self):
        return Slip(self.card, self.x, self.y, not self.rotated)

    def position(self, page, index):
        return {
            "page": page, "number": index, "serial": self.card["serial"], "sku": self.card["sku"],
            "left": round(self.x, 3), "top": round(self.y, 3), "width": self.width,
            "height": self.height, "rotated": self.rotated,
        }

    def render(self, parent, paper):
        content = element(parent, "g", transform=f"translate({number(self.x)} {number(self.y)})")
        drawing = content
        if self.rotated:
            drawing = element(content, "g", transform=f"translate({number(self.width)} 0) rotate(90)")
        dots = self.card["scene"]
        scale = 25.4 / dots["dpi"]
        inner = element(drawing, "g", transform=f"scale({number(scale)})")
        paint(inner, self.card, paper.monochrome)
        if paper.trim:
            for x, dx in [(0, -1), (self.width, 1)]:
                for y, dy in [(0, -1), (self.height, 1)]:
                    commands = f"M{x} {y}h{dx}M{x} {y}v{dy}"
                    element(content, "path", fill="none", stroke="#848888", stroke_width=0.1, d=commands)


@dataclass
class Lane:
    left: float
    top: float
    paper: Paper
    free: float
    height: float = 0
    entries: list[Slip] = field(default_factory=list)

    @property
    def used(self):
        return sum(item.width + self.paper.h_gap for item in self.entries)

    def candidate(self, card, top_band):
        proposed = Slip(card, self.left + self.used, self.top)
        options = [proposed, proposed.portrait()] if self.paper.rotate else [proposed]
        room = self.paper.across - self.used
        allowed = [item for item in options if item.width <= room and item.height <= self.free]
        if not allowed:
            return None
        if top_band:
            return min(allowed, key=lambda item: (item.height, item.rotated))
        level = [item for item in allowed if item.height <= self.height]
        return min(level, key=lambda item: (item.width, item.rotated)) if level else None

    def place(self, card):
        choice = self.candidate(card, not self.entries)
        if choice is None:
            return False
        self.entries.append(choice)
        self.height = max(self.height, choice.height)
        return True


class Sheet:
    def __init__(self, number, paper):
        self.number = number
        self.paper = paper
        self.lanes = []

    @property
    def used(self):
        return sum(line.height + self.paper.v_gap for line in self.lanes)

    @property
    def cards(self):
        return [piece for line in self.lanes for piece in line.entries]

    def place(self, card):
        if self.lanes:
            candidates = self.lanes[-1:] if self.paper.keep_sequence else self.lanes
            for lane in candidates:
                if lane.place(card):
                    return True
        upcoming = Lane(self.paper.left, self.paper.top + self.used, self.paper, self.paper.down - self.used)
        if not upcoming.place(card):
            return False
        self.lanes.append(upcoming)
        return True

    def draw(self, title, count):
        paper = self.paper
        root = svg(paper.width, paper.height, paper.width, paper.height)
        content = self.cards
        if paper.legend:
            heading = element(
                root, "text", x=paper.left, y=paper.top - 3, font_size=3,
                font_family="Microsoft YaHei, sans-serif", fill=INK["primary"],
            )
            heading.text = f"{title}      {self.number}/{count}     {len(content)} 张"
        for piece in content:
            piece.render(root, paper)
        return ET.tostring(root, encoding="unicode")

    def summary(self):
        area = sum(piece.width * piece.height for piece in self.cards)
        ratio = round(area * 10000 / (self.paper.across * self.paper.down))
        return {
            "page": self.number, "lanes": len(self.lanes), "count": len(self.cards),
            "usage_bp": ratio, "forms": dict(Counter(slip.card["template"] for slip in self.cards)),
        }


def page_proofs(
    batch: dict, paper: dict | None = None, title: str = "", selected: list[str] | None = None,
):
    """将送审签拼入打印纸，保留裁切标记及每张签的位置。"""
    page = Paper(**paper or {})
    papers = []
    positions = []
    for card in batch["cards"]:
        if selected and card["serial"] not in selected:
            continue
        if not papers or not papers[-1].place(card):
            layer = Sheet(len(papers) + 1, page)
            if not layer.place(card):
                raise RegisterError(8, f"{card['serial']} 超出打印纸尺寸")
            papers.append(layer)
    pages = []
    heading = title or batch["reference"] + "  货架签领用单"
    for sheet in papers:
        pages.append({**sheet.summary(), "svg": sheet.draw(heading, len(papers))})
        positions.extend(item.position(sheet.number, i) for i, item in enumerate(sheet.cards, 1))
    return {
        "title": heading, "reference": batch["reference"], "sheets": len(pages),
        "labels": len(positions), "positions": positions, "pages": pages,
        "width": page.width, "height": page.height,
    }


def proof_book(pages: dict):
    """将签样按物理纸型编入连续打印页面。"""
    width, height = pages["width"], pages["height"]
    title = escape(pages["title"])
    parts = [
        '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">',
        f"<title>{title}</title>",
        "<style>",
        "body{margin:0;color:#173c37;background:#e6e8e7;font:14px 'Microsoft YaHei',sans-serif}",
        "header{display:flex;align-items:center;justify-content:space-between;padding:16px 0}",
        f"header,article{{width:{width}mm;margin:0 auto}}",
        "article{background:white;box-shadow:0 3px 16px #21392e1c;margin-bottom:16px}",
        "strong{font-weight:600}svg{display:block}p{margin:0}",
        f"@page{{size:{width}mm {height}mm;margin:0}}",
        "@media print{header{display:none}body{background:#fff}article{margin:0;box-shadow:none;",
        "break-after:page}article:last-of-type{break-after:auto}}",
        "</style></head><body>",
        f"<header><strong>{title}</strong><p>{pages['labels']} 张标签 · {pages['sheets']} 页</p></header>",
    ]
    for page in pages["pages"]:
        parts.extend(["<article>", page["svg"], "</article>"])
    parts.append("</body></html>")
    return {"html": "\n".join(parts), "title": pages["title"], "pages": pages["sheets"]}
