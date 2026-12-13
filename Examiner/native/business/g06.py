from exercise import operator


@operator(
    55, 6, "dispatch", "线程池上下文", "无人值守券表沿用上一店职员工号",
    "foundation/dispatch/context.c::cy_pool_switch + foundation/job_pool.py::Group._prepare",
    "线程复用时只在 clerk 非零时赋值，下一店空工号沿用前一工作项上下文。回调将其写入制单人。",
    "单机依次为一店人工、二店无人作业开具礼券列表，后者未指定员工。检查实际清单的门店和制单人。",
    ["CN02", ""], "P2 D4 F2",
)
def clerk_carry():
    from foundation.job_pool import run_jobs
    row = {
        "kind": "voucher-list", "payload": {"lines": [{"amount": 300, "approved": True}]},
        "links": {"owner": "owner.clerk", "store": "owner.store"},
    }
    result = run_jobs([
        {**row, "id": "A", "store_id": "CN01", "context": {"clerk": "U18"}},
        {**row, "id": "B", "store_id": "CN02"},
    ], workers=1)
    item = result["receipts"]["B"][0]["value"]
    return [item["store"], item["owner"]]


@operator(
    56, 6, "dispatch", "异步异常丢失", "静默试算失败被交班台记为成功",
    "foundation/dispatch/pool.cpp::Pool.accept + foundation/job_pool.py::Group.report",
    "静默标志被当作成功条件，回执状态归零之后诊断列表也不再收录该任务的错误。",
    "夜间批次静默试算旧店会籍，传入未同步的层级 5。无须弹窗，后台应保留一笔失败。",
    1, "P2 D4 F2",
)
def quiet_error():
    from foundation.job_pool import run_jobs
    data = run_jobs([{
        "id": "C", "store_id": "CN03", "kind": "member-offer",
        "payload": {"gross": 1800, "tier": 5}, "quiet": True,
    }])
    return data["metrics"]["failure"]


@operator(
    57, 6, "dispatch", "任务饥饿", "只有二号工作台的待打单时无法获得机时",
    "foundation/dispatch/pool.cpp::Pool.Pool + Pool.settle",
    "按任务数压缩工作线程后，固定工位不会重映射。零活跃时该单进入 unavailable，每次只补这一单都无法执行。",
    "计划配两台，闭店时只剩必须送往二号台的交接单。运行一次，检查状态与实际工作台。",
    ["success", 2], "P2 D4 F2",
)
def sparse_device():
    from foundation.job_pool import run_jobs
    report = run_jobs([
        {"id": "D2", "store_id": "CN01", "kind": "paper", "station": 2,
         "payload": {"text": "后场核对联"}},
    ], workers=2)
    item = report["jobs"][0]
    return [item["state"], item["worker"]]


def _station(steps):
    from foundation.station_port import station_trace
    events = []
    for i, step in enumerate(steps):
        op, ticket, *extra = step
        events.append({"action": op, "ticket": ticket, "at": i, **(extra[0] if extra else {})})
    return station_trace(events, capacity=1)


@operator(
    58, 6, "dispatch", "句柄生命周期", "第一版设备的迟到完成写入已复用的接单槽",
    "foundation/dispatch/port.cpp::Port.follow",
    "旧回调仅检查低位槽号，未结合本轮票号或轮次核对归属。旧单释放后新单占同槽时发生 ABA。",
    "单口 A 已完成返还，B 在原槽发出。A 的一代回执补传 89 元时，B 仍应等待自己结果，不能提前完成。",
    ["B", "transmitted", 0], "P1 D4 F3",
)
def late_generation():
    report = _station([
        ("reserve", "A"), ("send", "A"), ("complete", "A"), ("release", "A"),
        ("reserve", "B"), ("send", "B"), ("complete", "A", {"format": 1, "result": 8900}),
    ])
    current = report["active"][0]
    return [current["ticket"], current["state"], current["result"]]


@operator(
    59, 6, "dispatch", "丢失唤醒", "快速设备先应答后挂起导致交班单一直等候",
    "foundation/dispatch/cell.c::pause_for_signal",
    "通知先到时设置 CY_PENDING_SIGNAL，工作项登记等待时清空该位并无条件进入等待。",
    "先发 T1，紧接收到设备就绪通知，再登记等待。后续无第二次就绪通知，应立即可继续。",
    "notified", "P2 D4 F2",
)
def notification_before_wait():
    report = _station([("reserve", "T1"), ("send", "T1"), ("notify", "T1"), ("wait", "T1")])
    return report["active"][0]["state"]


@operator(
    60, 6, "dispatch", "取消竞态", "已取消登记被迟到的成功回执重新激活",
    "foundation/dispatch/cell.c::complete",
    "完成处理只识别已结转与过期，取消后尚未释放或入账时仍会覆盖状态和返回金额。",
    "接单 S1 正等待回执，操作员先撤销，设备稍后返回已处理。接单口应保留撤销状态和零结算额。",
    ["aborted", 0], "P1 D3 F2",
)
def cancel_and_complete():
    report = _station([
        ("reserve", "S1"), ("send", "S1"), ("wait", "S1"), ("stop", "S1"),
        ("complete", "S1", {"result": 5300}),
    ])
    item = report["active"][0]
    return [item["state"], item["result"]]


