"""LP 系列标签绘制。版式设计坐标采用每毫米八格，实际输出按打印头分辨率换算。"""

from __future__ import annotations

from dataclasses import dataclass, field

from foundation.abi import RegisterError
from foundation.devices import display_width, typeset
from foundation.sales_cube import nearest
from foundation.symbol import encode_symbol

from .device import Layout, Printer, Workshop, dots


@dataclass(frozen=True)
class Area:
    x: int
    y: int
    width: int
    height: int

    @property
    def right(self):
        return self.x + self.width

    @property
    def bottom(self):
        return self.y + self.height

    def fits(self, width, height):
        return self.x >= 0 and self.y >= 0 and self.right <= width and self.bottom <= height

    def export(self):
        return {"x": self.x, "y": self.y, "w": self.width, "h": self.height}


@dataclass
class Scene:
    dpi: int
    width: int
    height: int
    ink: str
    reverse: bool
    operations: list = field(default_factory=list)
    warnings: list = field(default_factory=list)

    def note(self, issue: str, name: str, message: str):
        self.warnings.append({"issue": issue, "field": name, "message": message})

    def command(self, op, name, area, **fields):
        if not area.fits(self.width, self.height):
            self.note("outside", name, "图元超过签纸范围")
        self.operations.append({"op": op, "name": name, **area.export(), **fields})

    def export(self):
        return {
            "dpi": self.dpi, "width": self.width, "height": self.height,
            "ink": self.ink, "reverse": self.reverse, "operations": self.operations,
            "warnings": self.warnings,
        }


