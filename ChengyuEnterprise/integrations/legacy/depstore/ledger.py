"""把营业日报、月租条款、手工调整和争议登记转成供应商应付单。"""

from __future__ import annotations

from calendar import monthrange
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from datetime import date
from typing import Iterable

from foundation.abi import RegisterError
from foundation.disbursement import Order, apply_payments, propose_transfers, vendor_aging
from foundation.sales_cube import nearest

from .contracts import Assignment, Portfolio, Seller
from .daily import read_turnover, turnover


def last_of_month(day: str):
    current = date.fromisoformat(day)
    return current.replace(day=monthrange(current.year, current.month)[1]).isoformat()


@dataclass(frozen=True)
class Sheet:
    ref: str
    store: str = ""
    business_day: str = ""
    rows: list[dict] = field(default_factory=list)
    edition: str = "current"
    text: str = ""
    posted_by: str = ""
    filed: str = ""
    invoices: dict = field(default_factory=dict)
    tax: dict = field(default_factory=dict)
    blocked: list[str] = field(default_factory=list)
    memo: str = ""

    def unpack(self):
        if self.text:
            return read_turnover(self.text)
        return turnover(self.rows, self.business_day, self.store, self.edition)

    def receipt(self, packet):
        result = {
            "ref": self.ref, "store": packet["store"], "day": packet["business_day"],
            "edition": packet["edition"], "posted_by": self.posted_by, "memo": self.memo,
            "filed": self.filed, "rows": packet["count"], **packet["totals"],
            "included": 0, "excluded": 0, "blocked": 0, "with_variance": 0,
        }
        return result


@dataclass(frozen=True)
class Manual:
    ref: str
    issued: str
    seller: str
    amount: int
    reason: str
    due: str = ""
    store: str = ""
    counter: str = ""
    contract: str = ""
    kind: str = "service"
    currency: str = ""
    account: str = ""
    invoice: str = ""
    against: str = ""
    approved: bool = True
    stopped: bool = False
    release: str = ""
    owner: str = ""
    pool: bool = True

    def post(self, merchant: Seller):
        currency = self.currency or merchant.currency
        return Entry(
            ref=self.ref, issued=self.issued, due=self.due or self.issued, seller=self.seller,
            amount=self.amount, kind=self.kind, store=self.store, counter=self.counter,
            contract=self.contract, currency=currency, release=self.release,
            stopped=self.stopped or merchant.stop_payments,
            account=self.account or merchant.account(currency), memo=self.reason,
            source=self.invoice, against=self.against, pool=self.pool,
            tags=["manual", self.owner] if self.owner else ["manual"],
        )


@dataclass(frozen=True)
class Dispute:
    number: str
    order: str
    opened: str
    reason: str
    amount: int | None = None
    reviewer: str = ""
    released: str = ""
    finding: str = ""
    deduction: int = 0

    def status(self, day):
        if self.opened > day:
            return "future"
        if self.released and self.released <= day:
            return "deducted" if self.deduction else "released"
        return "pending"