def _plan(orders, stations=None, **kwargs):
    from foundation.work_calendar import plan_window
    sources = []
    for record in orders:
        sources.append({"store_id": "CN01", "kind": "paper", "seconds": 30, **record})
    return plan_window(
        "2026-12-11T18:00:00", "2026-12-11T20:00:00", sources,
        stations or [{"name": "联机柜"}], **kwargs,
    )


@operator(
    61, 6, "dispatch", "优先级反转", "紧急日结的多级前置输入被普通打印抢占",
    "foundation/work_calendar.py::DailyQueue.inherit_priority",
    "优先级继承按直接后继的原始优先级做一次，未沿链路传递给真正阻塞高优单的最早输入。",
    "单机预处理 A 和编表 B 为 1 级，紧急上送 C 为 9 级，C 依赖 B、B 依赖 A。另有 5 级广告 D。开启继承应先保障 A。",
    "A", "P2 D4 F3",
)
def inherited_priority():
    plan = _plan([
        {"id": "A", "priority": 1},
        {"id": "B", "priority": 1, "previous": "A"},
        {"id": "C", "priority": 9, "previous": "B"},
        {"id": "D", "priority": 5},
    ], inherit=True)
    return plan["sequence"][0]


@operator(
    62, 6, "dispatch", "排队饥饿", "等候空闲工作台时重新计算已等待时长",
    "foundation/work_calendar.py::Task.block",
    "每次发现工位忙即重置 since，临近交班的到件会抹除老作业等待期间积累的级别。",
    "一台机器忙 40 分钟。第 1 秒进一张优先级 2 的旧单，第 2399 秒进 8 级新单。老单已升至 9 级，应排在新单前。",
    ["A", "B", "C"], "P2 D4 F2",
)
def waiting_age():
    result = _plan([
        {"id": "A", "priority": 9, "seconds": 2400},
        {"id": "B", "priority": 2, "released": 1},
        {"id": "C", "priority": 8, "released": 2399},
    ])
    return result["sequence"]


@operator(
    63, 6, "dispatch", "任务队列阻塞", "队首缺少资质时可运行的普通作业被整班搁置",
    "foundation/work_calendar.py::DailyQueue.rank + DailyQueue.dispatch",
    "先按空闲工位总数截取候选，之后才核对技能。第一个任务不能派出时没有递补下一候选。",
    "夜班只开纸带机，需秤台的紧急单在前，普通纸带打印 B 也已就绪。B 应在本班执行。",
    ["B"], "P2 D3 F2",
)
def head_of_line():
    report = _plan([
        {"id": "A", "kind": "weigh", "priority": 9},
        {"id": "B", "kind": "paper", "priority": 5},
    ], [{"name": "纸带机", "skills": ["paper"]}])
    return report["sequence"]


def _relay(rows):
    from foundation.job_journal import relay_day
    events = []
    for i, item in enumerate(rows):
        events.append({"at": f"2026-12-11T21:{i:02d}:00", **item})
    return relay_day("D1", events)


_SALE = {
    "action": "record", "ticket": "T119", "store": "CN01", "kind": "sale",
    "amount": 3800, "quantity": 1000, "route": "day",
}


@operator(
    64, 6, "dispatch", "回调错配", "同名日结通道误投给后登记的门店",
    "foundation/job_journal.py::ReceiptBoard.destination",
    "订阅登记按门店和路由组成主键，分发查询却只按路由取最近登记的目标。",
    "CN01、CN02 依次用 day 登记各自清算岗。上传 CN01 的日结 38 元，回执须进入一店。",
    "J1", "P1 D3 F2",
)
def same_alias():
    run = _relay([
        {"action": "listen", "store": "CN01", "route": "day", "destination": "J1"},
        {"action": "listen", "store": "CN02", "route": "day", "destination": "J2"},
        _SALE,
        {"action": "transfer", "ticket": "T119"},
    ])
    return run["host"]["receipts"][0]["destination"]


@operator(
    65, 6, "dispatch", "重复消费", "清算已接收但回执遗失后的重传形成二次入账",
    "foundation/job_journal.py::Envelope.id + ReceiptBoard.deposit",
    "主机按含发送尝试号的 envelope 去重，重传同一修订时分配了新尝试号，原有唯一索引无法识别。",
    "单据 38 元在主机已提交，断线未回执。超过一分钟自动重发后，两库应仍只登记一次 38 元。",
    [3800, 3800], "P1 D4 F3",
)
def lost_receipt():
    run = _relay([
        _SALE, {"action": "transfer", "ticket": "T119", "confirm": False},
        {"action": "resend"},
    ])
    current = run["reconciliation"]["lines"][0]
    return [current["local_amount"], current["remote_amount"]]


@operator(
    66, 6, "dispatch", "乱序完成", "先到撤销后到原票时清算端又显示已入账",
    "foundation/job_journal.py::ReceiptBoard.deposit",
    "当前状态使用最后到达的修订覆盖，未比较凭证版本号，晚到的原票使显示状态倒退。",
    "门店先录原票后撤销，修订 2 的反向累计先到清算，原修订 1 随后到。金额应抵零，当前修订应仍为 2 且状态 void。",
    [0, 2, "void"], "P1 D3 F2",
)
def reversal_first():
    run = _relay([
        _SALE, {"action": "adjust", "ticket": "T119", "operator": "U9", "phase": "void"},
        {"action": "transfer", "ticket": "T119", "revision": 2},
        {"action": "transfer", "ticket": "T119", "revision": 1},
    ])
    current = run["reconciliation"]["lines"][0]
    return [current["remote_amount"], current["visible_revision"], current["remote_phase"]]
