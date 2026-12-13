"""地区报送格式和各岗位常用表式。"""

from copy import deepcopy
from dataclasses import dataclass
import json

from infrastructure.runtime import BusinessError, encode
from infrastructure.transport import get, post
from services.merchandise import baskets
from services.reporting import period
from . import sources, publisher


def column(key, title, kind='text', footer=None, **options):
    result = {'key':key,'label':title,'format':kind,**options}
    if footer:
        result['summary'] = footer
    return result


def money(key, title, **extra):
    return column(key,title,'money',extra.pop('summary','sum'),**extra)


def count(key, title, **extra):
    return column(key,title,'integer',extra.pop('summary','sum'),**extra)


def units(key, title):
    return column(key,title,'quantity','sum')


def percent(key, title, a=None, b=None, **options):
    if a is not None and b is not None:
        options['summary'] = '=RATE(['+a+'],['+b+'])'
    return column(key,title,'ratio',**options)


def expression(key, title, formula, kind='money', footer=True, **extra):
    return column(key,title,kind,'='+formula if footer else None,expression=formula,**extra)


def sheet(source, name, columns, **options):
    return {'source':source,'name':name,'columns':columns,**options}


def stores():
    return sheet('network','门店表现',[
        column('name','门店',width=30),count('open_days','营业日'),count('tickets','小票数'),
        money('net','销售净额',bar=True),money('margin','毛利'),money('previous','上期净额'),
        percent('growth_bp','增幅',summary='=GROWTH([net],[previous])*10000',alert='[growth_bp] < 0'),
        percent('share_bp','区域占比',summary='sum')
    ],order_by='net',order='desc',caption='原币明细见各门店月表。')


def trend():
    return sheet('sales','营业日走势',[
        column('day','营业日','date'),count('tickets','小票数',summary='overall'),
        money('sales','销售额'),money('refunds','退款'),money('net','净销售',bar=True),
        expression('basket','客单均价','[net]/[tickets]'),
        expression('cumulative','累计净额','RUNNING([net])',footer=False),
        expression('trend','七日均值','MOVING([net],7)',footer=False)
    ],dimensions=['day'],order_by='day',caption='退货按实际办理日冲减，累计从所选期间首日开始。')


def categories():
    return sheet('sales','品类表现',[
        column('category','品类',width=22),count('tickets','小票数',summary='overall'),
        money('net','净销售',bar=True),money('margin','毛利'),
        percent('margin_bp','毛利率','margin','net',alert='[margin_bp]<2500'),
        money('prior_net','上期净销售'),money('delta_net','增减额'),
        percent('share_bp','销售占比',summary='sum')
    ],dimensions=['category'],compare=True,order_by='net',order='desc',
        caption='小票数按期间内实际销售单号去重。浅橙色标记毛利率低于 25% 的品类。')


def frontline():
    return sheet('sales','收银交接',[
        column('operator','柜员'),count('tickets','收款笔数'),count('return_tickets','售后笔数'),
        money('sales','销售额'),money('refunds','退货额'),money('net','销售净额',bar=True),
        percent('return_bp','退销比','refunds','sales'),money('member_sales','会员净额'),
        percent('member_bp','会员贡献','member_sales','net')
    ],dimensions=['operator'],order_by='net',order='desc')


def category_items():
    return sheet('sales','商品明细',[
        column('category','类别'),column('sku','货号'),column('name','商品名称',width=30),
        units('quantity','销量'),money('discount','让利'),money('net','实际净额'),money('margin','毛利'),
        percent('margin_bp','毛利率','margin','net'),money('tax','含税额')
    ],dimensions=['category','sku','name'],groups=['category'],order_by='net',order='desc',
        caption='散称商品按千克计，成件商品按基本销售单位计。')


def checkout():
    return sheet('sales','营业渠道',[
        column('source','渠道'),count('tickets','收款笔数'),money('net','净销售',bar=True),
        count('members','会员人数',summary='overall'),money('member_sales','会员净额'),
        expression('per_head','人均消费','[member_sales]/[members]'),
        expression('items','每单件数','[quantity]/[tickets]','quantity'),
        column('quantity','实销数量','quantity','sum',hidden=True)
    ],dimensions=['source'],order_by='net',order='desc')


