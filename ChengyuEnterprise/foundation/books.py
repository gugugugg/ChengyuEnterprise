"""商场部日记账、门店凭证与月结工作底稿。

凭证金额按借贷两列录入。明细账按科目、门店和辅助核算项归集，
单位往来及银行卡渠道单独试算，便于财务跨日复核。
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from typing import Iterable

from .abi import RegisterError
from .periods import trading_day


@dataclass(frozen=True)
class Account:
    code: str
    caption: str
    group: str
    sign: int
    cash_flow: str = ""
    carried: bool = True

    @property
    def normal(self):
        return "debit" if self.sign == 1 else "credit"


DEFAULT_PLAN = (
    Account("1001", "库存现金", "cash", 1, "cash"),
    Account("1002", "银行存款", "cash", 1, "bank"),
    Account("1010", "在途收款", "cash", 1, "in_transit"),
    Account("1122", "应收货款", "current", 1),
    Account("1125", "支付渠道待结", "current", 1),
    Account("1131", "联营柜补贴应收", "current", 1),
    Account("1221", "内部往来", "current", 1),
    Account("1403", "在途商品", "inventory", 1),
    Account("1405", "库存商品", "inventory", 1),
    Account("1408", "待检商品", "inventory", 1),
    Account("1440", "库存跌价准备", "inventory", -1),
    Account("1601", "固定资产", "capital", 1),
    Account("1602", "累计折旧", "capital", -1),
    Account("2202", "应付供应商", "payable", -1),
    Account("2203", "预收储值款", "payable", -1),
    Account("2204", "待兑现礼券", "payable", -1),
    Account("2210", "联营柜待付", "payable", -1),
    Account("2221", "价内税额", "tax", -1),
    Account("2222", "可抵扣进项", "tax", 1),
    Account("2241", "包装物押金", "payable", -1),
    Account("2246", "积分负债", "payable", -1),
    Account("3001", "投入资本", "equity", -1),
    Account("3101", "期初结转", "equity", -1),
    Account("3103", "本期损益", "equity", -1),
    Account("3104", "未分配利润", "equity", -1),
    Account("6001", "商品销售收入", "sales", -1, carried=False),
    Account("6003", "配送服务收入", "sales", -1, carried=False),
    Account("6051", "联营扣点收入", "sales", -1, carried=False),
    Account("6053", "租赁收入", "sales", -1, carried=False),
    Account("6401", "商品销售成本", "cost", 1, carried=False),
    Account("6403", "存货报损", "cost", 1, carried=False),
    Account("6601", "促销费用", "expense", 1, carried=False),
    Account("6603", "支付渠道费用", "expense", 1, carried=False),
    Account("6605", "门店零用", "expense", 1, carried=False),
    Account("6610", "配送费用", "expense", 1, carried=False),
    Account("6711", "现金长短款", "variance", 1, carried=False),
    Account("6712", "盘盈盘亏", "variance", 1, carried=False),
)


class Chart:
    def __init__(self, plan: Iterable[Account] = DEFAULT_PLAN):
        self._accounts = {account.code: account for account in plan}

    def add(self, account: Account):
        self._accounts[account.code] = account

    def __getitem__(self, code):
        if code not in self._accounts:
            raise RegisterError(2, f"未登记的会计科目 {code}")
        return self._accounts[code]

    def report_order(self, codes: Iterable[str]) -> list[Account]:
        return [self._accounts[code] for code in sorted(codes)]


@dataclass(frozen=True)
class Posting:
    account: str
    debit: int = 0
    credit: int = 0
    party: str = ""
    department: str = ""
    memo: str = ""
    source_line: str = ""

    @property
    def delta(self):
        return self.debit - self.credit

    def reverse(self) -> Posting:
        return replace(self, debit=self.credit, credit=self.debit)

    @classmethod
    def amount(cls, account: str, signed: int, **attributes) -> Posting:
        return cls(account, max(0, signed), max(0, -signed), **attributes)

    def row(self):
        return {
            "account": self.account,
            "debit": self.debit,
            "credit": self.credit,
            "party": self.party,
            "department": self.department,
            "memo": self.memo,
            "source_line": self.source_line,
        }


@dataclass(frozen=True)
class Voucher:
    ref: str
    store: str
    date: str
    substance: str
    rows: tuple[Posting, ...]
    currency: str = "CNY"
    cashier: str = ""
    remark: str = ""
    original: str = ""
    opening: bool = False

    @classmethod
    def document(cls, data: dict):
        return cls(**{**data, "rows": tuple(Posting(**row) for row in data["rows"])})

    def reversal(self, ref: str, day: str, reason: str) -> Voucher:
        return Voucher(
            ref=ref,
            store=self.store,
            date=day,
            substance="reversal",
            rows=tuple(line.reverse() for line in self.rows),
            currency=self.currency,
            cashier=self.cashier,
            original=self.ref,
            remark=reason,
        )

    def totals(self):
        debits = sum(item.debit for item in self.rows)
        credits = sum(item.credit for item in self.rows)
        return {"debit": debits, "credit": credits, "balance": debits - credits}

    def detail(self):
        return {
            "ref": self.ref,
            "store": self.store,
            "date": self.date,
            "substance": self.substance,
            "currency": self.currency,
            "cashier": self.cashier,
            "remark": self.remark,
            "original": self.original,
            "opening": self.opening,
            "rows": [line.row() for line in self.rows],
            **self.totals(),
        }


@dataclass
class AccountActivity:
    prior: int = 0
    debit: int = 0
    credit: int = 0
    documents: set = field(default_factory=set)

    def apply(self, ref: str, row: Posting, opening: bool):
        if opening:
            self.prior += row.delta
        else:
            self.debit += row.debit
            self.credit += row.credit
            self.documents.add(ref)

    @property
    def movement(self):
        return self.debit - self.credit

    @property
    def balance(self):
        return self.prior + self.movement

    def report(self, account: Account):
        return {
            "account": account.code,
            "name": account.caption,
            "normal": account.normal,
            "group": account.group,
            "documents": len(self.documents),
            "opening_debit": max(0, self.prior),
            "opening_credit": max(0, -self.prior),
            "debit": self.debit,
            "credit": self.credit,
            "ending_debit": max(0, self.balance),
            "ending_credit": max(0, -self.balance),
            "value": self.balance * account.sign,
            "movement": self.movement * account.sign,
        }


class Journal:
    def __init__(self, chart: Chart | None = None):
        self.chart = chart or Chart()
        self.entries: list[Voucher] = []
        self.by_ref = {}
        self.posted_reversals = {}

    def post(self, voucher: Voucher):
        key = (voucher.store, voucher.ref)
        if key in self.by_ref:
            raise RegisterError(9, f"{voucher.store} 已登记凭证 {voucher.ref}")
        if voucher.totals()["balance"]:
            raise RegisterError(7, f"凭证 {voucher.ref} 借贷不平")
        for row in voucher.rows:
            self.chart[row.account]
            if row.debit < 0 or row.credit < 0 or (row.debit and row.credit):
                raise RegisterError(1, "分录应在借方或贷方填列非负金额")
        self.entries.append(voucher)
        self.by_ref[key] = voucher
        if voucher.original:
            self.posted_reversals[(voucher.store, voucher.original)] = voucher.ref
        return voucher

    def reverse(self, store: str, original: str, ref: str, day: str, reason: str):
        key = (store, original)
        if key in self.posted_reversals:
            raise RegisterError(9, f"原凭证已被 {self.posted_reversals[key]} 冲回")
        if key not in self.by_ref:
            raise RegisterError(2, "原凭证不在当前账簿")
        return self.post(self.by_ref[key].reversal(ref, day, reason))

    def scope(self, through: str, currency: str, stores: list[str] | None = None):
        return [
            entry for entry in self.entries
            if entry.currency == currency and entry.date <= through
            and (not stores or entry.store in stores)
        ]

    def account_book(
        self,
        account: str,
        since: str,
        through: str,
        currency: str = "CNY",
        stores: list[str] | None = None,
        party: str | None = None,
    ):
        meta = self.chart[account]
        movements = []
        opening = 0
        scope = self.scope(through, currency, stores)
        for voucher in sorted(scope, key=lambda doc: doc.date):
            for posting in voucher.rows:
                if posting.account != account or (party is not None and posting.party != party):
                    continue
                if voucher.date < since or voucher.opening:
                    opening += posting.delta
                    continue
                movements.append({
                    "date": voucher.date,
                    "ref": voucher.ref,
                    "store": voucher.store,
                    "source": voucher.substance,
                    **posting.row(),
                })
        ending = opening
        for row in movements:
            ending += row["debit"] - row["credit"]
            row["balance"] = ending * meta.sign
        return {
            "account": account,
            "caption": meta.caption,
            "currency": currency,
            "opening": opening * meta.sign,
            "lines": movements,
            "ending": ending * meta.sign,
        }

    def totals(self, since: str, through: str, currency: str = "CNY", stores: list[str] | None = None):
        movements = defaultdict(AccountActivity)
        for voucher in self.scope(through, currency, stores):
            opening = voucher.date < since or voucher.opening
            for row in voucher.rows:
                movements[row.account].apply(voucher.ref, row, opening)
        return movements

    def trial_balance(
        self, since: str, through: str, currency: str = "CNY", stores: list[str] | None = None
    ):
        totals = self.totals(since, through, currency, stores)
        rows = [
            totals[meta.code].report(meta)
            for meta in self.chart.report_order(totals.keys())
        ]
        grand = {
            column: sum(row[column] for row in rows)
            for column in (
                "opening_debit", "opening_credit", "debit", "credit", "ending_debit", "ending_credit"
            )
        }
        return {
            "since": since,
            "through": through,
            "currency": currency,
            "rows": rows,
            "total": grand,
            "opening_difference": grand["opening_debit"] - grand["opening_credit"],
            "difference": grand["debit"] - grand["credit"],
            "closing_difference": grand["ending_debit"] - grand["ending_credit"],
        }

    def auxiliary(
        self,
        since: str,
        through: str,
        currency: str = "CNY",
        stores: list[str] | None = None,
        dimension: str = "party",
    ):
        detail = defaultdict(AccountActivity)
        for voucher in self.scope(through, currency, stores):
            for row in voucher.rows:
                code = getattr(row, dimension)
                if not code:
                    continue
                key = (code, row.account)
                detail[key].apply(voucher.ref, row, voucher.opening or voucher.date < since)
        return [
            {dimension: key, **detail[(key, account)].report(self.chart[account])}
            for key, account in sorted(detail)
        ]

    def income(
        self,
        since: str,
        through: str,
        currency: str = "CNY",
        stores: list[str] | None = None,
    ):
        amounts = Counter()
        departments = defaultdict(Counter)
        for document in self.scope(through, currency, stores):
            if document.date < since or document.substance == "close" or document.opening:
                continue
            for row in document.rows:
                account = self.chart[row.account]
                if account.carried:
                    continue
                value = row.delta * account.sign
                departments[row.department or "公共"][account.group] += value
                amounts[account.group] += value

        def summary(data: Counter):
            margin = data["sales"] - data["cost"]
            profit = margin - data["expense"] - data["variance"]
            return {
                "sales": data["sales"],
                "cost": data["cost"],
                "gross_profit": margin,
                "expenses": data["expense"],
                "variance": data["variance"],
                "profit": profit,
                "margin_bp": (margin * 10000 // data["sales"]) if data["sales"] else None,
            }

        return {
            "departments": {name: summary(row) for name, row in departments.items()},
            **summary(amounts),
        }

    def close_voucher(self, store: str, ref: str, through: str, currency: str = "CNY"):
        closing = self.totals(through, through, currency, [store])
        rows = []
        earnings = 0
        for account in self.chart.report_order(closing.keys()):
            if account.carried:
                continue
            amount = closing[account.code].balance
            if amount:
                rows.append(Posting.amount(account.code, -amount, memo="结转 " + account.caption))
                earnings += amount
        if earnings:
            rows.append(Posting.amount("3103", earnings, memo="本期净额"))
        return Voucher(ref, store, through, "close", tuple(rows), currency)

    def cash_movements(
        self, since: str, through: str, currency: str = "CNY", stores: list[str] | None = None
    ):
        accounts = defaultdict(Counter)
        summary = Counter()
        for document in self.scope(through, currency, stores):
            balance = 0
            for row in document.rows:
                flow = self.chart[row.account].cash_flow
                if not flow:
                    continue
                if document.date < since or document.opening:
                    accounts[flow]["opening"] += row.delta
                else:
                    accounts[flow]["in"] += row.debit
                    accounts[flow]["out"] += row.credit
                    balance += row.delta
            if balance:
                summary[document.substance] += balance
        display = {
            name: {
                "opening": row["opening"],
                "in": row["in"],
                "out": row["out"],
                "closing": row["opening"] + row["in"] - row["out"],
            }
            for name, row in accounts.items()
        }
        return {
            "accounts": display,
            "by_operation": dict(summary),
            "net": sum(summary.values()),
        }


class CommercialEvents:
    def __init__(self, opening: str = "00:00"):
        self.opening = opening

    def sale_rows(self, item: dict):
        channel = {
            "cash": "1001",
            "card": "1125",
            "wallet": "1125",
            "gift": "2203",
            "paper": "2204",
            "account": "1122",
        }
        rows = []
        for part in item["payments"]:
            method = part["method"]
            settle = part["amount"] - part.get("change", 0)
            rows.append(Posting.amount(
                channel[method], settle,
                party=part.get("party", method) if method != "cash" else "",
                source_line=part.get("ref", ""),
            ))
        for index, article in enumerate(item["lines"], 1):
            department = article.get("department", "")
            tax = article.get("tax", 0)
            deposit = article.get("deposit", 0)
            delivery = article.get("delivery", 0)
            cost = article.get("cost_total", 0)
            subsidy = article.get("subsidy", 0)
            income = article["net"] + subsidy - tax
            detail = {"department": department, "source_line": str(index)}
            components = (
                ("1131", subsidy),
                ("6001", -income),
                ("2221", -tax),
                ("2241", -deposit),
                ("6003", -delivery),
                ("6401", cost),
                ("1405", -cost),
            )
            rows.extend(Posting.amount(code, value, **detail) for code, value in components if value)
        return rows

    def purchase_rows(self, item: dict):
        rows = []
        for position in item["lines"]:
            supplier = position.get("supplier", item.get("supplier", ""))
            tax = position.get("credit", 0)
            goods = position["inventory"]
            account = "1408" if position.get("inspecting") else "1405"
            rows.append(Posting.amount(account, goods, department=position.get("department", "")))
            if tax:
                rows.append(Posting.amount("2222", tax, party=supplier))
            rows.append(Posting.amount("2202", -goods - tax, party=supplier))
        return rows

    def bank_rows(self, item: dict):
        face = item["gross"]
        fee = item.get("fee", 0)
        rows = [
            Posting.amount("1002", face - fee, party=item.get("bank", "")),
            Posting.amount("1125", -face, party=item["channel"]),
        ]
        if fee:
            rows.append(Posting.amount("6603", fee, party=item["channel"]))
        return rows

    def inventory_rows(self, item: dict):
        rows = []
        for line in item["lines"]:
            variation = line["amount"]
            details = {"source_line": line["sku"], "department": line.get("department", "")}
            rows.append(Posting.amount("1405", variation, **details))
            rows.append(Posting.amount("6712", -variation, **details))
        return rows

    def post(self, item: dict):
        action = item["substance"]
        if action in ("sale", "refund"):
            rows = self.sale_rows(item)
            if action == "refund":
                rows = [row.reverse() for row in rows]
        elif action == "purchase":
            rows = self.purchase_rows(item)
        elif action == "bank":
            rows = self.bank_rows(item)
        elif action == "count":
            rows = self.inventory_rows(item)
        elif action == "cash_over":
            value = item["difference"]
            rows = [Posting.amount("1001", value), Posting.amount("6711", -value)]
        else:
            raise RegisterError(3, f"不支持的交易来源 {action}")
        return Voucher(
            ref=item["ref"],
            store=item["store"],
            date=trading_day(item["timestamp"], self.opening),
            substance=action,
            rows=tuple(rows),
            currency=item.get("currency", "CNY"),
            cashier=item.get("operator", ""),
            remark=item.get("remark", ""),
        )


def sales_book(
    since: str,
    through: str,
    vouchers: list[dict] | None = None,
    transactions: list[dict] | None = None,
    reversals: list[dict] | None = None,
    stores: list[str] | None = None,
    currency: str = "CNY",
    opening: str = "00:00",
    accounts: list[dict] | None = None,
    close: list[dict] | None = None,
    details: list[dict] | None = None,
) -> dict:
    chart = Chart()
    for record in accounts or ():
        chart.add(Account(**record))
    book = Journal(chart)
    for raw in vouchers or ():
        book.post(Voucher.document(raw))
    builder = CommercialEvents(opening)
    for record in transactions or ():
        book.post(builder.post(record))
    for rev in reversals or ():
        book.reverse(**rev)
    for notice in close or ():
        book.post(book.close_voucher(**notice))
    common = {"since": since, "through": through, "currency": currency, "stores": stores}
    return {
        "journal": [voucher.detail() for voucher in book.entries],
        "trial_balance": book.trial_balance(**common),
        "income": book.income(**common),
        "auxiliary": book.auxiliary(**common),
        "cash": book.cash_movements(**common),
        "accounts": [book.account_book(**{**common, **filters}) for filters in details or ()],
    }
