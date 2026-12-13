"""同一营业日内多个网点、仓库与营运中心的交接。"""

from .scenarios import Visit, case, line
from .station import RequestFailed
from .supply import on_hand


def balances(v, sku, warehouse):
    item = v.stock(sku, warehouse)
    return {name: item[name] for name in (
        "on_hand_milli", "available_milli", "blocked_milli", "reserved_milli")}


def stock_copy(v, store, warehouse, sku):
    return v.post("sync/stock/checkpoint", store_id=store, warehouse_id=warehouse, skus=[sku])


def consult(v, store, warehouse, sku):
    return v.post("sync/stock/reconcile", store_id=store, warehouse_id=warehouse, skus=[sku])


def snapshot(v, store, warehouse, sku):
    return v.get("sync/stock", store_id=store, warehouse_id=warehouse, sku=sku)["items"][0]


@case("late-cross-return", "原店与服务店先后断网，服务店先恢复并上报异店退货", 5, "interstore")
def late_cross_return(v: Visit):
    origin, service = "CN04", "CN05"
    sku = "P000012"
    local = on_hand(v, sku, "WH01")
    remote = on_hand(v, sku, "WH02")
    v.post("sync/connect", store_id=origin, online=False)
    v.start(origin)
    ticket = v.pay([line(sku, 2000)], store=origin)
    v.finish(origin)
    v.post("sync/connect", store_id=service, online=False)
    shift = v.start(service)
    refund = v.refund(ticket, [line(sku)], store=service)
    drawer = v.finish(service)
    v.equal("原店发出两件", on_hand(v, sku, "WH01"), local - 2000)
    v.equal("服务店实物退入一件", on_hand(v, sku, "WH02"), remote + 1000)
    v.equal("服务柜台仅支付一件退款", drawer["expected_cash"], shift["opening"] - refund["amount"])
    v.post("sync/connect", store_id=service, online=True)
    v.post("sync/run", store_id=service)
    v.equal("原销售仍由离线门店待送", v.get("sync", store_id=origin)["pending"], 1)
    v.post("sync/connect", store_id=origin, online=True)
    v.post("sync/run", store_id=origin)
    office = v.get("sync/central", store_id=origin, q=ticket["id"])["items"]
    v.equal("总部识别原销售门店", [x["store_id"] for x in office], [origin])
    v.equal("总部将先到的异店退款计入原票", office[0]["refunded"], refund["amount"],
            issue="CORE-099")
    v.equal("实际服务门店不增加销售票数",
            v.get("sync/central", store_id=service, q=ticket["id"])["total"], 0)


@case("relay-box", "松港门店停线，由清河里网点转送日报和盘点函", 5, "interstore")
def relay_box(v: Visit):
    shop, relay = "CN02", "CN03"
    v.post("sync/connect", store_id=shop, online=False)
    v.start(shop)
    sold = v.pay([line("P000006")], store=shop)
    v.finish(shop)
    note = v.post("correspondence", store_id=shop, subject="松港咖啡陈列盘点",
                  message="下班前已清点，请核对随车报表。", case_no=sold["id"])
    pouch = v.post("sync/parcels", store_id=shop, kinds=["sale", "contact"])
    v.equal("两份业务材料装入同一箱", pouch["count"], 2)
    incoming = v.post("office/parcels/receive", store_id=relay, content=pouch["content"])
    v.equal("交接单仍属松港", incoming["store_id"], shop)
    received = v.get("sync/central", store_id=shop, q=sold["id"])["items"]
    v.equal("异店送件后销售归原店", [row["id"] for row in received], [sold["id"]])
    replies = v.get("office/mail", store_id=shop, ref=sold["id"], direction="up")["items"]
    v.equal("同箱函件也归报送门店", [row["id"] for row in replies], [note["id"]], issue="CORE-109")
    path = f"sync/parcels/{pouch['number']}/ack"
    partial = v.post(path, store_id=shop, receipts=incoming["receipts"][:1])
    v.equal("只收到一份回执时保留另一份待交接", partial["status"] == "closed", False, issue="CORE-106")
    first_sent = v.get("sync", store_id=shop)["sent"]
    full = v.post(path, store_id=shop, receipts=incoming["receipts"])
    v.equal("全部回单收回后周转箱结清", [full["status"], full["received"]], ["closed", 2])
    v.equal("累计回执只增加新办结的那份", v.get("sync", store_id=shop)["sent"], first_sent + 1,
            issue="CORE-107")
    v.post("sync/connect", store_id=shop, online=True)
    v.equal("恢复连接后没有遗漏材料", v.post("sync/run", store_id=shop)["pending"], 0)


