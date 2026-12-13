from exercise import operator
from workshop import build_directory


@operator(
    88, 9, "legacy", "构建产物", "同一联营接口的现存静态库与用随附源码重编后的扣款金额不同",
    "integrations/legacy/depstore/src/billing.c::dp_share",
    "柜台仍链接早期计算库 lib/libdpbill.a，当时使用整除截尾。源文件已经按四舍五入更改，现有库和新编译库仍共用 dp_bill 符号。",
    "以 kit.py 编译 dpbill，分别链接随附档案和 archive.py 由同目录源码生成的库。10.05 元，扣点 10%，留存零，两者都应扣 1.01 元。",
    [101, 101], "P2 D4 F3",
)
def compiled_fees():
    with build_directory() as desk:
        desk.script("archive.py", "--out", desk.directory / "archive")
        desk.build("catalogue", "dpbill")
        desk.build("source", "dpbill", "--library", desk.directory / "archive/libdpbill.a")
        source = "F01\t1005\t0\t0\t1000\t0\t1\n"
        return [
            int(desk.use(path, "dpbill", source)[0]["commission"])
            for path in ("catalogue", "source")
        ]


@operator(
    89, 9, "native_build", "构建顺序", "首次安装付款日历失败，原命令再执行一次成功",
    "integrations/legacy/depstore/kit.py::GROUPS.calendar",
    "calendar 目标先编译读取 DPBusiness.h 的 dpcalendar，才生成银行开门日表。任务组在子任务失败后继续执行，所以第二次编译能读到产物。",
    "在空目标目录执行 kit.py calendar 两次。每次创建后查询 F01 于 2026-12-11 的应付日，应均可给出 12 月 18 日。",
    ["2026-12-18", "2026-12-18"], "P2 D3 F2",
)
def first_build():
    with build_directory() as desk:
        result = []
        for _ in range(2):
            call = desk.build("station", "calendar", check=False)
            if call.returncode:
                result.append("compile failed")
            else:
                rows = desk.use("station", "dpcalendar", "D11\tF01\t2026-12-11\n")
                result.append(rows[0]["payment_day"])
        return result


@operator(
    90, 9, "native_build", "增量构建", "单独重布日结客户端依赖上次整机安装的分店档",
    "integrations/legacy/depstore/kit.py::Workshop.compile",
    "dpday 独立目标没有声明 DPController.h 的生产步骤。只有组合安装 controller 写过该文件的输出目录能直接重编。",
    "相同输入 CN01 收 400 元退 4 元。分别在空目录和安装过 controller 的目录运行 kit.py dpday，再取该店的营业汇总。",
    [30294, 30294], "P2 D3 F2",
)
def inherited_header():
    with build_directory() as desk:
        desk.build("warm", "controller")
        results = []
        for folder in ("new", "warm"):
            status = desk.build(folder, "dpday", check=False)
            if status.returncode:
                results.append("compile failed")
            else:
                rows = desk.use(folder, "dpday", "CN01\t40000\t400\n")
                results.append(int(rows[0]["payable"]))
        return results


@operator(
    91, 9, "native_build", "文件系统", "定宽日报接收台编译依赖的头文件拼写与交付目录大小写不符",
    "integrations/legacy/depstore/clients/dpscan.c::include",
    "预处理器记录 include/dpstore.h，真实交付文件为 DPStore.h。Windows 从同一目录读取成功，严格区分路径的打包器和文件系统无法定位。",
    "在 depstore 下运行 gcc -MM -std=c89 -Iinclude clients/dpscan.c。逐一核对依赖路径与发布目录中的实际文件名，未匹配项应为空。",
    [], "P3 D2 F1",
)
def header_case():
    with build_directory() as desk:
        supplied = {entry.relative_to(desk.kit).as_posix() for entry in desk.kit.rglob("*") if entry.is_file()}
        return [entry for entry in desk.dependencies() if entry.replace("\\", "/") not in supplied]


