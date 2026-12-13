"""顾客自助选购、到店交接和售后。"""

from __future__ import annotations

from .commerce import collect, verify_handoff
from .customer import new_member
from .fulfillment import PARCEL, progress
from .scenarios import DEFAULT, FIRST, WEIGHED, Visit, case, line, shapes
from .station import RequestFailed
from .supply import HUB


def cart_for(v, person, **options):
    cart = v.post("online/carts", store_id=DEFAULT, member_id=person["id"], **options)
    return "online/carts/" + cart["id"]


@case("basket-split", "顾客勾选部分商品到店自提，其余留在购物车", 6, "shopping")
def basket_split(v: Visit):
    person = new_member(v, "柯鸣", "15500001981")
    cart = cart_for(v, person, name="上班早餐")
    picked = [line(FIRST, 2000), line(WEIGHED, 750)]
    parked = line(PARCEL, selected=False)
    draft = v.post(cart + "/add", store_id=DEFAULT, lines=picked + [parked])
    v.equal("只勾选两种早餐商品", [draft["count"], draft["selected"]], [3, 2])
    availability = v.get(cart + "/availability", store_id=DEFAULT)
    quote = v.post(cart + "/quote", store_id=DEFAULT)
    v.equal("可下单的勾选行数和购物车金额正确", [availability["available"], availability["estimated"]],
            [2, draft["amount"]])
    v.equal("结算预览只有勾选商品", sorted(shapes(quote["lines"])), sorted(shapes(picked)))
    placed = v.post(cart + "/checkout", store_id=DEFAULT, version=quote["version"])
    v.equal("下单金额与预览一致", placed["net"], quote["net"])
    v.equal("实单与勾选行逐项一致", sorted(shapes(placed["lines"])), sorted(shapes(picked)))
    progress(v, placed, "pay", method="card")
    collect(v, placed)
    handoff = verify_handoff(v, placed["id"], "completed")
    ticket = v.register(handoff["invoice"])
    v.equal("自提小票只列本次提货商品", sorted(shapes(ticket["lines"])), sorted(shapes(picked)))
    later = v.get(cart, store_id=DEFAULT)
    v.equal("保留原购物车和最近一次成交单号", [later["state"], later["last_order"]], ["open", placed["id"]])
    v.equal("未勾选商品留在购物车，未误计金额", [shapes(later["lines"]), later["amount"]],
            [shapes([parked]), 0])


@case("address-book", "顾客搬家后更正常用地址，已经发出的包裹仍送往原址", 6, "shopping")
def address_book(v: Visit):
    person = new_member(v, "杨熙", "15500001982")
    home = {"recipient": "杨熙", "phone": "15500001982", "address": "江湾路三十五号六栋"}
    updated = {"recipient": "杨熙", "phone": "15500001983", "address": "江湾路四十三号东门"}
    address = v.post("online/addresses", store_id=DEFAULT, member_id=person["id"], **home)
    first = cart_for(v, person, name="搬家用品", address_id=address["id"])
    v.post(first + "/add", store_id=DEFAULT, lines=[line(PARCEL)])
    order = v.post(first + "/checkout", store_id=DEFAULT)
    v.equal("订单使用已选收货资料", {key: order[key] for key in home}, home)
    progress(v, order, "pay", method="wallet")
    progress(v, order, "pick")
    progress(v, order, "ship", tracking="CY" + order["id"])
    v.post(f"online/addresses/{address['id']}/edit", store_id=DEFAULT, **updated)
    progress(v, order, "complete", collector=home["recipient"])
    result = v.get("web-orders/" + order["id"])
    v.equal("已发运订单保留原址和原电话", {key: result[key] for key in home}, home)
    second = cart_for(v, person, name="入住补货", address_id=address["id"])
    v.post(second + "/add", store_id=DEFAULT, lines=[line(PARCEL, 2000)])
    arrival = v.post(second + "/checkout", store_id=DEFAULT)
    v.equal("新包裹自动使用最新地址", {key: arrival[key] for key in updated}, updated)
    progress(v, arrival, "cancel", reason="另选规格")


