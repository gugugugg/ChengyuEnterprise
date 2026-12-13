"""跨币收款、原路退货和收单复核。"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from typing import Iterable

from .abi import RegisterError
from .bridge import basket
from .cash_fx import credit_piece, distribute
from .forex import Market, convert, fee_quote, money
from .freight import Remainder, share_amount
from .member import member_offer
from .returns import refund_amount
from .timebook import Timetable


@dataclass(frozen=True)
class Channel:
    code: str
    kind: str
    currency: str
    label: str = ""
    rate_mode: str = "mid"
    fee_bp: int = 0
    minimum: int = 0
    maximum: int = 0
    fixed: int = 0
    recovery_bp: int = 10000
    cash_step: int = 1
    settlement: str = ""
    change: bool = False
    account: str = ""
    clearing_days: int = 0
    refund_rank: int = 0

    @property
    def allow_change(self):
        return self.change or self.kind == "cash"

    @property
    def customer_rate(self):
        return self.rate_mode == "counter"

    @property
    def fees(self):
        return {
            "fee_bp": self.fee_bp, "fixed": self.fixed,
            "minimum": self.minimum, "maximum": self.maximum,
            "recovery_bp": self.recovery_bp, "inclusive": True,
        }


@dataclass
class Tender:
    channel: Channel
    ticket: str
    serial: str
    currency: str
    tendered: int
    converted: int
    applied: int
    change: int
    exchange: dict
    fee: int
    returned: int = 0
    credit: int = 0
    fee_back: int = 0

    @property
    def available(self):
        return self.applied - self.returned

    @property
    def source(self):
        return self.channel.currency

    @property
    def paid(self):
        return self.tendered

    def detail(self):
        return {
            "ticket": self.ticket, "serial": self.serial,
            "channel": self.channel.code, "kind": self.channel.kind,
            "label": self.channel.label or self.channel.code,
            "source": self.source, "target": self.currency,
            "given": self.tendered, "converted": self.converted,
            "applied": self.applied, "change": self.change,
            "fee": self.fee, "remaining": self.available,
            "returned": self.returned, "credit": self.credit,
            "fee_back": self.fee_back,
            "source_rate": self.exchange["source_rate"],
            "target_rate": self.exchange["target_rate"],
            "quote": self.exchange,
        }

    def cancel(self, amount: int, at: str, market: Market, region: str):
        if amount > self.available:
            raise RegisterError(7, "退款额超过该种支付方式剩余可返金额")
        refundable = self.tendered
        if self.change:
            refundable = convert(
                self.applied, self.currency, self.source,
                self.exchange["target_rate"], self.exchange["source_rate"],
            )
        row = credit_piece(
            refundable, self.applied, amount, self.fee,
            self.returned, self.credit, self.fee_back,
            self.channel.cash_step, self.channel.recovery_bp,
        )
        credit = row["receive"]
        if self.channel.kind == "card" and self.source != self.currency:
            current = market.pair(self.currency, self.source, at, region, self.channel.customer_rate)
            credit = convert(
                amount, self.currency, self.source, current["source_rate"], current["target_rate"],
            )
        self.returned += amount
        self.credit += credit
        self.fee_back += row["fee"]
        return {
            "ticket": self.ticket, "serial": self.serial, "channel": self.channel.code,
            "source": self.source, "target": self.currency,
            "given": credit, "booked": amount, "recovered_fee": row["fee"],
            "available": self.available, "closed": not self.available,
            "original_rate": self.exchange["source_rate"],
            "label": money(credit, self.source),
        }


@dataclass
class RetailLine:
    line: int
    sku: str
    name: str
    qty_milli: int
    unit_price: int
    gross: int
    discount: int
    net: int
    tax: int
    tax_bp: int
    credited: int = 0
    returned: int = 0

    def reverse(self, quantity: int):
        if quantity <= 0:
            raise RegisterError(1, "退货数量应为正数")
        charged = refund_amount(self.net, self.qty_milli, self.credited, quantity)
        tax = refund_amount(self.tax, self.qty_milli, self.credited, quantity)
        self.credited += quantity
        self.returned += charged
        return {
            "line": self.line, "sku": self.sku,
            "qty_milli": quantity, "amount": charged,
            "tax": tax, "remaining": self.qty_milli - self.credited,
        }


def ticket_lines(items: list[dict], member: dict | None = None) -> list[RetailLine]:
    entries = []
    batch = []
    for source in items:
        batch.append({
            "unit_price": source["unit_price"], "qty_milli": source.get("qty_milli", 1000),
            "discount_bp": source.get("discount_bp", 0), "tax_bp": source.get("tax_bp", 0),
        })
    original = basket(batch)
    if member:
        awarded = member_offer(original["net"], **member)
        discounts = share_amount(
            awarded["discount"], [row["net"] for row in original["lines"]], Remainder.FRACTIONS,
        )
    else:
        discounts = [0] * len(items)
    for line, (item, request, result, share) in enumerate(zip(items, batch, original["lines"], discounts), 1):
        net = result["net"] - share
        rate = request["tax_bp"]
        tax = (net * rate + (10000 + rate) // 2) // (10000 + rate) if rate else 0
        entries.append(RetailLine(
            line, item["sku"], item.get("name", ""), request["qty_milli"], request["unit_price"],
            result["gross"], result["discount"] + share, net, tax, rate,
        ))
    return entries


@dataclass
class Bill:
    ticket: str
    store: str
    at: str
    day: str
    currency: str
    region: str
    lines: list[RetailLine]
    tenders: list[Tender] = field(default_factory=list)
    reversals: list[str] = field(default_factory=list)

    @property
    def gross(self):
        return sum(line.gross for line in self.lines)

    @property
    def net(self):
        return sum(line.net for line in self.lines)

    @property
    def tax(self):
        return sum(line.tax for line in self.lines)

    @property
    def returned(self):
        return sum(line.returned for line in self.lines)

    @property
    def open(self):
        return self.net - self.returned

    @property
    def due(self):
        return self.net - sum(row.applied for row in self.tenders)

    def accept(
        self, channel: Channel, amount: int, market: Market, serial: str, rate_at: str = "",
    ):
        if amount <= 0:
            raise RegisterError(1, "收款金额应为正")
        if not self.due:
            raise RegisterError(6, "销售单已结清")
        source = channel.currency
        exchange = market.pair(source, self.currency, rate_at or self.at, self.region, channel.customer_rate)
        converted = convert(amount, source, self.currency, exchange["source_rate"], exchange["target_rate"])
        change = max(0, converted - self.due)
        if change and not channel.allow_change:
            raise RegisterError(7, f"{channel.label or channel.code} 不能超付")
        applied = converted - change
        fee = fee_quote(applied, self.currency, self.currency, "1", "1", **channel.fees)["fee"]
        line = Tender(
            channel, self.ticket, serial, self.currency, amount, converted, applied, change,
            exchange, fee,
        )
        self.tenders.append(line)
        return line

    def refund(
        self, ticket: str, at: str, lines: list[dict], market: Market, priority: list[str],
    ):
        if self.due:
            raise RegisterError(4, "原单收款未完成")
        by_line = {item.line: item for item in self.lines}
        detail = []
        for row in lines:
            item = by_line[row["line"]]
            detail.append(item.reverse(row["qty_milli"]))
        value = sum(item["amount"] for item in detail)
        left = value

        def sequence(tender: Tender):
            code = tender.channel.code
            preference = priority.index(code) if code in priority else len(priority)
            return preference, tender.channel.refund_rank

        refunds = []
        for tender in sorted(self.tenders, key=sequence):
            if left <= 0:
                break
            amount = min(tender.available, left)
            if amount:
                refunds.append(tender.cancel(amount, at, market, self.region))
                left -= amount
        if left:
            raise RegisterError(7, "原路返还金额不足")
        self.reversals.append(ticket)
        return {
            "ticket": ticket, "original": self.ticket, "at": at, "store": self.store,
            "currency": self.currency, "amount": value, "lines": detail,
            "tax": sum(row["tax"] for row in detail),
            "payments": refunds, "balance": self.open, "closed": not self.open,
        }

    def detail(self):
        return {
            "ticket": self.ticket, "store": self.store, "at": self.at, "day": self.day,
            "currency": self.currency, "gross": self.gross, "discount": self.gross - self.net,
            "net": self.net, "tax": self.tax, "returned": self.returned, "balance": self.open,
            "unpaid": self.due, "reversals": self.reversals,
            "lines": [vars(row) for row in self.lines],
            "payments": [item.detail() for item in self.tenders],
        }


class Desk:
    def __init__(
        self, quotes: list[dict], channels: list[dict], branches: list[dict],
        schedule: dict | None = None,
    ):
        self.prices = Market.from_rows(quotes)
        self.channels = {item["code"]: Channel(**item) for item in channels}
        self.branches = {item["store"]: item for item in branches}
        self.timing = Timetable(**schedule) if schedule else None
        self.orders = {}
        self.credits = []
        self.journal = []

    def moments(self, store: str, at: str):
        if self.timing is None:
            return at, at[:10]
        timing = self.timing.event(store, at)
        return timing["time"]["utc"], timing["day"]

    def open(
        self, ticket: str, store: str, at: str, items: list[dict],
        member: dict | None = None,
    ) -> Bill:
        if ticket in self.orders:
            raise RegisterError(9, "收款交接号重复")
        branch = self.branches[store]
        issued, day = self.moments(store, at)
        bill = Bill(
            ticket, store, issued, day, branch["currency"], branch.get("region", ""),
            ticket_lines(items, member),
        )
        self.orders[ticket] = bill
        return bill

    def tender(
        self, ticket: str, channel: str, amount: int,
        at: str = "", serial: str = "", rate_at: str = "",
    ):
        bill = self.orders[ticket]
        instrument = self.channels[channel]
        number = serial or f"{ticket}/{len(bill.tenders) + 1}"
        item = bill.accept(instrument, amount, self.prices, number, rate_at)
        self.journal.append({
            "ticket": bill.ticket, "store": bill.store, "day": bill.day, "at": at or bill.at,
            "serial": number, "channel": channel, "method": instrument.kind,
            "kind": "sale", "source": item.source, "target": item.currency,
            "amount": item.tendered, "booked": item.applied,
            "converted": item.converted, "change": item.change, "fee": item.fee,
        })
        return item

    def sale(
        self, ticket: str, store: str, at: str, items: list[dict], payments: list[dict],
        member: dict | None = None,
    ):
        bill = self.open(ticket, store, at, items, member)
        for row in payments:
            self.tender(ticket, **row)
        if bill.due:
            raise RegisterError(4, f"{ticket} 仍需收取 {money(bill.due, bill.currency)}")
        return bill

    def refund(
        self, ticket: str, original: str, at: str, items: list[dict],
        priority: list[str] | None = None,
    ):
        bill = self.orders[original]
        issued, day = self.moments(bill.store, at)
        note = bill.refund(ticket, issued, items, self.prices, priority or [])
        for part in note["payments"]:
            channel = self.channels[part["channel"]]
            self.journal.append({
                "ticket": ticket, "original": original, "store": note["store"],
                "day": day, "at": issued, "serial": part["serial"],
                "channel": channel.code, "method": channel.kind,
                "kind": "return", "source": part["source"], "target": part["target"],
                "amount": -part["given"], "booked": -part["booked"],
                "converted": -part["booked"], "change": 0, "fee": -part["recovered_fee"],
            })
        self.credits.append({**note, "day": day})
        return note

    def act(self, action: str, **fields):
        commands = {
            "open": self.open, "pay": self.tender, "sale": self.sale, "refund": self.refund,
        }
        return commands[action](**fields)

    def snapshot(self):
        group = totals_by_channel(self.journal)
        return {
            "orders": [item.detail() for item in self.orders.values()],
            "credits": self.credits, "journal": self.journal,
            "channels": group["channels"], "store_days": group["store_days"],
        }


def totals_by_channel(journal: list[dict]):
    channel_totals = defaultdict(Counter)
    store_totals = defaultdict(Counter)
    for row in journal:
        branch = row["store"], row["day"], row["target"]
        key = (*branch, row["channel"], row["source"])
        account = channel_totals[key]
        business = store_totals[branch]
        account["entries"] += 1
        account["given"] += row["amount"]
        account["refunded"] += -min(0, row["amount"])
        account["converted"] += row["converted"]
        account["change"] += row["change"]
        account["credited"] += row["booked"]
        account["fees"] += row["fee"]
        business["entries"] += 1
        business["sales"] += max(0, row["booked"])
        business["returns"] += -min(0, row["booked"])
        business["change"] += row["change"]
        business["fees"] += row["fee"]
        business["net"] += row["converted"]
    return {
        "channels": [
            {
                "store": store, "day": day, "channel": channel, "source": source, "target": target,
                **totals, "settle": totals["credited"] - totals["fees"],
            }
            for (store, day, target, channel, source), totals in sorted(channel_totals.items())
        ],
        "store_days": [
            {"store": store, "day": day, "currency": code, **totals}
            for (store, day, code), totals in sorted(store_totals.items())
        ],
    }


def currency_shift(
    quotes: list[dict], channels: list[dict], branches: list[dict],
    events: list[dict], schedule: dict | None = None,
):
    desk = Desk(quotes, channels, branches, schedule)
    for event in events:
        desk.act(**event)
    return desk.snapshot()


def translated_invoice(
    bill: dict, target: str, quotes: list[dict], rate_at: str = "", region: str = "",
):
    source = bill["currency"]
    market = Market.from_rows(quotes)
    pair = market.pair(source, target, rate_at or bill["at"], region)
    terms = {
        "source": source, "target": target,
        "source_rate": pair["source_rate"], "target_rate": pair["target_rate"],
    }
    lines = bill["lines"]
    funds = distribute(
        [{"line": row["line"], "amount": row["net"]} for row in lines], **terms,
    )
    tax = distribute(
        [{"line": row["line"], "amount": row["tax"]} for row in lines], **terms,
    )
    items = []
    for row, gross, charge in zip(lines, funds["lines"], tax["lines"]):
        items.append({
            "line": row["line"], "sku": row["sku"], "name": row["name"],
            "qty_milli": row["qty_milli"], "local": row["net"],
            "converted": gross["allocated"], "tax": charge["allocated"],
            "before_tax": gross["allocated"] - charge["allocated"],
            "adjustment": gross["shift"],
        })
    return {
        "ticket": bill["ticket"], "store": bill["store"], "rate": pair,
        "lines": items, "local": bill["net"], "converted": funds["totals"]["net"],
        "tax": tax["totals"]["net"],
        "before_tax": funds["totals"]["net"] - tax["totals"]["net"],
    }


def confirm_channel(shift: dict, collected: list[dict], tolerance: int = 0):
    posted = {}
    suspended = []
    matched = []
    grouped = defaultdict(Counter)
    for incoming in collected:
        key = incoming["channel"], incoming["serial"], incoming["kind"]
        posted.setdefault(key, []).append(incoming)
    for row in shift["journal"]:
        key = row["channel"], row["serial"], row["kind"]
        remaining = posted.get(key, [])
        candidates = [item for item in remaining if item["currency"] == row["source"]]
        exact = next((item for item in candidates if item["amount"] == row["amount"]), None)
        found = exact or (candidates[0] if candidates else None)
        summary = grouped[row["channel"], row["source"]]
        summary["expected"] += row["amount"]
        if not found:
            suspended.append({
                "ticket": row["ticket"], "serial": row["serial"],
                "channel": row["channel"], "expected": row["amount"], "reason": "no_line",
            })
            continue
        remaining.remove(found)
        difference = found["amount"] - row["amount"]
        summary["collected"] += found["amount"]
        summary["difference"] += difference
        result = {
            "ticket": row["ticket"], "serial": row["serial"],
            "channel": row["channel"], "currency": row["source"],
            "expected": row["amount"], "received": found["amount"],
            "receipt": found.get("receipt", ""), "difference": difference,
        }
        if abs(difference) <= tolerance:
            matched.append(result)
        else:
            suspended.append({**result, "reason": "difference"})
    for unused in posted.values():
        for item in unused:
            suspended.append({**item, "reason": "no_ticket"})
            grouped[item["channel"], item["currency"]]["collected"] += item["amount"]
    return {
        "matched": matched,
        "pending": suspended,
        "totals": [
            {
                "channel": code, "currency": local, **values,
                "difference": values["collected"] - values["expected"],
            }
            for (code, local), values in sorted(grouped.items())
        ],
    }
