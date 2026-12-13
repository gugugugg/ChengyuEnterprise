"""商品部月会所需的关联销售和毛利变动表。"""

from __future__ import annotations

import ctypes as ct
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Iterable

from .abi import Amount, Quantity, Record, Status, check, entry
from .sales_cube import Selection, ratio
from .summary import rollup

Count = ct.c_int64
Index = ct.c_size_t


class _Line(Record):
    _fields_ = [
        ("basket", Count), ("article", Count), ("quantity", Quantity),
        ("net", Amount), ("margin", Amount),
    ]


class _VisitSample(Record):
    _fields_ = [
        ("baskets", Index), ("distinct_items", Index), ("single", Index),
        ("shared", Index), ("kinds", Count), ("volume", Quantity),
        ("amount", Amount), ("margin", Amount),
    ]


class _Item(Record):
    _fields_ = [
        ("article", Count), ("visits", Count), ("alone", Count),
        ("lines", Count), ("quantity", Quantity), ("net", Amount),
        ("margin", Amount), ("basket_amount", Amount),
    ]


class _Link(Record):
    _fields_ = [
        ("base", Count), ("related", Count), ("together", Count),
        ("exposure", Count), ("coverage", Count), ("support_bp", Count),
        ("confidence_bp", Count), ("lift_bp", Count), ("basket_total", Amount),
        ("related_total", Amount), ("related_margin", Amount), ("attached", Amount),
    ]


class _History(Record):
    _fields_ = [("quantity", Quantity), ("net", Amount), ("cost", Amount)]

    @classmethod
    def row(cls, values):
        if values is None:
            return cls()
        return cls(values["quantity"], values["net"], values["cost"])


EFFECTS = ("volume", "price", "procurement", "added", "removed", "adjustment", "rounding")
STAGE = {1: "kept", 2: "new", 3: "withdrawn", 4: "settlement"}


class _Change(Record):
    _fields_ = [
        ("old_price", Amount), ("old_cost", Amount),
        ("new_price", Amount), ("new_cost", Amount),
        ("opening", Amount), ("closing", Amount), ("movement", Amount),
        *[(name, Amount) for name in EFFECTS], ("stage", ct.c_int32),
    ]


@dataclass
class PurchaseLine:
    key: tuple
    article: str
    quantity: int
    amount: int
    margin: int

    def deduct(self, row: dict):
        self.quantity += row["quantity"]
        self.amount += row["net"]
        self.margin += row["margin"]