@case("basket-update", "收银台调出清单待结算，顾客在手机补了一件商品", 6, "shopping")
def basket_update(v: Visit):
    person = new_member(v, "翟虹", "15500001984")
    cart = cart_for(v, person, name="家庭补货")
    v.post(cart + "/add", store_id=DEFAULT, lines=[line(FIRST)])
    screen = v.post(cart + "/quote", store_id=DEFAULT)
    current = v.post(cart + "/add", store_id=DEFAULT, lines=[line(PARCEL)])
    v.truth("手机补货后需要重新确认报价", screen["version"] != current["version"])
    original = v.stock(FIRST, HUB)["reserved_milli"]
    v.rejects("收银台过期报价不能结算", cart + "/checkout", store_id=DEFAULT, version=screen["version"])
    latest = v.get(cart, store_id=DEFAULT)
    v.equal("手机清单可继续编辑", [latest["state"], latest["count"]], ["open", 2])
    orders = v.get("web-orders", member_id=person["id"], store_id=DEFAULT)
    v.equal("重新确认之前顾客名下不应有未付款单", orders["total"], 0, issue="CORE-187")
    v.equal("未确认清单不应预占库存", v.stock(FIRST, HUB)["reserved_milli"], original)
    refreshed = v.post(cart + "/quote", store_id=DEFAULT)
    try:
        placed = v.post(cart + "/checkout", store_id=DEFAULT, version=refreshed["version"])
    except RequestFailed as ex:
        if ex.code != 409:
            raise
        v.equal("收银台刷新后可按新报价结算", "失败", "可提交", issue="CORE-187", detail=str(ex))
    else:
        v.equal("收银台刷新后可按新报价结算", "可提交", "可提交", issue="CORE-187")
        v.equal("按新报价生成订单", placed["net"], refreshed["net"])
        after = v.get("web-orders", member_id=person["id"], store_id=DEFAULT)
        v.equal("确认一次仅有一张待付款单", after["total"], 1)
        progress(v, placed, "cancel", reason="换一种配送方式")
    next_buyer = new_member(v, "贺庭", "15500001986")
    fresh = cart_for(v, next_buyer)
    v.post(fresh + "/add", store_id=DEFAULT, lines=[line(WEIGHED, 500)])
    try:
        another = v.post(fresh + "/checkout", store_id=DEFAULT)
    except RequestFailed as ex:
        if ex.code != 409:
            raise
        v.equal("下一位顾客的独立订单仍可分配单号", "冲突", "可提交", issue="CORE-187", detail=str(ex))
    else:
        v.equal("下一位顾客的独立订单仍可分配单号", "可提交", "可提交", issue="CORE-187")
        progress(v, another, "cancel", reason="改天再下单")


@case("parcel-return", "两件商品申请寄回，先收到一件，再到店交回另一件", 6, "shopping")
def parcel_return(v: Visit):
    person = new_member(v, "倪婉", "15500001985")
    cart = cart_for(v, person)
    v.post(cart + "/add", store_id=DEFAULT, lines=[line(PARCEL, 2000)])
    order = v.post(cart + "/checkout", store_id=DEFAULT)
    key = order["id"]
    price = order["net"] // 2
    progress(v, order, "pay", method="card")
    collect(v, order)
    verify_handoff(v, key, "completed")
    v.start()
    trial = v.post("online/returns", store_id=DEFAULT, order_id=key, reason="两件都需要更换规格",
                   mode="parcel", lines=[line(PARCEL, 2000)])
    path = "online/returns/" + trial["id"]
    v.post(path + "/assign", store_id=DEFAULT, owner="陆清")
    v.post(path + "/approve", store_id=DEFAULT)
    booked = v.post(path + "/parcel", store_id=DEFAULT, carrier="同城速递", tracking="CY" + key)
    parcel = booked["collection"][0]["id"]
    v.post(path + "/collect", store_id=DEFAULT, parcel=parcel)
    v.post(path + "/notes", store_id=DEFAULT, message="包裹仅一件，另件由顾客自行带到柜台")
    received = v.post(path + "/intake", store_id=DEFAULT, receipt="到件" + key,
                      lines=[{"position": 1, "qty_milli": 1000, "kind": "inspect"}])
    v.equal("回程单与实际验收件数一致", [received["collection"][0]["state"],
            received["lines"][0]["accepted_milli"]], ["received", 1000])
    estimate = v.get(path + "/credit", store_id=DEFAULT)
    v.equal("只退一件的款，另一件保留", [estimate["authorised"], estimate["total"], estimate["variance"]],
            [order["net"], price, -price])
    v.post(path + "/settle", store_id=DEFAULT)
    note = v.get(path + "/receipt", store_id=DEFAULT)
    v.equal("首次售后小票、平台、渠道、申请行一致",
            [note[k] for k in ("counter_total", "central_total", "channel_total", "credited")], [price] * 4)
    rest = v.get("online/returnable", order_id=key, store_id=DEFAULT)
    v.equal("允许另一件到店办理", [rest["remaining"], rest["items"][0]["available"]], [price, 1000])
    second = v.post("online/returns", store_id=DEFAULT, order_id=key, reason="余件到店",
                    mode="counter", lines=[line(PARCEL)])
    counter = "online/returns/" + second["id"]
    v.post(counter + "/approve", store_id=DEFAULT)
    v.post(counter + "/intake", store_id=DEFAULT,
           lines=[{"position": 1, "qty_milli": 1000, "kind": "inspect"}])
    v.post(counter + "/settle", store_id=DEFAULT)
    note = v.get(counter + "/receipt", store_id=DEFAULT)
    v.equal("第二次客退按本批对账，渠道退款累计为全额",
            [note[k] for k in ("counter_total", "central_total", "credited", "channel_total")],
            [price, price, price, order["net"]])
    end = v.get("online/returnable", order_id=key, store_id=DEFAULT)
    v.equal("两次退完后金额和数量全部结清", [end["remaining"], end["items"][0]["available"]], [0, 0])
    v.finish()


