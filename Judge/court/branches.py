"""收银设备和门店同步，分别从门店与总部查验交易。"""

from decimal import Decimal, ROUND_HALF_UP

from .scenarios import DEFAULT, FIRST, WEIGHED, Visit, case, line
from .supply import on_hand


@case("scale-print", "生鲜商品称重、结账、补打和打印量核对", 5, "devices")
def scale_print(v: Visit):
    inventory = v.get("devices", store_id=DEFAULT)
    v.truth("门店有在用打印机", any(x["kind"] == "printer" and x["status"] == "ready" for x in inventory))
    v.start()
    sku = v.get(f"products/{WEIGHED}")
    result = v.post("devices/weigh", store_id=DEFAULT, sku=WEIGHED, gross_grams=1342, tare_grams=62)
    net = 1280
    price = int((Decimal(sku["price"]) * net / 1000).quantize(Decimal(1), rounding=ROUND_HALF_UP))
    v.equal("扣皮以后净重", result["qty_milli"], net)
    v.equal("秤价按净重计算", result["amount"], price)
    ticket = v.pay([line(WEIGHED, net)])
    v.equal("称重商品票面原价", ticket["gross"], result["amount"])
    copy = v.post("devices/print", store_id=DEFAULT, order_id=ticket["id"], copies=2)
    v.truth("重印凭据仍是原单", ticket["id"] in copy["text"])
    jobs = v.get("devices/jobs", store_id=DEFAULT)["items"]
    v.truth("队列可查打印记录", any(x["id"] == copy["id"] for x in jobs))
    v.equal("多份小票只认一次销售", v.get("shift")["tickets"], 1)
    v.finish()


@case("offline-day", "门店短时断网继续收银，重连后两次核对", 5, "network")
def offline_day(v: Visit):
    v.start()
    before = v.get("sync", store_id=DEFAULT)
    initial = on_hand(v)
    disconnected = v.post("sync/connect", store_id=DEFAULT, online=False)
    v.equal("门店已离线", disconnected["online"], False)
    receipt = v.pay([line()], method="cash")
    v.equal("离线后仍能查到付款小票", v.register(receipt["id"])["status"], "paid")
    pending = v.get("sync", store_id=DEFAULT)
    v.truth("订单进入待同步", pending["pending"] > before["pending"])
    v.post("sync/connect", store_id=DEFAULT, online=True)
    first = v.post("sync/run", store_id=DEFAULT)
    second = v.post("sync/run", store_id=DEFAULT)
    v.equal("再次同步不会重复发送", second["sent"], first["sent"])
    v.equal("重连后待发已清", second["pending"], 0)
    v.equal("原交易只扣一件", on_hand(v), initial - 1000)
    v.equal("联网后订单查询只有一条", v.get("orders", q=receipt["id"], store_id=DEFAULT)["total"], 1)
    v.equal("再次同步没有重复开票", v.get("shift")["tickets"], 1)
    v.finish()


@case("offline-restart", "离线交易尚未同步时重启并交班", 5, "network", controlled=True)
def offline_restart(v: Visit):
    shift = v.start()
    v.post("sync/connect", store_id=DEFAULT, online=False)
    ticket = v.pay([line("P000008")], method="cash")
    prior = v.get("sync", store_id=DEFAULT)
    state = v.restart()
    v.equal("重启保留柜员班次", state["shift"]["id"], shift["id"])
    v.equal("未同步小票在重启后可读", v.register(ticket["id"])["net"], ticket["net"])
    sync = v.get("sync", store_id=DEFAULT)
    if not sync["online"]:
        v.equal("离线重启保留待发送量", sync["pending"], prior["pending"])
    v.post("sync/connect", store_id=DEFAULT, online=True)
    v.post("sync/run", store_id=DEFAULT)
    v.equal("重连后钱箱不会重复收款", v.get("shift")["expected_cash"], shift["opening"] + ticket["net"])
    v.finish()


def central(v, order):
    return v.get("sync/central", store_id=DEFAULT, q=order["id"])["items"][0]


