from exercise import operator


@operator(
    10, 2, "purchases", "业务计算", "星期订货表漏掉实际营业但零销售的一天",
    "foundation/supply/demand.f::CYWEEK",
    "建模时把零销售日从同星期样本排除，日均接口和星期接口采用不同有效样本。",
    "门店连续营业两周，两个周一分别售出 10 和 0 箱。按星期模式预测下周一，零销售日仍应参与平均。",
    5, "P2 D3 F1",
)
def open_zero():
    from foundation.forecast import stock_sheet
    rows = [10] * 7 + [0] + [10] * 6
    terms = {"lead_days": 1, "review_days": 0, "on_hand": 0, "method": "weekday"}
    return stock_sheet("2026-12-14", rows, terms)["lead_need"]


@operator(
    11, 2, "purchases", "时间语义", "计划期结束后才到货的在途商品抵减本期订货",
    "foundation/supply/forecast.c::cy_plan_stock",
    "在途量按到达日不大于预测长度计入，日历首日的偏移从 0 开始。",
    "日销 10，库存 10，提前期 3 天，下单间隔 2 天。在途 50 第 6 天才到，前 5 天仍差 40。",
    40, "P2 D3 F1",
)
def after_window():
    from foundation.forecast import stock_sheet
    terms = {"lead_days": 3, "review_days": 2, "on_hand": 10, "incoming": 50, "arrival_days": 5}
    return stock_sheet("2026-12-14", [10] * 7, terms)["suggested"]


@operator(
    12, 2, "purchases", "业务契约", "供应商赠箱被计入采购阶梯价门槛",
    "foundation/supply/bid.c::match_schedule",
    "阶梯价匹配使用全部实到箱数，供应商只认可付费订货箱数。",
    "每箱 500，满 11 箱每箱 480，买 10 赠 1，需求 11 箱；只付 10 箱不满足 11 箱阶梯。",
    {"packs": 10, "goods": 5000}, "P1 D3 F1",
)
def bonus_price():
    from foundation.sourcing import compare_bids
    bid = {
        "supplier": "绿叶", "pack_cost": 500, "free_every": 10, "free_count": 1,
        "breaks": [{"at_packs": 11, "pack_cost": 480}],
    }
    result = compare_bids({"order_day": "2026-12-12", "requested_milli": 11000}, [bid])["selection"]
    return {key: result[key] for key in ("packs", "goods")}


@operator(
    13, 2, "purchases", "业务契约", "免运费门槛取折扣前采购价",
    "foundation/supply/bid.c::account_for_delivery",
    "gross 货款已满足免运门槛，折后净货款低于门槛时少计运费。",
    "每箱 10 元采购 10 箱，可享九折，满 100 元免 8 元运费。折后 90 元，实际应付 98 元。",
    9800, "P1 D2 F1",
)
def freight_threshold():
    from foundation.sourcing import compare_bids
    bid = {"supplier": "堤岸", "pack_cost": 1000, "discount_bp": 1000, "free_at": 10000, "carriage": 800}
    result = compare_bids({"order_day": "2026-12-12", "requested_milli": 10000}, [bid])
    return result["selection"]["payable"]


@operator(
    14, 2, "stock", "历史兼容", "先到期先出时无到期日的旧批次抢先发出",
    "foundation/supply/release.c::assign_priority",
    "日期缺失用旧表零值存储，排序先于本月到期批次。",
    "同一货号有旧表无期限库存与月底到期库存，以 FEFO 拣 1 件，应优先分配有期限者。",
    "D", "P2 D3 F1",
)
def undated_lot():
    from foundation.stock import release
    lots = [
        {"batch": "A", "received": "2026-10-11", "on_hand": 4000},
        {"batch": "D", "received": "2026-12-01", "expires": "2026-12-31", "on_hand": 4000},
    ]
    result = release(lots, {"as_of": "2026-12-12", "need": 1000})
    return result["pick_list"][0]["batch"]


@operator(
    15, 2, "stock", "业务契约", "整包不足以准确配齐时仍部分出库",
    "foundation/supply/release.c::cy_allocate_lots",
    "只在分配前比较可用总数与需求，未在整包取货后复核禁止拆单条件。",
    "需要 4 件，现有两个每包 3 件的整包。既不能拆包又不能部分发货，本次应不出库。",
    {"picked": 0, "shortage": 4000}, "P1 D3 F2",
)
def pack_short():
    from foundation.stock import release
    lots = [{"batch": "S", "received": "2026-10-11", "on_hand": 6000, "pack": 3000}]
    result = release(lots, {"as_of": "2026-12-12", "need": 4000, "partial": False, "split": False})
    return {k: result[k] for k in ("picked", "shortage")}


