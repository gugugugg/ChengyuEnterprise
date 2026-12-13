"""拼车送货费用分摊。

按货主、送货单和仓库分组。运单金额在总账以一笔结算，对内分摊
明细随收货批次记录实际入库成本。
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from enum import Enum
from fractions import Fraction
from typing import Iterable

from .abi import RegisterError


class Basis(str, Enum):
    UNITS = "units"
    GROSS_WEIGHT = "weight"
    CHARGED_WEIGHT = "chargeable"
    CUBIC = "cube"
    PURCHASE = "purchase"
    CASES = "cases"
    EQUAL = "equal"


class Remainder(str, Enum):
    FRACTIONS = "fractions"
    LAST = "last"
    HEAVIEST = "heaviest"


def share_amount(total: int, weights: list[int], rule: Remainder) -> list[int]:
    """以非负权重分摊有符号金额，只对实质参与的行分零头。"""
    weight = sum(weights)
    if not weight:
        if total:
            raise RegisterError(7, "费用没有可参与分摊的明细")
        return [0 for _ in weights]

    quotient = []
    remainders = []
    eligible = []
    for i, part in enumerate(weights):
        allocation, remainder = divmod(abs(total) * part, weight)
        quotient.append(allocation)
        remainders.append(remainder)
        if part:
            eligible.append(i)

    undistributed = abs(total) - sum(quotient)
    if undistributed > 0:
        if rule is Remainder.LAST:
            quotient[eligible[-1]] += undistributed
        elif rule is Remainder.HEAVIEST:
            selected = max(eligible, key=weights.__getitem__)
            quotient[selected] += undistributed
        else:
            order = sorted(eligible, key=remainders.__getitem__, reverse=True)
            for index in order[:undistributed]:
                quotient[index] += 1
    if total < 0:
        return [-portion for portion in quotient]
    return quotient


@dataclass(frozen=True)
class Parcel:
    ref: str
    sku: str
    qty_milli: int
    purchase: int
    supplier: str = ""
    warehouse: str = ""
    bill: str = ""
    batch: str = ""
    group: str = ""
    weight_g: int = 0
    cube_cm3: int = 0
    cases: int = 1
    tax: int = 0
    deposit: int = 0
    direct: int = 0
    reimbursed: int = 0
    returnable: bool = False

    def weight(self, divisor: int) -> int:
        volumetric = (self.cube_cm3 * 1000 + divisor - 1) // divisor
        return max(volumetric, self.weight_g)

    def allocation_basis(self, rule: Basis, divisor: int) -> int:
        if rule == Basis.EQUAL:
            return 1
        if rule == Basis.UNITS:
            return self.qty_milli
        if rule == Basis.GROSS_WEIGHT:
            return self.weight_g
        if rule == Basis.CHARGED_WEIGHT:
            return self.weight(divisor)
        if rule == Basis.CUBIC:
            return self.cube_cm3
        if rule == Basis.PURCHASE:
            return self.purchase
        if rule == Basis.CASES:
            return self.cases
        raise RegisterError(3, "未知费用分摊基准")

    def initial_cost(self, tax_credit: bool) -> int:
        net = self.purchase - self.tax if tax_credit else self.purchase
        if not self.returnable:
            net += self.deposit
        return net + self.direct - self.reimbursed


@dataclass(frozen=True)
class Expense:
    number: str
    amount: int
    basis: str
    supplier: str = ""
    warehouse: str = ""
    group: str = ""
    bill: str = ""
    commodity: str = ""
    tax: int = 0
    remainder: str = "fractions"
    divisor: int = 6000
    capitalized: bool = True

    def matches(self, item: Parcel) -> bool:
        if self.supplier and self.supplier != item.supplier:
            return False
        if self.warehouse and self.warehouse != item.warehouse:
            return False
        if self.group and self.group != item.group:
            return False
        if self.bill and self.bill != item.bill:
            return False
        if self.commodity and self.commodity != item.sku:
            return False
        return True

    def weights(self, parcels: list[Parcel]) -> list[int]:
        rule = Basis(self.basis)
        return [
            parcel.allocation_basis(rule, self.divisor) if self.matches(parcel) else 0
            for parcel in parcels
        ]


class Allocation:
    def __init__(self, parcels: Iterable[Parcel], tax_credit: bool):
        self.parcels = list(parcels)
        self.tax_credit = tax_credit
        self.costs = [item.initial_cost(tax_credit) for item in self.parcels]
        self.operating = [0] * len(self.parcels)
        self.tax = [item.tax if tax_credit else 0 for item in self.parcels]
        self.shares = [[] for _ in self.parcels]
        self.bills = []

    def post(self, charge: Expense):
        weights = charge.weights(self.parcels)
        remainder = Remainder(charge.remainder)
        portions = share_amount(charge.amount, weights, remainder)
        credit = charge.tax if self.tax_credit else 0
        tax = share_amount(credit, weights, remainder)
        for index, amount in enumerate(portions):
            if not weights[index]:
                continue
            net = amount - tax[index]
            if charge.capitalized:
                self.costs[index] += net
            else:
                self.operating[index] += net
            self.tax[index] += tax[index]
            self.shares[index].append({
                "expense": charge.number,
                "basis": charge.basis,
                "weight": weights[index],
                "amount": amount,
                "credit": tax[index],
                "net": net,
                "capitalized": charge.capitalized,
            })
        self.bills.append({
            "expense": charge.number,
            "amount": charge.amount,
            "allocated": sum(portions),
            "weight": sum(weights),
            "credit": sum(tax),
            "participating": sum(1 for value in weights if value),
        })

    def line(self, index: int) -> dict:
        item = self.parcels[index]
        landed = self.costs[index]
        unit = Fraction(landed * 1000, item.qty_milli)
        per_unit = (unit.numerator * 2 + unit.denominator) // (2 * unit.denominator)
        return {
            "ref": item.ref,
            "sku": item.sku,
            "warehouse": item.warehouse,
            "batch": item.batch,
            "qty_milli": item.qty_milli,
            "deposit_held": item.deposit if item.returnable else 0,
            "purchase": item.purchase,
            "charges": self.shares[index],
            "inventory": landed,
            "per_unit": per_unit,
            "credit": self.tax[index],
            "expense": self.operating[index],
        }

    def summary(self) -> dict:
        documents = [self.line(i) for i in range(len(self.parcels))]
        by_sku = defaultdict(Counter)
        supplier_charges = defaultdict(Counter)
        for item, line in zip(self.parcels, documents):
            row = by_sku[item.sku]
            row["quantity"] += item.qty_milli
            row["total"] += line["inventory"]
            supplier = supplier_charges[item.supplier]
            supplier["claims"] += item.reimbursed
            supplier["deposit"] += line["deposit_held"]
            supplier["purchase"] += item.purchase
            supplier["direct"] += item.direct
        sku_cost = {
            sku: {
                **amount,
                "per_unit": (amount["total"] * 1000 + amount["quantity"] // 2) // amount["quantity"],
            }
            for sku, amount in by_sku.items()
        }
        return {
            "items": documents,
            "bills": self.bills,
            "inventory": sum(self.costs),
            "operating": sum(self.operating),
            "credit": sum(self.tax),
            "deposit": sum(line["deposit_held"] for line in documents),
            "by_sku": sku_cost,
            "by_supplier": {key: dict(row) for key, row in supplier_charges.items()},
        }


def allocate(parcels: list[dict], expenses: list[dict], tax_credit: bool = False) -> dict:
    invoice = Allocation((Parcel(**entry) for entry in parcels), tax_credit)
    for charge in expenses:
        invoice.post(Expense(**charge))
    return invoice.summary()


@dataclass(frozen=True)
class RouteBand:
    first_grams: int = 0
    first_charge: int = 0
    step_grams: int = 1000
    step_charge: int = 0
    minimum: int = 0
    maximum: int = 0
    divisor: int = 6000
    stop_fee: int = 0
    fuel_bp: int = 0
    cold_bp: int = 0
    max_cases: int = 0
    insured_bp: int = 0
    insurance_minimum: int = 0

    def quote(self, parcels: list[Parcel]) -> dict:
        if not parcels:
            return {"accepted": False, "reason": "empty"}
        cases = sum(item.cases for item in parcels)
        if self.max_cases and cases > self.max_cases:
            return {"accepted": False, "reason": "capacity", "boxes": cases}
        grams = sum(item.weight(self.divisor) for item in parcels)
        remaining = max(0, grams - self.first_grams)
        steps = (remaining + self.step_grams - 1) // self.step_grams
        base = self.first_charge + steps * self.step_charge
        base = max(base, self.minimum)
        if self.maximum:
            base = min(base, self.maximum)
        destinations = {item.warehouse for item in parcels}
        extras = max(0, len(destinations) - 1) * self.stop_fee
        fuel = (base * self.fuel_bp + 5000) // 10000
        cold = sum(item.weight(self.divisor) for item in parcels if item.group == "cold")
        cold_fee = 0
        if cold:
            taxable = (base * cold + grams // 2) // grams
            cold_fee = (taxable * self.cold_bp + 5000) // 10000
        face = sum(item.purchase for item in parcels)
        premium = (face * self.insured_bp + 5000) // 10000
        if self.insured_bp and face:
            premium = max(premium, self.insurance_minimum)
        charge = base + extras + fuel + cold_fee + premium
        return {
            "accepted": True,
            "chargeable": grams,
            "steps": steps,
            "additional_stops": extras,
            "freight": base,
            "fuel": fuel,
            "cold": cold_fee,
            "insured": premium,
            "amount": charge,
            "boxes": cases,
        }


def compare_routes(parcels: list[dict], rates: dict[str, dict]) -> dict:
    shipment = [Parcel(**item) for item in parcels]
    quotations = []
    for carrier, band in rates.items():
        quote = RouteBand(**band).quote(shipment)
        quotations.append({"carrier": carrier, **quote})
    eligible = [row for row in quotations if row["accepted"]]
    best = min(eligible, key=lambda row: row["amount"]) if eligible else None
    return {"carriers": quotations, "selection": best}