def stock():
    return sheet('inventory','存货占用',[
        column('name','品类'),count('products','品种'),units('qty_milli','在手量'),
        units('reserved_milli','预留'),units('blocked_milli','冻结'),units('available_milli','可用量'),
        money('value','存货成本',bar=True),count('low_stock','低于补货点'),count('empty','无可售数量')
    ],options={'group':'category'},caption='数量使用各品种库存基本单位。')


def supply():
    return sheet('buying','供应商履约',[
        column('name','供应商',width=32),count('documents','订单数'),money('requested_amount','订单金额'),
        money('received_amount','已验收',bar=True),money('refused_amount','拒收金额'),
        percent('value_bp','金额达成','received_amount','requested_amount'),
        percent('timely_bp','准时率','timely','lines',alert='[timely_bp]<9000'),
        count('lines','订货行数',hidden=True),count('timely','准时行数',hidden=True)
    ],options={'group':'supplier_id'},order_by='requested_amount',order='desc')


def range_report():
    return sheet('products','品类结构',[
        column('key','品类'),count('count','在册种数'),count('displayed','上架'),
        count('sales_count','动销'),count('main','核心种数'),count('slow','长期未售'),
        percent('coverage_bp','动销率','sales_count','count'),money('net','净额'),
        money('stock','在手成本',bar=True)
    ],options={'group_by':'category'})


def members():
    return sheet('customers','来客组成',[
        column('name','分类'),count('count','会籍数'),count('active','活跃'),
        count('new','新增'),count('multiple','多次到店'),percent('repeat_bp','复购率','multiple','active'),
        count('receipts','小票数'),money('net','销售净额',bar=True),
        expression('average','人均','[net]/[active]')
    ],options={'group':'segment'})


def start_period():
    items = [percent('period_'+str(n),'首月' if n==0 else '第 %d 月'%(n+1)) for n in range(6)]
    return sheet('cohort','会员留存',[
        column('cohort','批次'),count('members','入会数'),count('bought','已首购'),*items
    ],options={'group':'month','basis':'joined','periods':6},
        caption='每栏为该批入会人员在相应期间的消费比例，未到的月份留空。')


def promotions():
    return sheet('promo','活动让利',[
        column('name','活动',width=32),column('starts','开始','date'),column('ends','结束','date'),
        count('tickets','关联票',summary='overall'),money('benefit','让利'),money('recovered','退回'),
        money('expense','实占预算'),money('attributed','分摊销售',bar=True)
    ],options={'credit':'proportional'},caption='多项优惠同时使用时，按各项实付让利的比例分摊。')


def tie_in():
    return sheet('baskets','跨品联购',[
        column('base_name','基准品',width=25),column('related_name','联购品',width=25),
        count('together','联购笔数'),percent('support_bp','支持度'),
        percent('confidence_bp','置信度'),percent('lift_bp','提升度'),
        money('related_total','联购品净额'),money('related_margin','联购毛利')
    ],options={'minimum':3,'top':3},order_by='related_margin',order='desc',top=30,totals=False)


def arrival():
    return sheet('visitors','分日客流',[
        column('key','营业日','date'),count('incoming','到店'),count('outgoing','离店'),
        count('staff','员工'),count('visitors','访客',bar=True),count('parties','顾客组数'),
        percent('share_bp','客流占比',summary='sum')
    ],options={'group':'day'},order_by='key')


def service():
    return sheet('yield','分时人效',[
        column('key','时段'),count('visitors','进店'),count('parties','客群'),
        count('tickets','小票数'),percent('conversion_bp','转化率','tickets','parties'),
        money('net','成交净额',bar=True),money('wages','人工成本'),
        money('contribution','扣人工毛利'),percent('labor_bp','用工占比','wages','net')
    ],options={'group':'hour'},order_by='key')


def time_sheet():
    return sheet('attendance','班次考勤',[
        column('staff','工号'),column('role_at_work','岗位'),column('business_date','营业日','date'),
        column('start','到岗','time'),column('finish','离岗','time'),
        count('planned','排班'),count('actual','实际'),count('overtime','加班'),count('paid','计薪')
    ],groups=['staff'],order_by='business_date',caption='工时按分钟统计，间休以签回的班次联为准。')


def financial():
    return sheet('trial','科目余额',[
        column('account','科目'),column('title','名称',width=27),column('normal','方向'),
        money('open_amount','期初',summary='none'),money('debit','本期借方'),money('credit','本期贷方'),
        money('balance','期末',summary='none')
    ],caption='借贷双方按会计期间核对。')


