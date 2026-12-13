"""外币收付的明细尾差、原币退回和备用金配钞。"""

from __future__ import annotations

import ctypes as ct
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from typing import Iterable

from .abi import Amount, Record, RegisterError, Status, check, entry
from .drawer import make_change
from .forex import Exchange, Market, _Line, convert, money


class _Slice(Record):
    _fields_ = [
        ("given", Amount),
        ("initial", Amount),
        ("allocated", Amount),
        ("shift", Amount),
        ("numerator", ct.c_int64),
        ("denominator", ct.c_int64),
        ("position", ct.c_int32),
    ]


class _Head(Record):
    _fields_ = [
        ("given", Amount),
        ("rounded_lines", Amount),
        ("net", Amount),
        ("rounding", Amount),
        ("cash", Amount),
        ("change", Amount),
    ]


class _Return(Record):
    _fields_ = [
        ("paid", Amount),
        ("booked", Amount),
        ("fee", Amount),
        ("returned", Amount),
        ("paid_back", Amount),
        ("fee_back", Amount),
        ("request", Amount),
        ("step", ct.c_int32),
        ("refundable_bp", ct.c_int32),
    ]


class _Credit(Record):
    _fields_ = [
        ("receive", Amount),
        ("fee", Amount),
        ("payable", Amount),
        ("outstanding", Amount),
        ("open_fee", Amount),
        ("balance", Amount),
        ("closed", ct.c_int32),
    ]


class _Float(Record):
    _fields_ = [
        ("opening", Amount),
        ("target", Amount),
        ("minimum", Amount),
        ("replenishment", Amount),
        ("surplus", Amount),
        ("busiest", ct.c_int32),
        ("samples", ct.c_int32),
    ]


def distribute(
    lines: list[dict], source: str, target: str, source_rate: str, target_rate: str,
    cash_step: int = 1, rounding: str = "retail",
):
    """统一折合整单，再从未结清的有符号余量中分配送出最小单位。"""
    terms = Exchange(0, source, target, source_rate, target_rate, rounding, cash_step).native()
    amounts = (Amount * len(lines))(*(row["amount"] for row in lines))
    detail = (_Slice * len(lines))()
    totals = _Head()
    allocate = entry(
        "cy_fx_allocate", Status, ct.POINTER(_Line), ct.POINTER(Amount),
        ct.c_size_t, ct.POINTER(_Slice), ct.POINTER(_Head),
    )
    check(allocate(ct.byref(terms), amounts, len(lines), detail, ct.byref(totals)))
    return {
        "source": source, "target": target, "source_rate": source_rate, "target_rate": target_rate,
        "totals": totals.as_dict(),
        "lines": [{**row, **part.as_dict()} for row, part in zip(lines, detail)],
    }


def credit_piece(
    paid: int, booked: int, request: int, fee: int = 0, returned: int = 0,
    paid_back: int = 0, fee_back: int = 0, step: int = 1, refundable_bp: int = 10000,
):
    """按已退累计额分配原收币种，最后一次退清尾差。"""
    values = _Return(
        paid, booked, fee, returned, paid_back, fee_back, request, step, refundable_bp,
    )
    result = _Credit()
    credit = entry("cy_fx_refund", Status, ct.POINTER(_Return), ct.POINTER(_Credit))
    check(credit(ct.byref(values), ct.byref(result)))
    return {**result.as_dict(), "closed": bool(result.closed)}


def return_schedule(
    paid: int, booked: int, requests: list[dict], source: str, target: str,
    fee: int = 0, step: int = 1, refundable_bp: int = 10000,
):
    returned = 0
    issued = 0
    restored = 0
    slips = []
    for row in requests:
        amount = row["amount"]
        entry = credit_piece(
            paid, booked, amount, fee, returned, issued, restored, step, refundable_bp,
        )
        returned += amount
        issued += entry["receive"]
        restored += entry["fee"]
        slips.append({
            **row, **entry,
            "original": money(amount, target),
            "returned": money(entry["payable"], source),
        })
    return {
        "entries": slips, "booked": booked, "paid": paid,
        "cancelled": returned, "credit": issued, "fees": restored, "outstanding": booked - returned,
    }


