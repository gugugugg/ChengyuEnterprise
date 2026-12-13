"""整理门店各业务台下发的签条内容，按货架和作业台生成领用单。"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field, fields
from datetime import datetime
from typing import Iterable

from foundation.receipt import decimal
from foundation.sales_cube import nearest
from foundation.symbol import Marking, identify


UNITS = {
    "each": "件", "kg": "千克", "jin": "斤", "gram": "克", "box": "盒",
    "bag": "袋", "case": "箱", "ml": "毫升", "litre": "升", "metre": "米", "cm": "厘米",
}


def select_values(schema, record):
    return {item.name: record[item.name] for item in fields(schema) if item.name in record}


def date_time(value):
    return datetime.fromisoformat(value).isoformat(timespec="minutes")


def money(cents, currency="CNY"):
    text = decimal(cents, 0 if currency == "JPY" else 2)
    return {"CNY": "￥", "USD": "$", "JPY": "¥"}.get(currency, currency + " ") + text


@dataclass(frozen=True)
class Product:
    sku: str
    name: str
    unit: str
    price: int
    barcode: str = ""
    format: str = "auto"
    currency: str = "CNY"
    origin: str = ""
    grade: str = ""
    specification: str = ""
    supplier: str = ""
    legend: str = ""
    batch: str = ""
    expires: str = ""
    lot_size: int = 0
    package: int = 1000
    flags: list[str] = field(default_factory=list)
    normal_price: int = 0
    department: str = ""
    maker: str = ""
    enabled: bool = True

    @classmethod
    def from_item(cls, source):
        attributes = select_values(cls, source)
        if attributes.get("format") in ("gross", "net", "price", "count"):
            del attributes["format"]
        return cls(**attributes)

    @property
    def measure(self):
        return UNITS.get(self.unit, self.unit)

    def barcode_text(self, override="", kind=""):
        raw = override or self.barcode or self.sku
        symbol = kind or self.format
        if not override and not self.barcode:
            symbol = "code39"
        elif symbol == "auto":
            symbol = identify(raw)
        return Marking(symbol).complete(raw), symbol

    def content(self):
        result = asdict(self)
        result["measure"] = self.measure
        result["features"] = "  ".join(item for item in (self.origin, self.grade, self.specification) if item)
        result["legend"] = self.legend or self.name
        return result


@dataclass(frozen=True)
class Place:
    sku: str
    shelf: str
    zone: str = ""
    store: str = ""
    batch: str = ""
    display: str = ""
    copies: int = 1
    front: int = 1
    side: str = ""
    order: int = 0
    station: str = ""
    assigned: str = ""
    active: bool = True
    template: str = ""

    def position(self):
        return {
            "shelf": self.shelf, "zone": self.zone, "side": self.side,
            "station": self.station, "order": self.order, "display": self.display,
            "assigned": self.assigned, "front": self.front,
        }


@dataclass(frozen=True)
class Notice:
    ref: str
    sku: str
    price: int
    effective: str
    through: str = ""
    label: str = ""
    store: str = ""
    zone: str = ""
    batch: str = ""
    minimum: int = 0
    priority: int = 0
    posted: bool = True
    caption: str = ""
    note: str = ""

    def accepts(self, store, place, at):
        if not self.posted:
            return False
        if self.batch and place.batch != self.batch:
            return False
        if self.zone and self.zone != place.zone:
            return False
        if self.store and store != self.store:
            return False
        if date_time(self.effective) > at:
            return False
        if self.through:
            end = self.through
            if len(end) == 10:
                end += "T23:59"
            if at > date_time(end):
                return False
        return True

    def priority_key(self):
        return self.priority, bool(self.batch), bool(self.store), self.effective

    def presentation(self, product: Product):
        value = product.content()
        value.update(
            price=self.price, normal_price=product.normal_price or product.price,
            promo=self.ref, message=self.label or self.caption or "活动价",
            effective=self.effective, through=self.through, note=self.note,
        )
        if self.caption:
            value["legend"] = self.caption
        if self.minimum:
            value["condition"] = f"满 {decimal(self.minimum, 3, True)} {product.measure}"
        return value


def phrases(content):
    price = content["price"]
    currency = content.get("currency", "CNY")
    unit = content["measure"]
    origin = content.get("normal_price", 0)
    old = money(origin, currency) if origin and origin != price else ""
    amount = money(content.get("amount", price), currency)
    features = content.get("features", "")
    quantity = content.get("quantity", 0)
    pack = decimal(quantity, 3, True) + " " + unit if quantity else ""
    difference = origin - price if old else 0
    values = {
        "selling": money(price, currency),
        "unit_price": money(price, currency) + " / " + unit,
        "amount_text": amount,
        "unit_caption": "每" + unit,
        "origin_text": "原价 " + old if old else "",
        "saving": "省 " + money(difference, currency) if difference > 0 else "",
        "discount": nearest(10000 * difference, origin) if origin and difference > 0 else 0,
        "placement": " ".join(item for item in (
            content.get("zone"), content.get("shelf"), content.get("side")
        ) if item),
        "pack": pack, "features": features, "stamp": content.get("at", "").replace("T", " "),
        "campaign": " ".join(item for item in (
            content.get("message"), content.get("condition")
        ) if item),
        "period": " 至 ".join(item.replace("T", " ") for item in (
            content.get("effective"), content.get("through")
        ) if item),
    }
    for source, key, label in (
        ("batch", "batch_text", "批号 "), ("expires", "expiry_text", "有效至 "),
        ("purchase", "purchase_text", "订货 "), ("packed", "packed_text", "包装 "),
        ("supplier", "supplier_text", "供货 "), ("sku", "article", "货号 "),
    ):
        values[key] = label + str(content[source]) if content.get(source) else ""
    return values


class OrderBook:
    def __init__(self, store, at, reference):
        self.store = store
        self.at = date_time(at)
        self.reference = reference
        self.orders = []
        self.review = []
        self.deferred = []
        self.unchanged = []

    def request(self, source, template, copies, cause, origin=""):
        if not copies:
            self.deferred.append({"sku": source["sku"], "reason": "未申请印量"})
            return
        sequence = len(self.orders) + 1
        ref = f"{self.reference}-{sequence:03d}"
        values = {**source, "store": self.store, "at": self.at, "ref": ref}
        self.orders.append({
            "ref": ref, "sku": source["sku"], "name": source["name"], "template": template,
            "source": origin, "cause": cause, "copies": copies, "shelf": source.get("shelf", ""),
            "zone": source.get("zone", ""), "station": source.get("station", ""),
            "order": source.get("order", 0), "assigned": source.get("assigned", ""),
            "data": {**values, **phrases(values)},
        })

    def problem(self, source, explanation):
        self.review.append({
            "sku": source.get("sku", ""), "source": source.get("ref", ""),
            "shelf": source.get("shelf", ""), "reason": explanation,
        })

    def result(self):
        departments = defaultdict(Counter)
        routes = defaultdict(Counter)
        copies = 0
        for row in self.orders:
            copies += row["copies"]
            departments[row["template"]].update(orders=1, labels=row["copies"])
            routes[row["zone"], row["assigned"]].update(orders=1, labels=row["copies"])
        return {
            "reference": self.reference, "store": self.store, "at": self.at,
            "orders": self.orders, "labels": copies, "requests": len(self.orders),
            "review": self.review, "deferred": self.deferred, "unchanged": self.unchanged,
            "forms": [{"template": key, **total} for key, total in sorted(departments.items())],
            "route": [
                {"zone": zone, "assigned": worker, **total}
                for (zone, worker), total in sorted(routes.items())
            ],
        }


class ShelfDesk:
    def __init__(self, products: Iterable[dict], notices, previous):
        self.products = {row["sku"]: Product.from_item(row) for row in products}
        self.promotions = defaultdict(list)
        for row in notices:
            self.promotions[row["sku"]].append(Notice(**row))
        self.previous = {(item["sku"], item.get("batch", "")): item for item in previous}

    def differences(self, current, previous):
        if not previous:
            return ["new"]
        checks = (
            ("price", "price"), ("barcode", "barcode"), ("promo", "campaign"),
            ("name", "renamed"), ("specification", "package"), ("unit", "unit"),
            ("origin", "origin"), ("expires", "expiry"),
        )
        return [
            change for field, change in checks
            if field in previous and previous[field] != current.get(field, "")
        ]

    def collect(self, book, place, changes_only, per_face):
        if place.store and book.store != place.store:
            return
        product = self.products.get(place.sku)
        if not product:
            book.problem(asdict(place), "尚未领到商品档")
            return
        if not place.active or not product.enabled:
            book.deferred.append({"sku": place.sku, "shelf": place.shelf, "reason": "暂停陈列"})
            return
        eligible = [
            notice for notice in self.promotions[place.sku] if notice.accepts(book.store, place, book.at)
        ]
        campaign = max(eligible, key=Notice.priority_key, default=None)
        data = campaign.presentation(product) if campaign else product.content()
        data.update(place.position())
        data["batch"] = place.batch or product.batch
        data["barcode"], data["format"] = product.barcode_text()
        previous = self.previous.get((place.sku, data["batch"]))
        causes = self.differences(data, previous)
        if changes_only and not causes:
            book.unchanged.append({"sku": place.sku, "shelf": place.shelf, "batch": data["batch"]})
            return
        template = place.template or ("special" if campaign else "shelf")
        copies = place.copies * (place.front if per_face else 1)
        data["changes"] = causes
        data["retire"] = previous.get("serial", "") if previous else ""
        book.request(data, template, copies, ",".join(causes or ["renew"]), campaign.ref if campaign else "")


def shelf_orders(
    store: str, at: str, reference: str, products: list[dict], placements: list[dict],
    notices: list[dict] | None = None, previous: list[dict] | None = None,
    changes_only: bool = False, per_face: bool = False,
):
    """按价签通知、价目底表和陈列位置开单。可在更新时只取变动的标签。"""
    book = OrderBook(store, at, reference)
    supervisor = ShelfDesk(products, notices or [], previous or [])
    for row in placements:
        supervisor.collect(book, Place(**row), changes_only, per_face)
    return book.result()


def weighed_orders(
    store: str, at: str, reference: str, weighed: list[dict],
    products: list[dict] | None = None, copies: int = 1, station: str = "",
):
    """从电子秤试称或实称回单生成独立包装签，每包沿用秤台条码。"""
    book = OrderBook(store, at, reference)
    articles = {row["sku"]: row for row in products or ()}
    for entry in weighed:
        values = {**articles.get(entry["sku"], {}), **entry}
        product = Product.from_item(values)
        barcode, scheme = product.barcode_text(entry["label"], "ean13")
        data = {
            **product.content(), "barcode": barcode, "format": scheme,
            "gross": entry["gross_grams"], "tare": entry.get("tare", 0),
            "net_grams": entry["grams"], "quantity": entry["quantity"], "amount": entry["amount"],
            "weight_text": f"净含量 {entry['grams']} 克",
            "tare_text": f"皮重 {entry.get('tare', 0)} 克", "station": station,
            "key": entry.get("key", ""), "packed": entry.get("packed", book.at[:10]),
            "zone": values.get("zone", ""), "shelf": values.get("shelf", ""),
        }
        book.request(data, "weighed", copies, "pack", entry.get("id", entry["label"]))
    return book.result()


def carton_orders(
    store: str, at: str, reference: str, receipts: list[dict], products: list[dict],
    stations: dict | None = None, print_partial: bool = True, copies: int = 1,
):
    """用实收且检验放行的商品批次开箱签。整箱和散尾按实收数分别打印。"""
    book = OrderBook(store, at, reference)
    catalogue = {row["sku"]: Product.from_item(row) for row in products}
    stations = stations or {}
    cartons = []
    for row in receipts:
        if row.get("held") or not row["qty_milli"]:
            book.deferred.append({"sku": row["sku"], "reason": "待检或空行", "source": row["ticket"]})
            continue
        product = catalogue.get(row["sku"])
        if not product:
            book.problem(row, "无商品包装档")
            continue
        quantity = row["qty_milli"]
        filled, rest = divmod(quantity, product.package)
        count = filled + int(bool(rest and print_partial))
        if rest and not print_partial:
            book.deferred.append({
                "sku": product.sku, "reason": "尾箱待合包", "source": row["ticket"], "quantity": rest,
            })
        first = len(book.orders)
        for index in range(count):
            packed = product.package if index < filled else rest
            label = f"{row['ticket']}-{index + 1:02d}"
            data = {
                **product.content(), "batch": row.get("batch", ""), "ticket": row["ticket"],
                "purchase": row.get("purchase", ""), "expires": row.get("expires") or "",
                "received": row["at"], "quantity": packed, "carton": index + 1,
                "packed": row["at"], "total": count, "pack_mark": f"{index+1}/{count}",
                "barcode": label.upper(), "format": "code39", "station": stations.get(product.sku, ""),
                "zone": row.get("zone", "收货"), "inspection": row.get("inspection", ""),
                "message": "尾箱" if packed < product.package else "整箱",
            }
            book.request(data, "carton", copies, "receipt", row["ticket"])
        cartons.append({
            "sku": product.sku, "name": product.name, "ticket": row["ticket"], "quantity": quantity,
            "full": filled, "balance": rest, "cartons": count, "labels": copies * count,
            "first": first + 1 if count else None, "last": len(book.orders) if count else None,
        })
    return {**book.result(), "cartons": cartons}

def reduced_orders(
    at: str, reference: str, store: str, decisions: list[dict], goods: list[dict],
    placements: list[dict], strategy: str = "", by_pack: bool = False,
):
    """从临期调整清单生成本店降价签和更换任务。零散商品按陈列面换签。"""
    book = OrderBook(store, at, reference)
    products = {row["sku"]: Product.from_item(row) for row in goods if row.get("store", store) == store}
    places = defaultdict(list)
    for place in placements:
        if place.get("store", store) == store:
            places[place["sku"]].append(Place(**place))
    approval = []
    for item in decisions:
        if item["store"] != store:
            continue
        product = products.get(item["sku"])
        if not product:
            book.problem(item, "缺少商品基础价")
            continue
        if strategy:
            choice = next((trial for trial in item["scenarios"] if trial["label"] == strategy), None)
        else:
            choice = item.get("recommended")
        if not choice or choice["price"] >= product.price or item["expires"] < book.at[:10]:
            book.deferred.append({
                "sku": product.sku, "batch": item["batch"], "reason": "不安排换价",
            })
            continue
        usable = [
            place for place in places[product.sku]
            if place.active and (not place.batch or place.batch == item["batch"])
        ]
        if not usable:
            book.problem(item, "该批次没有陈列位置")
            continue
        eligible = min(item["available"], choice["qty"])
        count = (eligible + product.package - 1) // product.package
        placed = 0
        exposure = sum(place.front for place in usable)
        total = 0
        for place in usable:
            total += place.front
            quantity = nearest(count * total, exposure) - placed
            placed += quantity
            if not quantity and by_pack:
                continue
            notice = Notice(
                ref=f"{reference}/{item['batch']}", sku=product.sku, price=choice["price"],
                effective=book.at, through=item["expires"], label=choice["label"],
                store=store, batch=item["batch"],
            )
            data = notice.presentation(product)
            data.update(place.position())
            data.update(batch=item["batch"], expires=item["expires"])
            data["barcode"], data["format"] = product.barcode_text()
            number = quantity if by_pack else place.copies
            book.request(data, "special", number, "markdown", notice.ref)
            approval.append({
                "sku": product.sku, "name": product.name, "shelf": place.shelf,
                "batch": item["batch"], "expires": item["expires"], "packages": quantity,
                "old": product.price, "new": notice.price, "difference": product.price - notice.price,
                "label": choice["label"], "copies": number, "origin": notice.ref,
            })
    return {**book.result(), "approval": approval}


def merge_orders(reference: str, packets: list[dict], sequence: str = "route"):
    """合并同一发放单的货架、散装、临期和到货标签，保留申请岗位和原单号。"""
    rows = []
    review = []
    sources = []
    for packet in packets:
        source = packet["reference"]
        sources.append({
            "reference": source, "store": packet["store"], "at": packet["at"],
            "labels": packet["labels"], "requests": packet["requests"],
        })
        for item in packet["orders"]:
            rows.append({**item, "packet": source, "store": packet["store"]})
        review.extend(packet.get("review", ()))
    if sequence == "route":
        rows.sort(key=lambda item: (
            item["store"], item["zone"], item["order"], item["shelf"], item["sku"],
        ))
    elif sequence == "template":
        rows.sort(key=lambda item: (item["template"], item["station"], item["store"], item["sku"]))
    elif sequence == "clerk":
        rows.sort(key=lambda item: (item["assigned"], item["store"], item["zone"], item["shelf"]))
    labels = []
    for item in rows:
        for number in range(1, item["copies"] + 1):
            serial = f"{reference}-{len(labels)+1:05d}"
            data = {**item["data"], "serial": serial, "copy": number, "copies": item["copies"]}
            labels.append({
                **item, "copy": number, "serial": serial, "position": len(labels) + 1, "data": data,
            })
    return {
        "reference": reference, "packets": sources, "sequence": sequence,
        "requests": len(rows), "total": len(labels), "labels": labels, "review": review,
    }


def replacement(
    run: dict, reference: str, serials: list[str] | None = None,
    orders: list[str] | None = None, damaged: list[dict] | None = None, reason: str = "补印",
):
    """按签号、申请号或卷内区间提取补印。多次报告同一张时只补一张。"""
    selected = set(serials or [])
    order_set = set(orders or [])
    positions = set()
    for ranges in damaged or ():
        positions.update(range(ranges["first"], ranges["last"] + 1))
    ready = []
    matched = set()
    for item in run["labels"]:
        if not (
            item["serial"] in selected or item["ref"] in order_set or item["position"] in positions
        ):
            continue
        if item["serial"] in matched:
            continue
        matched.add(item["serial"])
        copy = item.get("reprint", 0) + 1
        note = {**item["data"], "reprint": copy, "comment": reason}
        ready.append({
            **item, "reprint": copy, "original": run["reference"],
            "position": len(ready) + 1, "reason": reason, "data": note,
        })
    return {
        "reference": reference, "primary": run["reference"], "total": len(ready),
        "labels": ready, "unknown": sorted(selected - matched), "reason": reason,
    }
