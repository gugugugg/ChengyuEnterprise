"""联营柜合同、生效顺序和柜组结算条件。"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from typing import Iterable

from foundation.abi import RegisterError
from foundation.commission import counter_statement
from foundation.periods import BankDays
from foundation.sales_cube import nearest

from .catalogue import Directory


@dataclass(frozen=True)
class Seller:
    seller: str
    title: str
    short_name: str = ""
    channel: str = "bank"
    office: str = ""
    contact: str = ""
    currency: str = "CNY"
    accounts: dict[str, str] = field(default_factory=dict)
    consolidation: str = ""
    approved: bool = True
    stop_payments: bool = False
    first: str = ""
    last: str = ""
    payment_minimum: int = 0
    allow_pool: bool = True

    def active(self, day: str):
        if self.first and day < self.first:
            return False
        if self.last and day > self.last:
            return False
        return self.approved

    def account(self, currency: str):
        return self.accounts.get(currency, "")

    @property
    def presentation(self):
        return self.short_name or self.title


@dataclass(frozen=True)
class Covenant:
    ref: str
    seller: str
    counter: str
    start: str
    end: str = ""
    store: str = ""
    area: str = ""
    label: str = ""
    currency: str = ""
    plan: str = ""
    sequence: int = 1
    active: bool = True
    commission_bp: int | None = None
    hold_bp: int | None = None
    payment_days: int | None = None
    hold_days: int | None = None
    minimum: int | None = None
    maximum: int = 0
    tiers: list[dict] = field(default_factory=list)
    pricing: str = "progressive"
    monthly_fee: int = 0
    minimum_sales: int = 0
    top_up_bp: int = 10000
    ignore_refunds: bool = False
    net_credit: bool = True
    cycle: str = "daily"
    month_day: int = 0
    bank_days: bool = False
    service_bp: int = 0
    reserve_start: str = "business"
    ceiling_held: int = 0
    include_tax: bool = True
    billing_group: str = ""
    contract_number: str = ""

    def matches(self, counter, store, area, day):
        if not self.active or day < self.start or self.end and day > self.end:
            return False
        if self.counter and self.counter != counter:
            return False
        if self.store and self.store != store:
            return False
        if self.area and self.area != area:
            return False
        return True

    def order(self):
        return self.start, bool(self.store), bool(self.area), bool(self.counter), self.sequence

    def expand(self, archive: Directory, shop: str):
        data = asdict(self)
        source = archive.contract(self.plan, shop) if self.plan else {}
        for name in ("commission_bp", "hold_bp", "hold_days", "minimum"):
            if data[name] is None:
                data[name] = source.get(name, 0)
        if data["payment_days"] is None:
            data["payment_days"] = source.get("delay", 0)
        return Covenant(**data)

    def charges(self, sale: dict):
        turnover = sale["sales"] if self.ignore_refunds else sale["net"]
        if not self.include_tax:
            turnover -= sale.get("tax", 0)
        sign = -1 if turnover < 0 else 1
        basis = abs(turnover)
        minimum = self.minimum if self.cycle == "daily" and sign > 0 and basis else 0
        contract = counter_statement(
            basis, calculation=self.pricing, rate_bp=self.commission_bp, tiers=self.tiers,
            cap=self.maximum, minimum=minimum,
        )
        commission = sign * contract["fee"]
        service = nearest(turnover * self.service_bp, 10000)
        after_fee = sale["net"] - commission - service
        retained = nearest(after_fee * self.hold_bp, 10000)
        if self.ceiling_held and retained > 0:
            retained = min(retained, self.ceiling_held)
        return {
            "basis": turnover, "fee": commission, "service": service,
            "retention": retained, "payable": after_fee - retained, "rates": contract["tiers"],
        }

    def payment_day(self, issued: str, calendar: BankDays):
        if self.month_day:
            return calendar.by_month(issued, 1, self.month_day)
        return calendar.settle(issued, self.payment_days, self.bank_days)

    def release_day(self, issued: str, due: str, calendar: BankDays):
        starts = due if self.reserve_start == "payment" else issued
        return calendar.settle(starts, self.hold_days, False)


@dataclass(frozen=True)
class Assignment:
    counter: str
    store: str
    day: str
    contract: Covenant
    merchant: Seller
    currency: str
    alternatives: list[str]

    def card(self):
        return {
            "counter": self.counter, "store": self.store, "day": self.day,
            "seller": self.merchant.seller, "seller_name": self.merchant.presentation,
            "currency": self.currency, "account": self.merchant.account(self.currency),
            "contract": self.contract.ref, "plan": self.contract.plan,
            "label": self.contract.label, "other_contracts": self.alternatives,
            "commission_bp": self.contract.commission_bp, "hold_bp": self.contract.hold_bp,
            "terms": self.contract.payment_days, "released": self.contract.hold_days,
        }


class Portfolio:
    def __init__(
        self, sellers: Iterable[Seller], agreements: Iterable[Covenant], bank: BankDays,
        regions: dict[str, str] | None = None,
    ):
        self.bank = bank
        self.archive = Directory()
        self.regions = {code: row["region"] for code, row in self.archive.stores.items()}
        self.regions.update(regions or {})
        self.sellers = {person.seller: person for person in sellers}
        self.contracts = defaultdict(list)
        self.references = {}
        for contract in agreements:
            self.contracts[contract.counter].append(contract)
            self.references[contract.ref] = contract

    @classmethod
    def open(cls, sellers, agreements, calendar=None, regions=None):
        return cls(
            (Seller(**item) for item in sellers), (Covenant(**item) for item in agreements),
            BankDays(**calendar or {}), regions,
        )

    def select(self, store: str, counter: str, day: str):
        area = self.regions.get(store, "")
        active = []
        for candidate in (*self.contracts[counter], *self.contracts[""]):
            if not candidate.matches(counter, store, area, day):
                continue
            seller = self.sellers[candidate.seller]
            if seller.active(day):
                active.append(candidate)
        if not active:
            raise RegisterError(2, f"{day} 在 {store} 的 {counter} 未设有效联营合同")
        active.sort(key=Covenant.order, reverse=True)
        contract = active[0].expand(self.archive, store)
        person = self.sellers[contract.seller]
        currency = contract.currency or person.currency
        return Assignment(counter, store, day, contract, person, currency, [item.ref for item in active[1:]])

    def renewals(self, as_of: str, window: int):
        last_day = date.fromisoformat(as_of) + timedelta(days=window)
        due = []
        for contract in self.references.values():
            if not contract.active or not contract.end or contract.end < as_of:
                continue
            expiry = date.fromisoformat(contract.end)
            if expiry > last_day:
                continue
            next_day = (expiry + timedelta(days=1)).isoformat()
            successor = ""
            for other in self.contracts[contract.counter]:
                if (other.ref != contract.ref and other.active and other.store == contract.store
                        and other.seller == contract.seller and other.area == contract.area
                        and other.start <= next_day and (not other.end or other.end > contract.end)):
                    successor = other.ref
                    break
            seller = self.sellers[contract.seller]
            due.append({
                "contract": contract.ref, "store": contract.store, "counter": contract.counter,
                "seller": contract.seller, "name": seller.presentation, "through": contract.end,
                "days": (expiry - date.fromisoformat(as_of)).days, "renewed": successor,
                "contact": seller.contact, "needs_review": not successor,
            })
        return sorted(due, key=lambda row: (row["through"], row["seller"], row["counter"]))


def counter_terms(
    sellers: list[dict], agreements: list[dict], requests: list[dict],
    as_of: str, regions: dict | None = None, calendar: dict | None = None,
    renewal_days: int = 30,
):
    """按门店、柜组和成交日查询合同，试算计费，并列出到期需续约的柜台。"""
    portfolio = Portfolio.open(sellers, agreements, calendar, regions)
    selections = []
    missing = []
    for request in requests:
        store = request["store"]
        counter = request["counter"]
        day = request.get("day", as_of)
        try:
            owner = portfolio.select(store, counter, day)
        except RegisterError as error:
            missing.append({"store": store, "counter": counter, "day": day, "reason": str(error)})
            continue
        report = owner.card()
        terms = owner.contract
        due = terms.payment_day(day, portfolio.bank)
        release = terms.release_day(day, due, portfolio.bank)
        report.update(payment_day=due, release_day=release)
        if "sales" in request:
            net = request["sales"] - request.get("refunds", 0)
            report.update(terms.charges({**request, "net": net}))
        selections.append(report)
    return {
        "as_of": as_of, "terms": selections, "unassigned": missing,
        "renewals": portfolio.renewals(as_of, renewal_days),
    }
