"""交班联、收单行和总账的同日交叉核对。"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass

from .abi import RegisterError
from .bank_match import bank_clear
from .books import CommercialEvents, Journal, Posting, Voucher
from .drawer import close, reverse, tender
from .periods import trading_day


@dataclass(frozen=True)
class Shift:
    ref: str
    store: str
    register: str
    operator: str
    opening: int
    counted: list[dict]
    movements: tuple[dict, ...] = ()
    currency: str = "CNY"
    day_start: str = "00:00"
    merchant: str = ""
    territory: str = ""


class DayFile:
    """同一个营业日可跨多台收银机，每台柜台独立清点、统一入总账。"""

    def __init__(self, day: str, shifts: list[Shift], bank_terms: dict[str, dict]):
        self.day = day
        self.shifts = {row.ref: row for row in shifts}
        self.bank_terms = bank_terms
        self.book = Journal()
        self.tickets = {}
        self.drawer_rows = defaultdict(list)
        self.payments = []
        self.variance = []
        self.review = []
        self.shift_totals = []
        self.actual = defaultdict(Counter)
        self.channel_days = defaultdict(Counter)

    def _bank_entries(self, shift: Shift, ticket: dict, payments: list[dict], direction: str):
        for row in payments:
            channel = row["method"]
            if channel not in self.bank_terms:
                continue
            amount = row["amount"] - row.get("change", 0)
            trace = row.get("trace", "")
            payment = {
                "ref": ticket["ref"],
                "store": shift.store,
                "merchant": shift.merchant,
                "terminal": shift.register,
                "channel": channel,
                "stamp": ticket["timestamp"],
                "gross": amount,
                "trace": trace,
                "currency": shift.currency,
                "batch": ticket.get("batch", ""),
                "operation": direction,
            }
            self.payments.append(payment)
            self.channel_days[shift.ref][channel] += amount if direction == "sale" else -amount

    def _sale(self, shift: Shift, document: dict, lines: list[dict]) -> list[dict]:
        due = sum(row["net"] + row.get("delivery", 0) + row.get("deposit", 0) for row in lines)
        payment = tender(due, document["payments"], len(self.tickets) + 1)
        if payment["outstanding"]:
            raise RegisterError(4, "本笔交易仍有未结金额")
        movements = [
            {**source, **applied}
            for source, applied in zip(document["payments"], payment["payments"])
        ]
        self.actual[shift.ref]["sales"] += due
        return movements

    def _refund(self, shift: Shift, document: dict) -> list[dict]:
        movements = []
        for index, row in enumerate(document["payments"], 1):
            movements.append({
                **row,
                "operation": "refund",
                "part": index,
                "number": len(self.tickets) + 1,
            })
            self.actual[shift.ref]["refunds"] += row["amount"]
        return movements

    def _void(self, shift: Shift, record: dict, day: str):
        original = record["original"]
        key = (shift.ref, original)
        rows = reverse(self.tickets[key])
        self.drawer_rows[shift.ref].extend(rows)
        self.book.reverse(shift.store, original, record["ref"], day, record.get("reason", "原单作废"))
        self.actual[shift.ref]["voids"] += sum(row["amount"] - row.get("change", 0) for row in rows)
        self._bank_entries(shift, record, rows, "void")
        self.tickets[(shift.ref, record["ref"])] = rows

    def post(self, transaction: dict):
        shift = self.shifts[transaction["shift"]]
        day = trading_day(transaction["timestamp"], shift.day_start)
        if day != self.day:
            self.review.append({
                "ref": transaction["ref"],
                "shift": shift.ref,
                "reason": "outside_day",
                "business_date": day,
            })
            return
        action = transaction["substance"]
        if action == "void":
            self._void(shift, transaction, day)
            return
        if action == "sale":
            movements = self._sale(shift, transaction, transaction["lines"])
        elif action == "refund":
            movements = self._refund(shift, transaction)
        else:
            raise RegisterError(3, "营业日报只接受销售、作废和退款联")
        data = {
            **transaction,
            "payments": movements,
            "operator": shift.operator,
            "store": shift.store,
            "currency": shift.currency,
        }
        builder = CommercialEvents(shift.day_start)
        self.book.post(builder.post(data))
        self.tickets[(shift.ref, transaction["ref"])] = movements
        self.drawer_rows[shift.ref].extend(movements)
        self._bank_entries(shift, transaction, movements, action)

    def _record_adjustments(self, shift: Shift):
        channels = {
            "float_in": (1, "1010"),
            "float_return": (-1, "1010"),
            "safe_drop": (-1, "1010"),
            "expense": (-1, "6605"),
            "reimbursed": (1, "6605"),
        }
        for index, entry in enumerate(shift.movements):
            movement = entry["operation"]
            sign, clearing = channels[movement]
            amount = entry["amount"] * sign
            ref = entry.get("ref", f"{shift.ref}-A{index + 1}")
            rows = (
                Posting.amount("1001", amount, memo=entry.get("memo", "")),
                Posting.amount(clearing, -amount, memo=entry.get("memo", "")),
            )
            voucher = Voucher(ref, shift.store, self.day, movement, rows, shift.currency, shift.operator)
            self.book.post(voucher)

    def settle_shifts(self):
        for shift in self.shifts.values():
            self._record_adjustments(shift)
            cashbook = self.drawer_rows[shift.ref] + list(shift.movements)
            result = close(shift.opening, cashbook, shift.counted)
            expected = self.actual[shift.ref]
            journal_gross = expected["sales"] - expected["voids"] - expected["refunds"]
            payment_total = result["cash_in"] - result["cash_reversed"] - result["cash_out"] - result["change"]
            for source in ("card", "wallet", "paper", "gift", "account"):
                payment_total += result[source]
            report = {
                "ref": shift.ref,
                "register": shift.register,
                "store": shift.store,
                "operator": shift.operator,
                "journal": journal_gross,
                "net_paid": payment_total,
                "difference": payment_total - journal_gross,
                "channels": dict(self.channel_days[shift.ref]),
                "drawer": result,
            }
            self.shift_totals.append(report)
            if report["difference"]:
                self.review.append({
                    "ref": shift.ref,
                    "reason": "tender_difference",
                    "amount": report["difference"],
                })
            if result["over_short"]:
                self.variance.append({
                    "ref": shift.ref,
                    "store": shift.store,
                    "operator": shift.operator,
                    "amount": result["over_short"],
                })

    def bank_reconciliation(self, statement: list[dict] | None, calendar: dict | None = None):
        return bank_clear(
            self.payments, self.bank_terms,
            statement=statement, calendar=calendar,
        )

    def summary(self):
        currencies = sorted({shift.currency for shift in self.shifts.values()})
        trial_balances = []
        for currency in currencies:
            stores = sorted({shift.store for shift in self.shifts.values() if shift.currency == currency})
            filters = dict(since=self.day, through=self.day, currency=currency, stores=stores)
            trial_balances.append({
                "currency": currency,
                "stores": stores,
                "trial": self.book.trial_balance(**filters),
                "income": self.book.income(**filters),
                "cash": self.book.cash_movements(**filters),
            })

        return {
            "day": self.day,
            "shifts": self.shift_totals,
            "trial_balances": trial_balances,
            "cash_differences": self.variance,
            "review": self.review,
            "vouchers": [voucher.detail() for voucher in self.book.entries],
        }


def cashier_day(
    day: str,
    shifts: list[dict],
    transactions: list[dict],
    bank_terms: dict[str, dict] | None = None,
    statement: list[dict] | None = None,
    calendar: dict | None = None,
):
    closeout = DayFile(day, [Shift(**payload) for payload in shifts], bank_terms or {})
    for movement in transactions:
        closeout.post(movement)
    closeout.settle_shifts()
    bank = closeout.bank_reconciliation(statement, calendar)
    return {**closeout.summary(), "banks": bank}


def settlement_days(days: list[dict], calendar: dict | None = None):
    register = []
    flags = []
    bank_totals = defaultdict(Counter)
    drawer = {}
    for workload in sorted(days, key=lambda item: item["day"]):
        result = cashier_day(**{**workload, "calendar": workload.get("calendar", calendar)})
        day = result["day"]
        for row in result["shifts"]:
            key = (row["store"], row["register"])
            if key in drawer and row["drawer"]["opening"] != drawer[key]:
                flags.append({
                    "day": day, "shift": row["ref"],
                    "previous": drawer[key],
                    "opening": row["drawer"]["opening"],
                })
            drawer[key] = row["drawer"]["counted"]
        for entry in result["banks"]["due"]:
            key = (entry["due"], entry["currency"])
            bank_totals[key]["gross"] += entry["gross"]
            bank_totals[key]["paid"] += entry["paid"]
            bank_totals[key]["fees"] += entry["fees"]
        register.append({
            "day": day,
            "shifts": result["shifts"],
            "review": result["review"],
            "cash_differences": result["cash_differences"],
            "trial_balances": result["trial_balances"],
        })
    return {
        "daily": register,
        "carry_checks": flags,
        "bank_calendar": [
            {"due": due, "currency": currency, **totals}
            for (due, currency), totals in sorted(bank_totals.items())
        ],
    }
