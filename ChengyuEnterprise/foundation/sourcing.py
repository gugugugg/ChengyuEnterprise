"""单品采购询价单、报价比较与到货窗口。"""

from __future__ import annotations

import ctypes as ct
from dataclasses import dataclass, field
from datetime import date
from enum import IntEnum
from typing import Iterable

from .abi import Amount, Quantity, Record, Status, check, entry


class Preference(IntEnum):
    LOW_COST = 0
    FIRST_AVAILABLE = 1
    WORKING_CAPITAL = 2


class Reason(IntEnum):
    ACCEPTABLE = 0
    SUPPLY_LIMIT = 1
    OUTSIDE_DATE = 2
    PAST_ETA = 3
    NOT_PACKED = 4
    OVER_SHELF = 5
    CREDIT_LIMIT = 6


class _Demand(Record):
    _fields_ = [
        ("requested_milli", Quantity),
        ("warehouse_limit", Quantity),
        ("order_day", ct.c_int32),
        ("delivery_day", ct.c_int32),
        ("preference", ct.c_int32),
        ("funding_bp", ct.c_int32),
        ("claim_tax", ct.c_int32),
        ("allow_extra", ct.c_int32),
    ]


class _Bid(Record):
    _fields_ = [
        ("bid_id", ct.c_int32),
        ("offer_begins", ct.c_int32),
        ("offer_ends", ct.c_int32),
        ("dispatch_days", ct.c_int32),
        ("journey_days", ct.c_int32),
        ("terms_days", ct.c_int32),
        ("tax_bp", ct.c_int32),
        ("discount_bp", ct.c_int32),
        ("damaged_bp", ct.c_int32),
        ("free_every", ct.c_int32),
        ("free_count", ct.c_int32),
        ("pack_milli", Quantity),
        ("minimum_milli", Quantity),
        ("limit_milli", Quantity),
        ("pack_cost", Amount),
        ("carriage", Amount),
        ("free_at", Amount),
        ("ship_per_pack", Amount),
        ("credit_left", Amount),
        ("deposit_per_case", Amount),
    ]


class _Break(Record):
    _fields_ = [
        ("bid_id", ct.c_int32),
        ("at_packs", ct.c_int32),
        ("pack_cost", Amount),
        ("extra_discount_bp", ct.c_int32),
    ]


class _Result(Record):
    _fields_ = [
        ("bid_id", ct.c_int32),
        ("rejection", ct.c_int32),
        ("promised_day", ct.c_int32),
        ("due_day", ct.c_int32),
        ("packs", ct.c_int32),
        ("free_packs", ct.c_int32),
        ("range_index", ct.c_int32),
        ("delivered_milli", Quantity),
        ("damaged_milli", Quantity),
        ("acceptable_milli", Quantity),
        ("spare_milli", Quantity),
        ("selected_cost", Amount),
        ("goods", Amount),
        ("off", Amount),
        ("transport", Amount),
        ("tax", Amount),
        ("recoverable", Amount),
        ("deposit", Amount),
        ("payable", Amount),
        ("landed", Amount),
        ("interest", Amount),
        ("effective", Amount),
        ("per_unit", Amount),
    ]


def _day(value: str | None) -> int:
    return date.fromisoformat(value).toordinal() if value else 0


@dataclass(frozen=True)
class Demand:
    order_day: str
    requested_milli: int
    warehouse_limit: int = 0
    delivery_day: str | None = None
    preference: str = "low_cost"
    funding_bp: int = 0
    claim_tax: bool = False
    allow_extra: bool = True

    def native(self) -> _Demand:
        return _Demand(
            self.requested_milli,
            self.warehouse_limit,
            _day(self.order_day),
            _day(self.delivery_day),
            Preference[self.preference.upper()],
            self.funding_bp,
            int(self.claim_tax),
            int(self.allow_extra),
        )


@dataclass(frozen=True)
class Step:
    at_packs: int
    pack_cost: int
    extra_discount_bp: int = 0


@dataclass(frozen=True)
class Quote:
    supplier: str
    pack_cost: int
    pack_milli: int = 1000
    offer_begins: str | None = None
    offer_ends: str | None = None
    dispatch_days: int = 0
    journey_days: int = 0
    terms_days: int = 0
    tax_bp: int = 0
    discount_bp: int = 0
    damaged_bp: int = 0
    free_every: int = 0
    free_count: int = 0
    minimum_milli: int = 0
    limit_milli: int = 0
    carriage: int = 0
    free_at: int = 0
    ship_per_pack: int = 0
    credit_left: int = 0
    deposit_per_case: int = 0
    breaks: tuple[Step, ...] = field(default_factory=tuple)

    def native(self, index: int) -> _Bid:
        return _Bid(
            index, _day(self.offer_begins), _day(self.offer_ends),
            self.dispatch_days, self.journey_days, self.terms_days,
            self.tax_bp, self.discount_bp, self.damaged_bp, self.free_every, self.free_count,
            self.pack_milli, self.minimum_milli, self.limit_milli, self.pack_cost,
            self.carriage, self.free_at, self.ship_per_pack, self.credit_left,
            self.deposit_per_case,
        )

    def schedule(self, index: int) -> list[_Break]:
        return [
            _Break(index, threshold.at_packs, threshold.pack_cost, threshold.extra_discount_bp)
            for threshold in self.breaks
        ]

    @classmethod
    def from_document(cls, doc: dict) -> Quote:
        ranges = tuple(Step(**row) for row in doc.get("breaks", ()))
        return cls(**{**doc, "breaks": ranges})


class Invitation:
    def __init__(self, quotes: Iterable[Quote]) -> None:
        self.quotes = tuple(quotes)
        rows = []
        tiers = []
        for index, quote in enumerate(self.quotes, start=1):
            rows.append(quote.native(index))
            tiers += quote.schedule(index)
        self.prices = (_Bid * len(rows))(*rows)
        self.tiers = (_Break * len(tiers))(*tiers)

    def _scorecard(self, record: _Result) -> dict:
        source = self.quotes[record.bid_id - 1]
        data = record.as_dict()
        data["supplier"] = source.supplier
        data["reason"] = Reason(record.rejection).name.lower()
        data["eligible"] = record.rejection == Reason.ACCEPTABLE
        data["promised_day"] = date.fromordinal(record.promised_day).isoformat()
        data["due_day"] = date.fromordinal(record.due_day).isoformat()
        index = data.pop("range_index")
        data["price_break"] = self.tiers[index].at_packs if index >= 0 else None
        return data

    def compare(self, need: Demand) -> dict:
        compare = entry(
            "cy_compare_bids", Status, ct.POINTER(_Demand), ct.POINTER(_Bid),
            ct.c_size_t, ct.POINTER(_Break), ct.c_size_t, ct.POINTER(_Result),
            ct.POINTER(ct.c_int32),
        )
        requirement = need.native()
        selected = ct.c_int32()
        output = (_Result * len(self.prices))()
        check(compare(
            ct.byref(requirement), self.prices, len(self.prices),
            self.tiers, len(self.tiers), output, ct.byref(selected),
        ))
        table = [self._scorecard(row) for row in output]
        choice = table[selected.value] if selected.value >= 0 else None
        return {
            "selection": choice,
            "quotes": table,
            "requested_milli": need.requested_milli,
            "preference": need.preference,
        }


def compare_bids(demand: dict, bids: list[dict]) -> dict:
    invitation = Invitation(Quote.from_document(doc) for doc in bids)
    return invitation.compare(Demand(**demand))
