"""会员和营销。每段采用顾客和店员可以实际完成的动作。"""

from __future__ import annotations

from datetime import date, timedelta

from .accounts import balanced, net_by_account
from .scenarios import DEFAULT, FIRST, Visit, case, last_page, line
from .station import RequestFailed
from .supply import HUB


@case("member-index", "门店从会员名册尾页回查顾客电话和实体卡", 4, "membership")
def member_index(v: Visit):
    local = last_page(v, "members", store_id=DEFAULT, local=1, status="active")
    v.truth("名册限定在本店的有效会员", all(row["store_id"] == DEFAULT and row["status"] == "active"
                                       for row in local["items"]))
    person = local["items"][-1]
    key, phone = person["id"], person["phone"]
    detail = v.get("members/" + key)
    number = next(card["number"] for card in detail["cards"] if card["status"] == "active")
    formatted = " ".join((phone[:3], phone[3:7], phone[7:]))
    for label, value in (("分段手机号", formatted), ("实体卡号", number)):
        rows = v.get("members", q=value, store_id=DEFAULT)["items"]
        v.equal(label + "在柜台检索结果中命中顾客", [row["id"] for row in rows], [key])
        matched = v.get("club/identify", number=value, store_id=DEFAULT)
        v.equal(label + "带出同一会员及权益", [matched[k] for k in ("id", "tier", "points", "balance")],
                [person[k] for k in ("id", "tier", "points", "balance")])


def new_member(v, name, phone):
    return v.post("members", store_id=DEFAULT, name=name, phone=phone)


def offer(v, kind, title, *, amount=0, threshold=0, rate=0, **attributes):
    today = date.fromisoformat(v.get("status")["business_date"])
    promotion = {
        "name": title, "kind": kind, "threshold": threshold, "amount": amount, "rate_bp": rate,
        "starts": today.isoformat(), "ends": (today + timedelta(days=7)).isoformat(),
        "status": "active", "store_id": DEFAULT, "stackable": False, "category": "",
    }
    return v.post("promotions", **{**promotion, **attributes})


def pause(v, key):
    return v.post(f"promotions/{key}/status", store_id=DEFAULT, status="paused")


def balance(v, key):
    return v.get(f"members/{key}", store_id=DEFAULT)["balance"]


@case("member-balance", "新客入会、储值、购买与原路退回", 4, "membership")
def member_balance(v: Visit):
    member = new_member(v, "汪青", "15500001962")
    key = member["id"]
    v.start()
    amount = 10_000
    before = balance(v, key)
    v.post(f"members/{key}/topup", store_id=DEFAULT, amount=amount, method="card")
    v.equal("储值到账", balance(v, key), before + amount)
    ticket = v.pay([line(FIRST)], method="balance", member_id=key)
    v.equal("扣取实际应收", balance(v, key), before + amount - ticket["net"])
    v.equal("会员号记录在小票", v.register(ticket["id"])["member_id"], key)
    result = v.refund(ticket, [line(FIRST)], method="original")
    v.equal("原路退回储值账户", [x["method"] for x in result["payments"]], ["balance"])
    v.equal("退货后储值余额还原", balance(v, key), before + amount)
    v.finish()


@case("point-cycle", "会员积分人工补登、抵扣并核对积分明细", 4, "membership")
def point_cycle(v: Visit):
    member = new_member(v, "顾乐", "15500001963")
    key = member["id"]
    endpoint = f"members/{key}"
    start = v.get(endpoint)["points"]
    v.post(endpoint + "/points", store_id=DEFAULT, delta=900, reason="上次购物漏登")
    v.equal("补登积分", v.get(endpoint)["points"], start + 900)
    v.start()
    lines = [line(FIRST, 3000)]
    before = v.price(lines, member_id=key)
    offer = v.price(lines, member_id=key, points=100)
    v.truth("积分抵扣降低应付", offer["net"] < before["net"])
    v.equal("试算不扣减积分", v.get(endpoint)["points"], start + 900)
    ticket = v.pay(lines, member_id=key, points=100)
    v.equal("实收与试算相符", ticket["net"], offer["net"])
    v.equal("实际使用积分与页面一致", ticket["points_used"], offer["points_used"])
    events = v.get(endpoint + "/points")["items"]
    v.truth("积分流水能追到原单", any(x["ref"] == ticket["id"] for x in events))
    current = v.get(endpoint)["points"]
    v.equal("积分余额与当次开户以来的累计发生一致", current, sum(x["delta"] for x in events))
    returns = [v.refund(ticket, [line(FIRST)], method="original") for _ in range(3)]
    v.equal("三次合计返还全部抵扣积分", sum(r["credit_points"] for r in returns),
            ticket["points_used"], issue="CORE-090")
    v.equal("三次合计扣回全部消费赠分", sum(r["debit_points"] for r in returns),
            ticket["earned"], issue="CORE-091")
    v.equal("全退后积分余额恢复购物前", v.get(endpoint)["points"], start + 900,
            detail="核对分项。少退一分和少收一分可能抵销。")
    v.finish()


