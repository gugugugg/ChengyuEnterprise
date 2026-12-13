"""经营报表与柜台、外币专柜及自提业务之间的勾稽。"""

from __future__ import annotations

from datetime import date

from .commerce import collect
from .fulfillment import progress
from .money import mixed_sale
from .scenarios import DEFAULT, FIRST, WEIGHED, OPERATOR, Visit, case, line


def report(v, shop, group, **scope):
    day = v.get("status", store_id=shop)["business_date"]
    return v.get("reports/sales", store_id=shop, group=group, to=day, **{"from": day}, **scope)


@case("basket-margin", "顾客将一瓶奶的货款在两种渠道平分，按支付法复核毛利", 8, "analysis")
def basket_margin(v: Visit):
    shop = "CN02"
    shift = v.start(shop)
    goods = [line(FIRST)]
    total = v.price(goods, shop)["net"]
    first = total // 2
    methods = [{"method": "card", "amount": first}, {"method": "cash", "amount": total - first}]
    receipt = v.pay(goods, store=shop, payments=methods)
    v.finish(shop)
    actual = report(v, shop, "method", shift_id=shift["id"])
    register = report(v, shop, "shift", shift_id=shift["id"])["totals"]
    by_method = {row["code"]: row["sales"] for row in actual["rows"]}
    v.equal("两种渠道实收均与小票相符", by_method, {p["method"]: p["amount"] for p in methods})
    v.equal("同一小票不因两种支付重复计算", actual["totals"]["tickets"], 1)
    v.equal("班次汇总对应原票销项税及商品成本", [register["tax"], register["cost"]],
            [receipt["tax"], receipt["lines"][0]["cost"]])
    for field in ("sales", "tax", "cost", "accounting_margin"):
        v.equal("分渠道合计与班次合计一致 " + field, sum(r[field] for r in actual["rows"]), register[field],
                issue="JUDGE-017" if field != "sales" else "")


@case("produce-credit", "两包苹果在同一电子秤标签上结算，分两次退清后查部门成本", 8, "analysis")
def produce_credit(v: Visit):
    shop = "CN03"
    shift = v.start(shop)
    ticket = v.pay([line(WEIGHED, 1250)], store=shop, method="card")
    refunds = [v.refund(ticket, [line(WEIGHED, 625)], store=shop, method="original") for _ in range(2)]
    v.finish(shop)
    v.equal("两次退款合计等于收银实付", sum(row["amount"] for row in refunds), ticket["net"])
    v.equal("两次退税累计与票面税额一致", sum(row["tax"] for row in refunds),
            ticket["tax"], issue="CORE-039")
    for group in ("sku", "category", "method"):
        values = report(v, shop, group, shift_id=shift["id"])["totals"]
        v.equal(group + " 一单两退，净销量与净收均归零",
                [values["tickets"], values["refund_count"], values["quantity"], values["net"]], [1, 2, 0, 0])
        v.equal(group + " 销售成本和含税毛利在全部退清后冲平",
                [values["cost"], values["margin"]], [0, 0], issue="JUDGE-018")


@case("price-brackets", "同一商品在三地入账，按票面本币查看单价区间", 8, "analysis")
def price_brackets(v: Visit):
    for shop in ("CN04", "US02", "JP02"):
        store = v.get("status", store_id=shop)["store"]
        shift = v.start(shop)
        receipt = v.pay([line(FIRST)], store=shop, method="card")
        v.finish(shop)
        prices = report(v, shop, "price", shift_id=shift["id"])
        amount = receipt["lines"][0]["price"]
        unit = 10 ** store["minor_units"]
        band = next((code for threshold, code in ((10, "S"), (50, "M"), (200, "L"))
                     if amount < unit * threshold), "XL")
        v.equal(shop + " 报表币种和净额与原票相符", [prices["currency"], prices["totals"]["net"]],
                [store["currency"], receipt["net"]])
        v.equal(shop + " 单价按本币主单位归档", [row["code"] for row in prices["rows"]], [band],
                issue="JUDGE-019" if shop == "JP02" else "",
                detail=f'{store["currency"]} {amount / unit:g}，报表为 {prices["rows"][0]["name"]}')


@case("tender-credit", "美元卡与人民币合付，办理原币全退后核对门店销售报表", 8, "analysis")
def tender_credit(v: Visit):
    shop = "CN02"
    shift, goods, slip, path = mixed_sale(v, shop)
    rebate = v.post(path + "/refund", store_id=shop, operator=OPERATOR, reason="礼品规格不符", lines=goods)
    v.finish(shop)
    by_method = report(v, shop, "method", shift_id=shift["id"])
    credits = {row["code"]: row["refunds"] for row in by_method["rows"]}
    v.equal("收银附联和退款单均按原币退回", [rebate["domestic"], rebate["foreign_total"]],
            [slip["domestic"], slip["foreign_total"]])
    v.equal("报表按原支付构成列示本币退款", credits,
            {"card": slip["foreign_total"], "cash": slip["domestic"]})
    v.equal("按收款渠道合计本币净额归零", by_method["totals"]["net"], 0)
    sku = report(v, shop, "sku", shift_id=shift["id"])
    v.equal("分渠道退回与按商品核对的退款额一致", by_method["totals"]["refunds"], sku["totals"]["refunds"])


@case("pickup-credit", "自提的称重品随单退回，核对柜台与线上来源的实收和数量", 8, "analysis")
def pickup_credit(v: Visit):
    before = {name: report(v, DEFAULT, name, source="online")["totals"] for name in ("sku", "source", "method")}
    order = v.post("web-orders", store_id=DEFAULT, recipient="张倩", phone="15500001978",
                   delivery="pickup", lines=[line(FIRST, 2000), line(WEIGHED, 875)])
    progress(v, order, "pay", method="card")
    completed = collect(v, order)
    ticket = v.register(completed["id"])
    v.start()
    refund = v.refund(ticket, [line(WEIGHED, 875)], method="original")
    v.finish()
    remaining = ticket["net"] - refund["amount"]
    for group, original in before.items():
        totals = report(v, DEFAULT, group, source="online")["totals"]
        fields = ("sales", "refunds", "net", "tickets", "quantity")
        v.equal(group + " 自提增量对应原销售与称重退回",
                [totals[field] - original[field] for field in fields],
                [ticket["net"], refund["amount"], remaining, 1, 2000])


@case("network-week", "门店和区域经理按同一营业周汇报部分退回后的实收", 8, "analysis")
def network_week(v: Visit):
    shop = "CN04"
    shift = v.start(shop)
    receipt = v.pay([line(FIRST, 2000)], store=shop, method="card")
    refund = v.refund(receipt, [line(FIRST)], store=shop, method="original")
    v.finish(shop)
    day = date.fromisoformat(receipt["business_date"])
    week = day.isocalendar()
    local = report(v, shop, "week", shift_id=shift["id"])
    regional = v.get("reports/network", branches=shop, group="week", shift_id=shift["id"],
                     to=day.isoformat(), **{"from": day.isoformat()})
    expected = receipt["net"] - refund["amount"]
    v.equal("集团和网点交接同一天的一单一退", [local["totals"]["net"], regional["totals"]["net"]],
            [expected, expected])
    v.equal("营业周取自同一张票的门店营业日", [row["date"] for row in regional["trend"]],
            [f"{week.year}-W{week.week:02}"])
    v.equal("逐店报告的营业周与这一家门店的区域趋势一致",
            [(row["code"], row["net"]) for row in local["rows"]],
            [(row["date"], row["net"]) for row in regional["trend"]], issue="JUDGE-020")