class Composer:
    def __init__(self, template: Layout, station: Printer, company):
        self.form = template
        self.device = station
        self.company = company
        self.frame = Scene(
            station.dpi, station.across, station.down, template.color, station.reverse ^ template.rotate,
        )
        self.barcode = None
        self.left = station.shift_x + (station.across - dots(template.width, station.dpi)) // 2
        self.top = station.shift_y + (station.down - dots(template.height, station.dpi)) // 2

    def length(self, units):
        return nearest(units * self.device.dpi * 10, 2032)

    def area(self, x, y, width, height):
        left = self.length(x)
        top = self.length(y)
        return Area(
            left + self.left, top + self.top, self.length(x + width) - left, self.length(y + height) - top,
        )

    def solid(self, name, x, y, width, height, ink="accent"):
        area = self.area(x, y, width, height)
        self.frame.command("rect", name, area, color=ink)

    def line(self, name, x, y, width, height=2):
        self.solid(name, x, y, width, height, "primary")

    def box(self, name, x, y, width, height, stroke):
        area = self.area(x, y, width, height)
        self.frame.command("outline", name, area, stroke=self.length(stroke), color="primary")

    def encoded(self, name, content):
        codepage = self.device.encoding
        raw = content.encode(codepage, errors="replace")
        restored = raw.decode(codepage)
        if restored != content:
            self.frame.note("glyph", name, f"{codepage} 字库缺字")
        return restored

    def single(self, name, text, area, font, align, color, strong):
        encoding = self.device.encoding
        occupied = nearest(display_width(text, encoding) * font, 2)
        if occupied > area.width:
            self.frame.note("wide", name, "单行超过指定宽度")
        extra = max(0, area.width - occupied)
        shift = extra if align == "right" else extra // 2 if align == "center" else 0
        top = area.y + max(0, (area.height - font) // 2)
        extent = Area(area.x + shift, top, occupied, font)
        self.frame.command(
            "text", name, extent, font=font, color=color,
            weight=700 if strong else 400, value=text,
        )

    def caption(
        self, name, text, x, y, width, height, size, align="left",
        color="primary", strong=False, minimum=12, wrap=1,
    ):
        if not text:
            return
        text = self.encoded(name, str(text))
        region = self.area(x, y, width, height)
        font = self.length(size)
        limit = self.length(minimum)
        encoding = self.device.encoding
        used = display_width(text, encoding)
        if wrap == 1:
            if used:
                font = min(font, max(limit, 2 * region.width // used))
            self.single(name, text, region, font, align, color, strong)
            return
        while True:
            count = max(1, 2 * region.width // font)
            lines = typeset(text, count, encoding, keep_words=True)
            if len(lines) <= wrap and len(lines) * font <= region.height:
                break
            if font <= limit:
                self.frame.note("rows", name, f"内容需要 {len(lines)} 行")
                break
            font -= 1
        accepted = lines[:wrap]
        step = max(font, region.height // max(1, len(accepted)))
        for row, line in enumerate(accepted):
            line_box = Area(region.x, region.y + row * step, region.width, step)
            self.single(name, line.text, line_box, font, align, color, strong)

    def bars(self, data, x, y, width, height, human=True):
        area = self.area(x, y, width, height)
        caption = self.length(18) if human else 0
        params = {
            "text": data["barcode"], "format": data.get("format", "auto"),
            "check": data.get("check", False), "ratio": data.get("ratio", 3),
            "height": area.height - caption - self.length(4), "extension": self.length(4),
        }
        symbol = encode_symbol(**params, unit=self.device.module)
        if symbol["width"] > area.width:
            unit = area.width // symbol["modules"]
            if unit < 1:
                raise RegisterError(8, "条码窄线已不足一个打印点，请改用大号箱签")
            symbol = encode_symbol(**params, unit=unit)
        if symbol["unit"] < 2:
            self.frame.note("narrow", "barcode", "窄线只有一个打印点")
        start = area.x + (area.width - symbol["width"]) // 2
        bounds = Area(start, area.y, symbol["width"], symbol["height"])
        self.frame.command(
            "symbol", "barcode", bounds, color="primary", bars=symbol["bars"],
            code=symbol["text"], unit=symbol["unit"], format=symbol["format"],
            ratio=symbol["ratio"], checked=symbol["checked"],
        )
        self.barcode = {key: value for key, value in symbol.items() if key not in ("bars", "bits")}
        if human:
            label = Area(area.x, area.bottom - caption, area.width, caption)
            self.single("numbers", symbol["text"], label, self.length(16), "center", "primary", False)

    def rail(self, data, width, caption, owner=""):
        self.solid("company_band", 12, 10, 112, 30)
        self.caption("company", self.company, 16, 10, 104, 30, 18, "center", "white", True)
        self.caption("class", caption, 138, 10, width - 310, 30, 18, color="accent", strong=True)
        self.caption("store", owner or data["store"], width - 165, 10, 149, 30, 17, "right")
        self.line("header_rule", 12, 45, width - 24)

    def foot(self, data, width, base):
        self.line("footer_rule", 12, base, width - 24, 1)
        trace = data["serial"]
        if data.get("reprint"):
            trace += f" 补{data['reprint']}"
        location = data.get("placement") or data.get("article", "")
        self.caption("location", location, 14, base + 3, width // 2 - 18, 20, 15)
        self.caption("serial", trace, width // 2 + 4, base + 3, width // 2 - 18, 20, 15, "right")

    def price(self, data, field, x, y, width, height):
        final = data[field]
        whole, dot, fractions = final.partition(".")
        space = 79 if dot else 0
        self.caption("whole", whole, x, y, width - space, height, height - 2, "right", "accent", True, 24)
        if dot:
            self.caption(
                "cents", dot + fractions, x + width - space, y + height // 3,
                space, height - height // 3 - 2, height // 2, "left", "accent", True, 16,
            )

    def paint_shelf(self, data):
        self.rail(data, 512, self.form.title or self.form.label)
        self.caption("name", data["name"], 14, 52, 484, 46, 34, strong=True, minimum=18)
        self.caption("features", data["features"], 14, 101, 479, 23, 19)
        self.caption("article", data["article"], 14, 135, 195, 30, 20)
        self.caption("measure", data["unit_caption"], 14, 167, 195, 29, 21, color="accent")
        self.price(data, "selling", 206, 124, 286, 73)
        self.bars(data, 14, 208, 484, 72)
        self.foot(data, 512, 286)

    def paint_special(self, data):
        self.rail(data, 512, data["campaign"] or "当期优惠")
        self.caption("name", data["name"], 14, 51, 484, 41, 32, strong=True)
        self.caption("was", data["origin_text"], 16, 99, 183, 28, 22)
        self.caption("saving", data["saving"], 16, 129, 183, 28, 20, color="accent", strong=True)
        self.caption("measure", data["unit_caption"], 16, 155, 183, 24, 17)
        self.price(data, "selling", 192, 97, 307, 73)
        period = data["period"] or data["expiry_text"]
        self.caption("campaign_end", period, 14, 179, 484, 22, 17, "center")
        self.bars(data, 14, 207, 484, 73)
        self.foot(data, 512, 286)

    def paint_weighed(self, data):
        self.rail(data, 512, "门店包装", data["article"])
        self.caption("name", data["name"], 14, 51, 484, 42, 33, strong=True)
        self.caption("mass", data["weight_text"], 15, 98, 225, 28, 22, strong=True)
        self.caption("tare", data["tare_text"], 15, 127, 225, 21, 16)
        self.caption("price", data["unit_price"], 15, 153, 225, 26, 20)
        self.caption("heading", "实付金额", 252, 97, 246, 20, 16, "right")
        self.price(data, "amount_text", 222, 114, 274, 61)
        self.caption("packed", data["packed_text"], 14, 182, 235, 19, 15)
        self.caption("expiry", data["expiry_text"], 252, 182, 245, 19, 15, "right")
        self.bars(data, 14, 208, 484, 72)
        self.foot(data, 512, 286)

    def paint_carton(self, data):
        self.rail(data, 640, "到货验收 · " + data["message"], data["ticket"])
        self.caption("name", data["name"], 16, 55, 602, 53, 38, strong=True, wrap=2)
        self.caption("article", data["article"], 16, 116, 286, 25, 20)
        self.caption("batch", data["batch_text"], 323, 116, 293, 25, 20, "right")
        self.line("body_rule", 15, 146, 604)
        self.caption("amount", data["pack"], 16, 155, 348, 62, 46, strong=True, color="accent")
        self.box("carton_frame", 403, 155, 212, 59, 2)
        self.caption("carton", data["pack_mark"], 408, 159, 202, 51, 38, "center", "accent", True)
        self.caption("purchase", data["purchase_text"], 16, 224, 327, 24, 17)
        self.caption("expiry", data["expiry_text"], 350, 224, 269, 24, 17, "right")
        self.bars(data, 16, 258, 602, 104)
        self.foot(data, 640, 368)

    def compose(self, item):
        design = getattr(self, "paint_" + self.form.code)
        design(item["data"])
        if self.form.border:
            width = round(self.form.width * 8)
            height = round(self.form.height * 8)
            self.box("border", 4, 4, width - 8, height - 8, 1)
        return {
            "station": self.device.code, "stock": self.device.paper, "template": self.form.code,
            "serial": item["serial"], "ref": item["ref"], "sku": item["sku"], "copy": item["copy"],
            "caption": item["name"], "edition": self.form.edition, "barcode": self.barcode,
            "scene": self.frame.export(),
        }


def render_ticket(
    label: dict, station: str = "", printers: list[dict] | None = None,
    templates: list[dict] | None = None, company: str = "",
):
    """按机型和纸张把单份标签绘制为打印点阵指令。"""
    shop = Workshop(printers, templates, company)
    if not station:
        devices = shop.select(label)
        if not devices:
            raise RegisterError(2, "找不到相应标签机")
        station = devices[0].code
    printer, template = shop.profile(station, label["template"])
    return Composer(template, printer, shop.company).compose(label)


def render_batch(
    run: dict, plan: dict, printers: list[dict] | None = None,
    templates: list[dict] | None = None, company: str = "",
):
    """按生产顺序排印各台签机的任务，记录任何占位和缺字情况。"""
    shop = Workshop(printers, templates, company)
    inputs = {task["serial"]: task for task in run["labels"]}
    cards = []
    attention = []
    for row in plan["plan"]:
        item = inputs[row["serial"]]
        device, form = shop.profile(row["station"], item["template"])
        try:
            label = Composer(form, device, shop.company).compose(item)
        except (RegisterError, ValueError) as error:
            attention.append({
                "station": device.code, "serial": item["serial"], "sku": item["sku"],
                "issue": "format", "message": str(error),
            })
            continue
        for warning in label["scene"]["warnings"]:
            attention.append({
                "station": device.code, "serial": item["serial"], "sku": item["sku"], **warning,
            })
        cards.append({**label, "position": row["position"], "index": row["index"]})
    return {
        "reference": run["reference"], "cards": cards, "prepared": len(cards),
        "attention": attention, "rejected": plan["assigned"] - len(cards),
    }
