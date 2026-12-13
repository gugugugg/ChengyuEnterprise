"""区域财务室和异店受理窗口一起办理的交接单。"""

from .scenarios import Visit, case, line


def transfer(v, store, label, *books):
    document = v.post("handoffs", store_id=store, label=label, owner="焦婧", books=list(books))
    path = "handoffs/" + document["id"]
    v.post(path + "/open", store_id=store)
    v.post(path + "/run", store_id=store)
    return path, "district/" + document["id"]


@case("balance-case", "晚班小票暂未交接，财务转办和取证，收到新底稿后复核办结", 9, "district")
def balance_case(v: Visit):
    store = "CN02"
    desk, regional = transfer(v, store, "松港财务交接", "sales", "ledger")
    v.start(store)
    receipt = v.pay([line("P000002")], method="card", store=store)
    v.finish(store)
    proof = v.post(desk + "/balance", store_id=store, tables=["tickets", "vouchers"])
    first = {r["kind"]:r["n_missing"] for r in proof["sheets"]}
    v.equal("交接前有一张原票未到", first["tickets"], 1)
    v.truth("同一张小票的凭证也待交接", first["vouchers"] > 0)
    root = "balance/" + proof["id"]
    taken = v.post(root + "/allocate", store_id=store, group="sheet", responsible="陈莹")
    v.equal("营业与记账各接一张转办单", len(taken["cases"]), 2)
    folders = ["settlement-cases/" + c["id"] for c in taken["cases"]]
    for i, path in enumerate(folders, 1):
        v.post(path + "/state", store_id=store, state="working", memo="夜班接办")
        seen = v.post(path + "/collect", store_id=store)
        v.truth(f"第{i}单归档原件", bool(seen["attachments"]))
    v.post(desk + "/run", store_id=store)
    remote = v.get(regional + "/ticket", store_id=store, ticket=receipt["id"])
    v.equal("营业存根实收与原小票一致", remote["net"], receipt["net"])
    for path in folders:
        v.post(path + "/state", store_id=store, state="answered", memo="两册均已送达")
    after = v.post(root + "/repeat", store_id=store)
    v.equal("复查后销售和凭证均已送达", sum(r["n_missing"] for r in after["sheets"]), 0)
    for i, path in enumerate(folders, 1):
        checked = v.post(path + "/recheck", store_id=store, comparison=after["id"])
        v.equal(f"第{i}单复查通过", checked["state"], "checked")
        v.truth(f"第{i}单原件和复核附件同时可调阅", len(checked["attachments"]) >= 2)
        if checked["state"] == "checked":
            v.post(path + "/state", store_id=store, state="closed", memo="对账完成")
        v.equal(f"第{i}单已办结", v.get(path, store_id=store)["state"], "closed")