@case("favourite-refill", "收藏补货清单，降价提醒后按原订单再买一次", 6, "shopping")
def favourite_refill(v: Visit):
    buyer = new_member(v, "苏温", "15500001880")
    customer = buyer["id"]
    coffee = "P000006"
    folder = "茶水间"
    listed = v.get("products/" + coffee, store_id=DEFAULT)["price"]
    campaign = listed - 200
    v.post("online/favourites", store_id=DEFAULT, member_id=customer, folder=folder,
           sku=coffee, desired=2000, remind_below=campaign)
    v.post("online/favourites", store_id=DEFAULT, member_id=customer, folder="日常杂货",
           sku=FIRST, desired=1000)
    cart = cart_for(v, buyer)
    before = v.post(cart + "/from-folder", store_id=DEFAULT, folder=folder)
    v.equal("仅导入所选分组和日常订购量", shapes(before["lines"]), [(coffee, 2000)])
    v.equal("补货按当时售价", before["amount"], listed * 2)
    sale = v.post(cart + "/checkout", store_id=DEFAULT)
    progress(v, sale, "pay", method="card")
    collect(v, sale)
    v.post(f"products/{coffee}/price", store_id=DEFAULT, price=campaign, reason="咖啡周")
    wishes = v.get("online/favourites", store_id=DEFAULT, member_id=customer, folder=folder)
    watch = wishes["items"][0]
    v.equal("降到提醒价时展示收藏价、现价和差额", [watch["price"], watch["current_price"],
            watch["difference"], watch["reached"]], [listed, campaign, -200, True])
    second = cart_for(v, buyer)
    refill = v.post(second + "/repeat", store_id=DEFAULT, order_id=sale["id"])
    v.equal("再买一次使用原订数量与现价", [shapes(refill["lines"]), refill["amount"]],
            [[(coffee, 2000)], campaign * 2])
    quote = v.post(second + "/quote", store_id=DEFAULT)
    v.equal("重新结算保留活动价", quote["gross"], campaign * 2)
    v.equal("首次原单金额不受之后调价影响", v.get("web-orders/" + sale["id"])["net"], sale["net"])
    v.post(second + "/close", store_id=DEFAULT, reason="周五再买")
    v.post(f"products/{coffee}/price", store_id=DEFAULT, price=listed, reason="恢复原价")
    renewed = v.get("online/favourites", store_id=DEFAULT, member_id=customer, folder=folder)["items"][0]
    v.equal("撤下活动后收藏页随店价恢复，结束降价提醒",
            [renewed["current_price"], renewed["reached"]], [listed, False], issue="CORE-003")
    v.equal("恢复门店原价后柜台同价", v.price([line(coffee)])["gross"], listed, issue="CORE-003")


