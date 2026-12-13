from datetime import datetime

from exercise import operator


@operator(
    1, 1, "devices", "计量与设备", "净重标签在柜台重复扣盒重",
    "foundation/register/weigh.c::cy_price_scale",
    "净重和毛重两种格式落入同一扣皮分支。秤端已为 21 标签扣皮。",
    "20 克盒装一份青提，秤上 270 克，每千克 4680 分，打印 21 秤码后在同一台扫描。",
    {"grams": 250, "amount": 1170}, "P1 D3 F1",
)
def net_label():
    from foundation.measures import ScaleButton, ScaleFormat, Unit
    fruit = ScaleButton(2001, Unit.KG, 4680, tare=20)
    reading = fruit.scan(fruit.weigh(270, ScaleFormat.NET))
    return {key: reading[key] for key in ("grams", "amount")}


@operator(
    2, 1, "pricing", "金额与单位", "定额称重标签扫回金额与已印金额不符",
    "foundation/register/weigh.c::cy_price_scale + foundation/counter.py::Catalogue.quote",
    "22 标签反推整克后又按重量计价，未保留熟食柜已经核定的金额。",
    "熟食柜按顾客预算打出整 10 元标签，现价每千克 46.80 元。以标签金额销售，反推克数只用于出库。",
    1000, "P2 D3 F2",
)
def amount_ticket():
    from foundation.measures import ScaleButton, ScaleFormat, Unit, scale_label
    from foundation.counter import Catalogue
    label = scale_label(ScaleFormat.AMOUNT, 2001, 1000)
    menu = Catalogue([{"sku": "F02", "name": "卤藕", "unit": "kg", "weighted": True, "price": 4680, "plu": 2001}])
    return menu.quote(label, datetime(2026, 12, 10, 10))["net"]


@operator(
    3, 1, "products", "金额与单位", "货架对比价放大克价舍入误差",
    "foundation/register/measure.c::cy_label_basis",
    "先算整分每克售价，再乘价签的 100 克显示单位。",
    "每千克 19.80 元的干货，打印每 100 克对比价。",
    198, "P3 D2 F1",
)
def per_hundred_grams():
    from foundation.measures import Unit, Packaging
    return Packaging().unit_price(1980, Unit.KG, Unit.GRAM)


@operator(
    4, 1, "products", "业务契约", "不可拆盒的成组销售品未同时满足整组要求",
    "foundation/register/measure.c::cy_sell_increment",
    "直接将最小步长取两者较大值，未考虑每组 4 件与每盒 6 件不整除。",
    "灯泡以 4 件为一个套组，整盒 6 件不允许拆，顾客至少买一组，求最低完整发货数（千分件）。",
    12000, "P2 D2 F1",
)
def packs_and_sets():
    from foundation.measures import Packaging
    return Packaging(units_per_box=6, boxes_per_case=4, min_sale_milli=4000).round_up(4000, False)


@operator(
    5, 1, "pricing", "时间语义", "星期五夜市变价单在周六凌晨失效",
    "foundation/register/tariff.cpp::Window::active",
    "跨午夜的营业时段按当前自然日检查星期，未使用该时段开始时的营业日。",
    "登记每周五 21:00 至次日 01:30 的八折活动。周六 2026-12-12 01:00 报价 10 元商品。",
    800, "P2 D3 F2",
)
def overnight():
    from foundation.tariffs import PriceBook, PriceNotice, Visit
    rule = PriceNotice(41, weekdays=(4,), opening="21:00", closing="01:30", discount_bp=2000)
    visit = Visit(datetime(2026, 12, 12, 1), 1000)
    return PriceBook([rule]).quote(visit)["totals"]["net"]


@operator(
    6, 1, "pos", "业务契约", "已找零现金单作废后交班虚增长款",
    "foundation/register/drawer.cpp::Drawer::post",
    "作废流水减去现金交入全额，未抵消原笔已找金额。",
    "开班备用金 100 元，8.5 元销售实收 10 元找 1.5 元，当场作废，按实点 100 元交班。",
    {"expected": 10000, "over_short": 0}, "P1 D3 F1",
)
def reverse_with_change():
    from foundation import drawer
    payment = drawer.tender(850, [{"method": "cash", "amount": 1000}], 3)["payments"]
    result = drawer.close(10000, payment + drawer.reverse(payment), [{"value": 10000, "total": 1}])
    return {key: result[key] for key in ("expected", "over_short")}


@operator(
    7, 1, "pos", "业务契约", "钱箱足以找零时仍报告零钱不足",
    "foundation/register/drawer.cpp::cy_count_change",
    "按面值从大到小取现，在缺少 10 元纸币的情况下不回退 50 元组合。",
    "应找 60 元，钱箱只剩一张 50 和三张 20，按现有库存配齐。",
    {"complete": True, "supplied": 6000, "units": 3}, "P3 D2 F2",
)
def sparse_cash():
    from foundation import drawer
    plan = drawer.make_change(6000, [{"value": 5000, "total": 1}, {"value": 2000, "total": 3}])
    return {key: plan[key] for key in ("complete", "supplied", "units")}


@operator(
    8, 1, "pos", "业务契约", "紧凑小票将原价与改价商品合并成同一单价",
    "foundation/receipt.py::group_lines",
    "收据行聚合键只含货号、计价单位与税率，覆盖了同款末件的临时改价。",
    "一件原价 12 元和一件主管改为 8 元的同款商品使用紧凑小票，顾客应能看到两种成交价。",
    [1200, 800], "P3 D2 F1",
)
def compact_receipt():
    from foundation.receipt import group_lines
    from foundation.counter import Catalogue
    items = Catalogue([{"sku": "P1", "price": 1200, "name": "陶杯"}])
    at = datetime(2026, 12, 10, 11)
    printed = group_lines([items.quote("P1", at), items.quote("P1", at, override=800)])
    return [row["price"] for row in printed]


@operator(
    9, 1, "pos", "隐式状态", "会员挂单取回后新扫商品不再享受原会员级别",
    "foundation/counter.py::Workstation.resume",
    "挂单时保存了会员级别，取回时只恢复商品明细，台面的默认级别仍是普通顾客。",
    "二级会员挂起一件九折商品，取回后再扫同款，核对两行合计。",
    1800, "P2 D3 F1",
)
def park_member():
    from foundation.counter import Catalogue, Workstation
    items = Catalogue(
        [{"sku": "P1", "price": 1000, "name": "鲜奶"}],
        {"P1": [{"ticket": 410, "level": 2, "type": "member", "discount_bp": 1000}]},
    )
    desk = Workstation(items, "方师傅")
    desk.identify(2)
    desk.scan("P1", "2026-12-11T08:00")
    desk.park("A")
    desk.resume("A")
    desk.scan("P1", "2026-12-11T08:10")
    return desk.subtotal()["net"]