@case("member-transfer", "顾客合并两张会员卡并核对两边权益", 4, "membership")
def member_transfer(v: Visit):
    source = new_member(v, "周涵", "15500001964")
    target = new_member(v, "周涵", "15500001965")
    path = "members/" + source["id"]
    target_path = "members/" + target["id"]
    v.start()
    v.post(path + "/points", delta=320, reason="原卡活动补登")
    v.post(target_path + "/points", delta=50, reason="新卡入会礼")
    v.post(path + "/topup", amount=2500, method="wallet")
    v.post(target_path + "/topup", amount=4400, method="card")
    a, b = v.get(path), v.get(target_path)
    v.post(path + "/merge", target_id=target["id"])
    old, new = v.get(path), v.get(target_path)
    v.equal("原卡停止使用", old["status"], "merged")
    v.equal("目标卡保留双卡积分", new["points"], a["points"] + b["points"])
    v.equal("目标卡保留双卡储值", new["balance"], a["balance"] + b["balance"])
    v.rejects("同一旧卡不能重复转入", path + "/merge", target_id=target["id"])
    v.equal("重试未增加余额", balance(v, target["id"]), new["balance"])
    v.finish()


@case("voucher-lifecycle", "单人优惠券从领取、试算到消费", 4, "marketing")
def voucher_lifecycle(v: Visit):
    member = new_member(v, "戴洁", "15500001966")
    member_id = member["id"]
    promo = offer(v, "coupon", "会员限定 · 早餐周", threshold=1000, amount=300)
    coupon = v.post(f"promotions/{promo['id']}/issue", member_id=member_id, store_id=DEFAULT)
    number = coupon["code"]
    owned = v.get(f"members/{member_id}/coupons")
    v.truth("券到账", any(x["code"] == number for x in owned))
    lines = [line(FIRST, 2000)]
    v.start()
    reference = v.price(lines, member_id=member_id)
    quote = v.price(lines, member_id=member_id, coupon=number)
    v.equal("满足门槛后减三元", quote["net"], reference["net"] - 300)
    v.equal("反复报价不会消耗券", v.price(lines, member_id=member_id, coupon=number)["net"], quote["net"])
    ticket = v.pay(lines, member_id=member_id, coupon=number)
    v.equal("消费券后的订单支付额", ticket["net"], quote["net"])
    try:
        again = v.price(lines, member_id=member_id, coupon=number)
        second_discount = again["net"] < reference["net"]
    except RequestFailed as error:
        if error.code not in (400, 409):
            raise
        second_discount = False
    v.equal("同一张已用券不再减价", second_discount, False)
    v.finish()
    pause(v, promo["id"])


@case("holiday-pause", "经理短时调整促销状态后核对门店报价", 4, "marketing")
def holiday_pause(v: Visit):
    contents = [line("P000005", 2000)]
    before = v.price(contents)
    promo = offer(v, "minus", "周末门店专享", threshold=before["gross"], amount=1850)
    activated = v.price(contents)
    v.truth("刚好达到门槛时使用折扣", activated["net"] <= before["gross"] - 1850)
    pause(v, promo["id"])
    v.equal("暂停后恢复原有报价", v.price(contents)["net"], before["net"])
    v.post(f"promotions/{promo['id']}/status", status="active", store_id=DEFAULT)
    v.equal("恢复活动后报价与首次相同", v.price(contents)["net"], activated["net"])
    pause(v, promo["id"])


@case("topup-reversal", "收银员误收储值款，当班撤销后同时对账", 4, "membership")
def topup_reversal(v: Visit):
    member = new_member(v, "谢平", "15500001967")
    key = member["id"]
    path = "members/" + key
    shift = v.start()
    account = v.get("club/purse-summary")["delta"]
    credit = v.post(path + "/topup", amount=12_000, method="cash")
    v.equal("收妥现金后钱箱增加", v.get("shift")["expected_cash"], shift["opening"] + 12_000)
    void = f"{path}/wallet/{credit['id']}/reverse"
    reversal = v.post(void, reason="柜台误将一百元录成一百二十元")
    v.equal("撤回记录与原交易关联", reversal["ref"], credit["id"])
    v.equal("会员余额回到充值前", balance(v, key), member["balance"])
    v.equal("储值日报回到充值前", v.get("club/purse-summary")["delta"], account)
    entries = balanced(v, credit["id"], "原充值和撤回")
    v.equal("并看原单和撤回单，现金和储值负债均抵销", net_by_account(entries), {})
    v.equal("撤回后交班应点现金也复原", v.get("shift")["expected_cash"], shift["opening"], issue="CORE-076")
    v.rejects("柜员不能再次撤回同一笔", void, reason="再次提交")
    v.finish(actual=shift["opening"])


