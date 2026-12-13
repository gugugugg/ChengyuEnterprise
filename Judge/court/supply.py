"""采购、调拨、批次和门店库存之间的实物动线。"""

from .scenarios import DEFAULT, FIRST, WEIGHED, Visit, case, line
from .station import RequestFailed

HUB = "WH01"
BRANCH = "WH02"
KEEPER = "简瑶"


def purchase(v, contents, warehouse=HUB, **kwargs):
    suppliers = v.get("suppliers", status="active", limit=1)["items"]
    vendor = suppliers[0]
    return v.post("purchases", warehouse_id=warehouse, supplier_id=vendor["id"],
                  operator=KEEPER, lines=contents, **kwargs)


def send(v, sku, qty, *, origin=HUB, dest=BRANCH, **item):
    return v.post("stock/transfer", warehouse_id=origin, to_warehouse_id=dest,
                  operator=KEEPER, lines=[line(sku, qty, **item)])


def on_hand(v, sku=FIRST, warehouse=HUB):
    return v.stock(sku, warehouse)["on_hand_milli"]


@case("receiving", "采购单分两车到货并核对收货明细", 2, "warehouse")
def receiving(v: Visit):
    before = on_hand(v)
    weighted = on_hand(v, WEIGHED)
    lines = [line(FIRST, 7000, cost=750), line(WEIGHED, 1500, cost=920)]
    order = purchase(v, lines)
    v.equal("首笔下单状态", order["status"], "ordered")
    v.equal("普通品与称重品采购合计", order["total"], 7 * 750 + 1380)
    key = order["id"]
    first = v.post(f"purchases/{key}/receive", operator=KEEPER, lines=[line(FIRST, 3000)])
    v.equal("部分到货状态", first["status"], "partial")
    v.equal("首车入库", on_hand(v), before + 3000)
    v.equal("未到货的称重品库存保持原值", on_hand(v, WEIGHED), weighted)
    detail = v.get(f"purchases/{key}")
    v.equal("尚余四件整件", detail["lines"][0]["outstanding_milli"], 4000)
    v.rejects("部分到货不可直接撤单", f"purchases/{key}/cancel", reason="供应商只发了一部分")
    last = v.post(f"purchases/{key}/receive", operator=KEEPER)
    v.equal("尾车到仓后的完成状态", last["status"], "received")
    v.equal("尾车入库只取余量", on_hand(v), before + 7000)
    v.equal("称重品按千分单位入库", on_hand(v, WEIGHED), weighted + 1500)
    notes = v.get("receipts", purchase_id=key)["items"]
    v.equal("分两次产生两张收货单", len(notes), 2)
    v.equal("两次验收金额与采购合计相等", sum(n["accepted_cost"] for n in notes), order["total"])
    v.rejects("结清采购不重复收货", f"purchases/{key}/receive", operator=KEEPER)
    v.equal("结清后库存保持不变", on_hand(v), before + 7000)


@case("supply-plan", "订单部分到货、拒收和补货建议", 2, "warehouse")
def supply_plan(v: Visit):
    def incoming():
        return v.get("stock/replenish", sku=FIRST, warehouse_id=HUB)["incoming_milli"]
    pending = incoming()
    initial = on_hand(v)
    order = purchase(v, [line(FIRST, 10_000)])
    v.equal("待到货量增加十件", incoming(), pending + 10_000)
    key = order["id"]
    detail = v.post(f"purchases/{key}/receive", operator=KEEPER,
                    lines=[line(FIRST, 7000, rejected_milli=2000, reason="外包装破损")])
    v.equal("供应商确认实收五件", detail["lines"][0]["received_milli"], 5000)
    v.equal("两件拒收列入回单", detail["lines"][0]["rejected_milli"], 2000)
    v.equal("入库剔除拒收", on_hand(v), initial + 5000)
    v.equal("补货建议只扣未到的五件", incoming(), pending + 5000, issue="CORE-015")
    v.post(f"purchases/{key}/receive", operator=KEEPER)
    v.equal("供方补齐后在途量回落", incoming(), pending)
    v.equal("收齐数量与原采购一致", on_hand(v), initial + 10_000)