def cash_profile(
    days: list[dict], periods: list[str], opening: int, reserve: int = 0,
    percentile: int = 90, step: int = 1,
) -> dict:
    """以同类营业日中各时段的收支计算起始备用金和缺钞高峰。"""
    count = len(days)
    width = len(periods)
    incoming = []
    outgoing = []
    for day in days:
        if len(day["incoming"]) != width or len(day["outgoing"]) != width:
            raise RegisterError(4, f"{day['day']} 缺少对应时段的收付金额")
        incoming.extend(day["incoming"])
        outgoing.extend(day["outgoing"])
    numbers = Amount * (count * width)
    seen = (Amount * count)()
    typical = (Amount * width)()
    result = _Float()
    plan = entry(
        "cy_fx_float", Status, ct.POINTER(Amount), ct.POINTER(Amount),
        ct.c_int32, ct.c_int32, Amount, Amount, ct.c_int32, Amount,
        ct.POINTER(_Float), ct.POINTER(Amount), ct.POINTER(Amount),
    )
    check(plan(
        numbers(*incoming), numbers(*outgoing), count, width,
        opening, reserve, percentile, step, ct.byref(result), seen, typical,
    ))
    return {
        **result.as_dict(),
        "period": periods[result.busiest - 1] if result.busiest else "",
        "percentile": percentile,
        "required": [{"day": day["day"], "peak": loss} for day, loss in zip(days, seen)],
        "by_period": [{"slot": slot, "draw": amount} for slot, amount in zip(periods, typical)],
    }


def float_from_book(
    movements: list[dict], periods: list[str], policies: list[dict],
    dates: list[str] | None = None,
):
    by_day = defaultdict(lambda: defaultdict(Counter))
    for item in movements:
        if item.get("method", "cash") != "cash":
            continue
        at = datetime.fromisoformat(item["at"])
        date = item.get("day") or at.date().isoformat()
        key = item["store"], item["currency"]
        minute = at.strftime("%H:%M")
        slot = max((i for i, edge in enumerate(periods) if edge <= minute), default=len(periods) - 1)
        if dates and date not in dates:
            continue
        direction = "incoming" if item["amount"] >= 0 else "outgoing"
        by_day[key][date][slot, direction] += abs(item["amount"])

    plans = []
    missing = []
    for terms in policies:
        config = dict(terms)
        store = config.pop("store")
        currency = config.pop("currency")
        selected = by_day[store, currency]
        names = sorted(dates or selected)
        if not names:
            missing.append({"store": store, "currency": currency})
            continue
        days = []
        for day in names:
            activity = selected[day]
            days.append({
                "day": day,
                "incoming": [activity[i, "incoming"] for i in range(len(periods))],
                "outgoing": [activity[i, "outgoing"] for i in range(len(periods))],
            })
        plan = cash_profile(days, periods, **config)
        plans.append({"store": store, "currency": currency, **plan})
    return {"plans": plans, "missing": missing}


@dataclass
class Denomination:
    value: int
    total: int
    reserve: int = 0
    soiled: int = 0

    @property
    def nominal(self):
        return self.value * self.total

    @property
    def available(self):
        return max(0, self.total - self.reserve - self.soiled)

    def state(self):
        return {
            **vars(self),
            "available": self.available,
            "nominal": self.nominal,
            "spendable": self.value * self.available,
        }


@dataclass
class Pocket:
    currency: str
    notes: dict[int, Denomination] = field(default_factory=dict)
    balance: int = 0
    received: int = 0
    dispensed: int = 0
    unfit: int = 0
    discrepancies: list[dict] = field(default_factory=list)

    def opening(self, stock: Iterable[dict]):
        for row in stock:
            item = Denomination(**row)
            self.notes[item.value] = item
        self.balance = sum(note.nominal for note in self.notes.values())

    def plan(self, amount: int):
        return make_change(amount, [vars(note) for note in self.notes.values()])

    def issue(self, amount: int, partial: bool = False):
        plan = self.plan(amount)
        if not plan["complete"] and not partial:
            return {"posted": False, **plan, "issued": []}
        for use in plan["issued"]:
            self.notes[use["value"]].total -= use["issued"]
        self.dispensed += plan["supplied"]
        self.balance -= plan["supplied"]
        return {"posted": True, **plan}

    def accept(self, cash: list[dict]):
        gross = 0
        for row in cash:
            value = row["value"]
            quantity = row["total"]
            unfit = row.get("soiled", 0)
            note = self.notes.setdefault(value, Denomination(value, 0))
            note.total += quantity
            note.soiled += unfit
            self.unfit += value * unfit
            gross += value * quantity
        self.received += gross
        self.balance += gross
        return gross

    def set_reserve(self, value: int, count: int):
        note = self.notes[value]
        amount = note.reserve
        note.reserve = count
        return {"value": value, "old": amount, "reserve": count, "available": note.available}

    def audit(self, count: list[dict], at: str, ref: str):
        observed = Counter()
        for line in count:
            observed[line["value"]] += line["total"]
        deltas = []
        for value in sorted(set(self.notes) | set(observed), reverse=True):
            actual = observed[value]
            recorded = self.notes.get(value, Denomination(value, 0)).total
            if actual != recorded:
                deltas.append({
                    "value": value, "book": recorded, "counted": actual,
                    "short": recorded - actual,
                    "amount": (actual - recorded) * value,
                })
        difference = sum(row["amount"] for row in deltas)
        result = {
            "currency": self.currency, "at": at, "ref": ref,
            "book": self.balance, "counted": self.balance + difference,
            "difference": difference, "detail": deltas,
        }
        self.discrepancies.append(result)
        return result

    def summary(self):
        notes = [item.state() for _, item in sorted(self.notes.items(), reverse=True)]
        return {
            "currency": self.currency,
            "balance": self.balance,
            "received": self.received, "issued": self.dispensed,
            "opening": self.balance - self.received + self.dispensed,
            "spendable": sum(row["spendable"] for row in notes),
            "soiled": sum(row["soiled"] * row["value"] for row in notes),
            "notes": notes, "audits": self.discrepancies,
        }