def transfer(v, origin, destination, sku, *, recipient="贺馨然", phone="15500001881"):
    buyer = v.post("members", store_id=origin, name=recipient, phone=phone)
    first = v.post("online/carts", store_id=origin, member_id=buyer["id"], name="出差途中自提")
    path = "online/carts/" + first["id"]
    before = v.post(path + "/add", store_id=origin, lines=[line(sku, 2000)])
    moved = v.post(path + "/transfer", store_id=origin, destination=destination)
    branch = v.get("status", store_id=destination)["store"]
    after = v.get(path + "/availability", store_id=destination)
    current = v.get(f"products/{sku}", store_id=destination)["price"]
    quote = v.post(path + "/quote", store_id=destination)
    v.equal("清单已转到新提货门店及其配送仓库",
            [moved["store_id"], moved["currency"], moved["lines"][0]["warehouse_id"]],
            [destination, branch["currency"], branch["warehouse_id"]])
    v.equal("新店可售查询和结算报价均按当地现价",
            [after["estimated"], quote["gross"]], [current * 2, current * 2])
    v.equal("转店未修改商品种类和数量", shapes(after["lines"]), shapes(before["lines"]))
    v.post(path + "/close", store_id=destination, reason="改为到店试用")
    return before, moved, current


@case("cart-transfer", "两家国内门店调价不同，转店后核对提货报价", 6, "shopping")
def domestic_transfer(v: Visit):
    destination = "CN02"
    sku = "P000011"
    base = v.get(f"products/{sku}", store_id=DEFAULT)["price"]
    previous = v.get(f"products/{sku}", store_id=destination)["price"]
    v.post(f"products/{sku}/price", store_id=destination, price=base - 110, reason="商圈专享")
    original, moved, current = transfer(v, DEFAULT, destination, sku)
    v.equal("转店后的清单金额按提货店陈列价", moved["amount"], current * 2, issue="JUDGE-011",
            detail=f"原店清单 {original['amount']} 分，提货店两件应为 {current * 2} 分")
    v.post(f"products/{sku}/price", store_id=destination, price=previous, reason="商圈活动结束")


@case("travel-basket", "旅途中切换自提门店，核对日元和人民币的清单明细", 7, "regions")
def travel_basket(v: Visit):
    directions = [("CN01", "JP01", "蒋云", "15500001882"), ("JP01", "CN01", "顾羽", "15500001883")]
    for origin, destination, name, phone in directions:
        original, moved, current = transfer(v, origin, destination, "P000008", recipient=name, phone=phone)
        label = origin + " 转至 " + destination
        item = moved["lines"][0]
        v.equal(label + " 的单价、币种和合计须匹配提货门店",
                [item["currency"], item["unit_price"], moved["amount"]],
                [moved["currency"], current, current * 2], issue="JUDGE-011",
                detail=f"转店前合计 {original['amount']}，币种 {original['currency']}。")


@case("pickup-boxes", "下班先领常温箱，家人到店再领冷藏箱", 6, "shopping")
def pickup_boxes(v: Visit):
    buyer = new_member(v, "卓安", "15500001884")
    cart = cart_for(v, buyer)
    v.post(cart + "/add", store_id=DEFAULT, lines=[line(FIRST), line(PARCEL)])
    order = v.post(cart + "/checkout", store_id=DEFAULT)
    key = order["id"]
    progress(v, order, "pay", method="card")
    progress(v, order, "pick")
    progress(v, order, "ship")
    rack = v.post("pickups/jobs", store_id=DEFAULT, order_id=key)
    station, path = rack["station"], "pickups/jobs/" + rack["id"]
    pieces = {row["storage"]: row for row in rack["pieces"]}
    v.equal("常温和冷藏分别占用独立格口", sorted(pieces), ["C", "N"])

    def occupancy():
        slots = v.get("pickups/stations/" + station, store_id=DEFAULT)["cells"]
        return sorted(cell["storage"] for cell in slots if cell.get("held_for") == rack["id"])

    def collect_box(kind, visitor):
        visit = v.post(path + "/queue", store_id=DEFAULT)
        announced = v.post("pickups/call", store_id=DEFAULT, station=station, counter="03", visit=visit["id"])
        v.equal(visitor + " 排号和叫号一致", [announced["number"], announced["job"]],
                [visit["number"], rack["id"]])
        return v.post(path + "/collect", store_id=DEFAULT, collector=visitor, boxes=[pieces[kind]["box"]])

    v.equal("柜体占用与寄存单一致", occupancy(), ["C", "N"])
    partial = collect_box("N", "卓安")
    v.equal("仅领一箱时保留另一箱", [partial["state"], partial["outstanding"], occupancy()],
            ["partial", 1, ["C"]])
    text = v.get(path + "/card", store_id=DEFAULT)["text"]
    v.equal("提货联注明一箱已领、一箱待领", [text.count("已领"), text.count("待领")], [1, 1])
    v.equal("余箱领取前商城保留待提状态", v.get("web-orders/" + key)["status"], "shipped")
    final = collect_box("C", "卓琪")
    v.equal("余箱提走后寄存单结清，格口已释放",
            [final["state"], final["outstanding"], occupancy()], ["collected", 0, []])
    v.equal("两次到访各有领取记录", [visit["state"] for visit in final["visits"]], ["served", "served"])
    comparison = verify_handoff(v, key, "completed")
    ticket = v.register(comparison["invoice"])
    v.equal("两次领取合为同一张门店小票", [ticket["id"], ticket["net"]], [key, order["net"]])


