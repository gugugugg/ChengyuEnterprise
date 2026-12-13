"""售后、收款、过账和关账，金额在各币种的最小记账单位内比较。"""

from __future__ import annotations

from collections import defaultdict
import json
from datetime import date, timedelta

from .scenarios import DEFAULT, FIRST, WEIGHED, Visit, case, line
from .supply import HUB, KEEPER, on_hand, purchase
from .station import RequestFailed


def journal(v: Visit, reference, *, store=DEFAULT):
    return v.get("ledger", store_id=store, ref=reference, limit=150)["items"]


def balanced(v: Visit, reference, label, *, store=DEFAULT):
    entries = journal(v, reference, store=store)
    v.truth(f"{label}可以按原始单号追到凭证", entries, detail=reference)
    by_voucher = defaultdict(int)
    for row in entries:
        by_voucher[row["voucher_id"]] += row["debit"] - row["credit"]
    v.equal(f"{label}借贷差异为零", sum(abs(n) for n in by_voucher.values()), 0, detail=reference)
    return entries


def net_by_account(entries):
    balances = defaultdict(int)
    for leg in entries:
        balances[leg["account"]] += leg["debit"] - leg["credit"]
    return {k: v for k, v in balances.items() if v}


@case("post-sale", "采购验收、收银交易和原路退货的凭证链", 3, "accounts")
def postings(v: Visit):
    before = on_hand(v)
    qty = 4000
    po = purchase(v, [line(FIRST, qty, cost=810)])
    receipt = v.post(f"purchases/{po['id']}/receive", operator=KEEPER)
    received = balanced(v, receipt["note_id"], "采购入库")
    v.equal("采购确认存货与应付", net_by_account(received), {"1405": 3240, "2201": -3240})
    shift = v.start()
    ticket = v.pay([line(FIRST, 2000)], method="card")
    sale = balanced(v, ticket["id"], "银行卡销售")
    refund = v.refund(ticket, [line(FIRST, 2000)], method="original")
    reversal = balanced(v, refund["id"], "退款")
    v.equal("全额退回顾客实付", refund["amount"], ticket["net"])
    v.equal("销售后原路全退冲平涉及科目", net_by_account(sale + reversal), {})
    v.equal("销售、退货及验收的实存变动", on_hand(v), before + qty)
    closed = v.finish()
    v.equal("原路退卡不使用柜台备用金", closed["expected_cash"], shift["opening"])


@case("return-rounding", "一笔销售分三次退款，检查累计金额和税额", 3, "accounts")
def refund_rounding(v: Visit):
    before = on_hand(v)
    v.start()
    ticket = v.pay([line(FIRST, 3000, discount_bp=1500)])
    order = f"orders/{ticket['id']}"
    values = []
    journal_rows = journal(v, ticket["id"])
    for index in range(1, 4):
        sale = v.register(ticket["id"])
        preview = v.post(order + "/refund-quote", lines=[line()])
        v.equal(f"第{index}次试算未占用退货额度", v.register(ticket["id"])["refunded"], sale["refunded"])
        back = v.refund(ticket, [line()])
        values.append(back)
        v.equal(f"第{index}次退款与试算一致", back["amount"], preview["amount"])
        v.equal(f"第{index}次完成后剩余可退", v.get(order + "/available")["amount"],
                ticket["net"] - sum(item["amount"] for item in values))
        journal_rows.extend(journal(v, back["id"]))
    v.equal("现金合计退回票面实付", sum(row["amount"] for row in values), ticket["net"])
    v.equal("退税合计冲抵原票税额", sum(row["tax"] for row in values), ticket["tax"], issue="CORE-039")
    v.equal("全部退回后科目余额还原", net_by_account(journal_rows), {}, issue="CORE-039")
    v.equal("订单归入全额已退", v.register(ticket["id"])["status"], "refunded")
    v.equal("原料实物全部返库", on_hand(v), before)
    v.rejects("不能重复退到第四件", order + "/refund", lines=[line()], reason="再次申请")
    v.finish()


