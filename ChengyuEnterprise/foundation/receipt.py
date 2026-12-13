"""柜台收据和对账联排版。

每条记录按纸卷有效列数折行，金额列保留至行尾。返回字符串数组，
发送到设备适配器之前不加页尾走纸指令。
"""

from __future__ import annotations

import unicodedata
from collections import OrderedDict
from dataclasses import dataclass
from typing import Iterable


def decimal(value: int, places: int = 2, trim: bool = False) -> str:
    sign = "-" if value < 0 else ""
    if not places:
        return str(value)
    whole, subunits = divmod(abs(value), 10 ** places)
    digits = f"{subunits:0{places}d}"
    if trim:
        digits = digits.rstrip("0")
    fraction = "." + digits if digits else ""
    return f"{sign}{whole}{fraction}"


def cell_width(ch: str) -> int:
    if unicodedata.combining(ch) or unicodedata.category(ch) in ("Cf", "Cc"):
        return 0
    return 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1


def width(text: str) -> int:
    return sum(cell_width(ch) for ch in text)


def wrap(text: str, columns: int) -> list[str]:
    result = []
    buf = []
    used = 0
    for ch in text:
        if ch in "\r\n":
            if ch == "\n":
                result.append("".join(buf))
                buf.clear()
                used = 0
            continue
        length = cell_width(ch)
        if used and used + length > columns:
            result.append("".join(buf))
            buf.clear()
            used = 0
        buf.append(ch)
        used += length
    if buf:
        result.append("".join(buf))
    return result


def group_lines(lines: Iterable[dict]) -> list[dict]:
    """合并连续扫码的同类销售行，称重品保留包装级明细。"""
    groups = OrderedDict()
    for position, item in enumerate(lines, 1):
        key = (
            item["sku"],
            item.get("unit", "件"),
            item.get("tax_bp", 0),
            position if item.get("weighted") else None,
        )
        if key not in groups:
            groups[key] = dict(item)
            continue
        old = groups[key]
        for column in ("qty_milli", "gross", "net", "discount", "tax"):
            old[column] = old.get(column, 0) + item.get(column, 0)
    return list(groups.values())


@dataclass(frozen=True)
class Roll:
    columns: int = 42
    currency: str = "CNY"
    places: int = 2
    compact: bool = False

    def money(self, value: int) -> str:
        return decimal(value, self.places)

    def line(self, left: str, right: str = "") -> list[str]:
        if not right:
            return wrap(left, self.columns)
        gap = self.columns - width(left) - width(right)
        if gap >= 1:
            return [left + " " * gap + right]
        left_lines = wrap(left, self.columns)
        right_lines = wrap(right, self.columns)
        return left_lines + [
            " " * max(0, self.columns - width(chunk)) + chunk for chunk in right_lines
        ]

    def center(self, text: str) -> list[str]:
        return [
            " " * max(0, (self.columns - width(chunk)) // 2) + chunk
            for chunk in wrap(text, self.columns)
        ]

    def divider(self, char: str = "-") -> str:
        return char * self.columns

    def item(self, row: dict) -> list[str]:
        heading = f"{row['sku']}  {row['name']}"
        quantity = decimal(row["qty_milli"], 3, trim=True)
        amount = row.get("price", row.get("unit_price", 0))
        unit = row.get("unit", "件")
        details = self.line(heading)
        details += self.line(f"  {quantity}{unit} × {self.money(amount)}", self.money(row["gross"]))
        if row.get("discount"):
            details += self.line("  优惠", self.money(-row["discount"]))
        if row.get("batch"):
            details += self.line("  批号", str(row["batch"]))
        if row.get("serial"):
            details += self.line("  序列号", str(row["serial"]))
        return details

    def vat_summary(self, lines: list[dict]) -> list[str]:
        groups = {}
        for item in lines:
            rate = item.get("tax_bp", 0)
            net, vat = groups.get(rate, (0, 0))
            groups[rate] = net + item["net"], vat + item.get("tax", 0)
        if not any(groups.keys()):
            return []
        text = [self.divider()]
        for rate, (net, vat) in sorted(groups.items()):
            caption = f"价内税 {decimal(rate, 2, True)}%"
            text += self.line(caption, self.money(vat))
            text += self.line("  未税金额", self.money(net - vat))
        return text

    def sale(self, receipt: dict) -> list[str]:
        body = self.center(receipt.get("store", "澄屿百货"))
        body += self.center(receipt.get("title", "销售凭证"))
        body += self.line("交易号", str(receipt["id"]))
        body += self.line("收银员", receipt.get("operator", ""))
        if receipt.get("created_at"):
            body += self.line("开单时间", str(receipt["created_at"]))
        if receipt.get("register"):
            body += self.line("收银机", str(receipt["register"]))
        if receipt.get("original"):
            body += self.line("原交易号", str(receipt["original"]))
        body.append(self.divider())
        rows = receipt["lines"]
        printed = group_lines(rows) if self.compact else rows
        for row in printed:
            body += self.item(row)
        body.append(self.divider("="))
        body += self.line("商品金额", self.money(receipt["gross"]))
        body += self.line("本次节省", self.money(receipt["discount"]))
        body += self.line(f"合计 {self.currency}", self.money(receipt["net"]))
        for part in receipt.get("payments", ()):
            method = part["method"]
            caption = _PAYMENT_NAMES.get(method, method)
            body += self.line(caption, self.money(part["amount"]))
        if "change" in receipt:
            body += self.line("找回", self.money(receipt["change"]))
        body += self.vat_summary(rows)
        body.append(self.divider())
        if receipt.get("notes"):
            for note in receipt["notes"]:
                body += self.line(str(note))
        body += self.center(receipt.get("footer", "感谢惠顾，欢迎再次光临"))
        return body

    def shift(self, register: str, cashier: str, close: dict) -> list[str]:
        body = self.center("交班清点表")
        body += self.line("收银机", register)
        body += self.line("交班人", cashier)
        body.append(self.divider())
        for key, caption in _SHIFT_ROWS:
            if key in ("tickets", "voids", "credits"):
                body += self.line(caption, str(close[key]))
            elif key == "-":
                body.append(self.divider())
            else:
                body += self.line(caption, self.money(close[key]))
        body += ["", "复核人 ____________________"]
        return body


_PAYMENT_NAMES = {
    "cash": "现金",
    "card": "银行卡",
    "wallet": "钱包",
    "gift": "礼品卡",
    "paper": "纸券",
    "account": "单位挂账",
}

_SHIFT_ROWS = (
    ("tickets", "销售笔数"),
    ("sales", "销售金额"),
    ("voids", "作废笔数"),
    ("reversals", "作废金额"),
    ("credits", "退款笔数"),
    ("refunds", "退款金额"),
    ("-", ""),
    ("card", "银行卡净收"),
    ("wallet", "钱包净收"),
    ("gift", "礼品卡净收"),
    ("paper", "纸券净收"),
    ("account", "单位挂账"),
    ("-", ""),
    ("opening", "开班备用金"),
    ("cash_in", "现金收取"),
    ("change", "现金找赎"),
    ("cash_reversed", "作废退回"),
    ("cash_out", "退款付现"),
    ("deposits", "补入备用金"),
    ("drops", "中途缴款"),
    ("expenses", "零用支出净额"),
    ("returned", "归还备用金"),
    ("-", ""),
    ("expected", "应有金额"),
    ("counted", "实点金额"),
    ("over_short", "长短款"),
)