@case("late-refund", "退货上传后未收到回执，收银员再次同步", 5, "network")
def late_refund(v: Visit):
    v.start()
    receipt = v.pay([line(FIRST, 2000)])
    v.post("sync/connect", store_id=DEFAULT, online=False)
    credit = v.refund(receipt, [line(FIRST)], method="original")
    v.equal("离线时总部未处理该退货", central(v, receipt)["refunded"], 0)
    v.post("sync/connect", store_id=DEFAULT, online=True)
    first = v.post("sync/run", direction="up", receipt="later")
    v.truth("首轮上报等待接收凭据", first["unconfirmed"] > 0)
    v.equal("首轮总部记录一件退款", central(v, receipt)["refunded"], credit["amount"])
    second = v.post("sync/run", direction="up")
    v.equal("补发后本地队列办结", second["pending"], 0)
    v.equal("本地仍只有一件退货", v.register(receipt["id"])["refunded"], credit["amount"])
    v.equal("补发回执不重复记退款", central(v, receipt)["refunded"], credit["amount"], issue="CORE-095")
    differences = v.get("sync/compare")["differences"]
    v.equal("日对账无该单差异", any(x["id"] == receipt["id"] for x in differences), False, issue="CORE-095")
    v.finish()


@case("sale-resend", "售后已完成，门店补送历史销售单", 5, "network")
def sale_resend(v: Visit):
    v.start()
    receipt = v.pay([line(FIRST)])
    returned = v.refund(receipt, [line(FIRST)], method="original")
    completed = central(v, receipt)
    v.equal("门店总部均已全退", completed["refunded"], returned["amount"])
    records = v.get("sync/events", kind="sale", ref=receipt["id"])
    v.equal("原销售事件可按小票追踪", records["total"], 1)
    packet = records["items"][0]
    before = v.get("sync")["sent"]
    v.post(f"sync/events/{packet['id']}/resend")
    v.equal("已确认过的交易补送不增加单据份数", v.get("sync")["sent"], before, issue="CORE-100")
    current = central(v, receipt)
    v.equal("补送原交易不能重置已退金额", current["refunded"], returned["amount"], issue="CORE-096")
    v.equal("补送原交易不能重开已退订单", current["status"], completed["status"], issue="CORE-096")
    v.finish()


@case("branch-price", "总部先后发布当日两份店价，柜台按最新指令报价", 5, "network")
def branch_price(v: Visit):
    sku = "P000019"
    contents = [line(sku)]
    other = v.price(contents, store="CN02")["gross"]
    initial = v.price(contents)["gross"]
    first = v.post("sync/announce", sku=sku, price=initial + 10, destination=DEFAULT)
    final = v.post("sync/announce", sku=sku, price=initial + 20, destination=DEFAULT)
    v.equal("第二份指令版号高于第一份", final["revision"], first["revision"] + 1)
    v.post("sync/run", direction="down", batch_size=1)
    v.equal("分批下发后第一份价格生效", v.price(contents)["gross"], initial + 10)
    v.post("sync/run", direction="down", batch_size=1)
    conflicts = v.get("sync/inbox", sku=sku, state="conflict")["items"]
    v.equal("总部更正没有与门店自主改价冲突", len(conflicts), 0, issue="CORE-101")
    for message in conflicts:
        v.post(f"sync/inbox/{message['message_id']}/decide", decision="head_office", operator="江湾店长")
    v.equal("更正后柜台取最后一份已接收价格", v.price(contents)["gross"], initial + 20,
            detail="先处理虚假冲突，再检查同日多次改价的优先顺序。")
    v.equal("定向下发不改变隔壁店价格", v.price(contents, store="CN02")["gross"], other)
    before = v.get("sync")["received"]
    v.post("sync/run", direction="down")
    v.equal("重复刷新价目表不重复接收", v.get("sync")["received"], before)


@case("double-label", "两个等重果盘分别打签，在同一小票一起售出", 5, "devices")
def double_label(v: Visit):
    v.start()
    contents = [v.post("devices/weigh", sku=WEIGHED, gross_grams=1085, tare_grams=85)
                for _ in range(2)]
    v.truth("两次称重各有独立存根", contents[0]["id"] != contents[1]["id"])
    start = on_hand(v, WEIGHED)
    scan = v.post("devices/scans", action="sale")
    path = "devices/scans/" + scan["id"]
    for record in contents:
        v.post(path + "/append", barcode=record["barcode"])
    result = v.get(path)
    v.equal("扫描小票包含两盘净重", result["units"], 2000)
    pay = {"method": "cash", "amount": result["amount"]}
    posted = v.post(path + "/finish", payments=[pay])
    key = posted["ref"]
    receipt = v.register(key)
    v.equal("收银金额与两张秤签相同", receipt["net"], sum(x["amount"] for x in contents))
    v.equal("仓库扣两千克", on_hand(v, WEIGHED), start - 2000)
    slips = v.get("devices/scale/slips", ticket=key)["items"]
    v.equal("两张秤签各有销售去向", sorted(x["id"] for x in slips),
            sorted(x["id"] for x in contents), issue="JUDGE-003")
    v.finish()