@case("mixed-wave", "同一次备货处理顾客自提和送货到家，按单分箱并核对仓库", 6, "shopping")
def mixed_wave(v: Visit):
    initial = v.stock(FIRST, HUB)
    checkout = [("pickup", "杜听", "15500001885", [line(FIRST), line(WEIGHED, 625)]),
                ("delivery", "林南", "15500001886", [line(FIRST, 2000), line(PARCEL)])]
    orders = {}
    for mode, recipient, phone, items in checkout:
        order = v.post("web-orders", store_id=DEFAULT, delivery=mode, recipient=recipient,
                       phone=phone, address="江湾路二十七号" if mode == "delivery" else "", lines=items)
        progress(v, order, "pay", method="card")
        orders[order["id"]] = order
    wave = v.post("picking/waves", store_id=DEFAULT, warehouse_id=HUB, orders=list(orders))
    v.equal("两张原单归入同一个混合波次", [wave["destination"], len(wave["orders"])], ["mixed", 2])
    path = "picking/waves/" + wave["id"]
    planned = v.post(path + "/release", store_id=DEFAULT)
    for section in planned["tasks"]:
        code = section["section"]
        v.post(path + "/assign", store_id=DEFAULT, section=code, picker="朱杨")
        for pick in planned["lines"]:
            if pick["section"] == code:
                v.post(path + "/scan", store_id=DEFAULT, line=pick["id"], barcode=pick["barcode"],
                       batch=pick["batch"], qty_milli=pick["quantity"])
        v.post(path + "/finish-area", store_id=DEFAULT, section=code)
    for ref, original in orders.items():
        area = original["delivery"]
        sorted_order = v.post(path + "/sort", store_id=DEFAULT, order_id=ref)
        contents = {}
        for tote in sorted_order["totes"]:
            for row in tote["contents"]:
                sku = row["sku"]
                contents[sku] = contents.get(sku, 0) + row["quantity"]
            v.post("picking/totes/" + tote["id"] + "/seal", store_id=DEFAULT, weight=tote["expected"])
        v.equal(area + " 逐单汇总箱内商品与重量", contents, dict(shapes(original["lines"])))
        desk = path + "/orders/" + ref
        checked = v.post(desk + "/check", store_id=DEFAULT)
        v.equal(area + " 复核签字后可交接", checked["state"], "ready")
        released = v.post(desk + "/send", store_id=DEFAULT)
        v.equal(area + " 实际出库不串单", [released["id"], released["status"]], [ref, "shipped"])
    done = v.post(path + "/close", store_id=DEFAULT)
    v.equal("全部交接后关闭波次", [done["state"], [row["state"] for row in done["orders"]]],
            ["closed", ["sent", "sent"]])
    for ref, order in orders.items():
        progress(v, order, "complete", collector=order["recipient"])
        proof = verify_handoff(v, ref, "completed")
        v.equal(order["delivery"] + " 交付金额与售出金额相同",
                v.register(proof["invoice"])["net"], order["net"])
    after = v.stock(FIRST, HUB)
    v.equal("两单合计出三瓶，仓库释放对应预留", [after["on_hand_milli"], after["reserved_milli"]],
            [initial["on_hand_milli"] - 3000, initial["reserved_milli"]])
