"""订单履约与后台任务。验证实际交付、库存归属和可见结果。"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from time import monotonic, sleep

from .scenarios import DEFAULT, Visit, case, line
from .station import RequestFailed
from .supply import HUB, KEEPER, on_hand

PICKUP = "P000012"
PARCEL = "P000018"


def create(v, sku, quantity, mode):
    return v.post("web-orders", store_id=DEFAULT, recipient="傅女士", phone="15500001967",
                  delivery=mode, address="江湾路社区北门收发处" if mode == "delivery" else "",
                  lines=[line(sku, quantity)])


def progress(v, order, action, **params):
    return v.post(f"web-orders/{order['id']}/{action}", store_id=DEFAULT, operator=KEEPER, **params)


def audit_steps(v, key, required):
    order = v.get(f"web-orders/{key}")
    changes = [event["status"] for event in order["events"]]
    v.equal("履约档案保留完整路径", [status for status in changes if status in required], required)
    return order


@case("pickup", "线上门店自提，核对取货后的可售与预留", 6, "online")
def pickup(v: Visit):
    original = v.stock(PICKUP, HUB)
    order = create(v, PICKUP, 2000, "pickup")
    warehouse = order["warehouse_id"]
    v.equal("自提由当前门店仓备货", warehouse, HUB)
    v.equal("建单尚未核销", order["status"], "created")
    paid = progress(v, order, "pay", method="wallet")
    v.equal("支付金额沿用订单", paid["net"], order["net"])
    v.equal("付款已确认", paid["status"], "paid")
    v.equal("拣货岗接单", progress(v, order, "pick")["status"], "picking")
    notice = progress(v, order, "ship")
    v.equal("顾客可以取货", notice["status"], "shipped")
    closed = progress(v, order, "complete")
    v.equal("门店交付已完成", closed["status"], "completed")
    audit_steps(v, order["id"], ["created", "paid", "picking", "shipped", "completed"])
    stock = v.stock(PICKUP, warehouse)
    v.equal("取货后扣除两件实存", stock["on_hand_milli"], original["on_hand_milli"] - 2000)
    v.equal("已提商品不再占用预留", stock["reserved_milli"], original["reserved_milli"])
    v.rejects("已交付单不能再次取消", f"web-orders/{order['id']}/cancel",
              reason="顾客改走售后", operator=KEEPER)


@case("shipping", "配送单生成运单后跟踪签收", 6, "online")
def shipping(v: Visit):
    original = on_hand(v, PARCEL)
    order = create(v, PARCEL, 3000, "delivery")
    progress(v, order, "pay", method="card")
    progress(v, order, "pick")
    tracking = "CY" + order["id"]
    item = progress(v, order, "ship", tracking=tracking)
    v.equal("发货时留下物流号", item["tracking"], tracking)
    progress(v, order, "complete")
    signed = v.get(f"web-orders/{order['id']}")
    v.equal("签收后物流号可追溯", signed["tracking"], tracking)
    v.equal("签收后状态", signed["status"], "completed")
    if order["warehouse_id"] == HUB:
        v.equal("配送扣除三件库存", on_hand(v, PARCEL), original - 3000)


@case("abandon-web", "顾客下单后未支付，取消订单并释放商品", 6, "online")
def abandon(v: Visit):
    old = v.stock(PICKUP, HUB)
    order = create(v, PICKUP, 1000, "pickup")
    cancelled = progress(v, order, "cancel", reason="自提地点选错")
    v.equal("取消未支付订单", cancelled["status"], "cancelled")
    v.rejects("取消后不能继续拣货", f"web-orders/{order['id']}/pick", operator=KEEPER)
    latest = v.stock(PICKUP, HUB)
    for key in ("on_hand_milli", "reserved_milli", "available_milli"):
        v.equal("取消后恢复 " + key, latest[key], old[key])


@case("last-carton", "团购预留后两名柜员同时出售最后一件", 6, "dispatch")
def last_carton(v: Visit):
    sku = "P000014"
    base = v.stock(sku, HUB)
    keep = base["available_milli"] - 1000
    if keep <= 0:
        raise ValueError("该批货没有可供团购和零售的库存")
    lock = v.post("stock/reservations", warehouse_id=HUB, ref="团餐预留",
                  channel="group", lines=[line(sku, keep)])[0]
    v.start()
    lines = [line(sku)]
    price = v.price(lines)["net"]
    gate = Barrier(2)

    def pay_at(name):
        gate.wait()
        try:
            order = v.post("orders", lines=lines, store_id=DEFAULT, operator=name,
                           payments=[{"method": "cash", "amount": price}])
            return order["id"]
        except RequestFailed as exc:
            if exc.code in (400, 409):
                return ""
            raise

    with ThreadPoolExecutor(max_workers=2) as checkout:
        tickets = list(checkout.map(pay_at, ["徐琳", "宋韵"]))
    v.equal("只售出一件", len([x for x in tickets if x]), 1)
    v.equal("班次只收到一笔应收", v.get("shift")["sales"], price)
    v.equal("没有动用团购预留量", v.stock(sku, HUB)["reserved_milli"], base["reserved_milli"] + keep)
    v.post(f"stock/reservations/{lock['id']}/release")
    final = v.stock(sku, HUB)
    v.equal("解除预留后净变动一件", final["available_milli"], base["available_milli"] - 1000)
    v.finish()


def finish_task(v, task):
    key = task["id"]
    start = monotonic()
    current = task
    while current["status"] in ("queued", "running"):
        if monotonic() - start > v.api.timeout:
            raise TimeoutError(f"仍在处理任务 {key}，末态 {current['status']}")
        sleep(0.15)
        current = v.get(f"tasks/{key}")
    return current


@case("work-list", "开店前同时提交补货检查和营业摘要", 6, "dispatch")
def work_list(v: Visit):
    orders = [("stock_check", 4), ("store_summary", 8), ("price_list", 5)]
    tasks = [v.post("tasks", kind=kind, store_id=DEFAULT, priority=priority, params={})
             for kind, priority in orders]
    v.equal("作业编号彼此独立", len({job["id"] for job in tasks}), len(tasks))
    for task, (kind, _) in zip(tasks, orders):
        finished = finish_task(v, task)
        v.equal(kind + " 的回执不串到其他作业", (finished["id"], finished["kind"]), (task["id"], kind))
        v.equal(kind + " 已完成", finished["status"], "done", detail=finished.get("error") or "")
        if finished["status"] == "done":
            v.equal(kind + " 完成进度", finished["progress"], 100)
            result = finished["result"]
            if kind == "stock_check":
                stock = v.get("stock", warehouse_id=HUB, limit=1)
                v.equal("库存检查应覆盖江湾店所属仓全部在账品种",
                        [result["warehouse_id"], result["checked"], result["count"]],
                        [HUB, stock["total"], stock["total"]])
            elif kind == "price_list":
                products = v.get("products", store_id=DEFAULT, active=1, limit=1)
                v.equal("价目表应列出本店全部在售商品",
                        [result["store_id"], result["products"], result["count"]],
                        [DEFAULT, products["total"], products["total"]])
            else:
                day = v.get("status", store_id=DEFAULT)["business_date"]
                preview = v.get("finance/preview", store_id=DEFAULT, period="day", date=day)
                keys = ("tickets", "sales", "refunds", "net")
                v.equal("营业快报应与当日结账预览的成交笔数、实收、退款及净额一致",
                        {key: result[key] for key in keys}, {key: preview[key] for key in keys})


@case("cancel-export", "同班重复申请报表后撤回其中一份", 6, "dispatch")
def cancel_export(v: Visit):
    args = {"kind": "order_export", "store_id": DEFAULT, "priority": 4,
            "params": {"date": v.get("status")["business_date"]}}
    first, second = v.post("tasks", **args), v.post("tasks", **args)
    target = f"tasks/{second['id']}"
    try:
        cancelled = v.post(target + "/cancel")
    except RequestFailed as exc:
        if exc.code not in (400, 409):
            raise
        cancelled = v.get(target)
    final_one = finish_task(v, first)
    final_two = finish_task(v, v.get(target))
    v.equal("原始报表仍可完成", final_one["status"], "done")
    if cancelled["status"] == "cancelled":
        v.equal("已确认撤回的作业不会在后台复活", final_two["status"], "cancelled")
    else:
        v.truth("撤回前已完成的作业保持可查", final_two["status"] in ("done", "cancelled"))
