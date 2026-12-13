from exercise import operator


@operator(
    44, 5, "devices", "字符转换", "中文品名后制表位向右漂移",
    "foundation/terminal/receipt.c::width_at + foundation/devices.py::_compose_line",
    "制表位采用字符序号，Python 展开也采用字符序号，两个环节都忽略双列汉字已占用的纸宽。",
    "在 32 列 GBK 纸卷按 8 列制表，先排两个汉字的品名，再排制表符和单价，金额应从第 9 列开始。",
    9, "P3 D3 F2",
)
def chinese_tabs():
    from foundation.devices import display_width, print_layout
    text = print_layout("红柚\t10.90", 32, "gbk")[0]
    return 1 + display_width(text[:text.index("10.90")], "gbk")


@operator(
    45, 5, "inventory", "库存契约", "盘点货损已隔离仍未显示预留缺口",
    "foundation/terminal/branch.c::cy_branch_review",
    "可售数量扣除了残损，但留货缺口仍和实盘总数比较，残损被当作能交付的库存。",
    "实盘 10 件，3 件已隔离，另有待提 9 件，能交付 7 件，尚差 2 件。",
    2000, "P2 D2 F1",
)
def damaged_count():
    from foundation.devices import count_review
    return count_review(10000, 10000, pending=9000, damaged=3000)["shortage"]


@operator(
    46, 5, "devices", "旧制式兼容", "早期手持机负调整上载后变成盘盈",
    "integrations/legacy/hdt/packed.c::hdt_packed",
    "HDT 1 的负号半字节为 B，编码器照旧写 B，解码只把新制式的 D 认作负号。",
    "一代盘点机录入净损耗 750 克，以 adjust 下发并分段接收同一条有符号数量。",
    -750, "P1 D3 F2",
)
def station_sign():
    from integrations.legacy.handheld import tray
    response = tray([{
        "store": "CN01", "terminal": "P1", "sequence": 61, "sku": "F2",
        "at": "2026-12-11T17:32:00", "quantity": -750, "kind": "adjust", "revision": 1,
    }], block_size=32)
    return response["readings"][0]["quantity"]


@operator(
    47, 5, "devices", "去重与重放", "前一日未回传的首条盘点覆盖次日首条",
    "integrations/legacy/handheld.py::Arrival.ingest",
    "手持机序号每天重起。到货去重键缺少日期，但记录号与缺号台账均包含日期。",
    "门店 P2 积压两天数据，11 日、12 日首条均为 1，再重发 11 日首条。应各保留一天。",
    2, "P2 D3 F2",
)
def station_days():
    from integrations.legacy.handheld import receive_stations
    first = {
        "store": "CN01", "terminal": "P2", "sequence": 1, "sku": "F2",
        "at": "2026-12-11T21:00:00", "quantity": 2500, "kind": "count",
    }
    second = {**first, "at": "2026-12-12T21:00:00", "quantity": 1700}
    return receive_stations([{"readings": [first]}, {"readings": [second, first]}])["accepted"]


@operator(
    48, 5, "sync", "乱序完成", "允许先传后页时过早确认连续收讫号",
    "foundation/terminal/postbox.cpp::PageReader.dispatch",
    "接受跳页时直接把确认游标提高到该页序号，之后的断点补传会被初始游标跳过。",
    "日包只收到第 1、3 页，允许先过账，次日补第 2 页。三次独立卖出各一件，结存必须为七件。",
    7000, "P1 D4 F3",
)
def offline_gap():
    from foundation.branch_sync import roll_forward
    pages = [
        {"store": "CN01", "terminal": "D1", "session": "1211", "sequence": n,
         "at": f"2026-12-11T18:0{n}:00", "rows": [{"sku": "S1", "kind": "sale", "quantity": 1000}]}
        for n in (1, 2, 3)
    ]
    result = roll_forward(
        [{"day": "2026-12-11", "pages": [pages[0], pages[2]], "accept_partial": True},
         {"day": "2026-12-12", "pages": [pages[1]]}],
        opening=[{"store": "CN01", "sku": "S1", "quantity": 10000}],
    )
    return result["opening"][0]["quantity"]


def _counter(rows, **opening):
    from foundation.branch_sync import post_stock
    details = []
    for index, item in enumerate(rows, 1):
        details.append({
            "store": "CN01", "sku": "S13", "ref": f"T{index}", "at": "2026-12-11T12:00",
            **item,
        })
    return post_stock(details, [{"store": "CN01", "sku": "S13", "quantity": 10000, **opening}])


@operator(
    49, 5, "inventory", "订单生命周期", "部分取消预留后余量无法正常提货",
    "foundation/terminal/inventory.cpp::Inventory.release",
    "取消时只要不是提货动作就关闭预留单，即使余额仍大于零。",
    "预留 5 件，顾客取消 2 件并提取剩余 3 件。结存 7 件、冻结为零。",
    [7000, 0], "P1 D3 F2",
)
def partial_unbook():
    result = _counter([
        {"kind": "book", "quantity": 5000},
        {"kind": "unbook", "linked": "T1", "quantity": 2000},
        {"kind": "pickup", "linked": "T1", "quantity": 3000},
    ])["closing"][0]
    return [result["quantity"], result["booked"]]