@operator(
    92, 9, "native_build", "生成式档案", "重制合同表把文创柜保证金返还周期从三周改回两周",
    "integrations/legacy/depstore/profiles/contracts.csv::C02",
    "文创柜 C02 的改约落在发布头文件 DPBands.h 上，合同源表仍写 14 天。重制会丢失已生效的 21 天约定。",
    "用 kit.py dpcontract 读取 C02 留存周期。另用 metadata.py --table contracts 在独立目录重制后再次编译查询。两者应都为 21 天。",
    [21, 21], "P1 D4 F2",
)
def published_contract():
    with build_directory() as desk:
        forms = desk.directory / "prepared"
        desk.script("metadata.py", "--out", forms, "--table", "contracts")
        desk.build("current", "dpcontract")
        desk.build("new", "dpcontract", "--published", forms)
        return [
            int(desk.use(where, "dpcontract", "", "C02")[0]["hold_days"])
            for where in ("current", "new")
        ]


@operator(
    93, 9, "native_build", "循环依赖", "新开店的日报表头与栏位编译器互相要求对方已生成的表",
    "integrations/legacy/depstore/registry.py::publish",
    "compile_columns.cpp 以 DPHeadings.h 验证栏名，compile_headings.cpp 用 DPColumns.h 决定顺序，两套源表齐备时也无法从空目录起步。",
    "在两个空目录分别按 columns 再 headings、headings 再 columns 的顺序调用 metadata.py。至少一种正常制作顺序应能完整形成两份表。",
    True, "P2 D4 F3",
)
def reciprocal_tables():
    with build_directory() as desk:
        attempts = [("columns", "headings"), ("headings", "columns")]
        for first, second in attempts:
            target = desk.directory / first
            status = desk.script(
                "metadata.py", "--out", target, "--table", first, "--table", second, check=False,
            )
            if not status.returncode and all((target / name).is_file() for name in ("DPColumns.h", "DPHeadings.h")):
                return True
        return False


@operator(
    94, 9, "native_build", "构建入口", "商品部和联营台读同一负扣点通知却给出相反方向的调整",
    "integrations/legacy/depstore/clients/adjust.cpp::command_delta",
    "协议增量是有符号字节，读取使用 plain char。商品部维护工具沿用 -funsigned-char，联营柜使用默认 char，两套入口对 E7 含义不同。",
    "用 kit.py dpchange 和 bulletin.py 分别安装调价客户端。合同 900 基点调整 E7 即减 25，金额 100 元，应均按 875 基点计费。",
    [875, 875], "P1 D4 F2",
)
def field_signedness():
    with build_directory() as desk:
        desk.build("station", "dpchange")
        desk.script("bulletin.py", "--out", desk.directory / "goods")
        record = "QH1\t10000\t900\tE7\n"
        return [
            int(desk.use(path, "dpchange", record)[0]["effective_bp"])
            for path in ("station", "goods")
        ]


@operator(
    95, 9, "native_build", "编译器代际", "交接目录工具在新工具链下默认编译失败",
    "integrations/legacy/depstore/clients/manifest.cpp::Batch.review",
    "dplist 未固定语言模式。GCC 15.2 默认的 C++17 下 u8string 返回 std::string，GCC 16.1 默认 C++20 下返回 std::u8string，无法直接赋值。",
    "分别以两套 GCC 安装 dplist，再列出一个有中文柜名的 .dps 文件。若缺第二编译器则以 CXXFLAGS 指定相应的默认语言标准。",
    [True, True], "P2 D4 F2",
)
def compiler_release():
    with build_directory() as desk:
        return [
            desk.manifest(folder, desk.toolchain(folder))
            for folder in ("baseline", "recent")
        ]


@operator(
    96, 9, "native_build", "工作目录", "制作区域档案只允许从旧工具目录启动",
    "integrations/legacy/depstore/kit.py::Workshop.offices",
    "读取 profiles/regions.csv 的目录随启动进程变化，其他设置和编译步骤均以套件目录为准。",
    "从项目根目录和联营套件目录分别执行同一路径 kit.py offices。输出目录各自为空，西区两家门店均应载入。",
    [["CN01", "CN02"], ["CN01", "CN02"]], "P2 D2 F1",
)
def launch_location():
    with build_directory() as desk:
        result = []
        for name, folder in (("project", desk.project), ("store", desk.kit)):
            call = desk.build(name, "offices", cwd=folder, check=False)
            if call.returncode:
                result.append("compile failed")
            else:
                result.append([entry["store"] for entry in desk.use(name, "dpregion", "", "W")])
        return result


