"""各岗位交接包。每个窗口保留一份完整工作结果和下游指定的文件。"""

from __future__ import annotations

import base64
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from foundation import printshop
from tools.native.counter_files import as_text, delimited, select
from . import handheld


@dataclass(frozen=True)
class Handout:
    filename: str
    recipient: str
    payload: bytes
    encoding: str
    count: int

    def info(self) -> dict:
        return {
            "filename": self.filename,
            "recipient": self.recipient,
            "encoding": self.encoding,
            "count": self.count,
            "bytes": len(self.payload),
        }


@dataclass(frozen=True)
class Position:
    code: str
    name: str
    job: str
    prepare: Callable
    guide: str


class Batch:
    def __init__(self, position: Position, form: dict, result):
        self.position = position
        self.form = form
        self.result = result
        self.files: list[Handout] = []

    def add(self, filename: str, desk: str, payload: bytes, encoding: str, count: int):
        self.files.append(Handout(filename, desk, payload, encoding, count))

    def table(self, filename: str, desk: str, source, fields: str = ""):
        records = select(self.result, source) if isinstance(source, str) else source
        columns = fields.split() if fields else None
        body = delimited(records, fields=columns)
        self.add(filename, desk, body.encode("utf-8-sig"), "UTF-8 BOM", len(records))

    def printer(self, filename: str, desk: str, forms):
        if isinstance(forms, dict):
            forms = [forms]
        pages = []
        for paper in forms:
            if isinstance(paper, dict) and "pages" in paper:
                pages.extend(as_text(page) for page in paper["pages"])
            else:
                pages.append(as_text(paper))
        body = "\f".join(page.replace("\r\n", "\n") for page in pages)
        text = body.replace("\n", "\r\n")
        self.add(filename, desk, text.encode("gb18030"), "GB18030", len(pages))

    def exchange(self, filename: str, desk: str, workfile: dict, count: int):
        encoding = workfile["encoding"]
        self.add(filename, desk, workfile["text"].encode(encoding), encoding, count)

    def handover(self):
        self.position.prepare(self)
        full = json.dumps(self.result, ensure_ascii=False, indent=2)
        self.add("业务全表.json", self.position.name, (full + "\n").encode("utf-8"), "UTF-8", 1)
        return self

    def manifest(self):
        return {
            "code": self.position.code,
            "desk": self.position.name,
            "job": self.position.job,
            "guide": "tools/native/" + self.position.guide,
            "files": [item.info() for item in self.files],
        }

    def save(self, directory: Path):
        directory.mkdir(parents=True, exist_ok=True)
        for out in self.files:
            (directory / out.filename).write_bytes(out.payload)
        manifest = self.manifest()
        body = delimited(manifest["files"], fields=[
            "filename=文件名", "recipient=交给", "count=记录或联数", "bytes=字节数", "encoding=格式",
        ])
        (directory / "签收目录.csv").write_bytes(body.encode("utf-8-sig"))
        return manifest


def _cashier(batch: Batch):
    slips = []
    close = []
    details = []
    for row in batch.result:
        if not isinstance(row, dict):
            continue
        if "id" in row and "payments" in row:
            slips.append(row)
            for item in row["lines"]:
                details.append({"ticket": row["id"], "time": row["created_at"], **item})
        elif "expected" in row and "over_short" in row:
            close.append(row)
    batch.table(
        "销售流水.csv", "交班会计", slips,
        "id=销售单 register=收款机 operator=收银员 created_at=开单时间 "
        "gross=原价分 discount=优惠分 net=实收分 change=找零分 tax=税额分",
    )
    batch.table(
        "商品明细.csv", "商品部", details,
        "ticket=销售单 time=时间 sku=货号 name=名称 unit=单位 qty_milli=数量千分件 "
        "price=标价分 gross=原价分 discount=优惠分 net=实收分",
    )
    batch.table(
        "钱箱.csv", "出纳", close,
        "opening=开班分 sales=销售分 refunds=退款分 cash_in=收现分 change=找零分 "
        "expected=应有分 counted=实点分 over_short=长短款分",
    )
    batch.printer("留存联.prn", "柜台", [row["output"] for row in slips + close if "output" in row])