@dataclass
class Entry:
    ref: str
    issued: str
    due: str
    seller: str
    amount: int
    currency: str
    account: str
    store: str
    counter: str
    contract: str
    kind: str
    stopped: bool = False
    release: str = ""
    memo: str = ""
    against: str = ""
    source: str = ""
    pool: bool = True
    tags: list[str] = field(default_factory=list)
    applied: int = 0
    frozen: int = 0
    deduction: int = 0
    carried: int = 0

    @classmethod
    def inherited(cls, value: dict):
        row = Order(**value)
        return cls(**asdict(row))

    @property
    def remaining(self):
        return abs(self.amount) - self.applied - self.deduction

    @property
    def free(self):
        return self.remaining - self.frozen - self.carried

    @property
    def maturity(self):
        return max(self.due, self.release)

    def hold(self, issue: Dispute, state: str):
        held = 0
        change = 0
        if state == "pending":
            requested = self.free if issue.amount is None else issue.amount
            held = min(self.free, requested)
            self.frozen += held
        elif state == "deducted":
            change = min(self.free, issue.deduction)
            self.deduction += change
        if held or change:
            self.tags.append(issue.number)
        return held, change

    def can_reduce(self, debit: Entry, pool: bool):
        if self.stopped or not self.free:
            return False
        if debit.against and debit.against != self.ref:
            return False
        if debit.kind == "retention":
            if self.kind != "retention" or debit.contract != self.contract:
                return False
        elif self.kind == "retention":
            return False
        if debit.contract and debit.contract != self.contract:
            return False
        if debit.store and debit.store != self.store:
            return False
        if not pool or not self.pool or not debit.pool:
            return self.contract == debit.contract and self.counter == debit.counter
        return True

    def order(self):
        return asdict(Order(
            ref=self.ref, issued=self.issued, due=self.due, seller=self.seller,
            amount=self.remaining, carried=self.carried, frozen=self.frozen,
            kind=self.kind, store=self.store, contract=self.contract,
            counter=self.counter, currency=self.currency, account=self.account,
            stopped=self.stopped, release=self.release, memo=self.memo,
            source=self.source, tags=self.tags,
        ))

    def history(self):
        return {
            "ref": self.ref, "issued": self.issued, "seller": self.seller,
            "store": self.store, "counter": self.counter, "contract": self.contract,
            "currency": self.currency, "kind": self.kind, "due": self.due,
            "maturity": self.maturity, "memo": self.memo, "source": self.source,
            "amount": self.amount, "offset": self.applied, "frozen": self.frozen,
            "deduction": self.deduction, "remaining": self.remaining,
            "net": self.remaining if self.amount >= 0 else -self.remaining,
            "stopped": self.stopped, "against": self.against, "tags": self.tags,
        }


@dataclass
class BillingGroup:
    owner: Assignment
    month: str
    stores: set = field(default_factory=set)
    counters: set = field(default_factory=set)
    contracts: set = field(default_factory=set)
    net: int = 0
    charged: int = 0
    sheets: int = 0
    discount: int = 0

    def append(self, item):
        self.stores.add(item["store"])
        self.counters.add(item["counter"])
        self.contracts.add(item["contract"])
        self.net += item["basis"]
        self.charged += item["fee"]
        self.sheets += 1

    def total(self, closed: str, number: int, portfolio: Portfolio):
        terms = self.owner.contract
        due = terms.payment_day(closed, portfolio.bank)
        target = terms.minimum_sales
        shortfall = max(0, target - self.net) if target else 0
        extra = nearest(shortfall * terms.top_up_bp, 10000)
        minimum = terms.minimum if terms.cycle == "monthly" else 0
        floor = max(0, minimum - self.charged) if minimum else 0
        fixed = terms.monthly_fee
        rent = fixed + extra + floor - self.discount
        seller = self.owner.merchant
        currency = self.owner.currency
        ref = f"M-{self.month.replace('-', '')}-{number:04d}"
        common = {
            "ref": ref, "seller": seller.seller, "name": seller.presentation,
            "currency": currency, "billing_group": terms.billing_group or terms.ref,
            "month": self.month, "closed": closed, "due": due, "stores": sorted(self.stores),
            "counters": sorted(self.counters), "contracts": sorted(self.contracts),
            "sheets": self.sheets, "net": self.net, "monthly_fee": fixed,
            "minimum_sales": target, "shortfall": shortfall, "top_up": extra,
            "minimum": minimum, "commission": self.charged, "floor": floor,
            "rent": rent, "discount": self.discount,
        }
        posting = Entry(
            ref=ref, issued=closed, due=due, seller=seller.seller, amount=-rent, kind="cost",
            currency=currency, account=seller.account(currency), stopped=seller.stop_payments,
            store=next(iter(self.stores)) if len(self.stores) == 1 else "",
            counter=next(iter(self.counters)) if len(self.counters) == 1 else "",
            contract=terms.ref if len(self.contracts) == 1 else "",
            memo=f"{self.month} 月费与保底", source=terms.contract_number or terms.ref,
            pool=terms.net_credit, tags=["closing", terms.billing_group or terms.ref],
        )
        return common, posting