@case("split-refund", "组合支付分次原路退款，各渠道均不超原收", 3, "accounts")
def mixed_refund(v: Visit):
    v.start()
    lines = [line(FIRST, 3000)]
    net = v.price(lines)["net"]
    card = 1000
    payment = [{"method": "card", "amount": card}, {"method": "cash", "amount": net-card}]
    ticket = v.pay(lines, payments=payment)
    credited = defaultdict(int)
    for _ in range(3):
        back = v.refund(ticket, [line()], method="original")
        for row in back["payments"]:
            credited[row["method"]] += row["amount"]
    v.equal("各渠道累计退回与原收一致", dict(credited), {"card": card, "cash": net-card}, issue="CORE-040")
    v.equal("退款合计", sum(credited.values()), net)
    shift = v.finish()
    v.equal("混合支付全部退回后抽屉余额", shift["expected_cash"], shift["opening"], issue="CORE-040")


@case("return-grade", "同一小票的正常回仓和待检退货分别入账", 3, "accounts")
def damaged_returns(v: Visit):
    sku = "P000004"
    original = v.stock(sku, HUB)
    v.start()
    ticket = v.pay([line(sku, 2000)])
    back = v.refund(ticket, [line(sku, 1000, kind="inspect"), line(sku, 1000, kind="available")])
    v.equal("两件均回库", on_hand(v, sku), original["on_hand_milli"])
    v.equal("一件待验一件可售", v.stock(sku, HUB)["available_milli"], original["available_milli"] - 1000)
    v.equal("待验品锁定", v.stock(sku, HUB)["blocked_milli"], original["blocked_milli"] + 1000)
    entries = balanced(v, back["id"], "待验退货")
    v.equal("一件待验成本", net_by_account(entries).get("1407"), ticket["lines"][0]["cost"])
    v.equal("一件完好回仓成本", net_by_account(entries).get("1405"), ticket["lines"][0]["cost"])
    v.finish()


@case("same-sku", "同一码分促销与原价两行，按指定位置办理退货", 3, "accounts")
def repeated_sku(v: Visit):
    v.start()
    ticket = v.pay([line(discount_bp=2000), line()])
    first, second = ticket["lines"]
    back = v.refund(ticket, [line(position=second["position"])])
    v.equal("按顾客带回的行原价退款", back["amount"], second["net"])
    remaining = v.get(f"orders/{ticket['id']}/available")
    v.equal("另一行仍可退让利后的实付", remaining["amount"], first["net"])
    v.equal("剩余可退行号", [r["position"] for r in remaining["lines"]], [first["position"]])
    v.equal("小票处于部分已退", v.register(ticket["id"])["status"], "partial")
    v.refund(ticket, [line()])
    v.equal("两次退完原单", v.get(f"orders/{ticket['id']}/available")["lines"], [])
    v.finish()


@case("suspended-refund", "换班后按原小票退回昨天购买的商品", 3, "accounts", controlled=True)
def after_shift(v: Visit):
    v.start()
    original = v.pay([line()], method="card")
    first = v.finish()
    sold = date.fromisoformat(original["business_date"])
    later = sold + timedelta(days=1)
    v.restart(clock=f"{later.isoformat()}T09:00:00+08:00")
    v.start()
    r = v.refund(original, [line()], method="original")
    second = v.finish()
    v.equal("退款在后一个营业日入账", r["business_date"], later.isoformat())
    v.equal("退款记到新班次", r["shift_id"], second["id"])
    v.equal("新班次退款额", second["refunds"], original["net"])
    historical = v.get(f"shifts/{first['id']}/summary")
    v.equal("原班次不追写新班退货", historical["refunds"], 0)
    v.equal("原班收入不变", historical["sales"], original["net"])


@case("correction", "班内更正误点的支付方式并进行交班", 3, "finance")
def correct_payment(v: Visit):
    shift = v.start()
    ticket = v.pay([line(WEIGHED, 1050)], method="cash")
    updated = v.post(f"orders/{ticket['id']}/correct-payment", position=1,
                     method="card", reference="B2-856", reason="已刷卡，收银端误录现金")
    v.equal("小票更正为刷卡", updated["payments"][0]["method"], "card")
    v.equal("应点现金扣除误录款项", v.get("shift")["expected_cash"], shift["opening"], issue="CORE-048")
    linked = v.get(f"orders/{ticket['id']}/links")["vouchers"]
    v.truth("小票同时关联原收和渠道更正凭证", {"payment-correction", "sale"}.issubset(
        {row["kind"] for row in linked}), issue="CORE-049")
    result = v.finish(actual=shift["opening"])
    detail = v.get(f"shifts/{result['id']}/summary")
    v.equal("更正后柜台无长短款", detail["difference"], 0, issue="CORE-048")
    v.equal("更正渠道不影响营业额", detail["sales"], ticket["net"])


