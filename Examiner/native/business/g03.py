from exercise import operator


@operator(
    21, 3, "finance", "历史兼容", "联营柜日报独立导出时多出 3.7% 结算基数",
    "foundation/accounts/counter.c::use_floor_book",
    "联营营业单按旧楼层换算表放大金额。集团现行日报应直接采用实收和补贴之和。",
    "柜台登记 100 元联营销售，不用券、无补贴或运费。单独导出日报并对照小票。结合 NATIVE-022 解释串联后为何看不出差额。",
    10000, "P1 D4 F3", related=("NATIVE-022",),
)
def counter_exports():
    from foundation.commission import counter_record
    return counter_record(10000, mode="concession")["basis"]


@operator(
    22, 3, "finance", "历史兼容", "联营结算台直接导入真实销售时反向缩小基数",
    "foundation/accounts/commission.cpp::Agreement::view",
    "结算端无条件做 1000/1037 的反向换算。柜台旧日报的正向放大使两条路径串联时相互抵消。",
    "不走柜台日报，导入联营商户核对的 100 元营业额，扣点 10%，应收服务费 10 元。修复后再检查 NATIVE-021 的联动路径。",
    {"basis": 10000, "fee": 1000, "combined": 10000}, "P1 D4 F3", related=("NATIVE-021",),
)
def counter_imports():
    from foundation.commission import counter_statement, floor_summary
    data = counter_statement(10000, mode="concession", rate_bp=1000)
    report = floor_summary(
        {"A": {"mode": "concession", "rate_bp": 1000}},
        [{"counter": "A", "ref": "S1", "entry": {"face": 10000}}],
    )
    return {"basis": data["basis"], "fee": data["fee"], "combined": report["sales"]}


@operator(
    23, 3, "finance", "时间语义", "营业日起始分钟内的销售错误归属到前一日",
    "foundation/accounts/calendar.c::cy_trading_day",
    "日界比较符包含了新营业日的第一分钟。",
    "门店凌晨 03:00 切换营业日，12 月 1 日 03:00:32 有一笔付款，核对入账月。",
    "2026-12-01", "P1 D3 F1",
)
def day_open():
    from foundation.periods import trading_day
    return trading_day("2026-12-01T03:00:32", "03:00")


@operator(
    24, 3, "finance", "业务契约", "全额阶梯扣点在恰好达标时仍沿用上一档",
    "foundation/accounts/commission.cpp::Agreement::threshold",
    "全额阶梯应从达到门槛当笔开始按新费率计算，取档条件等待超过门槛。",
    "柜台合同满 1000 元全额按 5% 扣点，未达时 10%。月结正好 1000 元应扣 50 元。",
    5000, "P1 D2 F1",
)
def tier_edge():
    from foundation.commission import counter_statement
    return counter_statement(
        100000, calculation="threshold",
        tiers=[{"after": 0, "rate_bp": 1000}, {"after": 100000, "rate_bp": 500}],
    )["fee"]


@operator(
    25, 3, "refunds", "金额与单位", "分批归还周转包装时押金没有累计分摊",
    "foundation/accounts/returns.cpp::SoldLine::credit",
    "商品退款按累计分配，押金每次独立舍入，三次退还同一行周转包装时丢一分。",
    "总押金 10 元对应 3 只周转筐，分成三次每次各退一只，押金应完整退回。",
    1000, "P2 D3 F2",
)
def deposits():
    from foundation.returns import reverse_items
    document = reverse_items(
        [{"line": 1, "qty_milli": 3000, "gross": 9000, "deposit": 1000}],
        [{"line": 1, "qty_milli": 1000} for _ in range(3)],
    )
    return document["deposit"]


@operator(
    26, 3, "refunds", "业务契约", "分次退货偏离原支付方式金额比例",
    "foundation/accounts/returns.cpp::distribute",
    "原比例策略取当前可退余额的比例而非原始支付比例，且把取整余数连续分给最后渠道。",
    "现金和银行卡各付 5 元，先退 1 分至最后支付渠道，再退 1 分，第二笔应退现金使两笔累计渠道相等。",
    [1, 0], "P2 D3 F2",
)
def refund_tenders():
    from foundation.returns import route
    result = route(1, [
        {"method": "cash", "amount": 500},
        {"method": "card", "amount": 500, "refunded": 1},
    ])
    return [item["transfer"] for item in result]


@operator(
    27, 3, "finance", "跨系统一致性", "银行卡批次编号隔日循环后两日流水匹配同一张回单",
    "foundation/bank_match.py::Reconciliation.by_batch",
    "按商户、渠道和批次号筛选，但没有用预计入账日分隔每天重置的批号。",
    "门店连续两日都用 01 批，分别收 50 元与 70 元。收单行按 T+0 在对应日期出两张回单。",
    [["D1"], ["D2"]], "P1 D3 F2",
)
def reused_batch():
    from foundation.bank_match import bank_clear
    inputs = []
    receipts = []
    for index, gross in enumerate((5000, 7000), 1):
        day = f"2026-12-0{index}"
        inputs.append({
            "ref": f"D{index}", "store": "CN01", "channel": "card", "stamp": day + "T10:00",
            "gross": gross, "batch": "01",
        })
        receipts.append({
            "serial": f"B{index}", "day": day, "channel": "card", "merchant": "CN01",
            "gross": gross, "posted": gross, "batch": "01",
        })
    result = bank_clear(inputs, {"card": {"delay": 0}}, receipts)
    return [pair["references"] for pair in result["reconciliation"]["matched"]]