class RentBook:
    def __init__(self, portfolio: Portfolio):
        self.portfolio = portfolio
        self.groups = {}
        self.billings = []
        self.pending = []
        self.discounts = defaultdict(int)

    def add_discount(self, row: dict):
        key = row["seller"], row["month"], row["billing_group"], row.get("currency", "CNY")
        self.discounts[key] += row["amount"]

    def register(self, owner: Assignment, row):
        contract = owner.contract
        regular = contract.monthly_fee or contract.minimum_sales
        if not regular and contract.cycle != "monthly":
            return
        account = contract.billing_group or contract.ref
        month = owner.day[:7]
        key = owner.merchant.seller, month, account, owner.currency, owner.store
        if key not in self.groups:
            self.groups[key] = BillingGroup(owner, month)
        self.groups[key].append(row)

    def close(self, as_of: str, through: str):
        for sequence, (key, ledger) in enumerate(sorted(self.groups.items()), 1):
            end = last_of_month(ledger.month + "-01")
            if end > as_of or end > through:
                self.pending.append({
                    "seller": key[0], "month": key[1], "billing_group": key[2],
                    "currency": key[3], "through": end, "net": ledger.net,
                    "stores": sorted(ledger.stores), "sheets": ledger.sheets,
                })
                continue
            ledger.discount = self.discounts[key[:4]]
            bill, entry = ledger.total(end, sequence, self.portfolio)
            self.billings.append(bill)
            if entry.amount:
                yield entry


class NetBook:
    def __init__(self, portfolio: Portfolio, as_of: str):
        self.portfolio = portfolio
        self.as_of = as_of
        self.rows = {}
        self.offsets = []
        self.disputes = []
        self.credit = defaultdict(list)
        self.debit = defaultdict(list)

    def add(self, item: Entry):
        if item.ref in self.rows:
            raise RegisterError(9, f"应付款单号 {item.ref} 重复")
        self.rows[item.ref] = item
        scope = (item.seller, item.currency)
        if item.amount >= 0:
            self.credit[scope].append(item)
        else:
            self.debit[scope].append(item)

    def dispute(self, issue: Dispute):
        target = self.rows.get(issue.order)
        state = issue.status(self.as_of)
        held = 0
        deduction = 0
        if target is None or target.amount <= 0:
            state = "unassigned"
        else:
            held, deduction = target.hold(issue, state)
        self.disputes.append({
            **asdict(issue), "state": state, "held": held, "assessed": deduction,
            "seller": target.seller if target else "", "currency": target.currency if target else "",
        })

    def apply(self, debit: Entry, credits: Iterable[Entry]):
        if debit.stopped or debit.maturity > self.as_of:
            return
        pool = self.portfolio.sellers[debit.seller].allow_pool
        for credit in credits:
            if not credit.can_reduce(debit, pool):
                continue
            if credit.release and credit.release > self.as_of:
                continue
            take = min(debit.remaining, credit.free)
            if not take:
                continue
            debit.applied += take
            credit.applied += take
            self.offsets.append({
                "debit": debit.ref, "credit": credit.ref, "seller": credit.seller,
                "store": credit.store, "counter": credit.counter, "currency": credit.currency,
                "reason": debit.memo, "amount": take, "credit_left": credit.remaining,
                "debit_left": debit.remaining, "on": max(debit.maturity, credit.issued),
            })
            if not debit.remaining:
                break

    def settle(self):
        for key, charges in self.debit.items():
            credits = sorted(self.credit[key], key=lambda value: (value.maturity, value.issued, value.ref))
            for debit in sorted(charges, key=lambda entry: (entry.maturity, entry.ref)):
                self.apply(debit, credits)

    def report(self):
        outstanding = []
        expenses = []
        summaries = defaultdict(Counter)
        history = []
        for item in self.rows.values():
            history.append(item.history())
            values = summaries[item.seller, item.currency]
            values["net"] += item.amount
            values["deducted"] += item.deduction
            if item.amount >= 0:
                values["receivable"] += item.amount
                values["covered"] += item.applied
                values["payable"] += item.remaining
                values["frozen"] += item.frozen
                values["carried"] += item.carried
                if item.remaining:
                    outstanding.append(item.order())
            else:
                values["charges"] -= item.amount
                values["carry_debit"] += item.remaining
                if item.remaining:
                    expenses.append(item.history())
        overview = []
        for (seller, currency), values in sorted(summaries.items()):
            control = values["net"] - values["deducted"] + values["carry_debit"]
            overview.append({
                "seller": seller, "currency": currency, **values,
                "expected": control, "difference": values["payable"] - control,
            })
        return {
            "orders": outstanding, "debits": expenses, "offsets": self.offsets,
            "disputes": self.disputes, "history": history, "balances": overview,
        }