@case("receiving-hold", "质检暂存批次不能立刻转仓", 2, "warehouse")
def receiving_hold(v: Visit):
    before = v.stock(FIRST, HUB)
    order = purchase(v, [line(FIRST, 4000)])
    key = order["id"]
    batch = "质检-" + key
    note = v.post(f"purchases/{key}/receive", operator=KEEPER,
                  lines=[line(FIRST, 4000, inspection=True, batch=batch)])
    after = v.stock(FIRST, HUB)
    v.equal("待验商品计入实存", after["on_hand_milli"], before["on_hand_milli"] + 4000)
    v.equal("待验商品不计入可用", after["available_milli"], before["available_milli"])
    v.equal("新增待验数量", after["blocked_milli"], before["blocked_milli"] + 4000)
    lots = v.get("stock/lots", warehouse_id=HUB, receipt=note["note_id"])["items"]
    v.equal("入库单能找到对应批次", [row["batch"] for row in lots], [batch])
    v.rejects("指定待验批次不得发货", "stock/transfer", warehouse_id=HUB,
              to_warehouse_id=BRANCH, lines=[line(FIRST, 1000, batch=batch)], operator=KEEPER)
    v.equal("拒绝后库存未变", on_hand(v), after["on_hand_milli"])


@case("handoff", "两仓分批交接并核销拒收和在途数", 2, "warehouse")
def handoff(v: Visit):
    src, dst = on_hand(v), on_hand(v, FIRST, BRANCH)
    def transit():
        return v.get("stock/overview", warehouse_id=BRANCH)["in_transit"]
    base = transit()
    shipped = send(v, FIRST, 5000)
    key = shipped["id"]
    v.equal("发出后只有发货仓扣账", [on_hand(v), on_hand(v, FIRST, BRANCH)],
            [src - 5000, dst])
    v.equal("调入仓看到在途五件", transit(), base + 5000)
    received = v.post(f"transfers/{key}/receive", operator="冯畅",
                      lines=[line(FIRST, 2000, rejected_milli=1000)])
    v.equal("一件退回发货仓", on_hand(v), src - 4000)
    v.equal("两件归入前置仓", on_hand(v, FIRST, BRANCH), dst + 2000)
    v.equal("调拨详情保留两件在途", received["in_transit_milli"], 2000)
    v.equal("调入仓概览剔除拒收件", transit(), base + 2000, issue="CORE-016")
    closed = v.post(f"transfers/{key}/receive", operator="冯畅")
    v.equal("尾批结清", closed["status"], "received")
    v.equal("全部交接后无本单在途", transit(), base)
    v.equal("两仓总量前后守恒", on_hand(v) + on_hand(v, FIRST, BRANCH), src + dst)
    v.rejects("已收货不能重复确认", f"transfers/{key}/receive", operator="冯畅")


@case("recall", "前置仓验收一部分后撤回剩余货物", 2, "warehouse")
def recall(v: Visit):
    src, dst = on_hand(v, WEIGHED), on_hand(v, WEIGHED, BRANCH)
    shipped = send(v, WEIGHED, 2800)
    key = shipped["id"]
    v.post(f"transfers/{key}/receive", operator="冯畅", lines=[line(WEIGHED, 1250)])
    cancelled = v.post(f"transfers/{key}/cancel", reason="尾箱改送另一网点")
    v.equal("撤回后没有在途尾箱", cancelled["in_transit_milli"], 0)
    v.equal("已经收货的部分留在前置仓", on_hand(v, WEIGHED, BRANCH), dst + 1250)
    v.equal("发货方收回余货", on_hand(v, WEIGHED), src - 1250)
    v.rejects("取消单不可继续签收", f"transfers/{key}/receive", operator="冯畅")


@case("stocktake", "称重商品盘点、损耗和二次复核", 2, "warehouse")
def stocktake(v: Visit):
    before = on_hand(v, WEIGHED)
    row = v.post("stock/count", warehouse_id=HUB, sku=WEIGHED,
                 count_milli=before + 470, reason="复秤", operator=KEEPER)
    v.equal("盘盈量按千分之一公斤计", row["delta_milli"], 470)
    v.equal("实存更新", on_hand(v, WEIGHED), before + 470)
    loss = v.post("stock/loss", warehouse_id=HUB, sku=WEIGHED,
                  qty_milli=350, reason="损耗", operator=KEEPER)
    v.equal("报损记负向流水", loss["delta_milli"], -350)
    result = v.post("stock/count", warehouse_id=HUB, sku=WEIGHED, count_milli=before + 120,
                    reason="复盘", operator=KEEPER)
    v.equal("复盘差额为零", result["delta_milli"], 0)
    v.equal("结存等于原量加净差", on_hand(v, WEIGHED), before + 120)
    v.equal("流水结存一致", result["balance_milli"], before + 120)


