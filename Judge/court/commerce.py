"""线上与门店交接。核对集团收银簿、仓储和消费权益。"""

from __future__ import annotations

from .accounts import balanced, journal
from .customer import new_member
from .fulfillment import PICKUP, PARCEL, create, progress
from .scenarios import DEFAULT, FIRST, WEIGHED, Visit, case, line
from .station import RequestFailed
from .supply import HUB, KEEPER


def verify_handoff(v, key, status):
    report = v.get(f"online/compare/{key}")
    v.equal("门店与集团处理阶段一致", [report["local_status"], report["central_status"]], [status, status])
    v.equal("单据版本和仓库实发数对得上", report["differences"], [])
    return report


def collect(v, order):
    progress(v, order, "pick")
    progress(v, order, "ship")
    return progress(v, order, "complete")


def office_ledger(v, store, kind, day):
    rows = v.get("office/register/summary", store_id=store, kind=kind)
    field = "sales" if kind == "sale" else "amount"
    selected = [row for row in rows if row["day"] == day and row["store_id"] == store]
    return sum(row["entries"] for row in selected), sum(row[field] for row in selected)


@case("office-upload", "离线销售与部分退款恢复联网后合并到集团收银簿", 6, "integration")
def office_upload(v: Visit):
    shop = "CN02"
    day = v.get("status", store_id=shop)["business_date"]
    v.start(shop)
    v.post("online/register-upload", store_id=shop)
    initial = {kind: office_ledger(v, shop, kind, day) for kind in ("sale", "refund")}
    v.post("sync/connect", store_id=shop, online=False)
    sale = v.pay([line(FIRST, 2000), line(WEIGHED, 750)], store=shop, method="card")
    refund = v.refund(sale, [line(FIRST)], store=shop, method="original")
    v.post("sync/connect", store_id=shop, online=True)
    v.post("sync/run", store_id=shop)
    v.post("online/register-upload", store_id=shop)
    repeated = v.post("online/register-upload", store_id=shop)
    v.equal("再次上报没有遗留单据", [repeated["submitted"], repeated["pending"]], [0, 0])
    for kind, amount, key in (("sale", sale["net"], sale["id"]), ("refund", refund["amount"], refund["id"])):
        sent = v.get("online/register-upload", store_id=shop, kind=kind, ref=key)
        received = v.get("office/register", store_id=shop, kind=kind, ref=key)
        v.equal(f"{kind} 门店和集团均只有一份", [sent["total"], received["total"]], [1, 1])
        count, previous = initial[kind]
        after, sum_after = office_ledger(v, shop, kind, day)
        v.equal(f"{kind} 集团日汇总笔数和金额", [after - count, sum_after - previous], [1, amount])
    v.finish(shop)


@case("web-cancel-paid", "会员用储值款预订后取消，储值和仓库均须复原", 6, "integration")
def web_cancel_paid(v: Visit):
    person = new_member(v, "林晴蓉", "15500005919")
    member = "members/" + person["id"]
    v.post(member + "/topup", amount=25_000, method="card")
    old_balance = v.get(member)["balance"]
    stock = v.stock(PICKUP, HUB)
    order = v.post("web-orders", store_id=DEFAULT, member_id=person["id"], delivery="pickup",
                   recipient=person["name"], phone=person["phone"], lines=[line(PICKUP, 2000)])
    paid = progress(v, order, "pay", method="balance")
    v.equal("线上付款从储值扣除一次", old_balance - v.get(member)["balance"], paid["net"])
    v.equal("已付款订单继续占用两件预留",
            v.stock(PICKUP, HUB)["reserved_milli"] - stock["reserved_milli"], 2000)
    cancelled = progress(v, order, "cancel", reason="顾客临时改期")
    v.equal("取消状态", cancelled["status"], "cancelled")
    v.equal("储值款全部退回", v.get(member)["balance"], old_balance)
    v.equal("库存重新可售", v.stock(PICKUP, HUB)["available_milli"], stock["available_milli"])
    verify_handoff(v, order["id"], "cancelled")


