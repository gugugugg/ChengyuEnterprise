"""地区门店与总部联系时，核对双方持有的单据、实物和日清数据。"""

from __future__ import annotations

import csv
import io

from .accounts import balanced
from .scenarios import FIRST, WEIGHED, Visit, case, line
from .supply import HUB, on_hand


@case("stock-reconcile", "离线销售和总部盘入同时发生，恢复连接后合账", 5, "network")
def stock_reconcile(v: Visit):
    sku = "P000013"
    before = on_hand(v, sku)
    v.post("sync/stock/checkpoint", warehouse_id=HUB, skus=[sku])
    v.start()
    v.post("sync/connect", online=False)
    v.pay([line(sku, 2000)])
    v.post("sync/stock/central", warehouse_id=HUB, sku=sku, on_hand_milli=before + 5000)
    v.equal("总部补录不改变离线门店记录", on_hand(v, sku), before - 2000)
    v.post("sync/connect", online=True)
    result = v.post("sync/stock/reconcile", warehouse_id=HUB, skus=[sku])
    item = result["changes"][0]
    v.equal("分列本地售出和总部补录数量", [item["local_delta"], item["remote_delta"]],
            [-2000, 5000])
    v.equal("两处增减合计净增三件", item["suggestion"], before + 3000)
    if item["state"] == "open":
        v.post(f"sync/stock/conflicts/{item['id']}/resolve", method="add")
    after = v.get("sync/stock", warehouse_id=HUB, sku=sku)["items"][0]
    v.equal("合账后总部门店实存一致", after["current_milli"], after["central_milli"])
    v.equal("保留两处的真实数量变化", on_hand(v, sku), before + 3000)
    again = v.post("sync/stock/reconcile", warehouse_id=HUB, skus=[sku])
    v.equal("未发生新交易时不二次合账", again["total"], 0)
    v.post("sync/run")
    v.finish()


@case("receipt-bag", "断网门店把销售与退款装入电子周转箱，总部接收再带回回单", 5, "network")
def receipt_bag(v: Visit):
    v.start()
    v.post("sync/connect", online=False)
    sent = v.get("sync")["sent"]
    ticket = v.pay([line(FIRST, 2000)])
    returned = v.refund(ticket, [line(FIRST)], method="original")
    box = v.post("sync/parcels", kinds=["sale", "refund"])
    parcel = {"content": box["content"]}
    preview = v.post("sync/parcels/inspect", **parcel)
    v.equal("箱中有销售小票和退款单", [x["ref"] for x in preview["items"]],
            [ticket["id"], returned["id"]])
    v.equal("回单合计按净额交接", sum(x["value"] for x in preview["totals"].values()),
            ticket["net"] - returned["amount"])
    receipts = v.post("office/parcels/receive", **parcel)
    repeat = v.post("office/parcels/receive", **parcel)
    v.equal("总部复查同一箱沿用接收单号", repeat["receipts"], receipts["receipts"])
    v.equal("原票退款额不翻倍", v.get("sync/central", q=ticket["id"])["items"][0]["refunded"],
            returned["amount"])
    ack = f"sync/parcels/{box['number']}/ack"
    closed = v.post(ack, receipts=receipts["receipts"])
    v.equal("回单匹配两张凭据", closed["received"], 2)
    v.equal("门店本批确认两张凭据", v.get("sync")["sent"], sent + 2)
    v.post("sync/connect", online=True)
    v.equal("联网后已交接的单据不再排队", v.post("sync/run")["pending"], 0)
    v.finish()


@case("branch-followup", "门店补交盘点依据，总部就补充材料回复", 5, "network")
def branch_followup(v: Visit):
    case_file = v.post("correspondence", subject="西区冷柜盘点复核",
                       message="请核对本店已经提交的盘点记录。", operator="简瑶")
    key = case_file["id"]
    source = f"correspondence/{key}"
    v.post(source + "/follow", message="补录另一侧货架的两件余货。", attachment={"件数": 2})
    extra = v.get("office/mail", ref=key, direction="up")["items"][0]
    v.equal("总部原件下有盘点补录", extra["payload"]["attachment"], {"件数": 2})
    suggestion = "已核对两侧合计，请完成当班复核。"
    v.post(f"office/mail/{extra['id']}/reply", message=suggestion)
    v.equal("门店收到一封复函", v.post("correspondence/fetch")["received"], 1)
    v.equal("再次取件不重复投递", v.post("correspondence/fetch")["received"], 0)
    result = v.get(source)
    replies = [msg["body"] for msg in result["messages"] if msg["direction"] == "in"]
    v.equal("原函中能看到这次补交的回复", replies, [suggestion], issue="CORE-108")
    threads = v.get("correspondence", q=case_file["subject"])
    v.equal("补件和复函仍在同一线程", threads["total"], 1, issue="CORE-108")
    v.post(source + "/read")
    v.post(source + "/close")
    v.rejects("已归档的函件不再追加", source + "/follow", message="已完成")


