"""单柜台流水处理。

供不连接总部的价签台、收款机及交班机使用。一次作业对应一个班次，
在交易和挂起的销售单之间保留行级价格与折让信息。
"""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass
from datetime import datetime
from typing import Iterable

from . import drawer
from .abi import RegisterError
from .bridge import price_line
from .measures import ScaleButton, Unit, parse_label
from .receipt import Roll
from .tariffs import PriceBook, PriceNotice, PriceSource, Visit


@dataclass(frozen=True)
class ShelfItem:
    sku: str
    name: str
    price: int
    unit: str = "件"
    weighted: bool = False
    tax_bp: int = 0
    barcode: str = ""
    plu: int = 0
    tare: int = 0
    tags: tuple[str, ...] = ()

    @property
    def button(self) -> ScaleButton:
        unit = {"kg": Unit.KG, "千克": Unit.KG, "公斤": Unit.KG, "斤": Unit.JIN}
        return ScaleButton(self.plu, unit.get(self.unit, Unit.EACH), self.price, self.tare)


def _offer(values: dict) -> PriceNotice:
    fields = dict(values)
    if isinstance(fields.get("type"), str):
        fields["type"] = PriceSource[fields["type"].upper()]
    return PriceNotice(**fields)


class Catalogue:
    def __init__(self, products: Iterable[dict], offers: dict[str, list[dict]] | None = None):
        self.items = {}
        self.aliases = {}
        self.scales = {}
        self.notices = {}
        for raw in products:
            item = ShelfItem(**raw)
            self.items[item.sku] = item
            for alias in (item.sku, item.barcode, *item.tags):
                if alias:
                    self.aliases[alias] = item.sku
            if item.plu:
                self.scales[item.plu] = item.sku
        for sku, changes in (offers or {}).items():
            self.notices[sku] = PriceBook(_offer(row) for row in changes)

    def resolve(self, code: str) -> tuple[ShelfItem, dict | None]:
        if code in self.aliases:
            return self.items[self.aliases[code]], None
        if len(code) == 13 and code[:2] in ("20", "21", "22", "23"):
            label = parse_label(code)
            if label["plu"] in self.scales:
                item = self.items[self.scales[label["plu"]]]
                return item, item.button.scan(code)
        raise RegisterError(2, f"找不到编码 {code} 对应的在售商品")

    def quote(
        self,
        code: str,
        at: datetime,
        qty_milli: int = 1000,
        level: int = 0,
        override: int | None = None,
    ) -> dict:
        item, scale = self.resolve(code)
        if scale:
            qty_milli = scale["quantity"]
        price = override if override is not None else item.price
        reading = {
            "sku": item.sku,
            "name": item.name,
            "unit": item.unit,
            "price": price,
            "qty_milli": qty_milli,
            "weighted": item.weighted,
            "tax_bp": item.tax_bp,
        }
        if scale:
            reading["weighed"] = scale
        if override is None and item.sku in self.notices:
            visit = Visit(at, item.price, qty_milli, level=level, tax_bp=item.tax_bp)
            chosen = self.notices[item.sku].quote(visit)
            return {**reading, **chosen["totals"], "offer": chosen["ticket"]}
        return {**reading, **price_line(price, qty_milli, tax_bp=item.tax_bp)}