def aim():
    return sheet('performance','销售进度',[
        column('value','门店'),count('days','日数',summary='max'),money('planned','全期目标'),
        money('expected','应完成'),money('posted','实际销售',bar=True),money('delta','超欠'),
        percent('achievement_bp','完成进度','posted','planned'),percent('pace_bp','达成率','posted','expected')
    ],options={'metric':'net','group':'store'})


def shops():
    return sheet('concessions','联营销售',[
        column('title','商户',width=30),count('days','售卖天数',summary='overall'),
        count('counters','专柜数'),money('net','销售净额',bar=True),money('income','经营收入'),
        percent('fee_bp','综合费率','income','net'),money('due','应付货款'),money('retained','质保金'),
        money('discrepancy','合同调整',alert='ABS([discrepancy])>0')
    ],options={'group':'tenant'},order_by='net',order='desc')


def leasing():
    return sheet('premises','楼面收益',[
        column('floor','楼层'),column('unit','铺位'),column('name','名称'),
        column('meters','营业面积','decimal','sum',expression='[area]/100'),
        percent('utilization_bp','使用率'),money('income','扣点与服务费'),money('rent','租金'),
        money('total','经营收入'),money('meter_day','日均平效',summary='none')
    ],groups=['floor'],order_by='unit')


def trade_accounts():
    return sheet('merchant','分户核对',[
        column('tenant','商户号'),column('name','商户',width=30),money('obligations','已立账'),
        money('deductions','核减'),money('paid','实付'),money('payable','到期'),
        money('frozen','争议'),money('balance','结余'),money('book','总账'),
        money('variance','差额',alert='[variance]<>0')
    ],order_by='tenant')


STANDARD = {
    'mall':('联营结算月报','联营会计',[shops,leasing,trade_accounts]),
    'manager':('店长经营月报','门店营运',[categories,trend,frontline,checkout]),
    'regional':('地区联席会议','区域管理',[stores,categories,trend]),
    'buyers':('商品部周会','商品部',[range_report,stock,supply,tie_in]),
    'membership':('会员与促销','会员部',[members,start_period,promotions]),
    'time':('人事交接表','人事管理',[arrival,service,time_sheet]),
    'accounts':('财务收付核对','财务部',[financial,frontline,checkout]),
    'items':('动销清单','商品部',[category_items]),
    'plan':('销售目标追踪','计划岗',[aim,trend])
}


def registered(name):
    if name not in STANDARD:
        raise BusinessError('未登记的业务表式 '+str(name))
    title,desk,make = STANDARD[name]
    sheets = []
    for index,factory in enumerate(make,1):
        data = factory()
        data.update(code=name+'-'+str(index))
        sheets.append(data)
    return {'title':title,'department':desk,'sheets':sheets,'template':name}


def input_data(form):
    entry = registered(form['template']) if form.get('template') else {}
    entry.update(form)
    if not entry.get('sheets'):
        raise BusinessError('请至少选择一张报表')
    if not entry.get('title'):
        entry['title'] = entry['sheets'][0].get('name','营运报表')
    return entry


def generate(ctx, form, values):
    source = input_data(form)
    selection = {**source.get('settings',{}),**values}
    span = period.selection(ctx,selection)
    sheets = []
    parameters = selection.get('params',{})
    for index,part in enumerate(source['sheets'],1):
        sample = sources.read(ctx,part,span,selection)
        style = {k:v for k,v in part.items() if k not in ('options','source','dimensions','period','rows')}
        style.setdefault('code','S%02d'%index)
        style.setdefault('name',sources.SERIES.get(part.get('source','sales'),'经营报表'))
        style.setdefault('subtitle',sample.description)
        sheets.append({
            **style,'rows':sample.rows,'overall':sample.totals,'currency':sample.currency,
            'params_used':parameters
        })
    author = selection.get('editor') or ctx.data.get('operator') or '营运主管'
    return publisher.book(ctx,source['title'],span,sheets,author,source.get('footnote'))


@get('/forms')
def available(ctx):
    catalog = []
    for name,(title,dept,items) in STANDARD.items():
        catalog.append({
            'id':name,'title':title,'department':dept,'pages':len(items),
            'sheets':[fn()['name'] for fn in items]
        })
    return {'templates':catalog,'sources':sources.SERIES,'sales_fields':sources.DIMENSIONS}


@get('/forms/templates/<name>')
def template(ctx, name):
    return registered(name)