@case("reversal", "错记的缴款凭证冲销后复查明细账", 3, "finance")
def manual_reversal(v: Visit):
    def balance():
        return v.get("finance/statement", store_id=DEFAULT, account="1001")["closing"]
    start = balance()
    amount = 12_500
    draft = v.post("finance/vouchers", memo="备用金移交结算户", store_id=DEFAULT,
                   lines=[{"account": "1002", "debit": amount}, {"account": "1001", "credit": amount}])
    v.equal("人工凭证先为草稿", draft["status"], "draft")
    v.equal("草稿不改变现金余额", balance(), start)
    path = f"finance/vouchers/{draft['id']}"
    v.post(path + "/post")
    v.equal("缴款后库存现金减少", balance(), start - amount)
    v.post(path + "/reverse", reason="同日已在另一营业点登记")
    v.equal("冲销后核对库存现金明细账", balance(), start, issue="CORE-050")
    v.rejects("冲销单据不得二次冲销", path + "/reverse", reason="重复申请")
    v.truth("总账试算平衡", v.get("finance/trial")["balanced"])


@case("refill-closed-month", "月末销售、闭账后跨月退款并核对历史结算", 3, "month-end", controlled=True)
def closed_month(v: Visit):
    today = date.fromisoformat(v.get("status")["business_date"])
    nxt = (today.replace(day=28) + timedelta(days=4)).replace(day=1)
    end = nxt - timedelta(days=1)
    v.restart(clock=f"{end.isoformat()}T16:30:00+08:00")
    v.start()
    sale = v.pay([line(FIRST, 2000, discount_bp=700)], method="card")
    v.finish()
    current = v.get("finance/preview", store_id=DEFAULT, period="month", date=end.isoformat())
    result = v.post("finance/close", period="month", store_id=DEFAULT, date=end.isoformat())
    for key in ("sales", "refunds", "net", "tickets"):
        v.equal(f"月结 {key} 与预览一致", result[key], current[key])
    v.restart(clock=f"{nxt.isoformat()}T10:00:00+08:00")
    v.start()
    r = v.refund(sale, [line(FIRST, 2000)], method="original")
    v.finish()
    v.equal("跨月退货按实收", r["amount"], sale["net"])
    closed = v.get(f"finance/closings/{result['id']}")
    v.equal("原月已确认的净额未变", closed["net"], result["net"])
    preview = v.get("finance/preview", store_id=DEFAULT, period="day", date=nxt.isoformat())
    v.equal("新月首日登记销售退货", preview["refunds"], r["amount"])
    v.equal("新月首日净收入", preview["net"], preview["sales"] - r["amount"])


@case("return-expiry", "短保商品退回待检并核对出库批次有效期", 3, "trace")
def return_expiry(v: Visit):
    sku = "P000009"
    today = date.fromisoformat(v.get("status")["business_date"])
    end = (today + timedelta(days=2)).isoformat()
    po = purchase(v, [line(sku, 3000)])
    key = po["id"]
    batch = "鲜-" + key
    v.post(f"purchases/{key}/receive", operator=KEEPER, lines=[line(sku, 3000, batch=batch, expires=end)])
    v.start()
    ticket = v.pay([line(sku)])
    outgoing = v.get("stock/movements", warehouse_id=HUB, sku=sku, ref=ticket["id"])["items"][0]
    lots = v.get(f"stock/movements/{outgoing['id']}")["lots"]
    result = v.refund(ticket, [line(sku, kind="inspect")])
    incoming = v.get("stock/lots", warehouse_id=HUB, sku=sku, receipt=result["id"])["items"][0]
    v.equal("原单优先售出临期小批次", lots[0]["batch"], batch)
    v.equal("待检批次保留销售批号", incoming["batch"], lots[0]["batch"])
    v.equal("退回待验不得重算保质期", incoming["expires"], lots[0]["expires"], issue="CORE-043")
    v.finish()