class Associations:
    def __init__(self, dimension: str, minimum: int, gifts: bool):
        self.dimension = dimension
        self.minimum = minimum
        self.gifts = gifts
        self.carts = {}
        self.products = {}
        self.prices = []
        self.codes = []
        self.reviews = []
        self.deductions = 0

    def prepare(self, rows: Iterable[dict], returns: bool):
        sales = []
        adjustments = []
        index = defaultdict(list)
        for row in rows:
            if row["gift"] and not self.gifts:
                continue
            if row["action"] != "sale":
                adjustments.append(row)
                continue
            key = row["store"], row["day"], row["register"], row["ticket"]
            product = PurchaseLine(key, row[self.dimension], row["quantity"], row["net"], row["margin"])
            sales.append(product)
            index[row["ticket"], row["sku"], row["line"]].append(product)
        if returns:
            for adjustment in adjustments:
                key = adjustment["original"], adjustment["sku"], adjustment["line"]
                eligible = index.get(key, [])
                within = [item for item in eligible if item.key[0] == adjustment["store"]]
                candidates = within or eligible
                if len(candidates) == 1:
                    candidates[0].deduct(adjustment)
                    self.deductions += 1
                else:
                    self.reviews.append({
                        "ticket": adjustment["ticket"], "original": adjustment["original"],
                        "sku": adjustment["sku"], "line": adjustment["line"],
                        "reason": "ambiguous" if candidates else "other_period",
                    })
        for item in sales:
            if item.quantity > 0:
                self.include(item)

    def include(self, line: PurchaseLine):
        basket = self.carts.setdefault(line.key, len(self.carts))
        if line.article not in self.products:
            self.products[line.article] = len(self.codes)
            self.codes.append(line.article)
        code = self.products[line.article]
        self.prices.append(_Line(basket, code, line.quantity, line.amount, line.margin))

    def measure(self):
        size = len(self.prices)
        source = (_Line * size)(*self.prices)
        totals = _VisitSample()
        items = (_Item * len(self.codes))()
        required = Index()
        compute = entry(
            "cy_visit_matrix", Status, ct.POINTER(_Line), Index, Count,
            ct.POINTER(_VisitSample), ct.POINTER(_Item), Index,
            ct.POINTER(_Link), Index, ct.POINTER(Index),
        )
        matrix = (source, len(source), self.minimum, ct.byref(totals), items, len(items))
        check(compute(*matrix, None, 0, ct.byref(required)))
        links = (_Link * required.value)()
        if required.value:
            check(compute(*matrix, links, len(links), ct.byref(required)))
        return totals, items, links

    def summarize(self, totals: _VisitSample, items, links):
        summary = {
            **totals.as_dict(),
            "average": ratio(totals.amount, totals.baskets, 1),
            "lines_milli": ratio(totals.kinds, totals.baskets, 1000),
            "shared_bp": ratio(totals.shared, totals.baskets),
            "adjusted": self.deductions,
        }
        related = []
        for cell in links:
            row = cell.as_dict()
            row.update(
                base=self.codes[cell.base], related=self.codes[cell.related],
                average=ratio(cell.basket_total, cell.together, 1),
                average_margin=ratio(cell.related_margin, cell.together, 1),
                related_margin_bp=ratio(cell.related_margin, cell.related_total),
            )
            related.append(row)
        products = []
        for item in items:
            row = item.as_dict()
            row.update(
                article=self.codes[item.article], shared=item.visits - item.alone,
                incidence_bp=ratio(item.visits, totals.baskets),
                penetration_bp=ratio(item.visits - item.alone, item.visits),
                basket_average=ratio(item.basket_amount, item.visits, 1),
                attached=ratio(item.basket_amount - item.net, item.visits, 1),
            )
            products.append(row)
        return summary, products, related


def basket_links(
    rows: list[dict], dimension: str = "sku", minimum: int = 1,
    selection: dict | None = None, include_gifts: bool = False,
    deduct_returns: bool = True, confidence_bp: int = 0, lift_bp: int = 0,
    order: str = "together", base: list[str] | None = None, limit: int = 0,
):
    """以包含基准商品的有效小票为条件，分别计算每个关联商品的支持度和置信度。"""
    ledger = Associations(dimension, minimum, include_gifts)
    ledger.prepare(Selection(**selection or {}).read(rows), deduct_returns)
    summary, articles, cells = ledger.summarize(*ledger.measure())
    selected = [
        row for row in cells
        if row["confidence_bp"] >= confidence_bp
        and row["lift_bp"] >= lift_bp
        and (not base or row["base"] in base)
    ]
    selected.sort(key=lambda row: (-row[order], -row["together"], row["base"], row["related"]))
    emitted = Counter()
    visible = []
    for row in selected:
        code = row["base"]
        emitted[code] += 1
        if limit and emitted[code] > limit:
            continue
        visible.append({**row, "position": emitted[code]})
    return {
        "dimension": dimension, "sample": summary, "articles": articles, "pairs": visible,
        "candidates": len(selected), "review": ledger.reviews,
    }


@dataclass(frozen=True)
class Placement:
    code: str
    shelves: list[str]
    department: str = ""
    preferred: list[str] = field(default_factory=list)
    moved: bool = False
    fixed: bool = False

    def adjacent(self, other, distance: dict):
        return min(
            (distance.get((a, b), 0 if a == b else None)
             for a in self.shelves for b in other.shelves
             if a == b or (a, b) in distance),
            default=None,
        )