@case("purse-payout", "会员要求将储值余额部分退现后交班", 4, "membership")
def purse_payout(v: Visit):
    customer = new_member(v, "莫雯", "15500001968")
    path = "members/" + customer["id"]
    shift = v.start()
    before = v.get("club/purse-summary")["delta"]
    v.post(path + "/topup", amount=8000, method="cash")
    refund = v.post(path + "/cashout", amount=3000, reason="按客户要求部分退款", method="cash")
    v.equal("余额留下五十元", v.get(path)["balance"], 5000)
    v.equal("储值日报净增五十元", v.get("club/purse-summary")["delta"], before + 5000)
    v.equal("储值明细保留退现渠道", refund["method"], "cash")
    v.equal("现金退现后钱箱仅净增五十元", v.get("shift")["expected_cash"],
            shift["opening"] + 5000, issue="CORE-077")
    v.finish(actual=shift["opening"] + 5000)


@case("family-points", "同月两次转赠积分并复核月度限额", 4, "membership")
def family_points(v: Visit):
    owner = new_member(v, "梁栩", "15500001969")["id"]
    source = new_member(v, "陈怡", "15500001970")["id"]
    v.post(f"members/{source}/points", delta=1000, reason="商场生日活动")
    family = v.post("households", owner_id=owner, title="梁家会员组")
    path = "households/" + family["id"]
    joined = v.post(path + "/join", member_id=source, relation="配偶", allowance=300)
    first = v.post(path + "/share", source_id=source, target_id=owner, points=200)
    v.equal("转赠后家庭内总积分不变", first["available"], joined["available"])
    v.equal("首次转入二百分", v.get(f"members/{owner}")["points"], 200)
    v.rejects("同月两次共四百分超出三百分月额度", path + "/share", issue="CORE-069",
              source_id=source, target_id=owner, points=200)
    v.equal("二次超额申请不扣积分", v.get(f"members/{source}")["points"], 800, issue="CORE-069")
    v.post(path + "/leave", member_id=source)
    v.rejects("退出后不能再用原家庭组转赠", path + "/share",
              source_id=source, target_id=owner, points=100)


@case("award-cancel", "一次预约两份积分礼物，取消后复核仓库与活动余量", 4, "membership")
def award_cancel(v: Visit):
    member = new_member(v, "夏思", "15500001971")["id"]
    customer = f"members/{member}"
    v.post(customer + "/points", delta=1500, reason="节日亲子活动")
    today = date.fromisoformat(v.get("status")["business_date"])
    gift = v.post("awards", name="会员周末两人礼", sku=FIRST, required=200, stock=8,
                  ends=(today + timedelta(days=14)).isoformat())
    path = "awards/" + gift["id"]
    def count():
        items = v.get("awards", all=1, limit=200)["items"]
        return next(x["stock"] for x in items if x["id"] == gift["id"])
    before = v.stock(FIRST, HUB)["available_milli"]
    claim = v.post(path + "/redeem", member_id=member, pieces=2)
    v.equal("预留两份后活动余量", count(), 6)
    v.equal("礼品预留占用两件可售库存", v.stock(FIRST, HUB)["available_milli"], before - 2000)
    v.equal("预扣两份所需积分", v.get(customer)["points"], 1100)
    cancel = f"redemptions/{claim['id']}/cancel"
    v.post(cancel)
    v.equal("取消后积分全额返回", v.get(customer)["points"], 1500)
    v.equal("取消后仓库解除两份预留", v.stock(FIRST, HUB)["available_milli"], before)
    v.equal("取消后活动余量也恢复两份", count(), 8, issue="CORE-079")
    v.rejects("同一预约不可再次返分", cancel)


@case("combined-account", "储值消费后合卡，随后按旧小票原路退款", 4, "membership")
def combined_account(v: Visit):
    older = new_member(v, "邱恒", "15500001972")
    newer = new_member(v, "邱恒", "15500001973")
    one = "members/" + older["id"]
    two = "members/" + newer["id"]
    v.start()
    v.post(one + "/topup", amount=9000, method="card")
    v.post(two + "/topup", amount=1000, method="card")
    lines = [line(FIRST)]
    receipt = v.pay(lines, member_id=older["id"], method="balance")
    preview = v.post(one + "/merge-preview", target_id=newer["id"])
    v.truth("合并预览包含本单消费积分", preview["transferred_points"] == receipt["earned"] > 0)
    v.post(one + "/merge", target_id=newer["id"])
    v.equal("合卡后余额与预览一致", v.get(two)["balance"], preview["balance"])
    v.equal("合卡后老卡交易仍可查询",
            [x["id"] for x in v.get(two + "/orders")["items"]], [receipt["id"]])
    v.refund(receipt, lines, method="original")
    v.equal("原交易退款后可用主卡有一百元", v.get(two)["balance"], 10_000, issue="JUDGE-001")
    v.equal("停用旧卡余额为零", v.get(one)["balance"], 0, issue="JUDGE-001")
    v.equal("主卡累计消费扣回旧交易", v.get(two)["lifetime_spend"], 0)
    v.equal("主卡积分扣回旧交易所得", v.get(two)["points"], 0, issue="JUDGE-002")
    v.finish()


