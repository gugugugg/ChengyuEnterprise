"""网店打包、配送调度和柜台交接。"""

from __future__ import annotations

from .accounts import balanced, net_by_account
from .fulfillment import PARCEL, progress
from .scenarios import DEFAULT, FIRST, WEIGHED, Visit, case, line
from .supply import HUB


def hand_to_carrier(v, goods, *, address="滨江新居南门收发处", phone="15500005966",
                    recipient="江海燕", **fields):
    order = v.post("web-orders", store_id=DEFAULT, recipient=recipient, phone=phone,
                   delivery="delivery", address=address, lines=goods, **fields)
    progress(v, order, "pay", method="card")
    progress(v, order, "pick")
    tracking = "SF" + order["id"]
    dispatched = progress(v, order, "ship", tracking=tracking)
    notes = v.get("delivery/notes", store_id=DEFAULT, order_id=order["id"])["items"]
    v.equal("电商发运与配送台运单一一对应", [row["tracking"] for row in notes], [tracking])
    return dispatched, v.get("delivery/notes/" + notes[0]["id"])


@case("freight-hold", "生鲜运单暂缓出发，顾客改约并核对包装和运力", 6, "delivery")
def freight_hold(v: Visit):
    control = v.get("delivery/control", store_id=DEFAULT)
    stock = v.stock(WEIGHED, HUB)
    area = v.get("delivery/areas", store_id=DEFAULT, q="滨江新居")["items"][0]
    order, note = hand_to_carrier(v, [line(FIRST), line(WEIGHED, 1750), line(PARCEL)])
    route = "delivery/notes/" + note["id"]
    v.equal("滨江新居进入对应片区", note["area"], area["id"])
    v.equal("包装箱都能查到", [note["crates"], len(note["boxes"])], [len(order["parcels"])] * 2)
    v.equal("各温层重量加总与包裹称重一致", note["ambient"] + note["cold"] + note["frozen"],
            order["weight_grams"])
    v.equal("调度台可按收货电话回查", v.get("delivery/notes", q=order["phone"])["total"], 1)
    held = v.post(route + "/hold", reason="顾客临时外出，稍后电话确认")
    v.equal("暂缓时运单留在配送台", held["status"], "held")
    v.equal("暂缓发运不自动退回出库数", v.stock(WEIGHED, HUB)["on_hand_milli"],
            stock["on_hand_milli"] - 1750)
    released = v.post(route + "/release", reason="顾客已确认下午在家")
    v.equal("解除暂缓后可再次排班", released["status"], "ready")
    updated = v.post(route + "/locate", opens="15:00", shuts="17:00", remark="到达前电话联系")
    v.equal("改约后保留新区间和原片区", [updated["opens"], updated["shuts"], updated["area"]],
            ["15:00", "17:00", area["id"]])
    after = v.get("delivery/control", store_id=DEFAULT)
    v.equal("调度台本批配送单、箱数与重量只增长一次",
            [after[k] - control[k] for k in ("drops", "crates", "grams")],
            [1, len(order["parcels"]), order["weight_grams"]])
    progress(v, order, "complete")
    final = v.get(route)
    v.equal("签收完成后仍可依运单追到原始网单", [final["status"], final["order_id"]],
            ["received", order["id"]])