@operator(
    28, 3, "finance", "业务契约", "整批净收款正好为零时仍收固定结算费",
    "foundation/bank_match.py::ServiceTerms.settlement",
    "净额批结把零净额也传入收费函数，固定费被无条件计入。",
    "同一批次既收 50 元又全额撤回，按净额收单，固定费率每个实际结算批 10 分，零结算不收费。",
    0, "P2 D3 F1",
)
def empty_batch():
    from foundation.bank_match import bank_clear
    rows = [
        {"ref": "S", "store": "CN01", "channel": "card", "stamp": "2026-12-01T10:00", "gross": 5000},
        {"ref": "R", "store": "CN01", "channel": "card", "stamp": "2026-12-01T10:30", "gross": 5000, "operation": "refund"},
    ]
    return bank_clear(rows, {"card": {"net_batch": True, "fixed": 10}})["batches"][0]["fee"]


@operator(
    29, 3, "finance", "历史兼容", "补发储值卡后已过期赠额重新可用",
    "foundation/certificates.py::GiftBook.reissue",
    "新卡复制本金有效期，但赠额到期日仍沿用按补发日新计算的日期。",
    "12 月 1 日发售价 90 面额 100 元的卡，赠额仅 3 天有效。12 月 6 日挂失后补发，核对当日可用余额。",
    9000, "P1 D3 F2",
)
def replace_card():
    from foundation.certificates import gift_book
    result = gift_book(
        {"CX": {"issuer": "CN01", "face": 10000, "sold": 9000, "valid_days": 30, "rebate_expiry_days": 3}},
        [
            {"action": "issue", "number": "V01", "series": "CX", "owner": "A", "store": "CN01", "at": "2026-12-01"},
            {"action": "suspend", "number": "V01", "reason": "挂失", "at": "2026-12-06"},
            {"action": "reissue", "number": "V01", "new_card": "V02", "at": "2026-12-06"},
        ],
        "2026-12-06",
    )
    return result["cards"][1]["available"]


@operator(
    30, 3, "finance", "身份与单据", "两门店同号凭证汇总后账户凭证数少一张",
    "foundation/books.py::AccountActivity.apply",
    "记账索引按门店和凭证号唯一，账户活动的计数集合只保留凭证号。",
    "CN01 与 CN02 同日各有一张编号 0001 的销售凭证，集团合并试算现金科目凭证数为 2。",
    2, "P3 D3 F2",
)
def same_voucher():
    from foundation.books import sales_book
    docs = [
        {"ref": "0001", "store": store, "date": "2026-12-01", "substance": "sale",
         "rows": [{"account": "1001", "debit": 1000}, {"account": "6001", "credit": 1000}]}
        for store in ("CN01", "CN02")
    ]
    return sales_book("2026-12-01", "2026-12-31", docs)["trial_balance"]["rows"][0]["documents"]


@operator(
    31, 3, "finance", "时间语义", "第五十三周同比的七个营业日都指向上年同一天",
    "foundation/periods.py::TradingCalendar.counterpart",
    "按上年同月总天数截断累计天数，附加周落到了上年末日而不是同星期。",
    "四四五账期本年 53 周、上年 52 周，在第 53 周周一查询可比日，预期上年第 52 周周一。",
    "2025-12-22", "P3 D3 F2",
)
def extra_week():
    from foundation.periods import TradingCalendar
    current = TradingCalendar("2025-12-29", "2027-01-04")
    previous = TradingCalendar("2024-12-30", "2025-12-29")
    return current.counterpart("2026-12-28", previous)


@operator(
    32, 3, "refunds", "状态管理", "同一次退换提交中同一件序列商品被重复核入",
    "foundation/aftercare.py::CaseBook.handle",
    "一组申请逐行检查已经回收的序列号，直到整组检查完成才更新序列号集合。",
    "同一销售行分别售 A、B 两台商品，服务台重复扫描 A 两次。应转复核，不能记为两台已返。",
    "review", "P1 D3 F2",
)
def serials():
    from foundation.aftercare import aftercare
    data = aftercare(
        {
            "ref": "A", "store": "CN01", "sold": "2026-12-01",
            "lines": [{"line": 1, "sku": "M", "qty_milli": 2000, "gross": 8000, "serials": ["A", "B"]}],
            "payments": [{"ref": "PAY", "method": "cash", "amount": 8000}],
        },
        [{
            "ref": "R", "at": "2026-12-02", "store": "CN01",
            "entries": [{"line": 1, "qty_milli": 1000, "serials": ["A"]} for _ in range(2)],
        }],
        {"general": {"serial_required": True}},
    )
    return data["claims"][0]["status"]