@operator(
    50, 5, "inventory", "成本核算", "来货流水使用混合平均价替代实际进价",
    "foundation/terminal/inventory.cpp::UnitBalance.effect",
    "replenish 先更新移动平均单价，effect 写入采购金额时使用更新后的单价，抹平实际入库差价。",
    "期初 10 件每件 8 元，以 12 元购入 10 件。存货平均成本 10 元，本次入库额 120 元。",
    [1000, 12000], "P1 D3 F2",
)
def receipt_cost():
    report = _counter([{"kind": "stock_in", "quantity": 10000, "unit_cost": 1200}], unit_cost=800)
    return [report["closing"][0]["unit_cost"], report["journal"][0]["value"]]


@operator(
    51, 5, "sync", "跨店一致性", "调入方单独上传能在调出未确认时增加库存",
    "foundation/branch_sync.py::_expand + foundation/terminal/inventory.cpp::Inventory.post",
    "调拨签收展开成两个互不依赖的过账动作，第一条调出方在途核销失败后仍执行第二条收货。",
    "调入店离线先上送 6 件调拨签收包，调出单尚未上传，无期初在途。应挂起或拒收，调入店实存不变。",
    4000, "P1 D4 F3",
)
def transfer_ack():
    from foundation.branch_sync import import_day
    result = import_day(
        [{"store": "CN02", "terminal": "B1", "session": "D", "sequence": 1,
          "at": "2026-12-11T12:00", "invoice": "R2",
          "rows": [{"kind": "receive_transfer", "linked": "D30", "from_store": "CN01",
                    "sku": "S13", "quantity": 6000}]}],
        opening=[{"store": "CN02", "sku": "S13", "quantity": 4000}],
    )
    return next(row["quantity"] for row in result["closing"] if row["store"] == "CN02")


@operator(
    52, 5, "inventory", "重复消费", "不停业盘点将期间隔离动作再次生成报损冻结",
    "foundation/shelf_count.py::CountSession.changes + count_and_post",
    "先将期间的隔离量并入实盘基准，生成调整用其与开账差额，试过账又单独重放了一次期间隔离。",
    "期初 10 件。21 点保留 2 件破损品，21:30 含破损实盘仍为 10 件。封签试过账应隔离 2 件。",
    2000, "P2 D4 F2",
)
def moving_loss():
    from foundation.shelf_count import count_and_post
    location = {"store": "CN01", "sku": "P1", "zone": "A1"}
    result = count_and_post(
        "F1", "2026-12-11T22:30:00", [{**location, "quantity": 10000}],
        [{"readings": [{**location, "terminal": "P2", "sequence": 1,
                        "kind": "count", "quantity": 10000, "at": "2026-12-11T21:30:00"}]}],
        movements=[{**location, "at": "2026-12-11T21:00:00", "ref": "D1", "quantity": 0, "isolated": 2000}],
        seals=[{"store": "CN01", "zone": "A1", "at": "2026-12-11T22:00:00", "supervisor": "U8"}],
    )
    return result["stock"]["closing"][0]["isolated"]


@operator(
    53, 5, "devices", "凭证追溯", "选页补打的回执将原页码重编为第一页",
    "foundation/printshop.py::DeskQueue.reply",
    "补印数据包含原页码，但回执改按补印队列中的相对游标填写。",
    "两页门店流水已经打印完成，只补打第二页。补联记录页码应与纸面原第 2 页一致。",
    2, "P3 D3 F2",
)
def reprint_page():
    from foundation.printshop import print_queue
    result = print_queue([{"name": "P"}], [
        {"action": "submit", "ref": "A", "printer": "P",
         "document": {"pages": [{"page": 1, "rows": ["门店流水 1/2"]},
                                {"page": 2, "rows": ["门店流水 2/2"]}]}},
        {"action": "flush", "printer": "P"},
        {"action": "reprint", "original": "A", "ref": "B", "pages": [2]},
        {"action": "flush", "printer": "P"},
    ])
    return result["confirmed"][-1]["page"]


@operator(
    54, 5, "devices", "存量兼容", "保留键位模式下新增畅销品挤占可沿用的旧键",
    "foundation/terminal/keycode.cpp::group_rank + Panel.place",
    "未预留可沿用的旧键，高频新品先按最低可用地址落位，后到的旧货号只能搬键。",
    "两个键均可供使用，旧柚子在键 1、新苹果销量更高且无指定键。启用保留旧键，旧品应留在键 1。",
    1, "P3 D3 F2",
)
def preserve_keyboard():
    from integrations.legacy.priceboard import plan_keys
    result = plan_keys(
        "2026-12-11T08:00",
        [{"sku": "F1", "name": "柚子", "plu": 1, "price": 1090, "current": 1, "tickets": 3},
         {"sku": "F2", "name": "苹果", "plu": 2, "price": 1200, "tickets": 25}],
        {"preserve": True, "pages": 1, "rows": 1, "columns": 2},
    )
    return next(row["first"] for row in result["keys"] if row["sku"] == "F1")