def _receiving(batch: Batch):
    batch.table(
        "实收清单.csv", "验货台", "receiving.receipts",
        "ticket=送货单 purchase=采购行 sku=货号 batch=批次 at=实收日期 expires=保质期至 "
        "qty_milli=数量千分件 net=实收金额分 tax=税额分",
    )
    batch.table(
        "发货差异.csv", "采购", "receiving.orders",
        "ref=采购行 sku=货号 ordered=订货量 accepted=验收量 held=待检量 refused=拒收量 damaged=破损量",
    )
    batch.table(
        "入库核价.csv", "库存会计", "valuation.items",
        "ref=收货凭证 warehouse=仓库 sku=货号 batch=批次 qty_milli=数量千分件 "
        "purchase=采购分 charges=费用分 inventory=入库分 credit=进项分 per_unit=单件分",
    )
    batch.table("运费结算.csv", "运输部", "valuation.bills")


def _service(batch: Batch):
    batch.table(
        "活动销售.csv", "服务总台", "receipts",
        "ref=小票 store=门店 at=日期 member=会员 paid=收款分 returned=已退分 earned=获赠积分",
    )
    batch.table(
        "积分余额.csv", "会籍", "points.members",
        "number=会员号 label=级别 balance=余额 reserved=预留 available=可用 pending=待生效 debt=欠分",
    )
    batch.table(
        "退货记录.csv", "售后", "returns",
        "ref=退货单 original=销售单 at=日期 store=退货店 refund=退款分 points_amount=退还积分",
    )
    batch.table(
        "券联营款.csv", "联营结算", "coupons.settlement",
        "sponsor=出资方 store=门店 orders=核销量 amount=金额分 discount=优惠分 funded=出资分",
    )
    batch.table("赠品领用.csv", "礼品库", "gifts.journal")


def _scale(batch: Batch):
    keys = batch.result["plan"]["keys"]
    batch.exchange("电子秤.tab", "设备岗", batch.result["sheet"], len(keys))
    batch.table(
        "称量复核.csv", "生鲜主管", "samples.samples",
        "key=按键 sku=货号 name=名称 label=条码 gross_grams=毛重克 tare=包装克 "
        "grams=净重克 price=标价分 amount=金额分",
    )
    batch.table("变价通知.csv", "物价员", "commands.write")
    batch.printer("键盘图.prn", "设备岗", batch.result["plan"]["preview"])


def _count(batch: Batch):
    for index, device in enumerate(batch.form["handhelds"], 1):
        archive = handheld.export_station(
            device["readings"], device.get("encoding", "gbk"), device.get("defaults"),
        )
        batch.add(
            f"盘点机{index:02d}.hdt", "盘点机",
            base64.b64decode(archive["stream"]), "HDT/" + archive["encoding"], archive["records"],
        )
    batch.table(
        "复盘对照.csv", "盘点主管", "report.items",
        "store=门店 zone=货区 sku=货号 name=品名 status=状态 opening=原存 "
        "counted=实盘 projected=应存 adjustment=调整数 cost_difference=金额差分",
    )
    batch.table(
        "调后余额.csv", "库存岗", "stock.closing",
        "store=门店 zone=货区 sku=货号 lot=批次 quantity=结存 booked=已订 isolated=隔离 available=可用",
    )
    copies = printshop.count_sheet(batch.result["report"], detailed=True)
    batch.printer("盘点清册.prn", "盘点主管", copies)


def _night(batch: Batch):
    result = batch.result
    if result.get("tape"):
        entries = result["relay"]["host"]["receipts"]
        batch.exchange("交接纸带.lx", "传输中心", result["tape"]["file"], len(entries))
    batch.printer("轮候表.prn", "机房", result["copies"]["staff"])
    batch.printer("差额表.prn", "夜班会计", result["copies"]["settlement"])
    batch.table(
        "机时汇总.csv", "运营", "operator_summary.operators",
        "station=岗位 handled=受理 expected_seconds=预计秒 wait_seconds=等候秒 "
        "run_us=实测微秒 completed=完成 labor_cost=费用分",
    )
    batch.table(
        "回执清册.csv", "传输中心", "relay.host.receipts",
        "number=回单号 accepted=时间 store=门店 ticket=单据 revision=版本 "
        "kind=业务 amount=金额分 quantity=数量千分件",
    )