class Drawer:
    def __init__(self, main: str, quotes: list[dict], opening: list[dict], region: str):
        self.main = main
        self.market = Market.from_rows(quotes)
        self.region = region
        self.funds = {}
        self.entries = []
        self.refused = []
        self.exchanges = {}
        for row in opening:
            self.pocket(row["currency"]).opening(row["notes"])

    def pocket(self, currency: str):
        return self.funds.setdefault(currency, Pocket(currency))

    def accept(self, ref: str, at: str, currency: str, notes: list[dict], reason: str = "float"):
        account = self.pocket(currency)
        amount = account.accept(notes)
        return {"ref": ref, "at": at, "currency": currency, "reason": reason, "amount": amount}

    def issue(
        self, ref: str, at: str, currency: str, amount: int, reason: str = "deposit",
        partial: bool = False,
    ):
        account = self.pocket(currency)
        plan = account.issue(amount, partial)
        if not plan["posted"]:
            self.refused.append({
                "ref": ref, "at": at, "currency": currency,
                "requested": amount, "short": plan["missing"],
            })
        return {
            "ref": ref, "at": at, "currency": currency, "reason": reason,
            "amount": -plan["supplied"] if plan["posted"] else 0, "plan": plan,
        }

    def exchange(
        self, ref: str, at: str, source: str, target: str, notes: list[dict],
        customer: bool = True, **terms,
    ):
        gross = sum(row["value"] * row["total"] for row in notes)
        quote = self.market.exchange(gross, source, target, at, self.region, customer, **terms)
        due = quote["credited"]
        plan = self.pocket(target).issue(due)
        result = {
            "ref": ref, "at": at, "source": source, "target": target,
            "given": gross, "paid": due if plan["posted"] else 0,
            "quote": quote, "plan": plan,
        }
        if plan["posted"]:
            self.pocket(source).accept(notes)
            self.exchanges[ref] = result
        else:
            self.refused.append({
                "ref": ref, "at": at, "currency": target, "requested": due,
                "short": plan["missing"],
            })
        return result

    def audit(self, ref: str, at: str, currency: str, notes: list[dict]):
        return self.pocket(currency).audit(notes, at, ref)

    def reserve(self, ref: str, at: str, currency: str, value: int, count: int):
        change = self.pocket(currency).set_reserve(value, count)
        return {"ref": ref, "at": at, "currency": currency, **change}

    def act(self, action: str, **values):
        available = {
            "accept": self.accept, "issue": self.issue,
            "exchange": self.exchange, "audit": self.audit, "reserve": self.reserve,
        }
        result = available[action](**values)
        self.entries.append({"action": action, **result})
        return result

    def close(self, at: str):
        ledger = []
        for code, account in sorted(self.funds.items()):
            pair = self.market.pair(code, self.main, at, self.region)
            values = account.summary()
            for name in ("opening", "received", "issued", "balance", "spendable"):
                values[name + "_base"] = convert(
                    values[name], code, self.main, pair["source_rate"], pair["target_rate"],
                )
            ledger.append(values)
        return {
            "at": at, "currency": self.main, "pockets": ledger,
            "balance": sum(item["balance_base"] for item in ledger),
            "spendable": sum(item["spendable_base"] for item in ledger),
            "events": self.entries, "refused": self.refused,
        }


def counter_cash(
    opening: list[dict], quotes: list[dict], actions: list[dict],
    as_of: str, main: str = "CNY", region: str = "",
):
    drawer = Drawer(main, quotes, opening, region)
    for action in actions:
        if action["at"] <= as_of:
            drawer.act(**action)
    return drawer.close(as_of)