@case("scan-count", "同一种商品分放两个陈列台，合并手持盘点结果", 5, "devices")
def scan_count(v: Visit):
    sku = "P000017"
    initial = on_hand(v, sku)
    total = initial // 1000
    code = v.get(f"products/{sku}")["barcode"]
    batch = v.post("devices/scans", action="count", operator="陈盈")
    path = f"devices/scans/{batch['id']}"
    v.post(path + "/append", barcode=code, count=total // 2)
    v.post(path + "/append", barcode=code, count=total - total // 2)
    v.equal("两处陈列数之和与原库存相同", v.get(path)["units"], initial)
    v.post(path + "/finish")
    counted = on_hand(v, sku)
    v.equal("盘点结束后库存仍为两处数量总和", counted, initial, issue="JUDGE-004")
    if counted != initial:
        v.post("stock/count", warehouse_id="WH01", sku=sku, count_milli=initial,
               operator="陈盈", reason="手工复盘两处实物")


@case("printer-interrupt", "小票多联打印途中缺纸，装纸后续打", 5, "devices")
def printer_interrupt(v: Visit):
    v.start()
    receipt = v.pay([line("P000008")])
    key = receipt["id"]
    first = v.post("devices/print", order_id=key, copies=1)
    standard = v.get("devices/jobs/" + first["id"])["stubs"][0]["length_mm"]
    # 用一段余纸，容许一联及联次标记，第二联需换卷。
    v.post("devices/paper", length_mm=standard + 10, name="前台余卷")
    job = v.post("devices/print", order_id=key, copies=2)
    path = "devices/jobs/" + job["id"]
    v.equal("第一联出纸，第二联待处理", [job["status"], job["printed"]], ["queued", 1])
    v.equal("设备报告纸卷不足", v.get("devices/paper")["status"], "paper_out")
    v.post("devices/paper", length_mm=60_000)
    v.post("devices/print-queue")
    finished = v.get(path)
    v.equal("换纸后任务已办结", finished["status"], "printed")
    v.equal("只补打缺少的联次", [s["copy_index"] for s in finished["stubs"]], [1, 2], issue="JUDGE-005")
    v.equal("打印计数与要求份数相符", finished["printed"], 2, issue="JUDGE-005")
    v.equal("换卷未触发重复收费", v.get("shift")["tickets"], 1)
    v.finish()


@case("paper-receipt", "打印机回执延迟，收银员核对存根后取回凭据", 5, "devices")
def paper_receipt(v: Visit):
    v.start()
    receipt = v.pay([line("P000004")])
    job = v.post("devices/print", order_id=receipt["id"], ack="later", copies=2)
    path = "devices/jobs/" + job["id"]
    v.equal("打印机已发送，等待柜台确认", job["status"], "sent")
    v.equal("存根确有两联", len(v.get(path)["stubs"]), 2)
    v.post("devices/print-queue")
    result = v.post(path + "/confirm")
    v.equal("取回回执后办结", [result["status"], result["printed"]], ["printed", 2])
    v.equal("刷新队列不重印", len(v.get(path)["stubs"]), 2)
    v.rejects("已出纸的任务不再直接取消", path + "/cancel")
    v.finish()


@case("auto-queue", "打印机断电仍可收银，重启后只打印保留的顾客联", 5, "devices", controlled=True)
def auto_queue(v: Visit):
    old = v.get("settings")
    v.post("settings", auto_print=True, receipt_copies=1)
    v.post("devices/printer/status", status="offline")
    v.start()
    one = v.pay([line("P000006")])
    two = v.pay([line("P000008")])
    jobs = [v.get("devices/jobs", order_id=key["id"])["items"][0] for key in (one, two)]
    v.equal("断电时两张小票均留在队列", [x["status"] for x in jobs], ["queued", "queued"])
    paths = ["devices/jobs/" + doc["id"] for doc in jobs]
    v.post(paths[0] + "/cancel")
    v.restart()
    v.post("devices/printer/status", status="ready")
    v.post("devices/print-queue")
    v.equal("取消的任务未重开", v.get(paths[0])["status"], "cancelled")
    v.equal("取消的任务没有纸质存根", len(v.get(paths[0])["stubs"]), 0)
    v.equal("恢复后第二张只出一联", len(v.get(paths[1])["stubs"]), 1)
    v.equal("停电期间仍收妥两笔", v.get("shift")["sales"], one["net"] + two["net"])
    v.finish()
    v.post("settings", auto_print=old["auto_print"], receipt_copies=old["receipt_copies"])