def card_order(v, method, contents, *, deferred=False):
    amount = v.price(contents)["net"]
    payment = v.post("devices/terminal/collect", method=method, amount=amount,
                     receipt="later" if deferred else "direct")
    path = f"devices/payments/{payment['id']}"
    if deferred:
        v.equal("收银员看见待确认状态", payment["local_state"], "waiting")
        v.restart()
        payment = v.post(path + "/check")
    v.equal("收单回执确认", payment["local_state"], "approved")
    paid = [{"method": method, "amount": amount, "reference": payment["authorisation"]}]
    ticket = v.pay(contents, payments=paid)
    history = v.get(path)
    v.equal("签购单回查到原小票", history["order_id"], ticket["id"])
    v.equal("本次收款有且仅有一个渠道记录", len(history["gateway"]), 1)
    return path, ticket


@case("terminal-bank", "签购回执延迟，重启核实后交班并向财务移交清算", 5, "devices", controlled=True)
def terminal_bank(v: Visit):
    opening = v.start()
    _, sale = card_order(v, "card", [line("P000012", 2000)], deferred=True)
    closed = v.finish()
    v.equal("刷卡不改变钱箱余额", closed["expected_cash"], opening["opening"])
    control = v.get("devices/terminal/control", method="card")
    v.equal("终端与渠道金额一致", control["gap"], 0)
    batch = v.post("devices/terminal/settle", method="card", commission_bp=60)
    v.equal("渠道批次收入等于小票", batch["payment_amount"], sale["net"])
    v.equal("清算净额扣除手续费", batch["received"], sale["net"] - batch["commission"])
    doc = v.post(f"devices/terminal/batches/{batch['id']}/forward")
    path = f"finance/statements/{doc['id']}"
    v.equal("财务可以自动核对渠道回单", v.post(path + "/match")["pending"], 0)
    confirmation = v.post(path + "/confirm")
    v.equal("财务到账与签购批次相同", confirmation["received"], batch["received"])
    balanced(v, doc["id"], "签购批次到账")


@case("terminal-return", "扫码收款后原路退一件，渠道与小票核对净额", 5, "devices")
def terminal_return(v: Visit):
    v.start()
    path, sale = card_order(v, "wallet", [line(FIRST, 2000)])
    refunded = v.refund(sale, [line(FIRST)], method="original")
    opposite = v.post(path + "/refund", amount=refunded["amount"])
    v.equal("渠道记负数退款", opposite["amount"], -refunded["amount"])
    state = v.get("devices/terminal/control", method="wallet")
    v.equal("渠道退款金额与原路退款小票吻合", state["acquirer"]["reverse_amount"], refunded["amount"])
    v.equal("小票和渠道净收一致", state["register"]["net"], sale["net"] - refunded["amount"])
    v.equal("终端轧账差额", state["gap"], 0)
    v.finish()


@case("legacy-daybook", "联营日清交接后，以原始报表回读逐笔对照", 5, "compatibility")
def legacy_daybook(v: Visit):
    store = "CN06"
    v.start(store)
    sale = v.pay([line("P000006", 2000), line(WEIGHED, 1250)], store=store)
    refunded = v.refund(sale, [line("P000006")], method="original", store=store)
    v.finish(store)
    book = v.post("exchange/counter-book", store_id=store)
    key = sale["id"][-14:].rjust(14, "0")
    rows = list(csv.DictReader(io.StringIO(book["head"])))
    row = next(x for x in rows if x["BILL"] == key)
    net = sale["net"] - refunded["amount"]
    v.equal("景福交接单表头等于已含费的实际净收", int(row["TOTAL"]), net, issue="CORE-097")
    v.equal("部分退货未将整单作废", int(row["ST"]), 0)
    v.equal("表头件重剔除已退数量", int(row["COUNT"]), 2250)
    lines = list(csv.DictReader(io.StringIO(book["lines"])))
    v.equal("联营明细保留原始净额", sum(int(x["TOTAL"]) for x in lines if x["BILL"] == key), net)
    statement = v.post("finance/concession/totals", store_id=store,
                       sales=[{"merchant": "景福生鲜店", "received": net}])
    v.equal("商户按实际净收回单，财务不应在计提佣金前另扣一次", statement["sales"], net,
            issue="CORE-098")
    back = v.post("exchange/conciliation", store_id=store, head=book["head"])
    resolved = [x for x in back["matched"] if x["local_id"] == sale["id"]]
    v.equal("同一交接单可还原到原交易金额", [x["received"] for x in resolved], [net],
            detail="内部读回可能抵销两处错误。另看表头与外部商户实收。")