@case("combined-points", "现金购物后合卡，全退只应冲减本次消费积分", 4, "membership")
def combined_points(v: Visit):
    previous = new_member(v, "赵瑜", "15500001974")["id"]
    current = new_member(v, "赵瑜", "15500001975")["id"]
    path = f"members/{current}"
    v.post(path + "/points", delta=300, reason="生日活动")
    shift = v.start()
    contents = [line(FIRST)]
    sold = v.pay(contents, member_id=previous, method="cash")
    v.truth("该笔现金消费正常赠分", sold["earned"] > 0)
    v.post(f"members/{previous}/merge", target_id=current)
    v.equal("主卡含生日赠分与旧卡消费积分", v.get(path)["points"], 300 + sold["earned"])
    v.refund(sold, contents, method="original")
    v.equal("现金全退后钱箱余额还原", v.get("shift")["expected_cash"], shift["opening"])
    v.equal("仅保留主卡生日活动赠分", v.get(path)["points"], 300, issue="JUDGE-002")
    v.finish()


@case("segment-delivery", "小批客群限额发券，在柜台核销后复查活动归属", 4, "marketing")
def segment_delivery(v: Visit):
    ids = [new_member(v, name, phone)["id"] for name, phone in (
        ("石晋", "15500001976"), ("吴晴", "15500001977"), ("伍岳", "15500001978"))]
    filters = {"ids": ids}
    audience = v.post("segments/preview", member_filter=filters)
    v.equal("名单预览三名顾客", audience["members"], 3)
    group = v.post("segments", title="三位体验顾客", member_filter=filters)
    promo = offer(v, "coupon", "试饮回访", quota=2, amount=250, threshold=1000)
    sent = v.post(f"segments/{group['id']}/coupons", promotion_id=promo["id"])
    v.equal("投放两张，第三位顾客列为未发", [len(sent["sent"]), len(sent["skipped"])],
            [2, 1], issue="CORE-082")
    stats = f"segments/history/{sent['id']}"
    v.equal("历史统计和投放结果一致", v.get(stats)["sent"], len(sent["sent"]))
    voucher = v.get(f"coupons/{sent['sent'][0]}")
    v.truth("受领人确在目标名单", voucher["member_id"] in ids)
    v.start()
    ticket = v.pay([line(FIRST)], member_id=voucher["member_id"], coupon=voucher["code"])
    used = v.get(stats)
    v.equal("活动核销一张", used["used"], 1)
    v.equal("投放业绩取实收", used["sales"], ticket["net"])
    v.finish()
    pause(v, promo["id"])


@case("coupon-roundtrip", "优惠券购买两件后分两次退货，核销和预算同步回滚", 4, "marketing")
def coupon_roundtrip(v: Visit):
    member = new_member(v, "蓝心语", "15500001979")
    promo = offer(v, "coupon", "季度首购", budget=10_000, amount=320, threshold=2000)
    path = f"promotions/{promo['id']}"
    voucher = v.post(path + "/issue", member_id=member["id"])["code"]
    v.start()
    receipt = v.pay([line(FIRST, 2000)], member_id=member["id"], coupon=voucher)
    v.equal("订单核销金额计入营销支出", v.get(path + "/usage")["spent"], 320)
    v.refund(receipt, [line(FIRST)], method="original")
    v.equal("部分退货暂不返券", v.get(f"coupons/{voucher}")["status"], "used")
    v.equal("留下一件承担一半营销费用", v.get(path + "/usage")["spent"], 160)
    v.refund(receipt, [line(FIRST)], method="original")
    v.equal("全退后有效券回到会员账户", v.get(f"coupons/{voucher}")["status"], "issued")
    usage = v.get(path + "/usage")
    v.equal("全退后活动净支出归零", usage["spent"], 0)
    v.equal("全退后活动预算核销与退回相同", usage["performance"]["returns"], 320)
    v.equal("全额退回后活动净使用订单为零", usage["performance"]["orders"], 0, issue="CORE-093")
    filters = {"category": v.get(f"products/{FIRST}")["category"], "ids": [member["id"]]}
    segment = v.post("segments/preview", member_filter=filters)
    v.equal("仅有一次已全退购物的会员不列入该品类净购买名单",
            segment["members"], 0, issue="CORE-094")
    pause(v, promo["id"])
    v.finish()