@operator(
    97, 9, "native_build", "优化差异", "租金估算在两套优化参数下出现一分差额",
    "integrations/legacy/depstore/clients/rent.cpp::estimate",
    "金额按浮点元相加后乘以比例和 100。批量编译允许重排浮点运算，在半分临界点给出与普通构建不同的舍入结果。",
    "编译 dprent 普通和 --speed 批量版本。18.90 元按 15% 计提，按分四舍五入都应为 284 分。",
    [284, 284], "P2 D4 F2",
)
def optimizer_difference():
    with build_directory() as desk:
        desk.build("shop", "dprent")
        desk.build("center", "dprent", "--speed")
        return [
            int(desk.use(folder, "dprent", "QH1\t1500\t18.90\n")[0]["rent"])
            for folder in ("shop", "center")
        ]

@operator(
    98, 9, "merchant", "核销次序", "未指定单号的到账款先冲销了后到期的货款",
    "foundation/reports/settle.cpp::ClearingBook::register_accounts",
    "原生商户队列先按开单日排序。对分属不同账期的同一商户，较早开单的长账期货款会抢在已逾期更久的短账期货款之前。",
    "商户两张应付分别在 12 月 1、2 日登记，14、10 日到期。15 日收到不指定单据的 50 元，10 日到期的短账期应先结清。",
    ["D2", [13000, 0]], "P2 D3 F2",
)
def payment_order():
    from foundation.disbursement import apply_payments
    orders = [
        dict(ref="D1", seller="M2", issued="2026-12-01", due="2026-12-14", amount=13000),
        dict(ref="D2", seller="M2", issued="2026-12-02", due="2026-12-10", amount=5000),
    ]
    result = apply_payments(orders, [dict(ref="FP", seller="M2", at="2026-12-15", amount=5000)], "2026-12-15")
    return [result["assignments"][0]["order"], [row["remaining"] for row in result["items"]]]


@operator(
    99, 9, "merchant", "退汇状态", "已核销部分全部退汇后原回单仍列为部分入账",
    "foundation/reports/settle.cpp::ClearingBook::cancel",
    "取消状态用退回金额和原指令票面金额比较，忽略原票中根本没有分配的款项。部分核销后原路退汇的净核销为零却不转 cancelled。",
    "100 元应付收到 120 元，核销 100 元。第二天退回已核销的 100 元，检查原回单状态、有效额、未分配尾款以及应付恢复额。",
    ["cancelled", 0, 2000, 10000], "P2 D4 F2",
)
def full_reversal():
    from foundation.disbursement import apply_payments
    orders = [dict(ref="D1", seller="M2", issued="2026-11-30", due="2026-12-07", amount=10000)]
    payments = [
        dict(ref="FP", seller="M2", at="2026-12-11", amount=12000),
        dict(ref="FPV", seller="M2", at="2026-12-12", amount=10000, reverse="FP"),
    ]
    statement = apply_payments(orders, payments, "2026-12-12")
    payment = statement["payments"][0]
    return [payment["state"], payment["effective"], payment["unused"], statement["items"][0]["remaining"]]


@operator(
    100, 9, "merchant", "合同匹配", "全区新签的通用费率盖过尚有效的门店专约",
    "integrations/legacy/depstore/contracts.py::Covenant.order",
    "合同候选以生效日为首要比较键，专柜的适用范围比通用费率的签约时间权重低。门店专约、区域约定、通用约定应先按适用范围排序。",
    "CN01 文创专柜 10 月签约扣 8%，12 月新发布全区域通用 11%。两份合同同时生效，12 月 11 日该门店 100 元成交按专约扣 8 元。",
    ["店约", 800], "P2 D3 F2",
)
def direct_contract():
    from integrations.legacy.depstore.contracts import counter_terms
    selected = counter_terms(
        [{"seller": "M10", "title": "文创工坊"}],
        [
            dict(ref="店约", seller="M10", start="2026-10-01", store="CN01", counter="文创", commission_bp=800),
            dict(ref="通约", seller="M10", start="2026-12-01", counter="文创", commission_bp=1100),
        ],
        [dict(store="CN01", counter="文创", sales=10000)], "2026-12-11",
    )["terms"][0]
    return [selected["contract"], selected["fee"]]