def _regional(batch: Batch):
    result = batch.result
    batch.table(
        "分店日报.csv", "区域经理", "branches",
        "store=门店 date=营业日 currency=币种 invoices=票数 sales=销售 credit=退货 "
        "base_sales=本币销售 tax=税额",
    )
    batch.table(
        "原币收支.csv", "现金管理", "cash",
        "store=门店 currency=币种 received=收款 returned=退款 change=找赎 net=净收",
    )
    batch.table("渠道待查.csv", "收单复核", "review.pending",
                "ticket=单据 channel=通道 currency=币种 expected=应收 received=实收 difference=差额")
    batch.printer("柜台回单.prn", "服务台", result["receipts"] + result["returns"])
    batch.printer("外币日报.prn", "区域经理", result["forms"])


def _closing(batch: Batch):
    batch.table(
        "往来余额.csv", "往来会计", "claims.items",
        "ref=业务单 name=单位 store=门店 currency=币种 nominal=原始金额 open=未结 "
        "due=到期日 carrying=账面 value=现值 realized=已实现 unrealized=未实现",
    )
    batch.table(
        "清算通知.csv", "支付岗", "clearing.instructions",
        "ref=通知单 payer=付款方 payee=收款方 due=到期日 currency=币种 "
        "amount=清算额 fee=费用 outbound=应付额 ready=已到期",
    )
    batch.table("账龄.csv", "财务经理", "aging.lines",
                "ref=业务单 partner=单位 days=账龄天 band=账龄组 amount=金额")
    batch.table("收付日历.csv", "资金管理", "calendar",
                "day=日期 currency=币种 incoming=收款 outgoing=付款 net=净收")
    batch.printer("往来重估.prn", "财务经理", batch.result["claims_print"])
    batch.printer("清算联.prn", "资金管理", batch.result["settlement_print"])


def _department(batch: Batch):
    statement = batch.result["statement"]
    batch.exchange("联营日报.dps", "联营总台", statement, statement["count"])
    batch.table(
        "柜组营业.csv", "柜组主管", "statement.rows",
        "serial=行号 code=柜号 sales=销售分 refunds=退货分 cost=成本分 tickets=小票数 "
        "net=净销分 commission=扣点分 retention=留存分 payable=应付分",
    )
    batch.table(
        "合同清单.csv", "联营会计", "payments",
        "code=柜号 contract=合同 title=合同名称 fee=费用分 additional=补收费分 "
        "payment_day=应付日 due=应付分 held=留存分 release_day=释放日",
    )
    batch.table(
        "预计付款.csv", "资金岗", "schedule",
        "day=日期 payment=支付分 fees=费用分 released=退还分 outflow=合计分",
    )


def _manager(batch: Batch):
    batch.table(
        "分店周报.csv", "区域经理", "branches.items",
        "store=门店 sales=销售分 refunds=退货分 net=净额分 quantity=净销量千分件 "
        "tickets=销售票数 average=客单分 member_bp=会员占比基点 cost=净成本分 margin=毛利分",
    )
    batch.table(
        "商品贡献.csv", "品类经理", "ranking",
        "rank=排名 code=货号 net=净额分 margin=毛利分 value=排名指标 "
        "share_bp=贡献基点 cumulative_bp=累计贡献基点 class=层级",
    )
    batch.table(
        "毛利分解.csv", "经营分析", "walk.products",
        "code=货号 stage=类型 opening=上期分 closing=本期分 movement=变动分 volume=销量分 "
        "price=售价分 procurement=进价分 added=新品分 removed=退市分 adjustment=调整分 rounding=尾差分",
    )
    batch.table(
        "商品关联.csv", "采购", "association.pairs",
        "base=主货号 related=关联货号 together=同购票数 exposure=主商品票数 "
        "support_bp=支持度基点 confidence_bp=置信度基点 lift_bp=提升度基点 related_margin=关联毛利分",
    )
    if "progress" in batch.result:
        batch.table(
            "预算进度.csv", "门店主管", "progress.stores",
            "store=门店 ref=计划号 metric=指标 planned=计划数 applied=进度数 posted=实绩数 "
            "remaining=尚差 achievement_bp=完成基点",
        )
    if "stock" in batch.result:
        batch.table(
            "商品周转.csv", "库存岗", "stock.items",
            "store=门店 sku=货号 name=名称 opening=期初 closing=期末 closing_value=库存分 "
            "sold_bp=售罄基点 turns_milli=周转千分次 gmroi_bp=毛利回报基点",
        )
    if "labor" in batch.result:
        batch.table(
            "时段人效.csv", "排班主管", "labor.intervals",
            "store=门店 start=起 end=止 visitors=客流 tickets=成交 conversion_bp=转化基点 "
            "staff=人数 wages=工资分 per_hour=每小时净销分",
        )
    batch.printer("周报全册.prn", "经营分析", list(batch.result["forms"].values()))


