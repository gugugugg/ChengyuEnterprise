"""商户批量转账登记和柜面回盘。金额一律按所列币种的最小单位传递。"""

from __future__ import annotations

import csv
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from io import StringIO
from itertools import groupby

from foundation.disbursement import Remittance

from .contracts import Seller


@dataclass(frozen=True)
class Column:
    name: str
    heading: str
    number: bool = False

    def decode(self, value):
        return int(value or "0") if self.number else value

    def encode(self, row):
        value = row.get(self.name, "")
        return str(value) if value is not None else ""


REQUEST = (
    Column("batch", "批号"),
    Column("line", "序号", True),
    Column("ref", "付款单"),
    Column("bank", "渠道"),
    Column("account", "付款账户"),
    Column("seller", "商户号"),
    Column("title", "收款户名"),
    Column("recipient", "收款账户"),
    Column("currency", "币种"),
    Column("amount", "付出", True),
    Column("fee", "预计费用", True),
    Column("arrival", "约定到账日"),
    Column("store", "分店"),
    Column("order", "业务凭据"),
    Column("purpose", "用途"),
)


CONFIRMATION = (
    Column("batch", "批号"),
    Column("ref", "付款单"),
    Column("receipt", "银行回单"),
    Column("day", "入账日期"),
    Column("action", "结果"),
    Column("amount", "发生额", True),
    Column("fee", "费用", True),
    Column("currency", "币种"),
    Column("original", "原回单"),
    Column("reason", "附言"),
)


def print_exchange(rows, columns, encoding):
    source = StringIO(newline="")
    writer = csv.writer(source)
    writer.writerow([column.heading for column in columns])
    for row in rows:
        writer.writerow([column.encode(row) for column in columns])
    body = source.getvalue()
    return {"count": len(rows), "text": body, "encoding": encoding, "bytes": len(body.encode(encoding))}


def open_exchange(text: str, columns):
    rows = []
    reader = csv.DictReader(StringIO(text.lstrip("\ufeff"), newline=""))
    for line in reader:
        rows.append({col.name: col.decode(line.get(col.heading, "")) for col in columns})
    return rows


@dataclass(frozen=True)
class BatchSpec:
    bank: str
    limit: int = 0
    ceiling: int = 0
    encoding: str = "gb18030"
    purpose: str = "联营结款"
    separate_day: bool = True

    def account(self, row: dict):
        return row["bank"], row["account"], row["currency"], row["arrival"] if self.separate_day else ""

    def split(self, rows):
        rolling = []
        subtotal = 0
        for row in rows:
            full = self.limit and len(rolling) >= self.limit
            expensive = self.ceiling and subtotal + row["amount"] > self.ceiling
            if rolling and (full or expensive):
                yield rolling
                subtotal = 0
                rolling = []
            rolling.append(row)
            subtotal += row["amount"]
        if rolling:
            yield rolling


class PaymentRun:
    def __init__(self, reference: str, sellers: list[dict], specs: list[dict]):
        self.reference = reference
        self.profiles = {row["seller"]: Seller(**row) for row in sellers}
        self.specs = {row["bank"]: BatchSpec(**row) for row in specs}
        self.files = []
        self.instructions = []
        self.held = []
        self.accounts = defaultdict(Counter)

    def spec(self, row):
        bank = row["bank"]
        return self.specs.get(bank, BatchSpec(bank))

    def account_key(self, row):
        return self.spec(row).account(row)

    def compose(self, spec, rows):
        number = len(self.files) + 1
        batch = f"{self.reference}-B{number:02d}"
        ready = []
        for note in rows:
            seller = self.profiles.get(note["seller"])
            problem = ""
            if not seller:
                problem = "missing_seller"
            elif not note["recipient"]:
                problem = "missing_account"
            elif spec.ceiling and note["amount"] > spec.ceiling:
                problem = "exceeds_batch"
            if problem:
                self.held.append({"ref": note["ref"], "reason": problem, "amount": note["amount"]})
                continue
            instruction = {
                **note, "title": seller.title, "batch": batch, "line": len(ready) + 1,
                "purpose": spec.purpose,
            }
            ready.append(instruction)
            tally = self.accounts[note["account"], note["currency"]]
            tally["count"] += 1
            tally["amount"] += note["amount"]
            tally["fee"] += note["fee"]
        if not ready:
            return
        transfer = print_exchange(ready, REQUEST, spec.encoding)
        sample = ready[0]
        self.files.append({
            **transfer, "batch": batch, "bank": spec.bank, "currency": sample["currency"],
            "account": sample["account"], "first": ready[0]["ref"], "last": ready[-1]["ref"],
            "amount": sum(row["amount"] for row in ready), "fee": sum(row["fee"] for row in ready),
            "file": batch + ".csv", "arrival": sample["arrival"] if spec.separate_day else "",
        })
        self.instructions.extend(ready)

    def present(self, plan):
        values = sorted(plan["vouchers"], key=self.account_key)
        for (bank, _, _, _), group in groupby(values, self.account_key):
            spec = self.specs.get(bank, BatchSpec(bank))
            for rows in spec.split(group):
                self.compose(spec, rows)
        return {
            "reference": self.reference, "day": plan["day"],
            "batches": self.files, "instructions": self.instructions, "held": self.held,
            "accounts": [
                {"account": account, "currency": currency, **values, "outgoing": values["amount"] + values["fee"]}
                for (account, currency), values in sorted(self.accounts.items())
            ],
        }


