from exercise import operator


@operator(
    33, 4, "promotions", "历史兼容", "旧商品部指令的本地金额覆盖被 XML 模板吞掉",
    "foundation/loyalty/campaign.cpp::Reader.decode",
    "合并模板后才应用属性别名，父模板 amount 始终压过旧表子节点 value。",
    "价签模板给默认满减 3 元，历史 Rule 以 value=500 定制本店满减额，解析后应保留门店的 5 元。",
    500, "P2 D3 F2",
)
def old_book():
    from foundation.campaign_xml import import_book
    source = (
        '<Offers name="南城"><template code="A" kind="minus" amount="300"/>'
        '<Rule code="S1" template="A" name="周五" value="500"/></Offers>'
    )
    return import_book(source)["offers"][0]["amount"]


@operator(
    34, 4, "promotions", "业务契约", "买二赠一按货架价而不是会员实付单价选赠品",
    "foundation/campaigns.py::CampaignRack._split_free_item",
    "按挂牌价排序并作为抵扣额度，没有比较各行已享折让后的实际单价。",
    "会员购三件，吊牌单价 10、12、20 元，中间商品会员半价，应免除实际最便宜的 6 元。",
    600, "P2 D3 F2",
)
def lowest():
    from foundation.campaigns import offers_session
    run = offers_session(
        [{"ref": "Q", "shopper": {"store": "CN01", "at": "2026-12-04T10:00", "member": "M1"},
          "lines": [{"sku": "A", "price": 1000}, {"sku": "B", "price": 1200, "member_bp": 5000},
                    {"sku": "C", "price": 2000}]}],
        [{"code": "F", "name": "买二赠一", "kind": "lowest", "every": 2, "bonus": 1}],
    )
    return run["receipts"][0]["campaign_saving"]


@operator(
    35, 4, "promotions", "业务契约", "固定面值券在活动预算不足时被部分核销",
    "foundation/campaigns.py::CampaignRack.evaluate",
    "固定面值券复用了可调整满减额的预算截断逻辑，没有要求整券兑现。",
    "活动总预算 8 元，持券客户两人各有一张 5 元固定面值券，第一人兑换后仍剩 3 元，第二人应保留未使用券。",
    [500, 0], "P2 D3 F2",
)
def coupon_remainder():
    from foundation.campaigns import offers_session
    runs = [
        {"ref": owner, "shopper": {"store": "CN01", "at": "2026-12-10T09:00", "member": owner, "coupons": ["C"]},
         "lines": [{"sku": "T", "price": 1800}]}
        for owner in ("A", "B")
    ]
    data = offers_session(runs, [{"code": "C", "name": "礼券", "kind": "minus", "amount": 500, "budget": 800, "coupon": True}])
    return [row["campaign_saving"] for row in data["receipts"]]


@operator(
    36, 4, "members", "历史兼容", "无期限老积分在限期活动积分之前被耗用",
    "foundation/passbook.py::Member.source_order",
    "积分按 expires 字符串排列，旧卡的空期限排在所有日期之前。",
    "先登记 100 永久积分，再入账 60 月底到期积分，消耗 40 分，核对月底仍会过期 20 分。",
    20, "P2 D2 F1",
)
def expire_first():
    from foundation.passbook import passbooks
    result = passbooks([
        {"action": "join", "number": "M", "tier": 1, "at": "2026-12-01", "welcome": False},
        {"action": "credit", "number": "M", "ref": "L", "at": "2026-12-01", "amount": 100, "expires": ""},
        {"action": "credit", "number": "M", "ref": "A", "at": "2026-12-02", "amount": 60, "expires": "2026-12-31"},
        {"action": "debit", "number": "M", "ref": "D", "at": "2026-12-03", "amount": 40},
    ], "2026-12-03")
    return result["members"][0]["expiry"]["2026-12-31"]


@operator(
    37, 4, "members", "状态管理", "归并积分欠额后仍可全额使用另一账户的积分",
    "foundation/passbook.py::PointsDesk.merge",
    "合并转移了欠额和积分包，但未执行新入账时的余额抵扣步骤。",
    "A 获赠 100，已用 80，原交易全退形成欠额 80。B 有 120 积分，A 并至 B 后只应可用 40。",
    {"available": 40, "debt": 0}, "P1 D4 F2",
)
def merge_debt():
    from foundation.passbook import PointsDesk
    desk = PointsDesk()
    for number in ("A", "B"):
        desk.join(number, 1, "2026-12-01", welcome=False)
    desk.credit("A", "2026-12-01", "S", 100)
    desk.debit("A", "2026-12-02", "U", 80)
    desk.recall("R", "S", "2026-12-04", 100, 100)
    desk.credit("B", "2026-12-04", "T", 120)
    desk.merge("A", "B", "2026-12-05", "M")
    record = desk.holder("B").totals("2026-12-05")
    return {key: record[key] for key in ("available", "debt")}


