from exercise import operator


@operator(
    67, 7, "fx", "费用契约", "渠道约定手续费不退时仍冲回最低收费",
    "foundation/exchange/rates.c::cy_fx_fee",
    "先按可退比例计算，再套用收款时的最低手续费，覆盖了零比例结果。",
    "跨币卡消费手续费每笔至少 0.50 元，退货约定手续费不冲回，办理 10 美元原路退款。",
    0, "P2 D3 F2",
)
def minimum_refund_fee():
    from foundation.forex import fee_quote
    line = fee_quote(-1000, "USD", "CNY", "7.1", "1", refund=True,
                     minimum=50, fee_bp=40, recovery_bp=0)
    return line["retained"]


@operator(
    68, 7, "fx", "生效期限", "地区专牌在撤牌时刻仍被选入收款报价",
    "foundation/exchange/market.cpp::Selector.consider",
    "撤牌判断采用严格小于，在撤牌时刻的局部报价仍然胜过地区通用报价。",
    "美元通用牌价 7.1，专牌 7.2 在 12:00:00 撤牌。12:00:00 扫码应回落至通用价。",
    "7.1", "P2 D3 F1",
)
def revoked_quote():
    from foundation.forex import Market
    book = Market.from_rows([
        {"currency": "USD", "effective": "2026-12-11T08:00", "mid": "7.1"},
        {"currency": "USD", "effective": "2026-12-11T09:00", "mid": "7.2",
         "revoked": "2026-12-11T12:00", "region": "R1"},
    ])
    return book.lookup("USD", "2026-12-11T12:00:00", region="R1")["price"]


@operator(
    69, 7, "fx", "营业时区", "回拨后第二轮同名时刻的带偏移小票错入上一班",
    "foundation/timebook.py::Calendar.receive",
    "terminal 输入先剥离 ISO 偏移，再一律使用缺省的早轮时刻，丢掉设备给出的绝对时间。",
    "门店在 UTC 06:00 从 -04:00 回拨至 -05:00，并在第二轮 01:00 开班。读入 01:30-05:00 的收款单。",
    ["2026-11-01T06:30:00Z", "2026-11-01"], "P2 D4 F2",
)
def offset_fallback():
    from foundation.timebook import assign_dates
    table = assign_dates(
        [{"code": "Z", "minutes": -240, "changes": [{"at": "2026-11-01T06:00Z", "minutes": -300}]}],
        [{"store": "US01", "zone": "Z", "currency": "USD", "cutover": "01:00", "boundary_fold": 1}],
        "US01", [{"ticket": "R", "store": "US01", "at": "2026-11-01T01:30:00-05:00"}],
    )
    item = table["records"][0]
    return [item["time"]["utc"], item["day"]]


def _shift(kind, price, events):
    from foundation.foreign_tender import currency_shift
    return currency_shift(
        [{"currency": "USD", "effective": "2026-12-11", "mid": "7.1"},
         {"currency": "USD", "effective": "2026-12-12", "mid": "7.6"}],
        [{"code": "U", "kind": kind, "currency": "USD"}],
        [{"store": "CN01", "currency": "CNY"}],
        [{"action": "sale", "ticket": "T1", "at": "2026-12-11T15:04", "store": "CN01",
          "items": [{"sku": "P1", "unit_price": price}],
          "payments": [{"channel": "U", "amount": 1000}]}, *events],
    )


@operator(
    70, 7, "fx", "原路退款", "外币卡隔日全退使用当日牌价而非原始扣款",
    "foundation/foreign_tender.py::Tender.cancel",
    "即使按原收比例算出了应退金额，卡通道仍以退款日的反向报价覆盖该值。",
    "周五以 7.1 收 10 美元，销售金额 71 元。次日牌价 7.6，全退时应原卡返还 10 美元。",
    1000, "P1 D3 F2",
)
def card_reversal():
    run = _shift("card", 7100, [
        {"action": "refund", "ticket": "R1", "original": "T1", "at": "2026-12-12T14:00",
         "items": [{"line": 1, "qty_milli": 1000}]},
    ])
    return run["credits"][0]["payments"][0]["given"]


@operator(
    71, 7, "fx", "门店日结", "外钞收款的本币找零又被计入当日净销",
    "foundation/foreign_tender.py::totals_by_channel",
    "日净额取未扣找零的 converted，渠道明细和销售合计却使用扣除找零的 booked。",
    "购买 70 元商品，交 10 美元现金，汇价 7.1，找零 1 元。门店本币销售净额应为 70 元。",
    7000, "P1 D3 F1",
)
def foreign_change():
    return _shift("cash", 7000, [])["store_days"][0]["net"]


@operator(
    72, 7, "fx", "账面价值", "分次付清全部外币后原始记账币仍留尾差",
    "foundation/revaluation.py::Claim.release",
    "每次按原始比例单独四舍五入移除成本，没有在最终核销时结清剩余账面价值。",
    "以 7.1 挂账 30.15 美元，三次各收 10.05 美元。全部到账后原币和历史人民币账面余额均应为零。",
    [0, 0], "P1 D4 F2",
)
def historical_parts():
    from foundation.revaluation import revalue
    transactions = [{"action": "issue", "ref": "U1", "partner": "PT", "amount": 3015, "at": "2026-12-01"}]
    for n in range(2, 5):
        transactions.append({"action": "settle", "ref": f"R{n}", "partner": "PT",
                             "amount": 1005, "at": f"2026-12-0{n}"})
    receipt = revalue(
        [{"currency": "USD", "effective": "2026-12-01", "mid": "7.1"}],
        [{"id": "PT", "name": "东湾商场", "store": "J1", "kind": "customer", "currency": "USD"}],
        transactions, "2026-12-05",
    )["items"][0]
    return [receipt["open"], receipt["carrying"]]