@case("customer-trace", "服务台从小票调取售后履历、凭证和出入库", 3, "trace")
def customer_trace(v: Visit):
    v.start()
    original = v.pay([line(qty=2000)], method="card")
    path = f"orders/{original['id']}"
    v.post(path + "/remark", message="顾客来电，明早带原件到服务台", tag="咨询")
    back = v.refund(original, [line()], method="original")
    history = v.get(path + "/timeline")
    links = v.get(path + "/links")
    v.equal("收款、咨询、退款按先后呈现", [x["action"] for x in history], ["payment", "remark", "return"])
    v.equal("履历净额与当前实收", sum(r["value"] for r in history), original["net"] - back["amount"])
    v.equal("退款号可从原单直接追踪", [x["id"] for x in links["refunds"]], [back["id"]])
    v.equal("关联业务净扣一件", sum(x["delta_milli"] for x in links["stock"]), -1000)
    v.equal("收款与退货的凭证齐全", sorted(x["ref"] for x in links["vouchers"]),
            sorted([original["id"], back["id"]]))
    v.finish()


@case("exchange", "顾客换货补差，原单、新单与服务工单连通", 3, "aftercare")
def exchange(v: Visit):
    old_sku, new_sku = "P000004", "P000008"
    start_old, start_new = on_hand(v, old_sku), on_hand(v, new_sku)
    shift = v.start()
    original = v.pay([line(old_sku)])
    path = f"orders/{original['id']}"
    case_record = v.post("cases", kind="exchange", order_id=original["id"],
                         reason="顾客更换品类", lines=[line(old_sku)], customer="田女士")
    request = dict(lines=[line(old_sku)], replacement=[line(new_sku)], reason="顾客补差价",
                   method="cash", service_id=case_record["id"])
    planned = v.post(path + "/exchange-quote", **request)
    v.equal("试算未动原小票", v.register(original["id"])["refunded"], 0)
    cell = v.post(path + "/exchange", **request)
    fresh = v.register(cell["replacement_id"])
    v.equal("补差等于新实收减退回", cell["difference"], fresh["net"] - original["net"])
    v.equal("实收补差与试算一致", cell["difference"], planned["difference"])
    v.equal("原商品返库", on_hand(v, old_sku), start_old)
    v.equal("替换商品实际出库", on_hand(v, new_sku), start_new - 1000)
    updated = v.get(f"cases/{case_record['id']}")
    v.equal("服务单关联新小票和退款",
            [updated["replacement_id"], updated["refund_id"]], [fresh["id"], cell["refund_id"]])
    v.equal("换货工单已处理", updated["status"], "resolved")
    v.equal("补差后钱箱只增加新单实收", v.get("shift")["expected_cash"], shift["opening"] + fresh["net"])
    links = v.get("exchanges", order_id=fresh["id"])["items"]
    v.equal("换货登记簿能按替换单号查询原单", [x["original_id"] for x in links], [original["id"]])
    fresh_path = f"orders/{fresh['id']}"
    history = json.dumps([v.get(fresh_path + "/timeline"), v.get(fresh_path + "/links")])
    v.equal("从新票履历和关联单据能查到原票", original["id"] in history, True, issue="CORE-047")
    v.post(f"cases/{case_record['id']}/close", feedback="补差确认")
    v.finish()


@case("inspection-claim", "服务台寄存质量投诉商品并办理退款", 3, "aftercare")
def inspection_claim(v: Visit):
    sku = "P000011"
    before = v.stock(sku, HUB)
    v.start()
    order = v.pay([line(sku)])
    service = v.post("cases", kind="return", order_id=order["id"], customer="宋女士",
                     reason="疑似破损，待质检", lines=[line(sku, kind="inspect")])
    path = f"cases/{service['id']}"
    v.post(path + "/assign", assigned="陈曦")
    waiting = v.post(path + "/contact", message="请携带原包装", wait_for_customer=True)
    v.equal("联系后等待客户", waiting["status"], "waiting")
    case_record = v.post(path + "/refund", method="original", operator="陈曦")
    back = v.get(f"refunds/{case_record['refund_id']}")
    v.equal("退款关联原工单", back["service_id"], service["id"])
    v.equal("按工单登记的待验方式处理", back["lines"][0]["kind"], "inspect", issue="CORE-045")
    v.equal("疑似破损商品回库后尚不能销售", v.stock(sku, HUB)["available_milli"],
            before["available_milli"] - 1000, issue="CORE-045")
    v.post(path + "/close", feedback="已电话回访")
    reopened = v.post(path + "/reopen", reason="补交购买记录")
    v.equal("重开后原处理结论留在历史中", reopened["resolution"] or None, None, issue="CORE-046")
    v.rejects("补交凭据不发起第二次退款", path + "/refund", method="original")
    v.post(path + "/resolve", resolution="凭证已补充")
    v.post(path + "/close")
    v.finish()


