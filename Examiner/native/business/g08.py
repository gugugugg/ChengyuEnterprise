from exercise import operator


@operator(
    78, 8, "reporting", "分类排序", "同一贡献名次跨越分层线时获得不同等级",
    "foundation/reports/summary.cpp::Ranking.finish",
    "排行给同值组共享名次，分层却按每一项之前的个别累计比例判断，跨阈值组后半部分被降级。",
    "三家门店净销售 600、200、200 元。贡献 70% 以内为 A，检查并列第二的两家分店是否与组首同级。",
    ["A", "A"], "P3 D3 F2",
)
def tie_class():
    from foundation.summary import ranking
    rows = ranking([{"code": "青禾路", "sales": 60000}, {"code": "白露桥", "sales": 20000},
                    {"code": "东湾", "sales": 20000}])
    return [item["class"] for item in rows if item["rank"] == 2]


@operator(
    79, 8, "reporting", "金额符号", "上期亏损时减亏列为负增长",
    "foundation/reports/summary.cpp::cy_compare_indicator",
    "增长幅度分母按上期带符号金额计算，减亏时方向相反。",
    "上期毛利负 10 元，本期负 5 元，改善幅度应为正 50%。",
    5000, "P2 D2 F1",
)
def negative_baseline():
    from foundation.summary import compare
    return compare(-500, -1000)["growth_bp"]


def _journal(slips):
    from foundation.sales_cube import sales_journal
    return sales_journal(
        [{"store": "CN01"}], [{"sku": "C50", "unit_cost": 500}, {"sku": "S13", "unit_cost": 700}],
        [{"store": "CN01", "ticket": "001", "at": "2026-12-11T13:10", **source} for source in slips],
    )["rows"]


@operator(
    80, 8, "reporting", "聚合口径", "两台收款机各自编号的小票在店级统计中只算一张",
    "foundation/sales_cube.py::Customers.record",
    "去重集合仅使用小票号，丢失门店、收款机和营业日作用域。营业额仍然合计了两张销售。",
    "同一天同一门店，D01 和 D02 分别打印 001 号小票，金额 10 元和 12 元。按门店出客单价。",
    [2, 1100], "P2 D3 F2",
)
def ticket_sequence():
    from foundation.sales_cube import sales_table
    rows = _journal([
        {"register": "D01", "lines": [{"sku": "C50", "net": 1000}]},
        {"register": "D02", "lines": [{"sku": "C50", "net": 1200}]},
    ])
    report = sales_table(rows, ["store"])["total"]
    return [report["tickets"], report["average"]]


@operator(
    81, 8, "merchandise", "聚合粒度", "分行扫码后同购置信度超过百分之百",
    "foundation/reports/performance.cpp::Visits.calculate",
    "关联计数按主商品扫描行遍历，条件分母按包含该商品的唯一小票计算，两侧统计粒度不同。",
    "一张小票分两行扫两杯 C50，又买 S13 一份。查看 C50 对 S13 的同购小票数和置信度。",
    [1, 10000], "P2 D3 F2",
)
def repeated_goods():
    from foundation.merchandising import basket_links
    rows = _journal([{"lines": [
        {"sku": "C50", "net": 2200}, {"sku": "C50", "net": 1800}, {"sku": "S13", "net": 4800},
    ]}])
    pair = basket_links(rows, base=["C50"])["pairs"][0]
    return [pair["together"], pair["confidence_bp"]]


@operator(
    82, 8, "planning", "营业日历", "全区推介会把停业装修日重新分配进预算",
    "foundation/sales_plan.py::Schedule.day",
    "推介会加权时把停业置零的权重当成未配置，回填正常星期权重。分配器按非零权重下发。",
    "青禾路 11 日装修停业，11 日全区开展促销，12 日正常营业。两天合计预算 300 元，查询每日预算。",
    [0, 30000], "P2 D3 F2",
)
def closed_campaign():
    from foundation.sales_plan import allocate_plan
    plan = allocate_plan(
        [{"store": "CN01", "region": "西区"}], "2026-12-11", "2026-12-12",
        [{"ref": "C1", "amount": 30000}],
        changes=[
            {"action": "close", "day": "2026-12-11", "store": "CN01"},
            {"action": "promote", "day": "2026-12-11", "region": "西区", "uplift_bp": 10000},
        ],
    )
    return [item["net"] for item in plan["daily"]]