def bank_exchange(plan: dict, sellers: list[dict], specs: list[dict] | None = None):
    """按付款渠道、账户、币种和到账日分批。可另设每批笔数上限及金额上限。"""
    run = PaymentRun(plan["reference"], sellers, specs or [])
    return run.present(plan)


def read_requests(text: str):
    """还原出纳留底的批量转账文件，核计应付本金和预计手续费。"""
    items = open_exchange(text, REQUEST)
    batches = defaultdict(Counter)
    for row in items:
        key = row["batch"], row["currency"]
        batches[key].update(amount=row["amount"], fee=row["fee"], slips=1)
    return {
        "instructions": items,
        "controls": [
            {"batch": number, "currency": currency, **values}
            for (number, currency), values in sorted(batches.items())
        ],
    }


def receipt_batch(receipts: list[dict], encoding: str = "gb18030"):
    """把柜面联抄成银行回单表。分次入账分行登记，退汇填原回单号。"""
    run = print_exchange(receipts, CONFIRMATION, encoding)
    amounts = defaultdict(Counter)
    for row in receipts:
        item = amounts[row["batch"], row["currency"]]
        item[row["action"]] += row.get("amount", 0)
        item["fee"] += row.get("fee", 0)
        item["count"] += 1
    return {
        **run,
        "controls": [
            {"batch": batch, "currency": currency, **values}
            for (batch, currency), values in sorted(amounts.items())
        ],
    }


@dataclass(frozen=True)
class Advice:
    receipt: str
    ref: str
    day: str
    action: str = "paid"
    batch: str = ""
    currency: str = ""
    amount: int | None = None
    fee: int | None = None
    original: str = ""
    reason: str = ""
    bank: str = ""
    recipient: str = ""

    def registration(self, note):
        return f"{note['bank']}/{self.receipt}"

    def original_ref(self, note):
        return f"{note['bank']}/{self.original}" if self.original else ""

    def agrees(self, note):
        if self.batch and self.batch != note["batch"]:
            return "batch"
        if self.bank and self.bank != note["bank"]:
            return "bank"
        if self.currency and self.currency != note["currency"]:
            return "currency"
        if self.recipient and self.recipient != note["recipient"]:
            return "account"
        if self.action not in ("paid", "returned", "accepted", "refused", "pending", "cancelled"):
            return "action"
        return ""

    def payment(self, note, amount):
        reverse = self.original_ref(note) if self.action == "returned" else ""
        return asdict(Remittance(
            ref=self.registration(note), seller=note["seller"], at=self.day, amount=amount,
            currency=note["currency"], account=note["account"], bank=note["bank"],
            target=note["order"], reverse=reverse, store=note["store"], reserves=True,
            memo=self.reason or note.get("purpose", ""),
        ))