@case("counter-stock", "到货后门店结账，核查仓库扣减及小票追溯", 2, "supply")
def counter_stock(v: Visit):
    before = on_hand(v)
    order = purchase(v, [line(FIRST, 4000)])
    key = order["id"]
    v.post(f"purchases/{key}/receive", operator=KEEPER)
    v.start()
    saved = v.post("holds", store_id=DEFAULT, name="隔壁店取货", lines=[line(FIRST, 3000)])
    v.equal("挂单没有实际出库", on_hand(v), before + 4000)
    contents = v.post(f"holds/{saved['id']}/take", store_id=DEFAULT)
    sale = v.pay(contents["lines"])
    v.finish()
    v.equal("实际收款扣减三件", on_hand(v), before + 1000)
    out = v.get("stock/movements", warehouse_id=HUB, sku=FIRST, ref=sale["id"])["items"]
    v.equal("出库量可按小票号追溯", sum(row["delta_milli"] for row in out), -3000)
    v.equal("顾客小票销售量", v.register(sale["id"])["lines"][0]["qty_milli"], 3000)


@case("sold-out", "门店最后一件售出后取消未付款购物篮", 2, "supply")
def sold_out(v: Visit):
    sku = "P000002"
    before = v.stock(sku, HUB)
    v.start()
    first = v.pay([line(sku, before["available_milli"])], method="card")
    v.equal("可售量已清", v.stock(sku, HUB)["available_milli"], 0)
    v.rejects("库存不足不成交", "orders", store_id=DEFAULT, operator=KEEPER,
              lines=[line(sku)], payments=[{"method": "cash", "amount": 10_000}])
    shift = v.get("shift")
    v.equal("失败的收款未增加班次票数", shift["tickets"], 1)
    v.equal("失败的收款未增加班次营业额", shift["sales"], first["net"])
    v.equal("仓库保持零可售", v.stock(sku, HUB)["available_milli"], 0)
    v.finish()
    po = purchase(v, [line(sku, before["available_milli"])])
    v.post(f"purchases/{po['id']}/receive", operator=KEEPER)
    v.equal("补到货后恢复开班前的货量", on_hand(v, sku), before["on_hand_milli"])


@case("supplier-return", "退供应商并将货款抵扣下一次结算", 2, "quality")
def supplier_return(v: Visit):
    sku = "P000004"
    start = on_hand(v, sku)
    order = purchase(v, [line(sku, 6000, cost=845)])
    route = f"purchases/{order['id']}"
    arrival = v.post(route + "/receive", operator=KEEPER)
    claim = v.post(route + "/return", sku=sku, qty_milli=2000,
                   operator=KEEPER, reason="拆箱发现两件包装受损")
    v.equal("只退两件", claim["amount"], 1690)
    v.equal("收退后实际增量", on_hand(v, sku) - start, 4000)
    v.equal("采购明细累计退货两件", v.get(route)["lines"][0]["returned_milli"], 2000)
    received = v.get(f"receipts/{arrival['note_id']}")
    v.equal("退货不会改写原验收单", received["lines"][0]["qty_milli"], 6000)
    path = f"vendor-claims/{claim['id']}/settle"
    settled = v.post(path, method="rebate")
    v.equal("货款抵扣后销账", settled["status"], "settled")
    v.rejects("已抵扣单不能再次退现金", path, method="cash")


@case("lot-release", "待检入库、放行、分储位与批次召回", 2, "quality")
def lot_release(v: Visit):
    start = v.stock(WEIGHED, HUB)
    order = purchase(v, [line(WEIGHED, 4500, cost=1250)])
    batch = "Q-" + order["id"]
    note = v.post(f"purchases/{order['id']}/receive", operator=KEEPER,
                  lines=[line(WEIGHED, 4500, inspection=True, batch=batch, expires="2027-06-01")])
    lot = v.get("stock/lots", warehouse_id=HUB, receipt=note["note_id"])["items"][0]
    path = f"stock/lots/{lot['id']}"
    approved = v.post(path + "/condition", status="available", reason="质检合格", operator=KEEPER)
    v.equal("新增批次已转可用", approved["status"], "available")
    v.equal("放行后可售增加", v.stock(WEIGHED, HUB)["available_milli"], start["available_milli"] + 4500)
    options = v.get(path + "/options")
    target = options[0]["code"]
    new_lot = v.post(path + "/relocate", bin=target, qty_milli=1500, operator=KEEPER)
    v.equal("移入相同批号", new_lot["batch"], lot["batch"])
    source = v.get(path)
    v.equal("旧位置留三公斤", source["qty_milli"], 3000)
    v.equal("新位置收一公斤半", new_lot["qty_milli"], 1500)
    traced = v.get("stock/trace", batch=batch, sku=WEIGHED)
    v.equal("追溯同批号分散在两处", len(traced["lots"]), 2)
    v.equal("移库后总量守恒", traced["remaining_milli"], 4500)
    v.post("stock/recall", batch=batch, sku=WEIGHED, reason="供方通知整批暂停售卖")
    stopped = v.stock(WEIGHED, HUB)
    v.equal("召回后两处均受限", stopped["blocked_milli"], start["blocked_milli"] + 4500)
    v.equal("召回没有改变实存", stopped["on_hand_milli"], start["on_hand_milli"] + 4500)
    v.post(path + "/dispose", qty_milli=800, reason="破包处置")
    residual = v.get(path)
    v.equal("部分处置后其余仍冻结", residual["status"], "recalled")
    v.equal("处置仅减少报损数量", v.stock(WEIGHED, HUB)["blocked_milli"], start["blocked_milli"] + 3700)