@case("two-depots", "两店分仓先调拨后抄送，总部看到的实存与在途一致", 5, "interstore")
def two_depots(v: Visit):
    source, dest, sku = "CN01", "CN02", "P000015"
    first, last = "WH01", "WH02"
    begin = on_hand(v, sku, first)
    target = on_hand(v, sku, last)
    stock_copy(v, source, first, sku)
    stock_copy(v, dest, last, sku)
    shipment = v.post("stock/transfer", store_id=source, warehouse_id=first, to_warehouse_id=last,
                      operator="江湾收发岗", lines=[line(sku, 6000)])
    path = f"transfers/{shipment['id']}/receive"
    initial = v.post(path, store_id=dest, operator="松港验收岗",
                     lines=[line(sku, 2000, rejected_milli=1000)])
    v.equal("首批验收后还有三瓶在路上", initial["in_transit_milli"], 3000)
    for shop, warehouse, wanted in ((source, first, begin - 5000), (dest, last, target + 2000)):
        consult(v, shop, warehouse, sku)
        v.equal(warehouse + " 总部实存按验收入库与拒收退回数计量",
                snapshot(v, shop, warehouse, sku)["central_milli"], wanted)
    end = v.post(path, store_id=dest, operator="松港验收岗")
    v.equal("尾批验收完毕，已无在途", end["in_transit_milli"], 0)
    consult(v, dest, last, sku)
    total = snapshot(v, source, first, sku)["central_milli"] + snapshot(v, dest, last, sku)["central_milli"]
    v.equal("全部收齐后总部两仓实物数量守恒", total, begin + target)


@case("cold-shelf", "冷柜暂扣一批乳品，总部补入可售批次后按仓核对", 5, "interstore")
def cold_shelf(v: Visit):
    shop, wh, sku = "CN05", "WH02", "P000009"
    before = balances(v, sku, wh)
    stock_copy(v, shop, wh, sku)
    records = v.get("stock/lots", store_id=shop, warehouse_id=wh, sku=sku)["items"]
    first = next(row for row in records if row["status"] == "available")
    inspection = f"stock/lots/{first['id']}/condition"
    v.post(inspection, store_id=shop, status="held", reason="等待冷柜温度复测")
    held = balances(v, sku, wh)
    v.truth("暂扣状态减少可售", held["available_milli"] < before["available_milli"])
    v.post("sync/stock/central", store_id=shop, warehouse_id=wh, sku=sku,
           on_hand_milli=before["on_hand_milli"] + 3000)
    change = consult(v, shop, wh, sku)["changes"][0]
    after = balances(v, sku, wh)
    v.equal("三杯新货可售，旧批次继续暂扣", after["available_milli"], held["available_milli"] + 3000)
    v.equal("联机抄送的可售与门店实物区分一致",
            change["available_milli"], after["available_milli"], issue="CORE-105")
    v.post(inspection, store_id=shop, status="available", reason="复测合格，解除暂扣")
    v.equal("放行后原批次可售量回归", balances(v, sku, wh)["available_milli"],
            before["available_milli"] + 3000)


@case("shared-purse", "南湖储值、梧桐购物、松港退货，核查三处储值日报", 5, "interstore")
def shared_purse(v: Visit):
    load, sale, after = "CN05", "CN04", "CN02"
    shops = (load, sale, after)
    original = {store: v.get("club/purse-summary", store_id=store)["delta"] for store in shops}
    customer = v.post("members", store_id=load, name="曾阳", phone="15500001987")
    member = "members/" + customer["id"]
    v.start(load)
    v.post(member + "/topup", store_id=load, amount=15_000, method="card")
    v.finish(load)
    v.start(sale)
    order = v.pay([line("P000011", 2000)], store=sale, member_id=customer["id"], method="balance")
    v.finish(sale)
    opening = v.start(after)
    refund = v.refund(order, [line("P000011")], store=after, method="original")
    closed = v.finish(after)
    v.equal("异店原路退款未扣现金", closed["expected_cash"], opening["opening"])
    for shop, change in zip(shops, (15_000, -order["net"], refund["amount"])):
        delta = v.get("club/purse-summary", store_id=shop)["delta"] - original[shop]
        v.equal(shop + " 储值日报按实际办理地登记", delta, change)
        v.equal(shop + " 会员查询三店同一余额", v.get(member, store_id=shop)["balance"],
                15_000 - order["net"] + refund["amount"])


