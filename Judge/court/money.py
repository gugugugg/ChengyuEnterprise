"""境外顾客在国内店消费，按原币核对收银和实物交接。"""

from __future__ import annotations

from .accounts import balanced
from .scenarios import FIRST, OPERATOR, Visit, case, line
from .station import RequestFailed


def cash_sales(v, shop):
    preview = v.get("finance/preview", store_id=shop, period="day")
    return sum(x["net"] for x in preview["payments"] if x["method"] == "cash")


def count_drawer(v, shop, drawer, denomination, count):
    path = "money/drawers/" + drawer["id"]
    counted = v.post(path + "/count", store_id=shop, notes={str(denomination): count})
    code = drawer["currency"]
    v.equal(code + " 盘点无长短款", [counted["observed"], counted["difference"]],
            [denomination * count, 0])
    handover = v.post(path + "/close", store_id=shop, retain=drawer["opening"])
    v.equal(code + " 留存开班备用金后上交本班实收",
            [handover["state"], handover["declared"]], ["closed", count * denomination - drawer["opening"]])
    slip = v.get(path + "/slip", store_id=shop)
    v.truth(code + " 交接联能定位到班次和上交袋号", drawer["shift_id"] in slip["text"]
            and handover["envelope"] in slip["text"])


@case("foreign-drawer", "日钞付款、人民币找零，班末分别核对钱箱和收款渠道", 7, "cash-desk")
def foreign_drawer(v: Visit):
    shop = "CN05"
    previous = cash_sales(v, shop)
    shift = v.start(shop)
    drawer = v.post("money/drawers", store_id=shop, currency="JPY", notes={"1000": 2})
    form = {"store_id": shop, "operator": OPERATOR, "lines": [line(FIRST, 2000)],
            "foreign": [{"currency": "JPY", "method": "cash", "amount": 1000}]}
    offer = v.post("money/preview", **form)
    receipt = v.post("money/checkout", **form)
    ticket = receipt["ticket"]
    value = ticket["net"]
    v.equal("日元附联折合与收银预览一致",
            [receipt["foreign_total"], receipt["change"]], [offer["foreign_total"], offer["change"]])
    v.equal("折合人民币减去本币找零等于小票实收", receipt["foreign_total"] - receipt["change"], value)
    v.equal("本币票款只承担找零", v.get("shift", store_id=shop)["expected_cash"],
            shift["opening"] - receipt["change"])
    filed = v.get("money/drawers/" + drawer["id"], store_id=shop)
    v.equal("分格钱箱收入一张千元日钞", [filed["cash_sales"], filed["expected"]], [1000, 3000])
    daily = v.get("money/day", store_id=shop)
    yen = next(row for row in daily["currencies"] if row["currency"] == "JPY")
    v.equal("外币日报原币与本币折合额一致", [yen["net"], yen["booked"]], [1000, receipt["foreign_total"]])
    count_drawer(v, shop, drawer, 1000, 3)
    v.finish(store=shop, actual=shift["opening"] - receipt["change"])
    close = v.get(f"shifts/{shift['id']}/summary", store_id=shop)
    v.equal("本币交班无长短款且只记录本次交易的营业额",
            [close["difference"], close["turnover"]], [0, value])
    cash = sum(row["amount"] for row in close["payments"] if row["method"] == "cash")
    v.equal("交班收款渠道与扣减找零后的零售实收一致", cash, value, issue="CORE-012")
    v.equal("结账预览的现金营业净额按实收折合", cash_sales(v, shop) - previous, value)
    balanced(v, ticket["id"], "外币售货", store=shop)
    balanced(v, receipt["id"], "现钞入格冲转", store=shop)


@case("two-currencies", "顾客用日元和美元合付一张小票，交班按币种核对", 7, "cash-desk")
def two_currencies(v: Visit):
    shop = "CN03"
    shift = v.start(shop)
    amounts = {"JPY": 1000, "USD": 500}
    boxes = {code: v.post("money/drawers", store_id=shop, currency=code, amount=0) for code in amounts}
    payment = [{"currency": code, "method": "cash", "amount": value} for code, value in amounts.items()]
    sale = v.post("money/checkout", store_id=shop, operator=OPERATOR, lines=[line("P000005")], foreign=payment)
    day = sale["business_day"]
    overview = v.get("money/foreign-turnover", store_id=shop, to=day, **{"from": day})
    v.equal("同单两币种只记一张收款附联", overview["receipts"], 1)
    v.equal("两张外钞折合总额等于附联所列", overview["booked"], sale["foreign_total"])
    grouped, selected = {}, {}
    for code, amount in amounts.items():
        total = next(row for row in overview["currencies"] if row["currency"] == code)
        part = v.get("money/foreign-turnover", store_id=shop, currency=code, to=day, **{"from": day})
        v.equal(code + " 独立查询与全币表的原币收入相同", total["foreign"], amount)
        grouped[code] = total.get("count", 0)
        selected[code] = part["receipts"]
        count_drawer(v, shop, boxes[code], amount, 1)
    v.equal("单独查询两种外币时各涉及一张票", selected, {"JPY": 1, "USD": 1})
    v.equal("全币种汇总和单币种查询的小票数一致", grouped, selected, issue="JUDGE-015")
    ended = v.finish(store=shop, actual=shift["opening"] - sale["change"])
    v.equal("本币钱箱只找一次零，未重复计入外钞", ended["expected_cash"], ended["actual_cash"])