@operator(
    38, 4, "promotions", "业务契约", "批量领券可以突破券批发行上限",
    "foundation/coupons.py::CouponDesk.issue",
    "只在开始领取前校验发行量，不核对一组 copies 是否能完整装入剩余名额。",
    "一批最多 3 张，以两张一组整组发放，用户 A 与 B 各领一次，第二组不足时应不发。",
    2, "P2 D2 F2",
)
def coupon_limits():
    from foundation.coupons import CouponDesk, Series
    desk = CouponDesk([Series("AB", "双份券", "2026-12-01", "2026-12-31", copies=2, issue_limit=3, member_limit=2)])
    for customer in ("A", "B"):
        desk.issue("AB", "2026-12-04", "CN01", customer)
    return len(desk.coupons)


@operator(
    39, 4, "promotions", "时间语义", "前日预占券隔日已过有效期仍被核销",
    "foundation/coupons.py::Coupon.quote",
    "预占单号相同时将状态恢复为可用，绕过了正式付款日的期限判断。",
    "12 月 1 日晚为线上单预占仅当日有效的券，付款在 12 月 2 日完成，应提示到期。",
    False, "P2 D3 F2",
)
def reserved_coupon():
    from foundation.coupons import CouponDesk, Series
    desk = CouponDesk([Series("AB", "当日用", "2026-12-01", "2026-12-01", amount=200)])
    desk.issue("AB", "2026-12-01", "CN01", "M", serial="C")
    rows = [{"sku": "P", "amount": 1000}]
    desk.reserve("C", "S", "2026-12-01", "CN01", "M", rows)
    return desk.redeem("C", "S", "2026-12-02", "CN01", "M", rows)["eligible"]


@operator(
    40, 4, "members", "业务契约", "家庭会籍续期将冻结附卡活动计入共享资格",
    "foundation/club.py::Club.participants",
    "家庭成员列表仅按 household 归组，缺少可参与当前资格评定的状态筛选。",
    "A 正常、B 冻结，同家庭。只有 B 有 250 元消费，家庭续会门槛 100 元，不应升级 A。",
    1, "P2 D3 F1",
)
def suspended_family():
    from foundation.club import club_review
    data = club_review(
        [{"number": "A", "home": "CN01", "joined": "2026-01-01", "household": "H"},
         {"number": "B", "home": "CN01", "joined": "2026-01-01", "household": "H", "status": "frozen"}],
        [{"ref": "S", "number": "B", "store": "CN01", "day": "2026-05-01", "amount": 25000}],
        [{"tier": 2, "spending": 10000}], "2026-12-01", policy={"group": True},
    )
    return data["members"][0]["next"]


@operator(
    41, 4, "members", "时间语义", "续期在会籍有效期最后一天提前降级",
    "foundation/club.py::GradePolicy.reserve",
    "截至日期按开区间处理，仍有当日营业时间时已实施降档。",
    "会员为银卡，截止日 12 月 31 日，当前未达标，于 12 月 31 日仍有交易机会，现级别应保留到当日终了。",
    2, "P2 D2 F1",
)
def last_day():
    from foundation.club import club_review
    info = club_review(
        [{"number": "M", "home": "CN01", "tier": 2, "joined": "2026-01-01", "expiry": "2026-12-31"}],
        [], [{"tier": 2, "spending": 10000}], "2026-12-31",
    )
    return info["members"][0]["next"]


@operator(
    42, 4, "members", "序列化", "卡表导出的多行备注无法再导入",
    "foundation/loyalty/import.cpp::Batch.dispatch",
    "CSV 写入器按引号保护换行备注，本机读取器逐物理行拆分，不等待引号闭合。",
    "会员台导出含两行服务说明的积分表，再由联营柜按修订版 2 导入，活动说明应原样保留。",
    "生日礼\n补登", "P2 D3 F2",
)
def multiline():
    from foundation.abi import RegisterError
    from foundation.card_archive import parse_archive, print_archive
    raw = print_archive([
        {"store": "CN01", "card": "0001234", "stamp": "2026-12-10", "kind": "points",
         "value": 300, "memo": "生日礼\n补登"},
    ])
    try:
        return parse_archive(raw["text"], 2)["movements"][0]["memo"]
    except RegisterError as error:
        return f"拒绝导入 {error.code}"


@operator(
    43, 4, "members", "状态管理", "消费积分返还原路时没有冲抵同账户欠分",
    "foundation/passbook.py::PointsDesk.refund",
    "原路返还直接减少旧积分包 spent，未像新入账一样冲回已有欠额。",
    "账户先消费 100 分，再撤销原赠分产生 100 欠分；随后抵扣订单退款回补 100 分，应冲平欠额。",
    {"available": 0, "debt": 0}, "P1 D4 F2",
)
def recall_and_return():
    from foundation.passbook import PointsDesk
    desk = PointsDesk()
    desk.join("A", 1, "2026-12-01", welcome=False)
    desk.credit("A", "2026-12-01", "S", 100)
    desk.debit("A", "2026-12-02", "U", 100)
    desk.recall("R", "S", "2026-12-04", 100, 100)
    desk.refund("B", "U", "2026-12-05", 100)
    record = desk.holder("A").totals("2026-12-05")
    return {key: record[key] for key in ("available", "debt")}