@case("counter-refund", "客人在另一家店退回部分商品，实物交接、班末递送与双方清算", 9, "district")
def agency(v: Visit):
    source, outlet = "CN04", "CN03"
    home, regional = transfer(v, source, "梧桐联办授权", "sales")
    peer, destination = transfer(v, outlet, "清河里退款交接", "sales")
    v.post(home + "/state", store_id=source, state="parallel", reason="区域会办")
    mandate = v.post(home + "/delegate", store_id=source, label="华东会办", clerk="孟云")
    v.post("agency/mandates/" + mandate["id"] + "/review",
           store_id=source, state="signed", memo="接管售后")
    v.post(home + "/state", store_id=source, state="central", reason="按通知承办")
    v.start(source)
    before = v.stock("P000002", "WH01")["on_hand_milli"]
    sold = v.pay([line("P000005"), line("P000002")], method="card", store=source)
    v.post(home + "/run", store_id=source)
    v.finish(source)
    v.start(outlet)
    request = {
        "ticket":sold["id"], "store_id":outlet, "disposition":"available",
        "lines":[line("P000002", position=2, kind="available")],
        "customer":"许晨", "reason":"多购一袋，包装未拆", "operator":"林舒",
    }
    proposal = v.post("agency/requests/quote", **request)
    value = sold["lines"][1]["net"]
    v.equal("试算仅退吐司", proposal["proposed"]["amount"], value)
    v.equal("剩余为原票大米实收", proposal["proposed"]["remaining"], sold["lines"][0]["net"])
    form = v.post("agency/requests", **request)
    path = "agency/requests/" + form["id"]
    v.equal("受理工单的售出和受理店没有混用", [form["sale_store"], form["outlet"]], [source, outlet])
    if form["state"] == "submitted":
        v.post(path + "/review", store_id=source, operator="孟云", action="approve", memo="票货相符")
    original = "agency/origins/" + sold["id"]
    balance = v.get(original, store_id=outlet)["receipt"]
    v.equal("审定后占用原票额度，尚未实付", [balance["held"], balance["refunded"]], [value, 0])
    slip = v.post(path + "/receive", store_id=outlet)
    v.equal("受理店领到审核意见", slip["state"], "approved")
    sheet = v.post(path + "/check-in", store_id=outlet, memo="原封完好")
    batch = "agency/inspections/" + sheet["id"]
    parcels = [{ "line": r["line"], "received_milli":r["qty_milli"], "kind":"available",
                 "appearance":"包装完整", "lot":r["lot"] } for r in sheet["items"]]
    check = v.post(batch + "/receive", store_id=outlet, lines=parcels, operator="钱玥")
    v.truth("验货数量与原票吻合", check["totals"]["complete"])
    v.post(batch + "/seal", store_id=outlet, memo="交柜面付款", operator="钱玥")
    actual = v.post(path + "/pay", store_id=outlet, operator="林舒", inspection=sheet["id"], defer=True)
    v.equal("原卡退回试算金额", [actual["refund"]["method"], actual["refund"]["amount"]], ["card", value])
    local = v.get("agency/reconciliation", store_id=outlet)["totals"]
    v.equal("交班实付、待送和试算相符", [local["paid"], local["unsent"], local["trial"]], [value, 1, 0])
    v.post(path + "/receive", store_id=outlet)
    copy = v.get(path, store_id=outlet, copy=1)
    v.equal("重领回执后柜员仍看到已付款", copy["state"], "paid", issue="CORE-379")
    v.post("agency/dispatch", store_id=outlet, kind="refund")
    v.equal("付款联已发出", v.get("agency/reconciliation", store_id=outlet)["totals"]["unsent"], 0)
    v.equal("同仓退回后吐司库存还原", v.stock("P000002", "WH01")["on_hand_milli"], before)
    v.finish(outlet)
    for store, desk in ((outlet, peer), (source, home)):
        v.post(desk + "/run", store_id=store)
    received = v.get(destination + "/refund", store_id=outlet, refund_no=actual["refund"]["id"])
    v.equal("受理店交接簿记录实付", received["amount"], value)
    archived = v.get(regional + "/ticket", store_id=source, ticket=sold["id"])
    v.equal("原销售店地区存根同步累计退货", archived["refunded"], value, issue="CORE-378")
    balance = v.get(original, store_id=outlet)["receipt"]
    v.equal("地区柜面已退与占用结清", [balance["refunded"], balance["held"]], [value, 0])
    settlement(v, source, outlet, form["id"], value, proposal["proposed"]["lines"][0]["cost"])


def settlement(v, source, outlet, application, value, cost):
    options = {"origin":source, "beneficiary":outlet, "rate_bp":150,
               "store_id":outlet, "applications":[application]}
    forecast = v.get("agency/unsettled", origin=source, beneficiary=outlet, rate_bp=150, store_id=outlet)
    row = next(r for r in forecast["items"] if r["application"] == application)
    remittance = value - cost + (value * 150 + 5000) // 10000
    v.equal("应拨等于退款减留存货值再加手续费", row["payable"], remittance)
    deal = v.post("agency/agreements", **options)
    path = "agency/agreements/" + deal["id"]
    v.post(path + "/sign", store_id=source, status="approved", remarks="核实销售及留存")
    plan = v.get(path + "/plan", store_id=source)
    v.equal("双方四张入账凭证分别平衡", [
        sum(r["debit"] - r["credit"] for r in part["entries"]) for part in plan["steps"]
    ], [0, 0, 0, 0])
    for kind, shop in (("claim", outlet), ("obligation", source), ("disburse", source)):
        v.post(path + "/book", store_id=shop, kind=kind)
    check = v.get("agency/offset-check", store_id=source)
    item = next(r for r in check["items"] if r["id"] == deal["id"])
    v.equal("汇出未收时门店和地区的在途一致",
            [item["local"]["in_transit"], item["portal"]["in_transit"]], [remittance, remittance])
    v.post(path + "/book", store_id=outlet, kind="collect")
    closed = v.get(path, store_id=outlet)
    v.equal("两方收付完成", [closed["status"], len(closed["postings"])], ["settled", 4])
    v.equal("销账后从在途与未结清单移出",
            [r["id"] for r in v.get("agency/aging", store_id=source)["items"] if r["id"] == deal["id"]], [])