class Workstation:
    def __init__(
        self,
        catalogue: Catalogue,
        operator: str,
        register: str = "01",
        store: str = "澄屿百货",
        opening: int = 0,
        roll: Roll | None = None,
    ):
        self.catalogue = catalogue
        self.operator = operator
        self.register = register
        self.store = store
        self.opening = opening
        self.roll = roll or Roll()
        self.current = []
        self.holds = OrderedDict()
        self.receipts = OrderedDict()
        self.journal = []
        self.ended = False
        self.member_level = 0
        self.cancelled = set()

    def scan(self, code: str, at: str, qty_milli: int = 1000, override: int | None = None) -> dict:
        moment = datetime.fromisoformat(at)
        line = self.catalogue.quote(code, moment, qty_milli, self.member_level, override)
        self.current.append(line)
        return {"item": line, "number": len(self.current)}

    def identify(self, level: int) -> dict:
        self.member_level = level
        return {"level": self.member_level}

    def erase(self, number: int) -> dict:
        if number < 1 or number > len(self.current):
            raise RegisterError(2, "销售单中没有此行")
        removed = self.current.pop(number - 1)
        return {"removed": removed, "remaining": len(self.current)}

    def park(self, name: str) -> dict:
        if not self.current or name in self.holds:
            raise RegisterError(9, "请给当前非空销售单指定新的挂单号")
        data = {"name": name, "level": self.member_level, **self.subtotal()}
        self.holds[name] = data
        self.current = []
        self.member_level = 0
        return data

    def resume(self, name: str) -> dict:
        if self.current:
            raise RegisterError(4, "请先处理当前销售单")
        if name not in self.holds:
            raise RegisterError(2, "找不到挂单号")
        held = self.holds.pop(name)
        self.current = list(held["lines"])
        return self.subtotal()

    def subtotal(self) -> dict:
        total = {
            name: sum(line[name] for line in self.current)
            for name in ("gross", "net", "discount", "tax", "ex_tax")
        }
        total["lines"] = list(self.current)
        return total

    def pay(self, at: str, payments: list[dict]) -> dict:
        if not self.current:
            raise RegisterError(4, "销售单为空")
        cart = self.subtotal()
        number = len(self.receipts) + 1
        applied = drawer.tender(cart["net"], payments, number)
        if not applied["complete"]:
            return applied
        ticket_id = f"{self.register}-{number:06}"
        transaction = {
            "id": ticket_id,
            "store": self.store,
            "register": self.register,
            "operator": self.operator,
            "created_at": at,
            "level": self.member_level,
            **cart,
            **applied,
        }
        self.receipts[ticket_id] = transaction
        self.journal.extend(applied["payments"])
        self.current = []
        self.member_level = 0
        return {**transaction, "output": self.roll.sale(transaction)}

    def void(self, ticket: str) -> dict:
        if ticket in self.cancelled:
            raise RegisterError(9, "原单已作废")
        if ticket not in self.receipts:
            raise RegisterError(2, "找不到本班次销售单")
        data = self.receipts[ticket]
        self.journal.extend(drawer.reverse(data["payments"]))
        self.cancelled.add(ticket)
        return {"id": ticket, "operation": "void", "amount": data["net"]}

    def print_copy(self, ticket: str) -> dict:
        if ticket not in self.receipts:
            raise RegisterError(2, "找不到本班次销售单")
        data = self.receipts[ticket]
        caption = "作废存根" if ticket in self.cancelled else "顾客联（补印）"
        return {"id": ticket, "output": self.roll.sale({**data, "title": caption})}

    def adjust(self, operation: str, amount: int, memo: str) -> dict:
        if operation not in drawer.OPERATIONS[4:]:
            raise RegisterError(3, "请选择备用金、缴款或报销类业务")
        movement = {"operation": operation, "amount": amount, "memo": memo}
        self.journal.append(movement)
        return {**movement, "position": len(self.journal)}

    def end(self, counted: list[dict]) -> dict:
        if self.holds or self.current:
            raise RegisterError(4, "尚有销售单待处理")
        statement = drawer.close(self.opening, self.journal, counted)
        self.ended = True
        return {**statement, "output": self.roll.shift(self.register, self.operator, statement)}

    def process(self, action: str, **params) -> dict:
        if self.ended and action != "print_copy":
            raise RegisterError(6, "当前班次已结束")
        methods = {
            "scan": self.scan,
            "identify": self.identify,
            "erase": self.erase,
            "park": self.park,
            "resume": self.resume,
            "subtotal": self.subtotal,
            "pay": self.pay,
            "void": self.void,
            "print_copy": self.print_copy,
            "adjust": self.adjust,
            "end": self.end,
        }
        if action not in methods:
            raise RegisterError(3, f"不支持的柜台业务 {action}")
        return methods[action](**params)


def post_shift(
    products: list[dict],
    operator: str,
    actions: list[dict],
    offers: dict[str, list[dict]] | None = None,
    printer: dict | None = None,
    **options,
) -> list[dict]:
    """依次处理收银操作，返回台面提示、单据及交班表。"""
    catalogue = Catalogue(products, offers)
    roll = Roll(**(printer or {}))
    workstation = Workstation(catalogue, operator, roll=roll, **options)
    return [workstation.process(**event) for event in actions]