@case("van-round", "冷藏车接两站配送，按调度单装箱签收并交回车辆", 6, "delivery")
def van_round(v: Visit):
    old_stock = v.stock(FIRST, HUB)
    first, east = hand_to_carrier(v, [line(FIRST, 2000)], address="澜庭一期东门",
                                  phone="15500005967", recipient="梁颖")
    second, west = hand_to_carrier(v, [line(FIRST), line(WEIGHED, 850)],
                                   phone="15500005968", recipient="潘茜")
    assignment = {east["id"]: first, west["id"]: second}
    jobs = dict(store_id=DEFAULT, notes=list(assignment), starts="11:30")
    plan = v.post("delivery/plan", **jobs)
    v.equal("调度方案包含两张托运单", sorted(stop["note"] for stop in plan["stops"]), sorted(assignment))
    v.equal("两笔冷藏货重合计", plan["load_grams"], first["weight_grams"] + second["weight_grams"])
    trip = v.post("delivery/rounds", name="午前冷链班", **jobs)
    base = "delivery/rounds/" + trip["id"]
    paper = v.get(base + "/manifest", columns=56)
    v.equal("派车单与车班一致", paper["reference"], trip["manifest"])
    for note in (east, west):
        v.truth("纸面派车记录指向 " + note["recipient"], note["tracking"] in paper["text"])
    box_ids = [box["id"] for box in trip["boxes"]]
    loaded = v.post(base + "/load", boxes=box_ids)
    v.equal("司机点算实装箱数", loaded["loaded"], len(first["parcels"]) + len(second["parcels"]))
    transit = v.post(base + "/depart", happened=trip["start_at"])
    v.equal("车辆已发车", transit["state"], "transit")
    for stop in transit["stops"]:
        path = "delivery/stops/" + stop["id"]
        order = assignment[stop["note"]]
        v.post(path + "/arrive", happened=stop["planned_in"])
        signed = v.post(path + "/sign", recipient=order["recipient"], happened=stop["planned_out"])
        label = order["recipient"] + " · "
        v.equal(label + "本站留有一次签收", [signed["status"], len(signed["proofs"])], ["delivered", 1])
        v.equal(label + "网上原单已完成", v.get("web-orders/" + order["id"])["status"], "completed")
        v.equal(label + "门店小票金额", v.register(order["id"])["net"], order["net"])
    final = v.post(base + "/finish", happened=trip["planned_end"], return_meters=plan["return_meters"])
    v.equal("两站均交付并回场", [final["state"], final["delivered"]], ["returned", 2])
    v.equal("全程含返程里程", final["actual_meters"], trip["planned_meters"])
    v.equal("装车和签收不会再次扣库存", v.stock(FIRST, HUB)["on_hand_milli"],
            old_stock["on_hand_milli"] - 3000)
    settle_round(v, final)


def settle_round(v, trip):
    carrier = trip["carrier_id"]
    initial = v.get("freight/open", store_id=DEFAULT)
    planned = v.get("delivery/rounds/" + trip["id"] + "/charges")
    price = v.post("delivery/rounds/" + trip["id"] + "/price")
    v.equal("承运计费与试算一致", price["net"], planned["net"])
    doc = v.post("freight/statements", carrier_id=carrier, store_id=DEFAULT)
    v.equal("本次对账从交车费用起算", doc["net"], price["net"])
    route = "freight/statements/" + doc["id"]
    approved = doc["net"] - 150
    v.post(route + "/confirm", approved=approved, note="双方确认社区装卸服务费折减一元五角")
    posted = v.post(route + "/post")
    entries = balanced(v, posted["id"], "配送应付")
    v.equal("应付凭证按双方确认额记账", net_by_account(entries)["2202"], -approved)
    outstanding = v.get("freight/open", store_id=DEFAULT)
    v.equal("运费未结余额按确认金额增加", outstanding["net"] - initial["net"], approved,
            issue="JUDGE-010")
    paid = v.post(route + "/pay")
    v.equal("付款金额沿用确认金额", paid["paid"], approved)
    cleared = balanced(v, posted["id"], "配送付款")
    v.equal("支付后应付账款已冲平", net_by_account(cleared).get("2202", 0), 0)
    v.equal("结清后未结余额恢复", v.get("freight/open", store_id=DEFAULT)["net"], initial["net"])
    v.rejects("结清的对账单不再重复付款", route + "/pay")


def visit_stop(v, trip):
    url = "delivery/rounds/" + trip["id"]
    v.post(url + "/load", boxes=[row["id"] for row in trip["boxes"]])
    v.post(url + "/depart", happened=trip["start_at"])
    stop = trip["stops"][0]
    target = "delivery/stops/" + stop["id"]
    v.post(target + "/arrive", happened=stop["planned_in"])
    return target