@case("invoice", "两张小票合开发票后按原单冲减", 3, "finance")
def invoice(v: Visit):
    v.start()
    first = v.pay([line(FIRST), line("P000008")], method="card")
    second = v.pay([line("P000004")], method="wallet")
    before = v.get("finance/invoice-summary")["totals"]
    invoice = v.post("finance/invoices", title="个人", orders=[first["id"], second["id"]])
    total = first["net"] + second["net"]
    v.equal("合开金额", invoice["total"], total)
    after = v.get("finance/invoice-summary")["totals"]
    v.equal("当日发票金额增加", after["total"] - before.get("total", 0), total)
    v.equal("跨税档合开只增加一份发票", after["documents"] - before.get("documents", 0), 1, issue="CORE-059")
    v.equal("第一张小票可开额度消耗完毕", v.get(f"orders/{first['id']}/invoiceable")["total"], 0)
    v.rejects("第二张小票不能重复开票", "finance/invoices", title="个人", orders=[second["id"]])
    reverse = v.post(f"finance/invoices/{invoice['id']}/reverse", reason="第二笔退货",
                     orders=[second["id"]])
    v.equal("只红冲第二笔", reverse["total"], -second["net"])
    v.refund(second, [line("P000004")], method="original")
    v.equal("第二笔全退后无可开额度", v.get(f"orders/{second['id']}/invoiceable")["total"], 0)
    v.equal("第一笔额度仍归原发票", v.get(f"orders/{first['id']}/invoiceable")["total"], 0)
    v.finish()


@case("staff-cost", "门店耗材报销、退回修改与财务付款", 3, "finance")
def staff_cost(v: Visit):
    form = v.post("finance/expenses", applicant="陈茵", dept="收银课", purpose="门店耗材",
                  lines=[{"type": "paper", "amount": 7500}])
    path = f"finance/expenses/{form['id']}"
    v.post(path + "/reject", reason="实际发票有折让，请按净额申请")
    fixed = v.post(path + "/amend", lines=[{"type": "paper", "amount": 6400}])
    v.equal("退回修改后表头跟随明细", fixed["amount"], sum(x["amount"] for x in fixed["lines"]), issue="CORE-062")
    try:
        v.post(path + "/approve", operator="凌经理")
    except RequestFailed as error:
        if error.code not in (400, 409):
            raise
        v.equal("修改后的有效申请可确认", "仍被拒绝", "通过", detail=str(error), issue="CORE-062")
        return
    paid = v.post(path + "/pay", method="bank")
    v.equal("报销状态已支付", paid["status"], "paid")
    rows = balanced(v, form["id"], "费用申请及付款")
    v.equal("费用确认并支付后应付平账", net_by_account(rows), {"6605": 6400, "1002": -6400})


@case("bank-slip", "银行卡回单、手续费、清算凭证与重复登记", 3, "finance")
def bank_slip(v: Visit):
    v.start()
    ticket = v.pay([line(qty=3000)], method="card")
    v.finish()
    amount = ticket["net"]
    slip = {"method": "card", "batch": f"本地结算-{ticket['id']}",
            "lines": [{"order_id": ticket["id"], "amount": amount, "fee": 19}]}
    register = v.post("finance/statements", **slip)
    path = f"finance/statements/{register['id']}"
    v.rejects("同一银行批次不重复登记", "finance/statements", **slip)
    matched = v.post(path + "/match")
    v.equal("银行收款与小票一致", matched["pending"], 0)
    settled = v.post(path + "/confirm")
    v.equal("入账剔除手续费", settled["received"], amount - 19)
    rows = balanced(v, register["id"], "银行卡到账")
    v.equal("到账费用分科目入账", net_by_account(rows),
            {"1002": amount - 19, "6603": 19, "1121": -amount})
    v.rejects("已完成清算不重复过账", path + "/confirm")