@case("price-correction", "社区店自行调价并更正，核对价签、扫码和隔壁店报价", 5, "interstore")
def price_correction(v: Visit):
    shop, neighbor = "CN03", "CN04"
    sku = "P000017"
    path = f"products/{sku}"
    before = v.get(path, store_id=shop)
    adjacent = v.price([line(sku)], store=neighbor)["gross"]
    first = before["price"] + 60
    final = first - 20
    v.post(path + "/price", store_id=shop, price=first, reason="新包装启用")
    label = v.post("labels", store_id=shop, sku=sku, quantity=2)
    v.equal("新价签和当店柜台同价", label["price"], first, issue="CORE-001")
    v.post(path + "/price", store_id=shop, price=final, reason="包装费调整")
    scanned = v.post("devices/scan", store_id=shop, barcode=before["barcode"])
    v.equal("更正后移动扫描机按新价计价", scanned["amount"], final, issue="CORE-003")
    v.equal("共用仓库的另一家店仍用自己的价", v.price([line(sku)], store=neighbor)["gross"], adjacent)


@case("warehouse-snapshot", "区域经理轮查两仓同一商品的抄送基线", 5, "interstore")
def warehouse_snapshot(v: Visit):
    sku, shop = "P000014", "CN02"
    warehouses = ("WH01", "WH02")
    for depot in warehouses:
        stock_copy(v, shop, depot, sku)
    for depot in warehouses:
        records = v.get("sync/stock", store_id=shop, warehouse_id=depot, sku=sku)["items"]
        values = [row["baseline_milli"] for row in records]
        v.equal(depot + " 的抄送基线与实物对应", values, [on_hand(v, sku, depot)],
                issue="CORE-102" if depot == "WH01" else "")


@case("while-counting", "盘差待主管签收期间，柜台又卖出两件库存", 5, "interstore")
def while_counting(v: Visit):
    shop, wh, sku = "CN03", "WH01", "P000020"
    base = on_hand(v, sku, wh)
    stock_copy(v, shop, wh, sku)
    v.start(shop)
    v.pay([line(sku)], store=shop)
    v.post("sync/stock/central", store_id=shop, warehouse_id=wh, sku=sku, on_hand_milli=base + 4000)
    conflict = consult(v, shop, wh, sku)["changes"][0]
    if conflict["state"] == "open":
        consult(v, shop, wh, sku)
        open_cases = v.get("sync/stock/conflicts", store_id=shop, warehouse_id=wh, state="open")
        v.equal("重复刷新同一处盘差只留一份待办",
                sum(r["sku"] == sku for r in open_cases["items"]), 1, issue="CORE-103")
        v.pay([line(sku, 2000)], store=shop)
        try:
            v.post(f"sync/stock/conflicts/{conflict['id']}/resolve", store_id=shop, method="add")
            expected = base + 4000 - 3000
        except RequestFailed as exc:
            if exc.code not in (400, 409, 422):
                raise
            expected = base - 3000
        v.equal("同意合并或退回复核都须保留待办期间的销售", on_hand(v, sku, wh), expected,
                issue="CORE-104")
    else:
        v.equal("自动合账保留两边增减", on_hand(v, sku, wh), base + 3000)
    v.finish(shop)


@case("shared-warehouse", "同仓两店各售一件，先后向总部同步存货", 5, "interstore")
def shared_warehouse(v: Visit):
    first, second, wh, sku = "CN03", "CN04", "WH01", "P000004"
    initial = on_hand(v, sku, wh)
    for shop in (first, second):
        stock_copy(v, shop, wh, sku)
        v.post("sync/connect", store_id=shop, online=False)
    receipts = {}
    for shop in (first, second):
        v.start(shop)
        receipts[shop] = v.pay([line(sku)], store=shop)
        v.finish(shop)
    v.equal("两店共用实存减少两件", on_hand(v, sku, wh), initial - 2000)
    for shop in (second, first):
        v.post("sync/connect", store_id=shop, online=True)
        v.post("sync/run", store_id=shop)
        consult(v, shop, wh, sku)
        order = v.get("sync/central", store_id=shop, q=receipts[shop]["id"])
        v.equal(shop + " 的销售单据单独归集", order["total"], 1)
    remote = snapshot(v, second, wh, sku)["central_milli"]
    v.equal("总部同仓库存没有重复扣减", remote, initial - 2000, issue="JUDGE-006")
    v.equal("门店仓实物仍为原数量减两件", on_hand(v, sku, wh), initial - 2000, issue="JUDGE-006")