@case("group-pick", "团购预留、分批取货后释放未提部分", 2, "quality")
def group_pick(v: Visit):
    sku = "P000005"
    before = v.stock(sku, HUB)
    ref = f"邻里团购-{v.get('status')['business_date']}"
    hold = v.post("stock/reservations", warehouse_id=HUB, channel="group", ref=ref,
                  lines=[line(sku, 6000)])[0]
    route = f"stock/reservations/{hold['id']}"
    v.equal("预留六件不扣实存", on_hand(v, sku), before["on_hand_milli"])
    v.equal("预留六件扣可售", v.stock(sku, HUB)["available_milli"], before["available_milli"] - 6000)
    v.post(route + "/pick", qty_milli=2000)
    v.post(route + "/release", qty_milli=1000)
    pick = v.get("stock/pick-list", ref=ref, warehouse_id=HUB)
    v.equal("拣货单中仅剩三件", sum(x["qty_milli"] for x in pick["picks"]), 3000)
    row = v.get("stock/reservations", ref=ref, warehouse_id=HUB)["items"][0]
    v.equal("备货列表与拣货单待发量一致", row["pending_milli"], 3000, issue="CORE-037")
    v.post(route + "/release")
    final = v.stock(sku, HUB)
    v.equal("未提部分全部释放", final["reserved_milli"], before["reserved_milli"])
    v.equal("实际交付两件", final["on_hand_milli"], before["on_hand_milli"] - 2000)
    v.equal("未提三件重新可售", final["available_milli"], before["available_milli"] - 2000)


@case("shelf-check", "柜组盘点复核后过账并核对期间销售", 2, "quality")
def shelf_check(v: Visit):
    sku = "P000006"
    start = on_hand(v, sku)
    cycle = v.post("cycles", warehouse_id=HUB, title="开门前柜组抽盘", kind="blind",
                   scope={"skus": [sku]}, operator=KEEPER)
    path = f"cycles/{cycle['id']}"
    v.post(path + "/count", operator=KEEPER, lines=[{"sku": sku, "count_milli": start}])
    v.post(path + "/review", operator=KEEPER)
    v.post(path + "/count", operator="黄珂", lines=[{"sku": sku, "count_milli": start}])
    v.start()
    order = v.pay([line(sku)], method="card")
    v.finish()
    v.equal("实物已由门店售出", on_hand(v, sku), start - 1000)
    try:
        v.post(path + "/close", operator="黄珂")
    except RequestFailed as error:
        if error.code not in (400, 409):
            raise
        v.post(path + "/abandon", operator="黄珂")
    v.equal("过账不能冲掉实盘后已完成的出库", on_hand(v, sku), start - 1000,
            detail=order["id"], issue="CORE-034")


@case("partial-po", "部分到货后缩减采购量并保留整单折让", 2, "quality")
def partial_po(v: Visit):
    sku = "P000004"
    start = on_hand(v, sku)
    order = purchase(v, [line(sku, 8000, cost=630)], freight=500, discount=260)
    path = f"purchases/{order['id']}"
    v.post(path + "/receive", operator=KEEPER, lines=[line(sku, 4000)])
    revised = v.post(path + "/revise", lines=[line(sku, 6000)])
    v.equal("缩单保留运费", revised["freight"], 500)
    v.equal("缩单保留整单优惠", revised["discount"], 260)
    v.equal("新金额应扣原优惠", revised["total"], 630 * 6 + 500 - 260, issue="CORE-022")
    v.rejects("不能改小至不足已经到货的数量", path + "/revise", lines=[line(sku, 3000)])
    v.post(path + "/receive", operator=KEEPER)
    v.equal("后续到货按新订单数量", on_hand(v, sku) - start, 6000)
