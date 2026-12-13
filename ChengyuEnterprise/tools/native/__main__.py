"""柜台配套作业工具。每个作业接收一个 JSON 数据包。"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from foundation import bridge, counter, drawer, forecast, sourcing, stock
from foundation import distribution, freight, purchasing, receiving, returns, slotting
from foundation import commission, periods, aftercare, bank_match, books, certificates, debts, end_of_day
from foundation import member, campaign_xml, campaigns, passbook, club, club_counter, coupons, card_archive
from foundation import branch_sync, devices, printshop, shelf_count
from foundation import dispatching, job_pool, job_journal, station_port, work_calendar, overnight
from foundation import summary, merchandising, sales_cube, sales_import, sales_plan
from foundation import sales_traffic, stock_yield, report_book
from foundation import cash_fx, clearing_fx, forex, foreign_tender, fx_reports, revaluation, timebook
from integrations.legacy import handheld, priceboard, tape, quote_sheet, depstore
from integrations.legacy.depstore import catalogue, contracts, ledger, bank_roll, seller_report
from foundation import disbursement, apportion, symbol
from integrations.legacy.labels import stock as label_stock
from integrations.legacy.labels import device as label_device
from integrations.legacy.labels import layout, proof, materials, routes, spool, walk, workshop
from integrations.legacy.labels import program as label_program
from integrations.legacy.labels import field_unit, counter as sign_counter
from integrations.legacy.depstore import folder, crosswalk, cutover, migration_report
from foundation.abi import RegisterError
from . import counter_files, exchange_files
from .front_office import (
    check_prices,
    compare_packs,
    convert_pack,
    decode_label,
    encode_label,
    print_receipt,
)

GROUPS = {
    "签纸与换价": {
        "bar-encode": (symbol.encode_symbol, "编制商品条码和库内单号条纹"),
        "bar-read": (symbol.read_symbol, "识读模组或试扫的黑白宽度"),
        "bar-inspect": (symbol.inspect_symbols, "抽查试印条码、空白区和线宽"),
        "label-stations": (label_device.station_cards, "查签纸设备和可用印签格式"),
        "label-calibrate": (label_device.calibration, "测量签纸横移和累计走纸误差"),
        "label-shelf": (label_stock.shelf_orders, "按价表、临时价和陈列位开货架签"),
        "label-weight": (label_stock.weighed_orders, "电子秤实称回单转成包装签"),
        "label-carton": (label_stock.carton_orders, "按验收入库批次和整箱数开箱签"),
        "label-short": (label_stock.reduced_orders, "用临期决策开批次活动签"),
        "label-merge": (label_stock.merge_orders, "合并各岗签条并编制流水号"),
        "label-reprint": (label_stock.replacement, "选择坏签和卷内区间重新排印"),
        "label-plan": (label_device.assign_stations, "按纸张、机型、卷存安排印签"),
        "label-draw": (layout.render_ticket, "将一张签排成机头绘制指令"),
        "label-batch": (layout.render_batch, "成批生成图元并列出排印意见"),
        "label-preview": (proof.proof, "查看一张签的实物尺寸矢量图"),
        "label-pages": (proof.page_proofs, "在整张打印纸拼印样签和裁切标记"),
        "label-book": (proof.proof_book, "生成可在浏览器打印的连续样册"),
        "label-write": (label_program.write_programs, "分机输出 LP 签纸程序"),
        "label-read": (label_program.read_program, "回读 LP 走纸和实际条纹"),
        "label-check": (label_program.program_checks, "按领签申请核验程序中的商品和签号"),
        "label-production": (workshop.production_run, "订签、排印、下发前核对和送审"),
        "label-spool": (spool.spool_shift, "各机并行传送、换纸和续印"),
        "label-receive": (spool.reconcile_shift, "勾对领签、走纸和扫码领取"),
        "label-sheet": (workshop.receipt_sheet, "按申请岗印制领签联"),
        "label-walk": (walk.shop_walk, "货架现场换签、复核、损坏和转交登记"),
        "label-route": (routes.walk_route, "分配现场换签任务及行走路线"),
        "label-prices": (walk.scan_prices, "核对在架签价和收银机试扫"),
        "label-retire": (walk.retire_cards, "编制活动终止撤签和坏签补领清单"),
        "label-cost": (materials.material_costs, "分摊签纸、碳带消耗和废签成本"),
        "label-stock": (materials.coverage_plan, "按预期印量估计耗材和领用卷数"),
        "label-hours": (materials.machine_time, "按实际走纸统计机时和开机费"),
        "label-list": (field_unit.tasks_for, "制作货架签的现场核对清单"),
        "label-scan": (field_unit.field_file, "把巡架机操作封装为签回批单"),
        "label-upload": (field_unit.read_events, "核对巡架机交回的扫码记录"),
        "label-csv": (field_unit.field_import, "从签收表格生成 LYD 手持机文件"),
        "label-history": (sign_counter.issue_history, "合并现场记录，追查一张签的去向"),
        "label-shift": (workshop.label_shift, "办理门店印签班、交接与巡架"),
    },
    "联营柜组": {
        "counter-turnover": (depstore.turnover, "生成定宽营业日报和扣点合计"),
        "counter-import": (depstore.read_turnover, "核对营业日报柜组与尾注"),
        "counter-guide": (catalogue.directory, "查看柜台档案、联营合同和日报字段"),
        "counter-calendar": (catalogue.contract_calendar, "按合同计算应付和留存返还日"),
    },
    "柜组移交": {
        "counter-split": (apportion.split_counter, "按柜组移交表拆分营业行和票数"),
        "folder-pack": (folder.compile_folder, "将原始日报和更正通知装订成批"),
        "folder-read": (folder.receive_folder, "开卷核对原始日报和交接状态"),
        "folder-join": (folder.concatenate_folders, "按机号和台账状态合订多卷"),
        "counter-links": (crosswalk.link_directory, "查询旧柜号接续表和适用日期"),
        "transfer-sheet": (crosswalk.transfer_sheet, "单张营业日报换为新柜组和新费率"),
        "transfer-book": (cutover.migrate_counters, "合并移交批次、原件修订和人工核准"),
        "transfer-check": (migration_report.register_control, "旧门店签收联和核准日报核对"),
        "transfer-days": (migration_report.completeness, "按旧门店营业计划查迟报和缺单"),
        "transfer-opening": (migration_report.carry_accounts, "以新柜台和历史付款编制承前余额"),
        "transfer-forms": (migration_report.activation_forms, "套印原单位和承接单位联次"),
        "transfer-round": (migration_report.transfer_round, "联营换档、批次迁移、催补和结转联办"),
    },
    "商户结款": {
        "counter-terms": (contracts.counter_terms, "核对商户合同、生效范围和续约"),
        "vendor-orders": (ledger.vendor_orders, "从联营日报立应付及保证金明细"),
        "pay-ledger": (disbursement.apply_payments, "核销转账、退汇和留存返还"),
        "vendor-aging": (disbursement.vendor_aging, "按商户或柜组出具应付账龄表"),
        "reserve-return": (ledger.release_schedule, "按日或月排质保金到期返还"),
        "pay-plan": (disbursement.propose_transfers, "按银行户头余额和手续费安排发款"),
        "pay-export": (bank_roll.bank_exchange, "拆分渠道付款批次并编写转账文件"),
        "pay-review": (bank_roll.read_requests, "读回柜面转账文件核计本金和费用"),
        "bank-receipts": (bank_roll.receipt_batch, "转抄银行回单及退汇"),
        "pay-confirm": (bank_roll.confirm_transfers, "合并银行回盘与柜面回单"),
        "vendor-statement": (seller_report.merchant_statement, "编制商户往来分户账及发票清单"),
        "vendor-invoices": (seller_report.compare_invoices, "核对联营商户开票金额"),
        "vendor-forms": (seller_report.merchant_forms, "套打联营商户往来核对单"),
        "vendor-returns": (seller_report.signed_returns, "收回商户签章并登记意见"),
        "merchant-cycle": (ledger.merchant_cycle, "柜组月结、银行回盘、往来对账联办"),

    },
    "经营报表": {
        "rollup": (summary.rollup, "按分组编码归并销售、退款、成本和毛利"),
        "rank": (summary.ranking, "按经营指标排行和贡献分层"),
        "indicator": (summary.compare, "比较本期、上期和计划"),
        "comparison": (summary.statement, "逐组比较当期、上期和预算"),
        "sales-import": (sales_import.import_windows, "汇入柜台小票、售后、会员及区域收款回单"),
        "sales-journal": (sales_cube.sales_journal, "建立原币和报表币两套销售明细"),
        "sales-table": (sales_cube.sales_table, "多级门店和商品分析及逐项追查"),
        "sales-matrix": (sales_cube.pivot_sales, "按门店、品类等生成交叉报表"),
        "sales-match": (sales_import.tie_out, "对照柜台日结和经营明细"),
        "basket-links": (merchandising.basket_links, "分析小票中同时购买的商品"),
        "adjacency": (merchandising.adjacency, "按关联销售和走道距离试排商品陈列"),
        "margin-walk": (merchandising.margin_walk, "将毛利变化分解为销量、售价和进价等影响"),
        "trading-calendar": (sales_plan.trading_calendar, "分店营业时段和月度权重日历"),
        "allocate-plan": (sales_plan.allocate_plan, "按营业日和门店分配目标"),
        "track-plan": (sales_plan.track_plan, "按营业进度核对目标和实绩"),
        "same-store": (sales_plan.like_for_like, "按共同营业日比较同店表现"),
        "rolling-sales": (report_book.rolling_sales, "按完整开店日历计算移动日均和趋势"),
        "sales-flags": (report_book.report_flags, "按经营规则提取待查项目"),
        "footfall": (sales_traffic.footfall, "接收客流计数器和门区修正"),
        "store-yield": (sales_traffic.store_yield, "按门店时段核算坪效、人效和客流转化"),
        "staff-demand": (sales_traffic.staffing_demand, "结合客群和服务时长预排人员"),
        "stock-yield": (stock_yield.turnover_book, "逐批计算周转、售罄和剩余保质期"),
        "markdown": (stock_yield.markdown_round, "测算临期品的调价和清退建议"),
        "operating-forms": (report_book.report_sheets, "按联次打印分店、商品和周转报表"),
        "operations": (report_book.operating_report, "成套合并经营周报与商品分析"),
    },
    "区域收付与折算": {
        "fx-quote": (forex.quote_amount, "按两边本币报价折合目标币"),
        "fx-lines": (forex.convert_lines, "按逐行报价整批折算"),
        "fx-fee": (forex.fee_quote, "计算兑换手续费与实入金额"),
        "rate-spread": (forex.spread, "由中间价和差价点数编制双向牌价"),
        "rate-board": (forex.market_board, "读取某一时点可用牌价"),
        "fx-batch": (forex.market_batch, "按不同交易时刻和地区匹配牌价"),
        "rate-import": (quote_sheet.read_rates, "读入银行外币牌价表"),
        "rate-export": (quote_sheet.write_rates, "按挂牌单位输出牌价表"),
        "rate-print": (quote_sheet.edit_rates, "生成柜台收付参考价"),
        "rate-publish": (quote_sheet.post_rates, "按地区下发价表及恢复离线门店"),
        "fx-split": (cash_fx.distribute, "按整单折算额分配行级尾差"),
        "fx-return": (cash_fx.return_schedule, "试算分次原币退款"),
        "float-day": (cash_fx.cash_profile, "按时段收支估计备用金"),
        "float-round": (cash_fx.float_from_book, "分柜台读取原币现金流水和补钞建议"),
        "currency-cash": (cash_fx.counter_cash, "分币种登记配钞、兑换和交班"),
        "currency-shift": (foreign_tender.currency_shift, "混合币种收款和退货"),
        "fx-invoice": (foreign_tender.translated_invoice, "按报表币种折合整单价税"),
        "fx-check": (foreign_tender.confirm_channel, "原币收单交接勾兑"),
        "retail-close": (fx_reports.retail_close, "营业终了联合处理外币票据和对账"),
        "fx-ledger": (revaluation.revalue, "供应商与客户分户核销和重估"),
        "fx-age": (revaluation.aging_report, "外币往来账龄"),
        "fx-cash-due": (revaluation.cash_due, "编制到期收付日历"),
        "fx-clearing": (clearing_fx.clearing_round, "集团内部门店转账及冲抵"),
        "fx-deposits": (clearing_fx.clearing_statement, "银行双向回单与清算通知核对"),
        "fx-closing": (fx_reports.closing_package, "期末重估、清算和报表成套作业"),
        "local-days": (timebook.opening_table, "计算门店营业时段和共同开账窗口"),
        "local-time": (timebook.assign_dates, "将柜台收单时刻归入各地营业日"),
        "delivery-time": (timebook.route_clock, "跨区运输与卸货窗口"),
    },
    "后台作业与交接": {
        "task-order": (bridge.task_order, "按优先级与等待时间排列后台任务"),
        "dispatch-batch": (dispatching.dispatch_batch, "试排门店和通道并行名额"),
        "job-run": (job_pool.run_jobs, "由工作线程运行柜台作业并收回结果"),
        "port-log": (station_port.station_trace, "接单口的通知、转交和返还"),
        "port-report": (station_port.station_report, "汇总接单口占用及挂起记录"),
        "plan-window": (work_calendar.plan_window, "按设备、岗位和截止时刻安排任务"),
        "compare-staff": (work_calendar.staffing_options, "比较班组和设备配置"),
        "plan-sheet": (work_calendar.schedule_sheet, "排印作业轮候表"),
        "relay-day": (job_journal.relay_day, "柜台作业和清算回执交接"),
        "relay-sheet": (job_journal.statement_packet, "输出日包交接差额对账表"),
        "tape-write": (tape.write_tape, "生成 LX 柜台回执纸带"),
        "tape-read": (tape.read_tape, "核对 LX 纸带行序与尾注"),
        "tape-board": (tape.from_board, "将清算接收簿转出为回执纸带"),
        "tape-check": (tape.reconcile_tape, "回执纸带与柜台流水勾对"),
        "overnight": (overnight.overnight, "夜班联合排班、运行、清算和报表"),
        "job-totals": (overnight.job_totals, "汇总作业时长、忙碌度和待办"),
        "service-level": (overnight.service_level, "复核各类作业的承诺完成率"),
        "machine-time": (overnight.predict_duration, "按历史班次估计下次机时"),
        "station-load": (overnight.grouped_windows, "按时段列出岗位和设备用量"),
    },
    "门店交换与盘点": {
        "stock-compare": (devices.reconcile_stock, "按共同基线归并单品库存"),
        "stock-diff": (devices.count_review, "计算实盘差异与留货缺口"),
        "stock-join": (branch_sync.join_balances, "门店与总仓结存逐批归并"),
        "restock-list": (branch_sync.prepare_restock, "按门店最低库存提取要货清单"),
        "receive-pages": (branch_sync.collect_pages, "核对柜台日包的顺序和缺页"),
        "post-stock": (branch_sync.post_stock, "登记店存、预留、调拨和报损"),
        "branch-day": (branch_sync.import_day, "接收门店离线日包并试过账"),
        "branch-days": (branch_sync.roll_forward, "处理跨日补传和库存结转"),
        "station-export": (handheld.export_station, "将盘点记录写入手持机交换文件"),
        "station-import": (handheld.import_station, "从整单文件或传输报文中取回记录"),
        "station-check": (handheld.tray, "按串口分段试装卸盘点机"),
        "station-join": (handheld.receive_stations, "合并多台盘点机的上传记录"),
        "shelf-count": (shelf_count.count_session, "按封签与复盘记录编制盘盈亏单"),
        "shelf-day": (shelf_count.count_and_post, "从盘点机下发到库存调整联合试算"),
    },
    "设备与单据": {
        "paper-fit": (devices.paper_preview, "查看卷纸的字宽与折行"),
        "paper-form": (printshop.stationery, "生成套打联次及本页小计"),
        "paper-count": (printshop.count_sheet, "分区打印盘点表和差异复核表"),
        "paper-stock": (printshop.stock_sheet, "分店打印库存流水"),
        "paper-queue": (printshop.print_queue, "串行打印、缺纸续打和补联"),
        "short-code": (priceboard.key_code, "给秤键商品取简码"),
        "plan-keys": (priceboard.plan_keys, "按货区与销量分配电子秤键位"),
        "key-changes": (priceboard.patch_keys, "生成电子秤换档差异文件"),
        "key-file": (priceboard.key_file, "制作制表符分栏的整机价目表"),
        "key-compare": (priceboard.compare_keys, "对照门店实机回传键位"),
        "key-test": (priceboard.weigh_samples, "电子秤称重与扫码复核"),
        "key-rollout": (priceboard.key_rollout, "生成分区键帽、价目表与试称记录"),
        "shelf-labels": (priceboard.shelf_labels, "按货架顺序排印多联价签"),
    },
    "会员服务台": {
        "grade": (member.grade, "按会员级别查阅权益"),
        "campaign-book": (campaign_xml.read_book, "读取商品部 XML 活动册"),
        "offers-session": (campaigns.offers_session, "模拟活动组合与预算占用"),
        "passbooks": (passbook.passbooks, "逐笔登记积分与到期通知"),
        "coupons": (coupons.coupon_book, "券批次发放、兑换与冲回"),
        "grade-review": (club.club_review, "续会、晋级与家庭消费资格"),
        "birthday": (club.birthday_window, "生成生日礼预发清单"),
        "spending": (club.members_by_spend, "按最近日期、频次与金额分群"),
        "club-shift": (club_counter.club_shift, "联合处理积分、券、赠品及退货"),
        "club-clearing": (club_counter.reconcile_club, "复核供应商活动经费"),
        "card-import": (card_archive.load_archive, "读入纸卡历史批次"),
        "card-export": (card_archive.print_archive, "输出柜台卡表交换文本"),
        "card-merge": (card_archive.migrate_cards, "联营柜卡表转换与归户"),
        "member-offer": (member.member_offer, "会员折让、活动和积分联合计算"),
    },
    "售后与核算": {
        "return-note": (returns.credit_note, "按原交易行计算退货与原路退款"),
        "refund-route": (returns.route, "试算组合支付退款分配"),
        "period-table": (periods.period_table, "编制四四五会计月历"),
        "bank-days": (periods.bank_schedule, "估算到账日与收款周历"),
        "counter-record": (commission.counter_record, "生成专柜营业日报"),
        "counter-fee": (commission.counter_statement, "按合同结算联营扣点"),
        "floor-statement": (commission.floor_summary, "从每日登记表归并专柜结算单"),
        "aftercare": (aftercare.aftercare, "退换货登记与销售单余额"),
        "sales-book": (books.sales_book, "记账凭证、试算平衡及期间损益"),
        "bank-clear": (bank_match.bank_clear, "渠道结算与银行流水勾兑"),
        "credit-book": (debts.collect_terms, "单位往来、收款核销和账龄"),
        "gift-book": (certificates.gift_book, "预售卡签发、使用与跨店清算"),
        "cashier-day": (end_of_day.cashier_day, "交班、收单与销售日报核对"),
        "cashier-period": (end_of_day.settlement_days, "多日营业与备用金结转"),
    },
    "采购与配送": {
        "stock-sheet": (forecast.stock_sheet, "按采购日历试算补货与供货天数"),
        "compare-bids": (sourcing.compare_bids, "采购询价和整包到岸成本比较"),
        "release": (stock.release, "计算单货号批次分配和剩余保质期"),
        "wave": (stock.dispatch_wave, "按多门店要货单组织拣选波次"),
        "cycle-count": (stock.cycle_count, "不停业盘点差异及复核建议"),
        "purchase-round": (purchasing.purchase_round, "按部门预算会签采购计划"),
        "receive-goods": (receiving.receive_goods, "收货、验货及待检商品核准"),
        "invoice-review": (purchasing.invoice_review, "匹配订货、实收与发票明细"),
        "dock-costs": (purchasing.dock_costs, "汇总到货台账与入库成本"),
        "allocate": (freight.allocate, "将拼车费用分摊到入库批次"),
        "compare-routes": (freight.compare_routes, "承运线路及运费报价比较"),
        "pallet": (slotting.plan_pallet, "装板层数与混排建议"),
        "put-away": (slotting.put_away, "结合货位容量和温区安排上架"),
        "schedule-bays": (slotting.schedule_bays, "月台预约与卸货时间表"),
        "ration": (distribution.ration, "紧缺品门店配给"),
        "campaign": (distribution.campaign, "多门店联动补货建议"),
        "delivery-board": (distribution.delivery_board, "按配送线路调配车辆"),
    },
    "柜台与交班": {
        "post-shift": (counter.post_shift, "按先后顺序处理一个柜台的班内作业"),
        "subtotal": (bridge.basket, "计算一张未付款销售单"),
        "tender": (drawer.tender, "计算分次付款与找赎"),
        "close-drawer": (drawer.close, "按资金流水编制交班表"),
        "make-change": (drawer.make_change, "给出当前钱箱的找零组合"),
        "print-sale": (print_receipt, "按指定卷纸重排销售凭证"),
    },
    "条码与价格": {
        "read-scale": (decode_label, "识读计量或计价标签"),
        "print-scale": (encode_label, "按电子秤预设键生成标签"),
        "check-prices": (check_prices, "核算柜台变价单及优先次序"),
        "split-pack": (convert_pack, "整箱与零散销售单位折算"),
        "compare-packs": (compare_packs, "比较不同包装的单位价格"),
    },
}


def arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("job", nargs="?", help="作业名称，不填则浏览目录")
    parser.add_argument("input", nargs="?", default="-", help="JSON 工作表或设备文件，省略时从标准输入读取 JSON")
    parser.add_argument("-o", "--output", type=Path, help="输出工作表或设备文件，格式由扩展名确定")
    parser.add_argument("--compact", action="store_true", help="每个作业输出一行")
    parser.add_argument("--batch", action="store_true", help="输入文件每行一个独立作业")
    parser.add_argument("--find", metavar="关键词", help="按岗位、名称或说明查找作业")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--describe", action="store_true", help="查看作业参数及使用说明")
    mode.add_argument("--sample", action="store_true", help="输出该作业的示例输入")
    mode.add_argument("--demo", action="store_true", help="用门店操作手册的数据执行一次")
    parser.add_argument("--pick", default="", help="从结果取指定字段，如 orders.0.lines")
    parser.add_argument("--fields", nargs="+", help="分栏输出字段，可写为 字段=标题")
    parser.add_argument("--format", default="", choices=("json", "csv", "tsv", "text"),
                        help="输出格式，默认按文件扩展名选择")
    parser.add_argument("--encoding", help="文件输出编码，分栏表默认 UTF-8 BOM")
    parser.add_argument("--source-encoding", default="", help="对接设备文字文件的输入编码")
    return parser.parse_args()


GUIDES = {
    "签纸与换价": "labels.md",
    "联营柜组": "department.md",
    "柜组移交": "transfer.md",
    "商户结款": "merchant.md",
    "经营报表": "reports.md",
    "区域收付与折算": "currency.md",
    "后台作业与交接": "dispatch.md",
    "门店交换与盘点": "branches.md",
    "设备与单据": "branches.md",
    "会员服务台": "club.md",
    "售后与核算": "finance.md",
    "采购与配送": "warehouse.md",
    "柜台与交班": "README.md",
    "条码与价格": "README.md",
}


def list_jobs(keyword: str = "") -> None:
    for group, jobs in GROUPS.items():
        selected = [
            (label, text) for label, (_, text) in jobs.items()
            if keyword.casefold() in f"{group} {label} {text}".casefold()
        ]
        if selected:
            print(f"{group}    tools/native/{GUIDES[group]}")
            for label, caption in selected:
                print(f"  {label:22} {caption}")
            print()
    print("在作业名后使用 --describe 查看参数，--sample 取样表，--demo 直接试算。")


def records(source, batch: bool):
    if batch:
        for line in source:
            if line.strip():
                yield json.loads(line)
    else:
        yield json.load(source)


def main() -> int:
    args = arguments()
    if not args.job:
        list_jobs(args.find or "")
        return 0
    jobs = {name: handler for group in GROUPS.values() for name, (handler, _) in group.items()}
    if args.job not in jobs:
        print(f"未登记的作业：{args.job}", file=sys.stderr)
        return 2

    from contextlib import ExitStack

    if args.describe:
        group = next(title for title, choices in GROUPS.items() if args.job in choices)
        fn, caption = GROUPS[group][args.job]
        counter_files.show_job(args.job, fn, caption, "tools/native/" + GUIDES[group])
        return 0

    kind = counter_files.destination(args.output, args.format)
    compact = args.batch or args.compact
    exchange = exchange_files.device_output(args.output, args.format)
    try:
        with ExitStack() as stack:
            if args.sample or args.demo:
                from .samples import Workbook
                incoming = [Workbook(jobs).data(args.job)]
            elif args.input == "-":
                incoming = records(sys.stdin, args.batch)
            else:
                path = Path(args.input)
                form = exchange_files.device_input(args.job, path, args.source_encoding)
                if form is not None:
                    incoming = [form]
                else:
                    source = stack.enter_context(path.open("r", encoding="utf-8-sig"))
                    incoming = records(source, args.batch)
            target = None
            for sequence, data in enumerate(incoming, 1):
                response = data if args.sample else jobs[args.job](**data)
                selected = counter_files.select(response, args.pick)
                if exchange:
                    file = args.output
                    if args.batch:
                        file = file.with_name(f"{file.stem}.{sequence:04d}{file.suffix}")
                    exchange_files.save_device(file, exchange, selected, args.encoding)
                    continue
                body = counter_files.encode(selected, kind, compact, args.fields)
                if args.output:
                    if target is None:
                        args.output.parent.mkdir(parents=True, exist_ok=True)
                        codec = args.encoding or ("utf-8-sig" if kind in {"csv", "tsv"} else "utf-8")
                        target = stack.enter_context(args.output.open("w", encoding=codec, newline=""))
                    target.write(body)
                else:
                    sys.stdout.write(body.replace("\r\n", "\n") if sys.platform == "win32" else body)
    except RegisterError as error:
        print(f"柜台状态 {error.code}，{error}", file=sys.stderr)
        return 1
    except (ValueError, TypeError, KeyError, IndexError, OSError) as error:
        print(f"无法识读作业数据，{error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