@case("web-return", "混合称重自提单交付后由柜台受理部分退款", 6, "integration")
def web_return(v: Visit):
    original = {sku: v.stock(sku, HUB) for sku in (FIRST, WEIGHED)}
    before = v.get("online/totals", store_id=DEFAULT)["net"]
    order = v.post("web-orders", store_id=DEFAULT, recipient="任菁", phone="15500001968",
                   delivery="pickup", lines=[line(FIRST, 2000), line(WEIGHED, 875)])
    progress(v, order, "pay", method="card")
    completed = collect(v, order)
    report = verify_handoff(v, completed["id"], "completed")
    ticket = v.register(report["invoice"])
    v.equal("集团实收与门店原票相符", ticket["net"], completed["net"])
    v.equal("线上完成后可在柜台找到原单", ticket["id"], completed["id"])
    balanced(v, ticket["id"], "线上自提交付")
    v.start()
    refund = v.refund(ticket, [line(FIRST)], method="original")
    v.equal("只退一瓶", refund["amount"], ticket["lines"][0]["net"] // 2)
    balanced(v, refund["id"], "自提单柜台退款")
    v.post("sync/run", store_id=DEFAULT)
    v.post("online/register-upload", store_id=DEFAULT)
    v.equal("集团收银索引可查到门店退款",
            v.get("office/register", store_id=DEFAULT, kind="refund", ref=refund["id"])["total"], 1)
    central = v.get("web-orders/" + completed["id"])
    sold_line = next(row for row in central["lines"] if row["sku"] == FIRST)
    retained = completed["net"] - refund["amount"]
    v.equal("商城原单反映退款金额和实退数量", [central["refunded"], sold_line["returned_milli"]],
            [refund["amount"], 1000], issue="JUDGE-007")
    receipts = v.get("online/payments", store_id=DEFAULT, order_id=completed["id"])["items"]
    v.equal("商城同单收款减退款与门店实留款一致", sum(row["amount"] for row in receipts), retained,
            issue="JUDGE-007")
    v.equal("商城日净收只增加退后留款", v.get("online/totals", store_id=DEFAULT)["net"] - before,
            retained, issue="JUDGE-007")
    entitlement = v.get("online/returnable", order_id=completed["id"], store_id=DEFAULT)
    bottle = next(row for row in entitlement["items"] if row["sku"] == FIRST)
    v.equal("柜面已退一瓶后，线上售后也只可再申请一瓶", [bottle["returned_milli"], bottle["available"]],
            [1000, 1000], issue="JUDGE-007")
    v.equal("瓶装商品净出一件", v.stock(FIRST, HUB)["on_hand_milli"], original[FIRST]["on_hand_milli"] - 1000)
    v.equal("未退称重品数量不变", v.stock(WEIGHED, HUB)["on_hand_milli"], original[WEIGHED]["on_hand_milli"] - 875)
    v.finish()


@case("web-contact", "付款后更正收货联系人，发运和签收仍对应同一订单", 6, "integration")
def web_contact(v: Visit):
    order = create(v, PARCEL, 1000, "delivery")
    progress(v, order, "pay", method="wallet")
    changed = {"recipient": "陈宇", "phone": "15500001969", "address": "江湾路社区北门物业服务处"}
    latest = progress(v, order, "modify", reason="本人出差，改由家人代收", **changed)
    v.equal("更改收货信息不改金额", latest["net"], order["net"])
    verify_handoff(v, order["id"], "paid")
    progress(v, order, "pick")
    progress(v, order, "ship", tracking="SF" + order["id"])
    progress(v, order, "complete", collector=changed["recipient"])
    result = v.get("web-orders/" + order["id"])
    v.equal("签收单保留新联系人资料", {field: result[field] for field in changed}, changed)
    verify_handoff(v, order["id"], "completed")


@case("web-restart", "网店拣货中重开系统，恢复待发单并交付", 6, "integration", controlled=True)
def web_restart(v: Visit):
    stock = v.stock(PICKUP, HUB)
    order = create(v, PICKUP, 1000, "pickup")
    progress(v, order, "pay", method="card")
    progress(v, order, "pick")
    v.restart()
    verify_handoff(v, order["id"], "picking")
    v.equal("重开后仍保留预留", v.stock(PICKUP, HUB)["reserved_milli"], stock["reserved_milli"] + 1000)
    progress(v, order, "ship")
    progress(v, order, "complete")
    check = verify_handoff(v, order["id"], "completed")
    v.equal("门店小票金额保持不变", v.register(check["invoice"])["net"], order["net"])
    v.equal("恢复发货后仅扣一次", v.stock(PICKUP, HUB)["on_hand_milli"], stock["on_hand_milli"] - 1000)


@case("delivery-shift", "付款后改送晚间时段，再取消并检查早晚两档可约余量", 6, "integration")
def delivery_shift(v: Visit):
    today = v.get("status")["business_date"]

    def window(starts, ends):
        return v.post("online/windows", day=today, starts=starts, ends=ends, capacity=5,
                      store_id=DEFAULT, district="江湾", service="same-day")

    first, second = window("15:00", "17:00"), window("18:00", "20:00")

    def remaining(slot):
        return v.get("online/windows/" + slot["id"])["remaining"]

    order = v.post("web-orders", store_id=DEFAULT, recipient="丁璇", phone="15500001973",
                   delivery="delivery", address="江湾东路社区服务站", slot_id=first["id"],
                   lines=[line(PARCEL)])
    progress(v, order, "pay", method="card")
    v.equal("已付款占用一个下午名额", remaining(first), 4)
    changed = progress(v, order, "reschedule", slot_id=second["id"], reason="下班后再接货")
    v.equal("换档成功", changed["slot_id"], second["id"])
    v.equal("晚间占用一个配送名额", remaining(second), 4)
    v.equal("原下午名额可重新预约", remaining(first), 5, issue="CORE-125")
    progress(v, order, "cancel", reason="另行到店自取")
    v.equal("最终取消后晚间名额全部恢复", remaining(second), 5)


@case("chilled-rate", "生鲜到家核对续重、免首重和实际入账运费", 6, "integration")
def chilled_rate(v: Visit):
    service = "chilled-express"
    policy = dict(store_id=DEFAULT, service=service, base_amount=480, included_grams=1000,
                  step_grams=1000, step_amount=150, cold_amount=210, chilled_free=False)
    base = v.post("online/tariffs", name="生鲜门店配送价", **policy)
    fields = dict(store_id=DEFAULT, service=service, delivery="delivery",
                  recipient="莫雅琳", phone="15500001975", address="江湾路五号")
    enquiry = v.post("web-orders/estimate", **fields, lines=[line(WEIGHED, 2750)])
    v.equal("果品带入实际称重克数", enquiry["weight_grams"], 2750)
    v.equal("超出首重 1.75 kg 应按两档续重", enquiry["shipping"], 480 + 2 * 150 + 210,
            issue="CORE-126")
    v.post("online/tariffs/" + base["id"] + "/archive")
    v.post("online/tariffs", name="生鲜节满十元免首重", free_at=1000, **policy)
    offer = v.post("web-orders/estimate", **fields, lines=[line(WEIGHED, 3000)])
    v.truth("果品金额已达到免首重门槛", offer["goods"] >= 1000)
    v.equal("满额后仍收续重和温控箱费用", offer["shipping"], 2 * 150 + 210, issue="CORE-127")
    order = v.post("web-orders", **fields, lines=[line(WEIGHED, 3000)])
    v.equal("下单金额沿用配送试算", order["net"], offer["net"])
    progress(v, order, "pay", method="wallet")
    progress(v, order, "pick")
    progress(v, order, "ship", tracking="TC" + order["id"])
    progress(v, order, "complete")
    ticket = v.register(order["id"])
    freight = [row for row in ticket["lines"] if row["sku"] == "SRV-FREIGHT"]
    v.equal("入账小票只列一笔实际运费", [row["net"] for row in freight], [order["shipping"]])
    v.equal("商品加配送服务费等于实收", sum(row["net"] for row in ticket["lines"]), ticket["net"])
    balanced(v, order["id"], "冷链配送")


@case("web-retry", "外部商城确认超时，付款前和交付后重发同一笔订单", 6, "integration")
def web_retry(v: Visit):
    fields = dict(store_id=DEFAULT, external_id="JD-261212-0257", channel="mall", delivery="pickup",
                  recipient="沈雨然", phone="15500001977", lines=[line(PICKUP)])
    original = v.stock(PICKUP, HUB)
    placed = v.post("web-orders", **fields)
    retried = v.post("web-orders", **fields)
    v.equal("付款前原号重送仍指向同一网单", retried["id"], placed["id"])
    v.equal("只留一份库存", v.stock(PICKUP, HUB)["reserved_milli"], original["reserved_milli"] + 1000)
    progress(v, placed, "pay", method="wallet")
    collect(v, placed)
    archived = v.post("web-orders", **fields)
    v.equal("交付后重送返回已完成网单", [archived["id"], archived["status"]], [placed["id"], "completed"])
    final = v.stock(PICKUP, HUB)
    v.equal("交付只扣一次", final["on_hand_milli"], original["on_hand_milli"] - 1000)
    v.equal("历史单重发不产生新预留", final["reserved_milli"], original["reserved_milli"])


@case("web-short-balance", "网店储值支付余额不足，会员、门店和商城均应保持未收款", 6, "integration")
def web_short_balance(v: Visit):
    member = new_member(v, "陈雯欣", "15500005929")
    profile = "members/" + member["id"]
    v.post(profile + "/topup", amount=1000, method="card")
    old_balance = v.get(profile)["balance"]
    previous = v.get("online/totals", store_id=DEFAULT)["net"]
    order = v.post("web-orders", store_id=DEFAULT, member_id=member["id"], delivery="pickup",
                   recipient=member["name"], phone=member["phone"], lines=[line(FIRST, 2000)])
    v.truth("购买金额高于储值余额", order["net"] > old_balance)
    v.rejects("余额不足未能付款", f'web-orders/{order["id"]}/pay', method="balance", store_id=DEFAULT)
    v.equal("储值账户未扣款", v.get(profile)["balance"], old_balance)
    local = v.get("online/register/" + order["id"])
    central = v.get("web-orders/" + order["id"])
    v.equal("门店仍显示未付款", local["stage"], "created")
    v.equal("商城订单仍待收款", [central["status"], central["captured"]], ["created", 0],
            issue="JUDGE-008")
    v.equal("商城净收未增加", v.get("online/totals", store_id=DEFAULT)["net"] - previous, 0,
            issue="JUDGE-008")


@case("web-after-close", "交班后收到签收消息，重开当日账再登记交付", 6, "integration")
def web_after_close(v: Visit):
    order = create(v, PARCEL, 1000, "delivery")
    key = order["id"]
    progress(v, order, "pay", method="card")
    progress(v, order, "pick")
    progress(v, order, "ship", tracking="SF" + key)
    day = v.get("status", store_id=DEFAULT)["business_date"]
    report = v.post("finance/close", store_id=DEFAULT, period="day", date=day)
    v.equal("当日营业账已关", report["status"], "closed")
    v.rejects("闭账期间不再入当日销售凭证", f"web-orders/{key}/complete",
              store_id=DEFAULT, operator=KEEPER)
    state = v.get("online/compare/" + key)
    v.equal("门店流水未过账", state["local_status"], "shipped")
    v.equal("闭账日没有多出销售凭证", len(journal(v, key)), 0)
    v.equal("集团订单尚未标为已完成", state["central_status"], "shipped", issue="JUDGE-008")
    v.post(f'finance/closings/{report["id"]}/reopen', reason="补录配送员交班前签收的货单")
    try:
        progress(v, order, "complete")
        outcome = "正常交付"
    except RequestFailed as error:
        if error.code not in (400, 409):
            raise
        outcome = error.reason
    v.equal("重开后按原订单确认签收", outcome, "正常交付", issue="JUDGE-008")
    credits = journal(v, key)
    v.equal("重开后仅登记一份销售凭证", len({row["voucher_id"] for row in credits}), 1,
            issue="JUDGE-008")