class Cabinet:
    def __init__(self, portfolio: Portfolio, as_of: str, tolerance: int, hold_variance: bool):
        self.portfolio = portfolio
        self.as_of = as_of
        self.tolerance = tolerance
        self.hold_variance = hold_variance
        self.receipts = {}
        self.interventions = []
        self.variances = []
        self.details = []
        self.awaiting = []
        self.rent = RentBook(portfolio)
        self.net = NetBook(portfolio, as_of)

    def intake(self, sheet: Sheet):
        if sheet.ref in self.receipts:
            self.interventions.append({"ref": sheet.ref, "reason": "日报已接收", "type": "repeat"})
            return
        packet = sheet.unpack()
        store = packet["store"]
        day = packet["business_day"]
        if day > self.as_of or sheet.filed > self.as_of:
            self.awaiting.append({
                "ref": sheet.ref, "store": store, "business_day": day,
                "reason": "未到记账日", "filed": sheet.filed, "type": "future",
            })
            return
        receipt = sheet.receipt(packet)
        self.receipts[sheet.ref] = receipt
        for sale in packet["rows"]:
            try:
                owner = self.portfolio.select(store, sale["code"], day)
            except RegisterError as error:
                self.interventions.append({
                    "ref": sheet.ref, "store": store, "serial": sale["serial"], "counter": sale["code"],
                    "net": sale["net"], "reason": str(error), "type": "contract",
                })
                receipt["excluded"] += 1
                continue
            row = self.record(sheet, owner, sale)
            self.details.append(row)
            self.rent.register(owner, row)
            receipt["included"] += 1
            receipt["blocked"] += int(row["stopped"])
            receipt["with_variance"] += int(row["variance"])

    def record(self, sheet: Sheet, owner: Assignment, sale: dict):
        terms = owner.contract
        dates = self.portfolio.bank
        due = terms.payment_day(owner.day, dates)
        release = terms.release_day(owner.day, due, dates)
        number = f"{sheet.ref}-{sale['serial']:03d}"
        invoice = sheet.invoices.get(owner.counter, "")
        tax = sheet.tax.get(owner.counter, 0)
        quoted = terms.charges({**sale, "tax": tax})
        fee_diff = sale["commission"] - quoted["fee"]
        held_diff = sale["retention"] - quoted["retention"]
        due_diff = sale["payable"] - quoted["payable"]
        variance = max(abs(fee_diff), abs(held_diff), abs(due_diff)) > self.tolerance
        if variance:
            self.variances.append({
                "ref": number, "sheet": sheet.ref, "code": owner.counter,
                "store": owner.store, "seller": owner.merchant.seller,
                "currency": owner.currency, "contract": terms.ref,
                "fee_diff": fee_diff, "held_diff": held_diff, "due_diff": due_diff,
                "reported": sale["payable"], "assessed": quoted["payable"],
                "blocked": self.hold_variance,
            })
        suspended = (
            owner.merchant.stop_payments or owner.counter in sheet.blocked
            or self.hold_variance and variance
        )
        order = number + "-G"
        guarantee = number + "-R"
        common = {
            "issued": owner.day, "seller": owner.merchant.seller, "currency": owner.currency,
            "store": owner.store, "counter": owner.counter,
            "contract": terms.ref, "account": owner.merchant.account(owner.currency),
            "source": invoice or sheet.ref, "pool": terms.net_credit, "stopped": suspended,
        }
        tags = [sheet.ref, "turnover"]
        if variance:
            tags.append("review")
        if quoted["payable"]:
            self.net.add(Entry(
                **common, ref=order, due=due, amount=quoted["payable"], kind="goods",
                memo=f"{owner.counter} 柜款", tags=tags.copy(),
            ))
        if quoted["retention"]:
            self.net.add(Entry(
                **common, ref=guarantee, due=due, release=release,
                amount=quoted["retention"], kind="retention",
                memo=f"{owner.counter} 质保金", tags=tags + ["reserve"],
            ))
        return {
            **owner.card(), **quoted, "ref": number, "sheet": sheet.ref, "invoice": invoice,
            "serial": sale["serial"], "sales": sale["sales"], "refunds": sale["refunds"],
            "net": sale["net"], "tax": tax, "reported_fee": sale["commission"],
            "reported_retention": sale["retention"], "reported_payable": sale["payable"],
            "order": order if quoted["payable"] else "", "deposit": guarantee if quoted["retention"] else "",
            "payment_day": due, "release_day": release, "stopped": suspended, "variance": variance,
        }

    def opening(self, order: dict):
        item = Entry.inherited(order)
        if item.issued <= self.as_of:
            seller = self.portfolio.sellers[item.seller]
            item.stopped = item.stopped or seller.stop_payments
            item.account = item.account or seller.account(item.currency)
            self.net.add(item)

    def journal(self, change: Manual):
        if change.issued > self.as_of or not change.approved:
            self.awaiting.append({
                "ref": change.ref, "seller": change.seller, "issued": change.issued,
                "reason": "未审核" if not change.approved else "未到记账日", "type": "manual",
            })
            return
        if change.seller not in self.portfolio.sellers:
            self.interventions.append({
                "ref": change.ref, "reason": "未登记商户", "seller": change.seller, "type": "manual",
            })
            return
        self.net.add(change.post(self.portfolio.sellers[change.seller]))

    def close(self, close_through: str, discounts, disputes):
        for row in discounts:
            self.rent.add_discount(row)
        for entry in self.rent.close(self.as_of, close_through):
            self.net.add(entry)
        for item in disputes:
            self.net.dispute(Dispute(**item))
        self.net.settle()
        return {
            "as_of": self.as_of, "receipts": list(self.receipts.values()), "details": self.details,
            "adjustments": self.variances, "rejected": self.interventions, "awaiting": self.awaiting,
            "month_close": self.rent.billings, "month_open": self.rent.pending,
            "through": close_through, **self.net.report(),
        }