def mixed_sale(v, shop):
    shift = v.start(shop)
    lines = [line("P000006", 2_000)]
    foreign = [{"currency": "USD", "method": "card", "amount": 500, "reference": "跨行收单0047-" + shop}]
    offer = v.post("money/preview", store_id=shop, lines=lines, foreign=foreign)
    domestic = offer["missing"]
    receipt = v.post("money/checkout", store_id=shop, operator=OPERATOR, lines=lines, foreign=foreign,
                     payments=[{"method": "cash", "amount": domestic}])
    v.equal("原始附联含美元卡收款和本币补款", [receipt["foreign"][0]["amount"], receipt["domestic"]],
            [500, domestic])
    return shift, lines, receipt, "money/slips/" + receipt["id"]


@case("slip-fx-refund", "持美元收款附联在外币专柜办原路全退", 7, "cash-desk")
def slip_fx_refund(v: Visit):
    shop = "CN06"
    shift, lines, receipt, lookup = mixed_sale(v, shop)
    request = {"store_id": shop, "operator": OPERATOR, "reason": "原封退回", "lines": lines}
    estimate = v.post(lookup + "/estimate", **request)
    result = v.post(lookup + "/refund", **request)
    v.equal("专柜原币退卡与本币补款分摊均对应原收款",
            [result["foreign_total"], result["domestic"], result["total"]],
            [receipt["foreign_total"], receipt["domestic"], receipt["total"]])
    v.equal("专柜试算和实际原卡退款均为五美元",
            [part["amount"] for part in estimate["foreign"]], [500])
    v.equal("原币与原卡一并保留", [(row["currency"], row["amount"], row["pay_ref"])
            for row in result["foreign"]], [("USD", 500, receipt["foreign"][0]["pay_ref"])])
    linked = v.get(lookup, store_id=shop)
    v.equal("附联上的退款凭据对应本笔退货",
            [linked["state"], linked["collected"], linked["reversals"][0]["id"]],
            ["refunded", 0, result["id"]])
    day = v.get("money/day", store_id=shop)
    v.equal("外币专柜退清后日报净收为零", day["booked"], 0)
    ended = v.finish(shop)
    v.equal("专柜全退后本币钱箱回到开班金额", ended["expected_cash"], shift["opening"])


@case("ordinary-fx-refund", "持外币刷卡和本币合付的销售小票到普通柜台办全退", 7, "cash-desk")
def ordinary_fx_refund(v: Visit):
    shop = "CN04"
    shift, lines, receipt, lookup = mixed_sale(v, shop)
    route = "普通柜台受理"
    try:
        note = v.refund(receipt["ticket"], lines, store=shop, method="original")
    except RequestFailed as ex:
        if ex.code not in (400, 409):
            raise
        route = "柜台提示后改由外币专柜办理，原提示为 " + ex.reason
        redirected = v.post(lookup + "/refund", store_id=shop, operator=OPERATOR,
                            reason="客户持外币附联退回原单", lines=lines)
        note = redirected["receipt"]
    v.equal("根据柜台指引完成整张小票退回", note["amount"], receipt["total"], detail=route)
    v.equal("柜台本币钱箱回到开班金额", v.get("shift", store_id=shop)["expected_cash"], shift["opening"])
    linked = v.get(lookup, store_id=shop)
    v.equal("原外币收款附联同步结清", [linked["state"], linked["collected"]], ["refunded", 0],
            issue="JUDGE-016")
    daily = v.get("money/day", store_id=shop)
    dollar = next(row for row in daily["currencies"] if row["currency"] == "USD")
    v.equal("美元原卡退款后日报净收归零", [dollar["payments"], dollar["net"], dollar["booked"]],
            [500, 0, 0], issue="JUDGE-016")
    v.finish(store=shop)
