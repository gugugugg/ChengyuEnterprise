"""同一班次从柜台到总部的交易回放。只消费公开业务接口。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from .station import RequestFailed

DEFAULT = "CN01"
FIRST = "P000001"
WEIGHED = "P000003"
OPERATOR = "许文静"


@dataclass(frozen=True)
class Scenario:
    name: str
    title: str
    generation: int
    group: str
    exercise: Callable
    controlled: bool = False


SCENARIOS: dict[str, Scenario] = {}


def case(name, title, generation, group, *, controlled=False):
    def register(function):
        SCENARIOS[name] = Scenario(name, title, generation, group, function, controlled)
        return function
    return register


class Visit:
    def __init__(self, station, scenario, record):
        self.station = station
        self.scenario = scenario
        self.api = station.api
        self.api.case = scenario.name
        self.record = record
        self.get, self.post = self.api.get, self.api.post

    def equal(self, label, actual, expected, *, detail="", issue=""):
        self.record({
            "id": issue,
            "scenario": self.scenario.name,
            "title": self.scenario.title,
            "check": label,
            "status": "pass" if expected == actual else "fail",
            "actual": actual,
            "expected": expected,
            "detail": detail,
        })

    def truth(self, label, result, *, detail="", issue=""):
        self.equal(label, bool(result), True, detail=detail, issue=issue)

    def rejects(self, label, route, *, issue="", **data):
        try:
            self.post(route, **data)
        except RequestFailed as ex:
            if not (400 <= ex.code < 500) or ex.reason == "工作台没有该功能":
                raise
            self.equal(label, "拒绝", "拒绝", detail=str(ex), issue=issue)
        else:
            self.equal(label, "已受理", "拒绝", issue=issue)

    def all_items(self, route, *, limit=100, **query):
        """对账清册可能跨页，使用服务器返回的实际分页大小。"""
        first = self.get(route, limit=limit, **query)
        items = list(first["items"])
        size = first["limit"]
        for page in range(2, (first["total"] + size - 1) // size + 1):
            items.extend(self.get(route, page=page, limit=size, **query)["items"])
        return items

    def start(self, store=DEFAULT, opening=20_000):
        return self.post("shift/open", store_id=store, opening=opening, operator=OPERATOR)

    def finish(self, store=DEFAULT, *, actual=None):
        if actual is None:
            actual = self.get("shift", store_id=store)["expected_cash"]
        return self.post("shift/close", store_id=store, actual_cash=actual)

    def price(self, lines, store=DEFAULT, **kwargs):
        return self.post("quote", store_id=store, lines=lines, **kwargs)

    def pay(self, lines, *, payments=None, store=DEFAULT, method="cash", **kwargs):
        if payments is None:
            quote = self.price(lines, store, **kwargs)
            payments = [{"method": method, "amount": quote["net"]}]
        return self.post("orders", store_id=store, lines=lines, payments=payments,
                         operator=OPERATOR, **kwargs)

    def refund(self, order, lines, *, store=DEFAULT, method="cash"):
        return self.post(f"orders/{order['id']}/refund", store_id=store,
                         reason="规格不合，商品未拆封", method=method, lines=lines)

    def stock(self, sku, warehouse):
        rows = self.get("stock", warehouse_id=warehouse, q=sku)["items"]
        return next(item for item in rows if item["sku"] == sku)

    def register(self, key, store=DEFAULT):
        return self.get(f"orders/{key}", store_id=store)

    def restart(self, *, clock=None):
        result = self.station.restart(clock)
        self.api.case = self.scenario.name
        return result


def line(sku=FIRST, qty=1000, **options):
    return {"sku": sku, "qty_milli": qty, **options}


def shapes(lines):
    return [(item["sku"], item["qty_milli"]) for item in lines]


@case("lookup", "按条码与名称确认同一商品", 1, "browse")
def lookup(v: Visit):
    state = v.get("status")
    sku = v.get(f"products/{FIRST}", store_id=DEFAULT)
    v.equal("当前门店", state["store_id"], DEFAULT)
    for field in ("barcode", "name"):
        rows = v.get("products", q=sku[field], store_id=DEFAULT)["items"]
        v.truth(f"{field} 检索命中在售商品", any(item["sku"] == FIRST for item in rows))
    v.truth("分类中可以找到商品所属分类", sku["category"] in v.get("categories"))
    v.truth("称重业务使用秤量商品", v.get(f"products/{WEIGHED}")["weighted"])
    v.equal("整件计价", v.price([line()])["gross"], sku["price"])


def last_page(v, route, **query):
    head = v.get(route, limit=40, **query)
    page = (head["total"] - 1) // head["limit"] + 1
    return v.get(route, page=page, limit=head["limit"], **query) if page > 1 else head


@case("market-shelf", "选取目录尾页新品设置早市台，按门店特价复核陈列", 1, "browse")
def market_shelf(v: Visit):
    store, shelf = "CN02", "早市新品特价台"
    tail = last_page(v, "products", store_id=store, active=1)
    goods = [row for row in tail["items"] if not row["weighted"]]
    selected = [goods[-1], goods[0], goods[len(goods) // 2]]
    keys = [row["sku"] for row in selected]
    offer_item = max(selected, key=lambda row: row["price"])
    old = v.get("products/" + offer_item["sku"], store_id=DEFAULT)["price"]
    offer = min(row["price"] for row in selected) * 4 // 5
    v.post("assortments", store_id=store, name=shelf, skus=keys)
    v.post(f'products/{offer_item["sku"]}/price', store_id=store, price=offer, reason="早市引流")
    arranged = v.get("products", store_id=store, group=shelf)["items"]
    v.equal("前台按店长保存的按键顺序装载", [row["sku"] for row in arranged],
            keys, issue="CORE-009")
    ranked = v.get("products", store_id=store, group=shelf, sort="price", limit=1)
    v.equal("按店价浏览时，特价商品出现在第一位", [row["sku"] for row in ranked["items"]],
            [offer_item["sku"]], issue="CORE-002")
    matches = v.get("products", store_id=store, q=offer_item["barcode"])["items"]
    v.equal("扫描条码显示当前店价", [row["price"] for row in matches], [offer])
    v.equal("收银台试算使用当前价", v.price([line(offer_item["sku"])], store=store)["gross"], offer)
    v.equal("其他门店仍保留原售价", v.get("products/" + offer_item["sku"], store_id=DEFAULT)["price"], old)
    v.equal("其他门店没有该陈列组", v.get("products", store_id=DEFAULT, group=shelf)["total"], 0)


@case("cash", "开班后办理一笔包含称重品的现金销售", 1, "retail")
def cash(v: Visit):
    initial = 20_000
    v.start(opening=initial)
    lines = [line(qty=2000), line(WEIGHED, 1250)]
    quoted = v.price(lines)
    v.equal("商品合计与应收一致", sum(x["net"] for x in quoted["lines"]), quoted["net"])
    v.equal("小票减免勾稽", quoted["gross"] - quoted["discount"], quoted["net"])
    change = 300
    ticket = v.pay(lines, payments=[{"method": "cash", "amount": quoted["net"] + change}])
    v.equal("订单金额采用柜台报价", ticket["net"], quoted["net"])
    v.equal("找零正确", ticket["change"], change)
    order = v.register(ticket["id"])
    v.equal("小票保留各行数量", shapes(order["lines"]), shapes(lines))
    v.equal("小票状态", order["status"], "paid")
    v.equal("班次应点现金扣除找零", v.get("shift")["expected_cash"], initial + quoted["net"])
    v.equal("班次只算一次收款", v.get("shift")["tickets"], 1)
    v.finish(actual=initial + quoted["net"])
    v.equal("交班后柜台关闭", v.get("shift"), None)


@case("split-tender", "银行卡与现金混合付款后交班", 1, "retail")
def split_tender(v: Visit):
    initial = 16_000
    v.start(opening=initial)
    lines = [line(qty=3000)]
    due = v.price(lines)["net"]
    card = due // 2
    tenders = [{"method": "card", "amount": card}, {"method": "cash", "amount": due - card + 200}]
    ticket = v.pay(lines, payments=tenders)
    v.equal("两种方式共用一张小票", len(ticket["payments"]), 2)
    v.equal("混合支付找零", ticket["change"], 200)
    v.equal("现金抽屉剔除卡收和找零", v.get("shift")["expected_cash"], initial + due - card)
    v.equal("销售额计入全单", v.get("shift")["sales"], due)
    v.finish(actual=initial + due - card)


@case("hold", "先挂单，处理另一位顾客后继续收银", 1, "retail")
def hold(v: Visit):
    v.start()
    lines = [line(qty=2000), line(WEIGHED, 930)]
    key = v.post("holds", store_id=DEFAULT, name="周女士", lines=lines)["id"]
    held = v.get("holds", store_id=DEFAULT)
    v.truth("挂单可从列表取回", any(item["id"] == key for item in held["items"]))
    v.equal("暂存时班次还没有收款", v.get("shift")["tickets"], 0)
    other = v.pay([line()], method="card")
    recalled = v.post(f"holds/{key}/take", store_id=DEFAULT)
    v.equal("原购物清单恢复", shapes(recalled["lines"]), shapes(lines))
    v.rejects("同一张挂单只能取一次", f"holds/{key}/take", store_id=DEFAULT)
    sold = v.pay(recalled["lines"])
    v.equal("两笔已支付订单", v.get("shift")["tickets"], 2)
    v.equal("班次营业额", v.get("shift")["sales"], sold["net"] + other["net"])
    v.finish()


@case("manual-price", "已获授权的行折扣在挂单取回后仍生效", 1, "retail")
def manual_price(v: Visit):
    v.start()
    lines = [line(qty=2000, discount_bp=1500)]
    before = v.price(lines)
    key = v.post("holds", store_id=DEFAULT, name="特价商品", lines=lines)["id"]
    recalled = v.post(f"holds/{key}/take", store_id=DEFAULT)
    resumed = v.price(recalled["lines"])
    v.equal("取单前后成交价", resumed["net"], before["net"], issue="CORE-010")
    v.equal("取单前后减免金额", resumed["discount"], before["discount"], issue="CORE-010")
    v.finish()


@case("drawer", "开班备用金、补零与缴存后的实点差异", 1, "retail")
def drawer(v: Visit):
    initial = 5_000
    v.start(opening=initial)
    v.post("shift/float", store_id=DEFAULT, direction="in", amount=2_000, reason="财务补零")
    v.post("shift/float", store_id=DEFAULT, direction="out", amount=4_500, reason="午间缴存")
    counter = v.get("shift")
    v.equal("补缴记录数", v.get("shift/float")["total"], 2)
    v.equal("抽屉余额", counter["expected_cash"], 2_500)
    v.equal("内部现金调拨不记销售", counter["sales"], 0)
    v.finish(actual=0)
    receipt = v.get(f"shifts/{counter['id']}/summary")
    v.equal("备用金全数交走但未登记时的短款", receipt["difference"], -2_500, issue="CORE-014")
    v.equal("非销售现金不记营业收入", receipt["cash_revenue"], 0, issue="CORE-011")


@case("continue", "中途重开工作台后继续未完成的班次", 1, "retail", controlled=True)
def resume(v: Visit):
    original = v.start()
    ticket = v.pay([line(qty=2000)])
    held = v.post("holds", store_id=DEFAULT, name="下班前取货", lines=[line()])
    state = v.restart()
    v.equal("保留在岗班次", state["shift"]["id"], original["id"])
    v.equal("恢复后已成交小票只保留一笔", state["shift"]["tickets"], 1)
    v.equal("订单金额保持不变", v.register(ticket["id"])["net"], ticket["net"])
    v.equal("挂单未丢失", v.post(f"holds/{held['id']}/take", store_id=DEFAULT)["id"], held["id"])
    v.finish()
