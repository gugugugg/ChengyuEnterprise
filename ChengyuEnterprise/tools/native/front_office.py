"""门店服务台的文件传递协议。"""

from datetime import datetime

from foundation.counter import _offer
from foundation.measures import Packaging, ScaleButton, ScaleFormat, Unit, parse_label
from foundation.receipt import Roll
from foundation.tariffs import PriceBook, Visit


def encode_label(
    plu: int,
    price: int,
    grams: int,
    unit: str = "kg",
    tare: int = 0,
    format: str = "gross",
) -> dict:
    key = ScaleButton(plu, Unit[unit.upper()], price, tare)
    digits = key.weigh(grams, ScaleFormat[format.upper()])
    return {"barcode": digits, **parse_label(digits)}


def decode_label(barcode: str, price: int, unit: str = "kg", tare: int = 0) -> dict:
    parts = parse_label(barcode)
    key = ScaleButton(parts["plu"], Unit[unit.upper()], price, tare)
    return key.scan(barcode)


def compare_packs(items: list[dict], unit: str) -> list[dict]:
    result = []
    for record in items:
        packaging = Packaging(**record.get("packaging", {}))
        value = packaging.unit_price(record["price"], Unit[record["unit"].upper()], Unit[unit.upper()])
        result.append({"sku": record["sku"], "comparison": value, "unit": unit})
    return sorted(result, key=lambda item: item["comparison"])


def convert_pack(packaging: dict, quantity: int, unit: str, split: bool = True) -> dict:
    pack = Packaging(**packaging)
    pieces = pack.convert(quantity, Unit[unit.upper()], Unit.EACH)
    minimum = pack.round_up(pieces, allow_split=split)
    return {
        "quantity": pieces,
        "actual": pack.split(pieces),
        "minimum": minimum,
        "issue": pack.split(minimum),
        "label": pack.display(minimum),
    }


def print_receipt(receipt: dict, printer: dict | None = None) -> list[str]:
    roll = Roll(**(printer or {}))
    return roll.sale(receipt)


def check_prices(offers: list[dict], visits: list[dict]) -> list[dict]:
    book = PriceBook(_offer(o) for o in offers)
    result = []
    for raw in visits:
        at = datetime.fromisoformat(raw["at"])
        visit = Visit(**{**raw, "at": at})
        result.append({
            "at": at.isoformat(),
            "selection": book.quote(visit),
            "offers": book.explain(visit),
        })
    return result
