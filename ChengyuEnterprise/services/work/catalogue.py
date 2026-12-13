"""日间服务、批处理和设备任务使用同一张作业卡。"""

from dataclasses import dataclass
from infrastructure.runtime import BusinessError


@dataclass(frozen=True)
class Definition:
    title:str
    lane:str
    unit:str
    default_priority:int = 4
    produces:str = ''


LANES = [
    ('counter','日间营业','auto',2),
    ('report','运营报表','auto',1),
    ('exchange','区域交换','auto',1),
    ('depot','仓库交接','auto',1),
    ('night','夜间批次','manual',1),
    ('service','客服中心','auto',1),
]

CARD = {
    'gate_readings': Definition('门岗收带','counter','笔',5),
    'rail_prepare': Definition('晨会夹条下发','depot','张',6),
    'rail_receipts': Definition('价签回条认领','counter','批',5),
    'rail_inspect': Definition('清点货架签位','depot','位',4),
    'film_prepare': Definition('营业留存联缩印','report','张',4),
    'film_review': Definition('档案室逐卷核对','report','项',3),
    'film_send': Definition('营业卷送总目','exchange','卷',4),
    'film_sign': Definition('总目批复领回','exchange','卷',5),
    'film_service': Definition('调阅室借条回转','exchange','张',5),
    'film_book': Definition('档案交接册','report','页',4,'营业档案'),
    'agency_mail': Definition('会办付款凭单递送','exchange','张',6),
    'agency_delivery': Definition('会办回执领用','service','张',5),
    'agency_expire': Definition('异店申请到期清点','service','单',4),
    'district_files': Definition('会核底稿套印','report','页',4,'会核底稿'),
    'district_reconcile': Definition('区域营业核对','report','组',5),
    'district_cycle': Definition('区域账务递送','exchange','张',6),
    'district_ack': Definition('区域账务回执','exchange','份',5),
    'edition_update': Definition('前台资料领用','exchange','张',5),
    'edition_receipts': Definition('柜面装订回执','exchange','张',5),
    'tenant_statement': Definition('商户往来对账','report','户',5,'商户核对联'),
    'form_report': Definition('经营表式发行','report','行',3,'经营报表'),
    'stock_check': Definition('门店库存检查','depot','件',4,'库存检查表'),
    'store_summary': Definition('营业快报','counter','单',6,'营业快报'),
    'price_list': Definition('商品价目表','report','项',3,'门店价目表'),
    'sync': Definition('门店数据同步','exchange','张',7),
    'order_export': Definition('销售单据导出','report','笔',3,'营业流水'),
    'branch_prices': Definition('价签更换清单','depot','份',4,'价签更换'),
    'label_run': Definition('货架价签打印','depot','张',5),
    'paper_queue': Definition('重启打印队列','counter','单',7),
    'ledger_extract': Definition('财务凭证导出','report','行',4,'明细账'),
    'member_cards': Definition('制卡档案交换','exchange','张',3,'会籍卡表'),
    'points_expire': Definition('会员积分到期处理','service','户',4),
    'reserve_expire': Definition('预留到期核销','depot','行',6),
    'online_close': Definition('超时订单处理','service','单',6),
    'online_notice': Definition('发送线上单通知','service','条',5),
    'online_report': Definition('即时零售日汇总','report','行',4,'线上交易渠道汇总'),
    'network_upload': Definition('收银簿转送','exchange','份',5),
    'inventory_publish': Definition('中心仓余额抄送','exchange','项',3),
    'price_receive': Definition('门店接收价令','exchange','条',5),
    'vendor_daily': Definition('供应商待交清册','report','单',3,'供应商催货清册'),
    'daybook': Definition('柜组营业日记','report','项',4,'柜组营业日记'),
    'write_off': Definition('盘盈盘亏审批表','depot','项',4,'盘差报告'),
    'consignment': Definition('景福联营交接表','exchange','张',5,'景福交接'),
    'price_change': Definition('调价批复','counter','项',5),
    'counter_post': Definition('终端清算交接','counter','笔',6),
    'statement_close': Definition('门店日结','night','日',7),
    'tax_breakdown': Definition('不含税单价表','report','项',3,'商品税价换算'),
    'scale_download': Definition('电子秤键盘价表更新','depot','键',4),
    'credit_report': Definition('储值变动导出','service','笔',4,'储值流水'),
    'cash_pouch': Definition('现金室班结袋复核','report','班',5,'现金室交接汇总'),
    'bulk_receipt': Definition('采购入库台账','depot','项',4,'到货验收表'),
}


def lookup(name):
    if name not in CARD:
        raise BusinessError('请选择已登记的营业任务')
    return CARD[name]


def installed():
    return [{'kind':key,'title':item.title,'lane':item.lane,'priority':item.default_priority,
             'unit':item.unit,'document':item.produces} for key,item in CARD.items()]