@operator(
    101, 9, "merchant", "合并月租", "同一计租组在多门店开柜被重复收取固定月费和保底差额",
    "integrations/legacy/depstore/ledger.py::RentBook.register",
    "租金归集键在商户、月份、计租组和币种之外额外加了门店。按合同应合并达到保底的两柜各自计算了不足额。",
    "两门店同一商户同一计租组分别净销 600 和 500 元，组月费 100、保底 1000、未达补 10%。达标后只收 100 元固定费。",
    [1, 10000, 0], "P1 D4 F3",
)
def pooled_rent():
    from integrations.legacy.depstore.ledger import vendor_orders
    rows = vendor_orders(
        [{"seller": "M4", "title": "两店花房"}],
        [dict(ref="F", seller="M4", counter="花卉", start="2026-10-01",
              billing_group="花房", monthly_fee=10000, minimum_sales=100000, top_up_bp=1000)],
        [dict(ref=store, store=store, business_day="2026-11-30", rows=[dict(code="花卉", sales=net)])
         for store, net in [("CN01", 60000), ("CN02", 50000)]],
        "2026-12-01",
    )["month_close"]
    return [len(rows), sum(row["rent"] for row in rows), sum(row["top_up"] for row in rows)]


@operator(
    102, 9, "merchant", "定向抵扣", "普通扣费抢占了唯一可以抵扣指定退货的原应付单",
    "integrations/legacy/depstore/ledger.py::NetBook.settle",
    "同日借项仅按到期日和单号先后消耗应付。明确指定 against 的扣款没有优先预留额度，导致存在其他可付款项时仍形成挂账。",
    "两张各 100 元货款 D1、D2，另有普通灯箱费 100 元和指定抵扣 D1 的退货 100 元同日到期。普通费应扣 D2，全部结清。",
    [0, 0], "P2 D4 F3",
)
def directed_offset():
    from integrations.legacy.depstore.ledger import vendor_orders
    balances = vendor_orders(
        [{"seller": "M4", "title": "花房"}], [], [], "2026-12-10",
        opening=[dict(ref=ref, seller="M4", issued="2026-12-01", due=due, amount=10000)
                 for ref, due in [("D1", "2026-12-04"), ("D2", "2026-12-05")]],
        changes=[
            dict(ref="A", seller="M4", issued="2026-12-06", reason="灯箱费", amount=-10000),
            dict(ref="T", seller="M4", issued="2026-12-06", reason="退货", amount=-10000, against="D1"),
        ],
    )["balances"][0]
    return [balances["payable"], balances["carry_debit"]]


@operator(
    103, 9, "merchant", "银行回盘", "银行以受理时的回单号补发到账结果被当作记录冲突",
    "integrations/legacy/depstore/bank_roll.py::Reconciler.receive",
    "初次受理与最终到账共用同一银行流水。登记表仅以渠道和回单号查重，没有区分同笔业务的正常状态迁移与互相矛盾的终态回单。",
    "同一付款单 12 月 18 日收到银行 R01 受理通知，21 日 R01 确认到账 45 元。应按实际入账日提交一条核销，没有待查记录。",
    ["paid", [["2026-12-21", 4500]], []], "P1 D3 F3",
)
def bank_completion():
    from integrations.legacy.depstore.bank_roll import confirm_transfers
    exchange = {"instructions": [
        dict(ref="B1", bank="东街", account="商场户", recipient="收款户", batch="M12",
             currency="CNY", amount=4500, fee=0, seller="M5", store="CN01", order="D1")
    ]}
    result = confirm_transfers(exchange, [
        dict(ref="B1", receipt="R01", action="accepted", day="2026-12-18"),
        dict(ref="B1", receipt="R01", action="paid", day="2026-12-21", amount=4500),
    ])
    return [
        result["details"][0]["state"],
        [[item["at"], item["amount"]] for item in result["payments"]],
        [item["error"] for item in result["errors"]],
    ]