def vendor_orders(
    sellers: list[dict], agreements: list[dict], sheets: list[dict], as_of: str,
    opening: list[dict] | None = None, changes: list[dict] | None = None,
    disputes: list[dict] | None = None, concessions: list[dict] | None = None,
    regions: dict | None = None, calendar: dict | None = None, close_through: str = "",
    tolerance: int = 0, hold_variance: bool = False,
):
    """按商户和币种立账。日报出货款与留存两张应付单，同期费用先抵扣，再转入核销。"""
    portfolio = Portfolio.open(sellers, agreements, calendar, regions)
    desk = Cabinet(portfolio, as_of, tolerance, hold_variance)
    for item in opening or ():
        desk.opening(item)
    for report in sheets:
        desk.intake(Sheet(**report))
    for item in changes or ():
        desk.journal(Manual(**item))
    return desk.close(close_through or as_of, concessions or (), disputes or ())


def release_schedule(
    statement: dict, through: str = "", period: str = "day", include_stopped: bool = False,
):
    """提取尚未归还的质保金并按归还日或归还月编制放款计划。"""
    grouped = defaultdict(Counter)
    lines = []
    earliest = statement["as_of"]
    for item in statement["items"]:
        if item["kind"] != "retention" or not item["remaining"]:
            continue
        if item["stopped"] and not include_stopped:
            continue
        day = max(item["maturity"], earliest)
        if through and day > through:
            continue
        available = 0 if item["stopped"] else max(0, item["remaining"] - item["frozen"])
        reserve = item["remaining"] - available
        key = day[:7] if period == "month" else day
        bucket = grouped[key, item["currency"]]
        bucket["ready"] += available
        bucket["restricted"] += reserve
        bucket["balance"] += item["remaining"]
        bucket["orders"] += 1
        if day == earliest:
            bucket["immediate"] += available
        lines.append({
            "ref": item["ref"], "contract": item["contract"], "seller": item["seller"],
            "store": item["store"], "counter": item["counter"], "source": item["source"],
            "currency": item["currency"], "issued": item["issued"], "held": item["amount"],
            "ready_on": day, "due": item["maturity"], "remaining": item["remaining"],
            "ready": available, "restricted": reserve, "stopped": item["stopped"], "period": key,
        })
    return {
        "through": through, "as_of": earliest,
        "lines": sorted(lines, key=lambda row: (row["ready_on"], row["seller"], row["ref"])),
        "schedule": [
            {"period": key, "currency": currency, **values}
            for (key, currency), values in sorted(grouped.items())
        ],
    }