@dataclass
class Transfer:
    request: dict
    accepted: str = ""
    refused: str = ""
    paid: int = 0
    returned: int = 0
    charged: int = 0
    last: str = ""
    comment: str = ""
    history: list[str] = field(default_factory=list)
    claims: dict[str, int] = field(default_factory=dict)

    @property
    def amount(self):
        return self.request["amount"]

    @property
    def remaining(self):
        return self.amount - self.paid

    @property
    def state(self):
        if self.refused:
            return self.refused
        if self.paid:
            if self.returned == self.paid:
                return "returned"
            if self.returned:
                return "partial_return"
            if self.remaining:
                return "partial"
            return "paid"
        if self.accepted:
            return "accepted"
        return "unconfirmed"

    def describe(self):
        paid = self.paid - self.returned
        expected = self.request["fee"] if self.paid else 0
        replacement = self.returned + (self.remaining if self.refused else 0)
        return {
            "ref": self.request["ref"], "batch": self.request["batch"],
            "seller": self.request["seller"], "order": self.request["order"],
            "bank": self.request["bank"], "account": self.request["account"],
            "currency": self.request["currency"], "amount": self.amount,
            "last": self.last, "accepted": self.accepted, "state": self.state,
            "paid": self.paid, "returned": self.returned, "net": paid,
            "remaining": self.remaining, "replacement": replacement,
            "awaiting": self.remaining if not self.refused else 0, "fee": self.charged,
            "estimated": expected, "variation": self.charged - expected,
            "comment": self.comment, "receipts": self.history,
        }

    def amount_of(self, advice):
        if advice.amount is not None:
            return advice.amount
        if advice.action == "paid":
            return self.remaining
        if advice.action == "returned":
            return self.claims.get(advice.original, 0)
        return 0

    def assessment(self, advice, amount):
        if advice.action == "paid":
            if self.refused:
                return "cancelled"
            if amount > self.remaining:
                return "overpayment"
        elif advice.action == "returned":
            if advice.original not in self.claims:
                return "original"
            if amount > self.claims[advice.original]:
                return "excess_return"
        else:
            return ""
        return "" if amount > 0 else "amount"

    def record(self, advice, amount):
        if advice.action == "accepted":
            self.accepted = advice.day
        elif advice.action in ("refused", "cancelled"):
            self.refused = advice.action
        elif advice.action == "paid":
            self.claims[advice.receipt] = amount
            first = not self.paid
            self.paid += amount
            if first and advice.fee is None:
                self.charged += self.request["fee"]
        elif advice.action == "returned":
            self.claims[advice.original] -= amount
            self.returned += amount
        if advice.fee:
            self.charged += advice.fee
        if advice.reason:
            self.comment = advice.reason
        self.last = advice.day
        self.history.append(advice.receipt)


class Reconciler:
    def __init__(self, exchange, through):
        self.through = through
        self.transfers = {row["ref"]: Transfer(row) for row in exchange["instructions"]}
        self.parsed = {}
        self.accepted = []
        self.repeated = []
        self.errors = []
        self.deferred = []
        self.payments = []
        self.settled_on = exchange.get("day", "")

    def receive(self, advice: Advice):
        note = asdict(advice)
        if self.through and advice.day > self.through:
            self.deferred.append(note)
            return
        if advice.ref not in self.transfers:
            self.errors.append({**note, "error": "missing"})
            return
        item = self.transfers[advice.ref]
        issue = advice.agrees(item.request)
        if issue:
            self.errors.append({**note, "error": issue})
            return
        key = advice.registration(item.request)
        if key in self.parsed:
            if self.parsed[key] == advice:
                self.repeated.append(note)
            else:
                self.errors.append({**note, "error": "conflicting_advice"})
            return
        amount = item.amount_of(advice)
        issue = item.assessment(advice, amount)
        if issue:
            self.errors.append({**note, "error": issue})
            return
        item.record(advice, amount)
        self.parsed[key] = advice
        self.settled_on = max(self.settled_on, advice.day)
        self.accepted.append({
            **note, "amount": amount, "applied": key,
            "state": item.state, "net": item.paid - item.returned,
        })
        if advice.action in ("paid", "returned"):
            self.payments.append(advice.payment(item.request, amount))

    def summarize(self):
        controls = defaultdict(Counter)
        notices = []
        orders = []
        states = Counter()
        for item in self.transfers.values():
            detail = item.describe()
            orders.append(detail)
            states[detail["state"]] += 1
            key = detail["batch"], detail["account"], detail["currency"]
            amounts = controls[key]
            for column in (
                "amount", "paid", "returned", "net", "fee", "awaiting",
                "replacement", "estimated", "variation",
            ):
                amounts[column] += detail[column]
            if detail["replacement"]:
                notices.append({
                    "ref": detail["ref"], "seller": detail["seller"], "order": detail["order"],
                    "bank": detail["bank"], "currency": detail["currency"],
                    "reissue": detail["replacement"], "reason": detail["comment"],
                })
        batches = []
        for (batch, account, currency), values in sorted(controls.items()):
            balance = values["amount"] - values["net"] - values["replacement"] - values["awaiting"]
            batches.append({
                "batch": batch, "account": account, "currency": currency, **values,
                "debit": values["net"] + values["fee"], "difference": balance,
            })
        return {
            "through": self.through or self.settled_on, "states": dict(states),
            "batches": batches, "details": orders, "accepted": self.accepted,
            "repeated": self.repeated, "errors": self.errors, "deferred": self.deferred,
            "reissue": notices, "payments": self.payments,
        }


def confirm_transfers(
    exchange: dict, receipts: list[dict] | None = None, files: list[str] | None = None,
    through: str = "",
):
    """银行回盘及柜面回单合并后按入账日登记，输出可直接用于核销的付款和退汇。"""
    source = [Advice(**row) for row in receipts or ()]
    for text in files or ():
        source.extend(Advice(**row) for row in open_exchange(text, CONFIRMATION))
    desk = Reconciler(exchange, through)
    for receipt in sorted(source, key=lambda row: row.day):
        desk.receive(receipt)
    return desk.summarize()