def _old_sheet(code, sales, store="CN01", day="2026-12-01"):
    return {"store": store, "business_day": day, "rows": [{"code": code, "sales": sales, "tickets": 10}]}


@operator(
    104, 9, "legacy", "新旧约定", "总台标为不合格的日报在装卷后列为可接收",
    "foundation/reports/parcel.c::disposition",
    "工作站的 DP_DONE 和区域中心的 CY_BAD_ENTRY 均为 1。文件状态在检查发件机类别之前即按旧接口判为完成。",
    "将旧柜台和区域中心各自状态为 1 的原单装入同一批次。开卷应收旧柜台销售 100 元，中心的 200 元应待核。",
    [["ready", "rejected"], 10000], "P1 D4 F2",
)
def mixed_results():
    from integrations.legacy.depstore.folder import compile_folder, receive_folder
    index = compile_folder("T2", "W1", "2026-12-02", [
        {"ref": "X1", "station": "counter", "status": 1, "source": _old_sheet("餐饮", 10000)},
        {"ref": "X2", "station": "hub", "status": 1, "source": _old_sheet("文创", 20000)},
    ])
    result = receive_folder(index["data"])
    return [[item["state"] for item in result["documents"]], result["control"]["net"]]


@operator(
    105, 9, "legacy", "拆柜分摊", "不承担商品成本的代销柜仍分得一部分商品进价",
    "foundation/reports/movement.cpp::Share::Share",
    "Python 层已将未给出的专项权重补成通用权重，原生构造器又把显式指定的 0 替换成通用比例，无法表达某柜不分摊成本的约定。",
    "原门店净销 200 元，商品成本 80 元。两个承接柜按 3 比 2 分销售额，但成本都归第一个柜，第二柜 cost_share 明填 0。",
    [[12000, 8000], [8000, 0]], "P2 D4 F2",
)
def explicit_cost_share():
    from foundation.apportion import split_counter
    result = split_counter(
        {"sales": 20000, "cost": 8000, "tickets": 5},
        [{"counter": "后厨", "share": 3, "cost_share": 3}, {"counter": "代销", "share": 2, "cost_share": 0}],
    )
    return [[part["sales"], part["cost"]] for part in result["parts"]]


@operator(
    106, 9, "legacy", "档案接续", "不同柜组使用的带零和不带零的柜号相互干扰",
    "integrations/legacy/depstore/crosswalk.py::normalized",
    "沿革表将纯数字编码转整型再转字符串，导致门店同时使用的 017 和 17 被当成同一柜号，无法确认应接续的部门。",
    "原店分别设 017 糕点和 17 茶饮。按两种号码分别查询接续表，应给出不同承接柜组且无待核件。",
    [["烘焙", "茶饮"], 0], "P2 D3 F2",
)
def numeric_counters():
    from integrations.legacy.depstore.crosswalk import link_directory
    report = link_directory(
        [{"previous": "东门", "store": "CN01"}],
        [
            dict(ref="C1", previous="017", targets=[{"counter": "烘焙"}]),
            dict(ref="C2", previous="17", targets=[{"counter": "茶饮"}]),
        ],
        [dict(store="东门", day="2026-12-01", counter=code) for code in ("017", "17")],
    )
    return [[row["rules"][0]["counter"] for row in report["selected"]], len(report["review"])]


def _revisions(values, actions=None):
    from integrations.legacy.depstore.cutover import migrate_counters
    source = [dict(ref="S1", source=_old_sheet("茶饮", 10000))]
    last = "S1"
    for revision, amount in values:
        ref = f"S{revision}"
        source.append(dict(
            ref=ref, original=last, step="replace", revision=revision,
            source=_old_sheet("茶饮", amount),
        ))
        last = ref
    return migrate_counters(
        "FD1", [], [], [dict(reference="H1", machine="T1", day="2026-12-02", documents=source)],
        approve=True, keep_unlisted=True, actions=actions,
    )