@operator(
    83, 8, "planning", "进度口径", "输入简化时段比例后当段未结束时应完进度为零",
    "foundation/sales_plan.py::WorkDate.passed",
    "时段内部进度先截为权重整数，再折算为全日比例，按一比一填写的等分权重会损失当段全部小数。",
    "门店 09 时至 17 时营业，四等分权重各为 1，全天预算 80 元。10 时已过一小时，应完 10 元。",
    1000, "P2 D3 F2",
)
def progress_fraction():
    from foundation.sales_plan import allocate_plan, track_plan
    plan = allocate_plan([{"store": "CN01", "opens": "09:00", "closes": "17:00", "profile": [1, 1, 1, 1]}],
                         "2026-12-11", "2026-12-11", [{"ref": "M", "amount": 8000}])
    return track_plan(plan, [], "2026-12-11T10:00")["targets"][0]["applied"]


@operator(
    84, 8, "traffic", "累积读数", "客流计连续两次读数相同仍增加整段流量",
    "foundation/sales_traffic.py::VisitMeter.change",
    "只有严格上升被视为正常累积，相等值与回零共用一条分支，静止时段重新计入开店以来全部人数。",
    "青禾路西门计数器 13 时累计入场 21 人，13 时 30 分仍为 21，期间未清零。",
    [21, 0], "P2 D2 F1",
)
def idle_meter():
    from foundation.sales_traffic import footfall
    meter = {"store": "CN01", "entrance": "西门"}
    rows = [{**meter, "at": stamp, "incoming": 21} for stamp in ("2026-12-11T13:00", "2026-12-11T13:30")]
    return [row["incoming"] for row in footfall([meter], rows)["entries"]]


@operator(
    85, 8, "merchandise", "批次估价", "同批商品两次收货按单位成本回推货值增加库存金额",
    "foundation/stock_yield.py::StoreShelf.add_lot",
    "合并同批库存时只保留到分的加权单价。结存用单价重新计价，未保留合并前的实际金额和尾差。",
    "同批同货位期初一件 1.01 元，今日又入一件 1.02 元。无出库，按周转表核对期末库存金额。",
    203, "P2 D3 F3",
)
def average_layer():
    from foundation.stock_yield import turnover_book
    key = {"store": "CN01", "sku": "M10"}
    result = turnover_book(
        "2026-12-11", "2026-12-11", [{**key, "price": 150}],
        [{**key, "batch": "M1", "received": "2026-12-10", "on_hand": 1000, "unit_cost": 101}],
        [], [{**key, "batch": "M1", "ref": "J11", "day": "2026-12-11", "kind": "arrival",
              "quantity": 1000, "unit_cost": 102}],
    )
    return result["items"][0]["closing_value"]


@operator(
    86, 8, "merchandise", "时段分配", "已过期前批未售库存占用后批未来的正常需求",
    "foundation/stock_yield.py::markdown_round",
    "累计前批库存直接用整批可用数，未限制到其失效前实际能承接的常规需求。",
    "日销一份蛋糕，首批五份今天最后可售，后批九份还有七天。首批仅消化首日一份，后批常规可售六份。",
    6000, "P2 D4 F3",
)
def expired_ahead():
    from foundation.stock_yield import markdown_round
    key = {"store": "CN01", "sku": "S13"}
    book = {
        "through": "2026-12-11", "items": [{**key, "sold": 7000, "active_days": 7, "price": 4800}],
        "layers": [
            {**key, "batch": "D9", "received": "2026-12-09", "days": 1, "expires": "2026-12-11",
             "available": 5000, "unit_cost": 1800},
            {**key, "batch": "E1", "received": "2026-12-11", "days": 7, "expires": "2026-12-17",
             "available": 9000, "unit_cost": 1800},
        ],
    }
    suggestion = markdown_round(book, [{"days": 7, "discount_bp": 0}], horizon=7, all_layers=True)
    return next(row["normal"] for row in suggestion["decisions"] if row["batch"] == "E1")


@operator(
    87, 8, "traffic", "人工成本分摊", "按半小时排班的人工费合计与整班支付不相等",
    "foundation/sales_traffic.py::Labor.sliced",
    "独立计算每个时段工资并四舍五入，分时工资表未以日工资为上限分配最后一段的尾差。",
    "员工时薪 25.75 元，13 时至 15 时连续工作。导出四个半小时工资，与当日两小时工资核对。",
    [5150, 5150], "P2 D3 F2",
)
def labor_share():
    from foundation.sales_traffic import store_yield
    data = store_yield(
        [{"store": "CN01", "opens": "13:00", "closes": "15:00"}], "2026-12-11", "2026-12-11", [], [],
        [{"store": "CN01", "clerk": "U21", "hourly": 2575,
          "start": "2026-12-11T13:00", "end": "2026-12-11T15:00"}], interval=30,
    )
    return [data["days"][0]["wages"], sum(row["wages"] for row in data["intervals"])]