def return_load(v, trip, stop, note, reason, expected):
    issue = v.post(stop + "/incident", reason=reason, happened=trip["stops"][0]["planned_out"])
    base = "delivery/incidents/" + issue["problem"]
    v.post(base + "/assign", owner="配送客服田芸")
    v.post(base + "/contact", message="已与顾客协商，当日下午三点后再次派送")
    returned = v.post("delivery/rounds/" + trip["id"] + "/finish", happened=trip["planned_end"])
    v.equal("按计划行驶但未填里程时往返路程都应入账", returned["actual_meters"], trip["planned_meters"],
            issue="CORE-177")
    intake = v.post(base + "/intake")
    received = [box["id"] for box in intake["crates"] if box["load_state"] == "returned"]
    v.equal("回场验收只收到未签的周转箱", sorted(received), sorted(expected))
    done = v.post(base + "/resolve", action="redeliver", conclusion="今日第二班交接",
                  promised=trip["day"], opens="15:00", shuts="18:00")
    v.equal("异常处理记录可追到待重新派发的运单", [done["status"], done["follow_up"]], ["closed", note["id"]])
    next_trip = v.post("delivery/rounds", store_id=DEFAULT, notes=[note["id"]], starts="15:00")
    return next_trip


def final_delivery(v, trip, order, note, *, collector=None):
    stop = visit_stop(v, trip)
    v.post(stop + "/sign", recipient=collector or order["recipient"],
           relation="家人代收" if collector else "本人", happened=trip["stops"][0]["planned_out"])
    v.post("delivery/rounds/" + trip["id"] + "/finish", happened=trip["planned_end"])
    final = v.get("delivery/notes/" + note["id"])
    v.equal("完成重送后仍可查到两次上门记录", len(final["visits"]), 2)
    complete = v.get("web-orders/" + order["id"])
    v.equal("重送后才确认商城交付", complete["status"], "completed")
    if collector:
        v.equal("重送委托家人代收后商城记录实际签收人", complete["events"][-1]["metadata"]["recipient"],
                collector, issue="CORE-178")
    v.equal("两趟配送仍按原订单结算一次", v.register(order["id"])["net"], order["net"])


@case("second-visit", "顾客外出未收到货，实物回场后重新派送", 6, "delivery")
def second_visit(v: Visit):
    initial = v.stock(PARCEL, HUB)["on_hand_milli"]
    order, note = hand_to_carrier(v, [line(PARCEL, 2000)], phone="15500005970")
    first = v.post("delivery/rounds", store_id=DEFAULT, notes=[note["id"]], starts="11:25")
    stop = visit_stop(v, first)
    expected = [box["id"] for box in first["boxes"]]
    second = return_load(v, first, stop, note, "收货人临时外出", expected)
    v.equal("二次派发沿用原件", [box["id"] for box in second["boxes"]], expected)
    final_delivery(v, second, order, note, collector="王静")
    v.equal("二次上门没有重复扣库存", v.stock(PARCEL, HUB)["on_hand_milli"], initial - 2000)


@case("part-delivery", "顾客先收冷藏箱，常温箱交回后另派一趟", 6, "delivery")
def part_delivery(v: Visit):
    order, note = hand_to_carrier(v, [line(FIRST), line(PARCEL)], phone="15500005971")
    first = v.post("delivery/rounds", store_id=DEFAULT, notes=[note["id"]], starts="11:40")
    stop = visit_stop(v, first)
    cold = next(box for box in first["boxes"] if box["class"] == "冷藏")
    normal = next(box for box in first["boxes"] if box["class"] == "普通")
    sign = v.post(stop + "/sign", boxes=[cold["id"]], recipient=order["recipient"],
                  happened=first["stops"][0]["planned_in"])
    v.equal("顾客签收一箱时整单仍在途", sign["status"], "partial")
    expected = [normal["id"]]
    second = return_load(v, first, stop, note, "常温箱条码模糊，带回仓内复核", expected)
    boxes = [box["id"] for box in second["boxes"]]
    v.equal("补送清单只列回场交接的一箱", boxes, expected, issue="JUDGE-009")
    v.equal("补送车载重只含常温箱", second["load_grams"], normal["grams"], issue="JUDGE-009")
    if boxes == expected:
        final_delivery(v, second, order, note)
    else:
        v.post("delivery/rounds/" + second["id"] + "/cancel", reason="复点实物与装车清单不符")