@operator(
    107, 9, "legacy", "修订顺序", "十号修订单不能替换已登记的九号单",
    "integrations/legacy/depstore/cutover.py::TransferLog.classify",
    "修订号在卷内原为无符号数，接入数据库时转为文本，后续新旧判断和 SQL 排序都以字典序比较。",
    "收到 S1 原件，随后补交第 9 次修订 S9 和第 10 次修订 S10。S10 净销 93 元，应以该件为接续依据。",
    [["S10", 9300]], "P2 D3 F3",
)
def two_digit_revision():
    result = _revisions([(9, 9400), (10, 9300)])
    return [[row["ref"], row["net"]] for row in result["originals"]]


@operator(
    108, 9, "legacy", "原件恢复", "撤回最近一次核准的更正时还原成最初日报",
    "integrations/legacy/depstore/cutover.py::TransferLog.undo",
    "登记簿已记载修订所替换的上一件 id，撤销时却按同根单的接收顺序取最早归档件，遗漏了仍然有效的中间更正。",
    "原柜日报净销 100 元，连续两次更正为 96 元、94 元。主管撤销第二次更正，应恢复最近一次仍获批准的 96 元。",
    [["S2", 9600]], "P1 D4 F3",
)
def revision_rollback():
    result = _revisions(
        [(2, 9600), (3, 9400)],
        actions=[dict(action="undo", ref="S3", operator="林会计", day="2026-12-03")],
    )
    return [[row["ref"], row["net"]] for row in result["originals"]]

def _shelf_session(copies=1):
    from integrations.legacy.labels.stock import shelf_orders, merge_orders
    packets = shelf_orders(
        "CN01", "2026-12-16T08:00", "S",
        [dict(sku="C50", name="金桂乌龙", price=2200, unit="盒", barcode="6907123450023")],
        [dict(sku="C50", shelf="B02", zone="茶饮", copies=copies)],
    )
    return merge_orders("LY", [packets])


@operator(
    109, 9, "labels", "换签通知", "同价商品移到新货架后增量换签单未开印",
    "integrations/legacy/labels/stock.py::ShelfDesk.differences",
    "增量比较表不含架位、货区等实际印在签底的字段。按商品和批号找到旧签后，只有架位变化的情况被跳过。",
    "金桂乌龙从 A01 移到 B02，售价不变。previous 填原位置和价格，changes_only 开启，仍应补发一张印有 B02 的标签。",
    ["B02"], "P2 D3 F2",
)
def relocated_labels():
    from integrations.legacy.labels.stock import shelf_orders
    job = shelf_orders(
        "CN01", "2026-12-17T08:00", "S",
        [dict(sku="C50", name="金桂乌龙", price=2200, unit="盒")],
        [dict(sku="C50", shelf="B02")],
        previous=[dict(sku="C50", serial="Y09", price=2200, shelf="A01")], changes_only=True,
    )
    return [row["shelf"] for row in job["orders"]]


@operator(
    110, 9, "labels", "箱签追溯", "同张到货单的多个品种各自从第一箱编号造成条码重复",
    "integrations/legacy/labels/stock.py::carton_orders",
    "箱条码的顺序部分使用当前明细的循环计数器，同一送货单每读一个货号都从第一箱重编，导致一张验收单多个箱签可扫出同一号码。",
    "同一送货凭证 XM104 上有两种茶叶，各一整箱。分别生成签条后检查实物箱码，应能识别两个不同的箱号。",
    2, "P1 D3 F2",
)
def multi_sku_carton():
    from integrations.legacy.labels.stock import carton_orders
    slip = carton_orders(
        "CN01", "2026-12-16T09:00", "X",
        [dict(ticket="XM104", at="2026-12-16", sku=sku, qty_milli=12000) for sku in ("G10", "G20")],
        [dict(sku=sku, name=name, unit="盒", price=1900, package=12000)
         for sku, name in [("G10", "乌龙"), ("G20", "红茶")]],
    )
    return len({item["data"]["barcode"] for item in slip["orders"]})