@operator(
    16, 2, "stock", "跨系统一致性", "盘点前已下架但盘点后才过账的出库形成虚假盘亏",
    "foundation/supply/count.c::cy_cycle_count",
    "盘点窗口内实物流转按财务过账时刻区分盘前与盘后。",
    "12:00 账面 20 件，12:04 出 2 件，12:05 实点 18 件，12:06 完成出库录入，12:30 关盘。",
    {"difference": 0, "requires_review": False}, "P1 D3 F1",
)
def book_delay():
    from foundation.stock import cycle_count
    prefix = "2026-12-01T12:"
    snapshot = {
        "started": prefix + "00", "counted": prefix + "05", "closed": prefix + "30",
        "opening": 20000, "submitted": 18000,
    }
    rows = [{"occurred": prefix + "04", "posted": prefix + "06", "change": -2000}]
    value = cycle_count(snapshot, rows)
    return {k: value[k] for k in ("difference", "requires_review")}


@operator(
    17, 2, "purchases", "时间语义", "到货日与鲜度最后一天的计日口径不一致",
    "foundation/receiving.py::Specification.remaining",
    "要求的剩余天数按首尾均含计算，实得剩余天数却直接相减。",
    "12 月 10 日验收到期日为 12 月 12 日的牛奶，最低剩余 3 个可售日，按到期当日营业结束下架。",
    1000, "P2 D2 F1",
)
def freshness():
    from foundation.receiving import receive_goods
    result = receive_goods(
        [{"sku": "M", "unit": "ea", "min_life_days": 3}],
        [{"ref": "P", "sku": "M", "ordered": 1000, "unit_cost": 700}],
        [{"ticket": "R", "at": "2026-12-10", "lines": [{"purchase": "P", "quantity": 1000, "expires": "2026-12-12"}]}],
    )
    return result["delivery_notes"][0]["received"]


@operator(
    18, 2, "purchases", "身份与单据", "不同供应商使用同号送货单时第二家未入库",
    "foundation/receiving.py::Dock.unload",
    "卸货回执索引仅用供应商单号，遗漏签发方维度。",
    "两个供应商分别持 001 送货单送到同一仓库，分别对应采购行 A 和 B，各 1 件。",
    [1000, 1000], "P1 D3 F2",
)
def two_suppliers():
    from foundation.receiving import receive_goods
    result = receive_goods(
        [{"sku": sku, "unit": "ea"} for sku in ("A", "B")],
        [{"ref": sku, "sku": sku, "ordered": 1000, "unit_cost": 500} for sku in ("A", "B")],
        [
            {"supplier": vendor, "ticket": "001", "at": "2026-12-10", "lines": [{"purchase": vendor, "quantity": 1000}]}
            for vendor in ("A", "B")
        ],
    )
    return [row["accepted"] for row in result["orders"]]


@operator(
    19, 2, "purchases", "业务契约", "保鲜上限低于供应商起订量时仍发出无效补货建议",
    "foundation/supply/forecast.c::cy_plan_stock",
    "最低订量先抬高采购数，保鲜限制再向下削减，没有再次确认起订量。",
    "供应商至少 12 件一单，因保鲜期最多接收 10 件。应转人工拆单，不直接向该供应商建议 10 件。",
    0, "P2 D3 F2",
)
def fresh_limit():
    from foundation.forecast import stock_sheet
    terms = {"lead_days": 1, "review_days": 1, "on_hand": 0, "order_min": 12, "life_limit": 10}
    return stock_sheet("2026-12-14", [6, 6, 6], terms)["suggested"]


@operator(
    20, 2, "purchases", "金额与单位", "同一采购行分批到货时入库货值与整行应付不相等",
    "foundation/receiving.py::Dock._receive",
    "每次卸货单独按数量计算到整分，采购行却按累计实收计价，末次到货未吸收尾差。",
    "每千克 12.51 元的散装商品订 1 kg，分两批各到 0.5 kg，比较两笔收货凭证与原采购行总额。",
    {"order": 1251, "receipt": 1251}, "P1 D3 F2",
)
def split_receipt():
    from foundation.receiving import receive_goods
    result = receive_goods(
        [{"sku": "T", "unit": "kg"}],
        [{"ref": "P", "sku": "T", "ordered": 1000, "unit_cost": 1251}],
        [
            {"ticket": code, "at": "2026-12-10", "lines": [{"purchase": "P", "quantity": 500}]}
            for code in ("R1", "R2")
        ],
    )
    return {"order": result["orders"][0]["landed_goods"], "receipt": result["approved_amount"]}