def eligible(statement: dict, sellers: list[dict]):
    profiles = {row["seller"]: Seller(**row) for row in sellers}
    payable = Counter()
    for row in statement["items"]:
        payable[row["seller"], row["currency"]] += row["available"]
    planned = []
    deferred = []
    for row in statement["items"]:
        if not row["available"]:
            continue
        merchant = profiles[row["seller"]]
        total = payable[row["seller"], row["currency"]]
        if not row["account"]:
            reason = "missing_account"
        elif not merchant.active(statement["as_of"]):
            reason = "inactive"
        elif total < merchant.payment_minimum:
            reason = "below_minimum"
        elif merchant.channel != "bank":
            reason = merchant.channel
        else:
            planned.append(row)
            continue
        deferred.append({
            "order": row["ref"], "seller": row["seller"], "currency": row["currency"],
            "amount": row["available"], "total": total, "reason": reason,
            "minimum": merchant.payment_minimum,
        })
    return {**statement, "items": planned}, deferred


def merchant_cycle(
    reference: str, as_of: str, sellers: list[dict], agreements: list[dict],
    sheets: list[dict], channels: list[dict], payments: list[dict] | None = None,
    opening: list[dict] | None = None, changes: list[dict] | None = None,
    disputes: list[dict] | None = None, concessions: list[dict] | None = None,
    regions: dict | None = None, calendar: dict | None = None, close_through: str = "",
    tolerance: int = 0, hold_variance: bool = False, funding: dict | None = None,
    statement_form: dict | None = None, confirmation: dict | None = None,
):
    """从柜组日报到商户对账、付款建议和银行回盘。已确认部分再入核销簿。"""
    from .bank_roll import bank_exchange, confirm_transfers
    from .seller_report import merchant_forms, merchant_statement

    intake = vendor_orders(
        sellers, agreements, sheets, as_of, opening, changes, disputes, concessions,
        regions, calendar, close_through, tolerance, hold_variance,
    )
    ledger = apply_payments(intake["orders"], payments or [], as_of)
    pending, deferred = eligible(ledger, sellers)
    plan = propose_transfers(pending, channels, reference, calendar=calendar, **funding or {})
    export = bank_exchange(plan, sellers)
    signature = None
    reconciled = ledger
    if confirmation:
        signature = confirm_transfers(export, **confirmation)
        through = max(as_of, signature["through"])
        settlement = [*(payments or []), *signature["payments"]]
        reconciled = apply_payments(intake["orders"], settlement, through)
    overview = merchant_statement(intake, reconciled, sellers)
    paperwork = merchant_forms(overview, reference, **statement_form or {})
    return {
        "reference": reference, "as_of": as_of, "intake": intake, "ledger": ledger,
        "aging": vendor_aging(ledger), "reserve": release_schedule(reconciled),
        "excluded": deferred, "proposal": plan, "payment_file": export,
        "confirmation": signature, "settlement": reconciled, "summary": overview, "forms": paperwork,
    }