def _labels(batch: Batch):
    work = batch.result["production"]
    batch.table(
        "签纸申请.csv", "印签室", work["run"]["labels"],
        "serial=签号 ref=申请号 sku=货号 name=商品 template=版式 zone=货区 shelf=位置 "
        "copy=联次 assigned=领签人 packet=来源批次",
    )
    batch.table(
        "机台作业.csv", "领班", work["plan"]["machines"],
        "station=机号 printer=岗位 stock=用纸 labels=签数 millimetres=长度毫米 time_ms=机时毫秒",
    )
    batch.table(
        "走纸记录.csv", "印签员", "shift.printed",
        "station=机号 job=作业 serial=签号 sku=货号 code=商品码 stock=纸张 reel=卷号 slot=卷内位置 operator=印签员",
    )
    batch.table(
        "印量核对.csv", "签收岗", "audit.labels",
        "serial=签号 ref=申请号 sku=货号 printed=已印 waste=损耗 state=核对 shelf=位置",
    )
    batch.table(
        "拼版位置.csv", "核样岗", work["proof"]["positions"],
        "page=页 number=序 serial=签号 sku=货号 left=横向毫米 top=纵向毫米 width=宽毫米 height=高毫米 rotated=转向",
    )
    for i, job in enumerate(work["files"]["files"], 1):
        batch.exchange(f"机头{i:02d}.lpr", job["station"], job, job["labels"])
    book = batch.result["book"]
    batch.add("送审样册.html", "门店主管", book["html"].encode("utf-8"), "UTF-8", book["pages"])
    batch.printer("领签单.prn", "领签岗", batch.result["receipts"]["forms"])
    if "materials" in batch.result:
        batch.table(
            "耗材流水.csv", "仓库", "materials.materials",
            "item=物料 title=名称 opening=开班量 used=领用量 scrap=损耗 balance=结余 "
            "charged=费用分 loss=报损分 closing=余值分 reorder=建议补料量 packs=包数",
        )
    if "walk" in batch.result:
        from .labels.field_unit import field_file

        walk = batch.form["walk"]
        scan = field_file("巡架", work["reference"], walk["readings"])
        batch.exchange("巡架回盘.lyd", "现场主管", scan, scan["count"])
        batch.table(
            "现场记录.csv", "楼面主管", "walk.entries",
            "serial=签号 sku=货号 shelf=货架 name=商品 price=价格 state=状态 "
            "owner=领签人 installed=换签时刻 checked_by=复核人 confirmed=复核时刻",
        )
    if "routes" in batch.result:
        batch.table(
            "巡架路线.csv", "换签员", "routes.visits",
            "clerk=人员 sequence=顺序 source=出发点 destination=下一站 path=行走路线 "
            "metres=米数 shelf=货架 start=出发 arrival=抵达 finish=预计完成 labels=签数",
        )
    if "recalls" in batch.result and batch.result["recalls"]["jobs"]:
        batch.table(
            "撤签与补签.csv", "下一班", "recalls.jobs",
            "action=作业 at=计划时间 serial=签号 shelf=货架 sku=货号 name=商品 operator=经办人",
        )