def adjacency(
    analysis: dict, displays: list[dict], paths: list[dict],
    minimum_distance: int = 2, same_department: bool = False,
    allowance: int = 0, selected: list[str] | None = None,
):
    """将跨区关联销售与走道步数配对，按可带动的关联商品毛利安排调架复核。"""
    fixtures = {record["code"]: Placement(**record) for record in displays}
    distance = {}
    for route in paths:
        source, target = route["source"], route["target"]
        distance[source, target] = route["steps"]
        if not route.get("one_way", False):
            distance[target, source] = route["steps"]
    points = sorted({key for edge in distance for key in edge})
    for middle in points:
        for start in points:
            if (start, middle) not in distance:
                continue
            for end in points:
                if (middle, end) not in distance:
                    continue
                steps = distance[start, middle] + distance[middle, end]
                current = distance.get((start, end), steps)
                distance[start, end] = min(current, steps)
    result = []
    missing = []
    represented = set()
    for pair in analysis["pairs"]:
        base, peer = pair["base"], pair["related"]
        if selected and base not in selected:
            continue
        identity = frozenset((base, peer))
        if identity in represented:
            continue
        left, right = fixtures.get(base), fixtures.get(peer)
        if not left or not right:
            missing.append({"base": base, "related": peer, "reason": "shelf"})
            continue
        if left.fixed and right.fixed:
            continue
        if same_department and left.department != right.department:
            continue
        steps = left.adjacent(right, distance)
        if steps is None:
            missing.append({"base": base, "related": peer, "reason": "path"})
            continue
        if steps < minimum_distance:
            continue
        represented.add(identity)
        move = right if not right.fixed else left
        anchor = left if move is right else right
        preferred = [shelf for shelf in move.preferred if shelf in anchor.shelves]
        aim = preferred or anchor.shelves
        result.append({
            "base": base, "related": peer, "distance": steps,
            "purchases": pair["together"], "margin": pair["related_margin"],
            "from": move.shelves, "near": aim, "move": move.code,
            "additional": move.moved, "confidence_bp": pair["confidence_bp"],
        })
    result.sort(key=lambda row: (-row["margin"], -row["distance"], row["base"]))
    return {
        "proposals": result[:allowance] if allowance else result,
        "reserve": result[allowance:] if allowance else [],
        "missing": missing,
    }


def _merge_periods(previous: list[dict], current: list[dict]):
    products = {}
    for turn, records in enumerate((previous, current)):
        for line in rollup(records):
            records_for_code = products.setdefault(line["code"], [None, None])
            records_for_code[turn] = line
    return products


def margin_walk(previous: list[dict], current: list[dict]):
    """以每个货号上期单位毛利计算销量影响，本期数量计算售价和进价影响。"""
    products = _merge_periods(previous, current)
    length = len(products)
    old = (_History * length)(*(_History.row(row[0]) for row in products.values()))
    new = (_History * length)(*(_History.row(row[1]) for row in products.values()))
    result = (_Change * length)()
    compute = entry(
        "cy_trade_change_batch", Status, ct.POINTER(_History), ct.POINTER(_History),
        Index, ct.POINTER(_Change),
    )
    check(compute(old, new, length, result))
    details = []
    totals = Counter()
    assortment = defaultdict(Counter)
    for index, code in enumerate(products):
        old_sales = old[index]
        new_sales = new[index]
        cell = result[index]
        stage = STAGE[cell.stage]
        values = {key: getattr(cell, key) for key in ("opening", "closing", "movement", *EFFECTS)}
        dominant = max(EFFECTS, key=lambda name: abs(values[name]))
        detail = {
            "code": code, **cell.as_dict(), "stage": stage,
            "old_quantity": old_sales.quantity, "new_quantity": new_sales.quantity,
            "old_net": old_sales.net, "new_net": new_sales.net,
            "main": dominant if values[dominant] else "",
        }
        details.append(detail)
        totals.update(values)
        assortment[stage].update(values)
        assortment[stage]["count"] += 1
    running = totals["opening"]
    turns = []
    for key in EFFECTS:
        delta = totals[key]
        turns.append({"kind": key, "before": running, "amount": delta, "after": running + delta})
        running += delta
    details.sort(key=lambda item: abs(item["movement"]), reverse=True)
    return {
        "products": details, "total": dict(totals), "stages": turns,
        "assortment": [{"stage": key, **values} for key, values in assortment.items()],
        "difference": totals["closing"] - running,
    }