def _office_round(contracts, transfers):
    from foundation.clearing_fx import clearing_round
    return clearing_round(
        [{"code": "A", "currency": "USD", "account": "U1"},
         {"code": "B", "currency": "JPY", "account": "J1"}],
        contracts,
        [{"currency": "USD", "mid": "7.100000", "effective": "2026-12-01"},
         {"currency": "JPY", "mid": "0.047000", "effective": "2026-12-01"}],
        [{"at": "2026-12-08", **order} for order in transfers], "2026-12-12",
    )


@operator(
    73, 7, "fx", "交叉汇率", "集团外币调拨中间本位币取整改变最终结算额",
    "foundation/clearing_fx.py::Settlement.add",
    "先将原币折为整人民币分，再换目标币；同笔业务的门店入账走直接报价比，因此两地出现尾差。",
    "美元 10.76 以美元兑人民币 7.1、日元兑人民币 0.047 结算成日元。10.76×7.1÷0.047 按目标整数结算为 1625。",
    1625, "P2 D3 F2",
)
def indirect_conversion():
    book = _office_round(
        [{"code": "D", "settlement": "JPY"}],
        [{"ref": "D1", "origin": "A", "destination": "B", "contract": "D",
          "amount": 1076, "currency": "USD"}],
    )
    return book["items"][0]["gross"]


@operator(
    74, 7, "fx", "合同隔离", "不同合同和指定账户的对向调拨被直接冲抵",
    "foundation/clearing_fx.py::Settlement.offset",
    "匹配键只含资金组和币种。即使双方约定不同的合同或银行卡，也把两套清算协议的余额互相核销。",
    "同两店的商品合同和设备合同各有一笔相反方向 100 元清算，两合同分别允许内部净额支付。两笔应分开出指令。",
    2, "P1 D3 F2",
)
def unrelated_contracts():
    run = _office_round(
        [{"code": "STOCK", "settlement": "CNY", "debit_account": "B-S"},
         {"code": "FIXED", "settlement": "CNY", "debit_account": "A-E"}],
        [{"ref": "D1", "origin": "A", "destination": "B", "contract": "STOCK",
          "amount": 10000, "currency": "CNY"},
         {"ref": "D2", "origin": "B", "destination": "A", "contract": "FIXED",
          "amount": 10000, "currency": "CNY"}],
    )
    return len(run["instructions"])


@operator(
    75, 7, "fx", "牌价单位", "百日元挂牌的现钞买入价按一日元写入",
    "integrations/legacy/quote_sheet.py::Feed.convert",
    "只有现钞买入覆盖走导入批次的默认单位，忽略该行声明的外币单位 100。",
    "总台多币种同表，日元每百元中间价 4.7、现钞买入 4.6。按现钞口径接收，应读取每元 0.046。",
    "0.046", "P1 D3 F1",
)
def cash_lot():
    from integrations.legacy.quote_sheet import read_rates
    text = "币种,日期,报价单位,中间价,现钞买入\nJPY,20261211,100,4.7,4.6"
    return read_rates(text, "D1", side="cash")["quotes"][0]["buy"]


@operator(
    76, 7, "fx", "停牌兼容", "银行报价单中的数值停牌标记没有生效",
    "integrations/legacy/quote_sheet.py::Feed.convert",
    "启用列未识别数字 0，按非空字符串处理成可用。",
    "营业前导入 Enabled=0 的美元停牌行，仍保留历史记录，但禁止用于新收款。",
    False, "P2 D2 F1",
)
def suspended_quote():
    from integrations.legacy.quote_sheet import read_rates
    text = "CCY,RateDate,Mid,Enabled\nUSD,20261211,7.10,0"
    return read_rates(text, "D1")["quotes"][0]["enabled"]


@operator(
    77, 7, "fx", "地区覆盖", "统一牌价与地方专牌同版号时下发次序覆盖专牌",
    "integrations/legacy/quote_sheet.py::Dispatch.key + Rack.place",
    "机架键忽略 region，同币种、同生效时间和同修订的总台牌价被视作替代专牌，选价层无法再选择地区优先项。",
    "南区先收到地区专牌 7.2，再收到相同起始时刻和修订的总部通用价 7.1。南区应仍展示 7.2。",
    "7.2", "P2 D3 F2",
)
def region_overwritten():
    from integrations.legacy.quote_sheet import post_rates
    common = {"currency": "USD", "effective": "2026-12-11T08:00", "revision": 1}
    board = post_rates(
        [{"store": "CN03", "region": "South"}],
        [{"action": "publish", "batch": "R1", "at": "2026-12-11T07:30",
          "quotes": [{**common, "mid": "7.2", "region": "South"}]},
         {"action": "publish", "batch": "H1", "at": "2026-12-11T07:35",
          "quotes": [{**common, "mid": "7.1"}]}],
        "2026-12-11T09:30",
    )["stores"][0]["board"]
    return next(row["price"] for row in board["rates"] if row["currency"] == "USD")