def _transfer(batch: Batch):
    from .depstore.folder import Folder, compile_folder

    for number, sheet in enumerate(batch.form["folders"], 1):
        if "data" in sheet:
            payload = sheet["data"]
        else:
            payload = compile_folder(
                sheet["machine"], sheet["reference"], sheet["day"], sheet["documents"],
            )["data"]
        body = base64.b64decode(payload)
        count = Folder.open(body).cover.items
        batch.add(f"原卷{number:02d}.dpb", "移交室", body, "DPB1", count)
    for number, report in enumerate(batch.result["report"]["reports"], 1):
        batch.exchange(f"承接日报{number:02d}.dps", report["store"], report, report["count"])
    batch.table(
        "批次状态.csv", "档案员", "report.documents",
        "machine=原机号 parcel=卷号 seq=行次 ref=原单 root=首发单 action=动作 revision=修订号 "
        "business_day=营业日 original_store=原店 state=入账情况 net=净销分 tickets=票数",
    )
    batch.table(
        "转录清单.csv", "承接单位", "report.groups",
        "from_store=原店 previous=原柜 store=现店 counter=现柜 link=接续关系 "
        "documents=单数 net=净销分 cost=成本分 fee=扣点分 retention=保证金分 payable=实付分",
    )
    batch.table(
        "原单位核对.csv", "移交单位", "control.entries",
        "store=原店 day=营业日 reference=签收单 reported_net=应收分 net=转录分 "
        "net_difference=差额分 reported_tickets=原票数 tickets=已收票数 state=结论 signed=交接人",
    )
    if batch.result["status"]["follow_up"]:
        batch.table(
            "补报清单.csv", "营运部", "status.follow_up",
            "store=原店 day=营业日 due=应交日 manager=负责人 expected=应收份数 received=实收份数 "
            "left=未收份数 delay=迟报天数 state=状态",
        )
    if "carried" in batch.result:
        batch.table(
            "承前余额.csv", "付款会计", "carried.balances",
            "seller=商户 currency=币种 documents=单据数 amount=应付 carried=原单位已付 remaining=余额 "
            "in_reserve=含保证金 available=本日可付 difference=核对差额",
        )
    batch.printer("交接签收联.prn", "移交单位与承接单位", batch.result["print"]["forms"])


def _merchant(batch: Batch):
    batch.table(
        "商户应付.csv", "付款会计", "summary.summary",
        "seller=商户 title=名称 currency=币种 opening=期初 credit=本期增加 debit=本期冲抵 "
        "closing=期末 due=到期 overdue=逾期 restricted=受限 deposit_balance=质保金 difference=核对差额",
    )
    batch.table(
        "应付发生.csv", "往来会计", "intake.history",
        "ref=单号 issued=记账日 seller=商户 currency=币种 source=原始单据 memo=摘要 "
        "amount=原额 offset=冲抵 frozen=争议金额 deduction=核减 net=净额",
    )
    batch.table(
        "质保金.csv", "资金主管", "reserve.lines",
        "ref=应付单 seller=商户 contract=合同 currency=币种 counter=柜组 issued=发生日 "
        "due=到期 ready_on=发款日 held=计提 remaining=余额 ready=可付",
    )
    batch.table(
        "账款核销.csv", "明细账", "settlement.assignments",
        "payment=银行回单 date=入账日 seller=商户 currency=币种 order=应付单 "
        "applied=本次核销 outstanding=余款 returned=后续退汇 original=原转账",
    )
    for number, roll in enumerate(batch.result["payment_file"]["batches"], 1):
        batch.exchange(f"汇款{number:02d}.bfi", "出纳", roll, roll["count"])
    confirmed = batch.result["confirmation"]
    if confirmed:
        batch.table(
            "回盘核对.csv", "出纳", confirmed["batches"],
            "batch=批号 account=账户 currency=币种 amount=指令金额 paid=实际转账 returned=退汇 "
            "awaiting=待确认 replacement=需重付 net=实付 fee=费用 debit=银行扣款 difference=差额",
        )
        if confirmed["reissue"]:
            batch.table(
                "退汇重办.csv", "出纳", confirmed["reissue"],
                "ref=付款单 seller=商户 order=应付单 bank=银行 currency=币种 reissue=需重付 reason=原因",
            )
    batch.printer("往来核对单.prn", "联营商户", batch.result["forms"]["forms"])


POSITIONS = {
    item.code: item
    for item in [
        Position("labels", "印签巡架", "label-shift", _labels, "labels.md"),
        Position("cashier", "柜台交班", "post-shift", _cashier, "README.md"),
        Position("receiving", "验收入库", "dock-costs", _receiving, "warehouse.md"),
        Position("service", "会员总台", "club-shift", _service, "club.md"),
        Position("scale", "秤台变价", "key-rollout", _scale, "branches.md"),
        Position("count", "盘点交接", "shelf-day", _count, "branches.md"),
        Position("night", "夜班作业", "overnight", _night, "dispatch.md"),
        Position("region", "区域收款", "retail-close", _regional, "currency.md"),
        Position("closing", "财务结账", "fx-closing", _closing, "currency.md"),
        Position("manager", "经营周会", "operations", _manager, "reports.md"),
        Position("transfer", "柜组移交", "transfer-round", _transfer, "transfer.md"),
        Position("merchant", "商户结款", "merchant-cycle", _merchant, "merchant.md"),
        Position("department", "联营专柜", "counter-calendar", _department, "department.md"),
    ]
}