@operator(
    111, 9, "labels", "机头协议", "按两张切纸时未切末尾的单张标签",
    "integrations/legacy/labels/program.py::Producer.finish",
    "写出控制指令时只在张数整除 cut_after 的 FEED 之后切纸，尾注未对不足一组的剩余签发出切纸。机时计划按向上取整核计。",
    "指定 P1 每两张切纸，申请三张同款货架签。设备计划两刀，回读机头程序应在第 2、3 张后均有 CUT。",
    [2, [2, 3]], "P3 D3 F2",
)
def incomplete_strip():
    from integrations.legacy.labels.device import station_cards, assign_stations
    from integrations.legacy.labels.layout import render_batch
    from integrations.legacy.labels.program import write_programs, read_program
    devices = station_cards()["profiles"]
    for printer in devices:
        printer["cut_after"] = 2
    run = _shelf_session(3)
    plan = assign_stations(run, printers=devices)
    art = render_batch(run, plan, printers=devices)
    job = write_programs(art, printers=devices)["files"][0]
    return [plan["machines"][0]["cuts"], read_program(job["text"])["cut_positions"]]


@operator(
    112, 9, "labels", "异步回执", "同一机头的送印结果随记录状态栏日志与否发生变化",
    "integrations/legacy/labels/spool.py::PrintRoom.collect",
    "interval 兼容窗口在任务开始后仅等固定时间就读取 Future。开启设备日志时，格式化 CounterDisplay 又排入同步查询，间接等完前面的传送。关闭日志后印出成功但窗口报未确认。",
    "普通货架签设置旧机响应约 120 毫秒、轮询 5 毫秒。对比开启和未开启设备状态日志时首条命令的回执，以及交班时机头实印张数。",
    [["printed", 1], ["printed", 1]], "P2 D5 F3",
)
def printer_acknowledgement():
    from integrations.legacy.labels.device import assign_stations
    from integrations.legacy.labels.layout import render_batch
    from integrations.legacy.labels.program import write_programs
    from integrations.legacy.labels.spool import spool_shift
    run = _shelf_session()
    files = write_programs(render_batch(run, assign_stations(run)))["files"]
    outcomes = []
    for logging in (True, False):
        machine = {
            "code": "P1", "profile": "interval", "latency_ms": 120, "polling_ms": 5,
            "tracing": logging, "reels": [{"serial": "R8", "stock": "货架白签", "remaining": 9}],
        }
        ledger = spool_shift([machine], files)
        outcomes.append([ledger["history"][0]["state"], len(ledger["printed"])])
    return outcomes


@operator(
    113, 9, "labels", "现场复核", "团队领签后由实际安装人复核自己的工作仍获通过",
    "integrations/legacy/labels/walk.py::Ticket.apply",
    "双人复核比较的是领用人或转交接手人，而非此签实际 install 的操作员。一个人代全组领签、另一人安装和复核时无法落实双人要求。",
    "张领班领取 B02 货架的签，林店员安装并自行复核，witness 打开。状态应保持已安装，待其他人员复核。",
    "installed", "P2 D3 F2",
)
def installer_check():
    from integrations.legacy.labels.walk import shop_walk
    run = _shelf_session()
    entries = [
        dict(action=action, serial="LY-00001", at="2026-12-16T08:" + minute, operator=person, shelf="B02")
        for action, person, minute in [("claim", "张领班", "15"), ("install", "林店员", "20"), ("verify", "林店员", "22")]
    ]
    return shop_walk(run, entries, "2026-12-16T08:45", witness=True)["entries"][0]["state"]


@operator(
    114, 9, "labels", "收费核对", "同一商品在多处陈列时一次匿名试扫被当作所有位置都已核过",
    "integrations/legacy/labels/walk.py::scan_prices",
    "试扫回单不带签号和位置且候选售价相同时，seen 一次登记全部候选签。总部可以接受该商品价格，却无法判断实际核过的是哪个陈列位。",
    "A01 和 B02 均陈列同一款同价茶品，已上架复核。收银台按商品码试扫，无签号无架位。价格可检验，但两个位置都应继续列在待实地扫码表。",
    ["A01", "B02"], "P3 D3 F2",
)
def register_visit():
    from integrations.legacy.labels.walk import scan_prices
    positions = [
        dict(serial=position, shelf=position, store="CN01", code="6907123450023", sku="C50",
             state="verified", notes=[], price=2200, currency="CNY")
        for position in ("A01", "B02")
    ]
    response = scan_prices(
        {"entries": positions},
        [{"ref": "Z1", "store": "CN01", "barcode": "6907123450023", "amount": 2200}],
    )
    return [item["shelf"] for item in response["unscanned"]]
