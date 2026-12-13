"""营运工作簿可用的业务表。取数单位保持与营业簿一致。"""

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta

from foundation import sales_cube
from infrastructure.runtime import BusinessError, Request
from services.finance import closing
from services.merchandise import baskets, assortment, scorecard
from services.purchasing import performance
from services.reporting import period, network, facts, campaigns, inventory, loyalty, clients
from services.roster import output, traffic, timecards
from services.stock import layout


@dataclass
class Data:
    rows: list
    totals: dict = field(default_factory=dict)
    currency: str = ''
    description: str = ''


def display_columns(rows, columns):
    return [{k:r.get(k) for k in columns} for r in rows]


DIMENSIONS = {
    'store':'门店','department':'柜组','category':'品类','sku':'货号','name':'品名',
    'brand':'品牌','unit':'单位','supplier':'供方','origin':'产地','buyer':'买手',
    'day':'营业日','month':'营业月','week':'营业周','weekday':'星期','hour':'小时',
    'operator':'经办人','member':'会员','ticket':'票号','source':'来源','action':'业务类型'
}
SHIFT = {
    'day':'日','weekday':'星期','hour':'小时','period':'时段','week':'营业周'
}
SERIES = {
    'sales':'销售汇总','network':'集团营业','inventory':'存货结构','buying':'采购执行',
    'customers':'会籍分层','cohort':'复购周期','performance':'目标实绩','baskets':'联购推荐',
    'promo':'促销核算','attendance':'考勤','yield':'营业人效','visitors':'客流统计',
    'trial':'总账余额','products':'月评组合','concessions':'联营业绩','premises':'租区收益','merchant':'商户往来'
}


def reduce_table(ctx, span, view, columns, compare):
    branches,currency = baskets.branches_in(ctx,ctx.data)
    if not columns or any(k not in DIMENSIONS for k in columns):
        raise BusinessError('请选择已登记的销售资料维度')
    values = facts.rows(ctx,span,branches,ctx.data)
    current = sales_cube.sales_table(values,columns,sort=view.get('rank_by',''))
    active = current['items']
    result = current['total']
    if compare:
        previous = period.reference(ctx,span)
        history = sales_cube.sales_table(facts.rows(ctx,previous,branches,ctx.data),columns)
        prior = {tuple(r[k] for k in columns):r for r in history['items']}
        for row in active:
            a = prior.get(tuple(row[k] for k in columns),{})
            prior_values(row,a)
        prior_values(result,history['total'])
    if 'store' in columns:
        for row in active:
            row['store_name'] = ctx.site.stores[row['store']]['name']
    if 'sku' in columns and 'name' not in columns:
        names = dict(ctx.db.execute('SELECT sku,name FROM item'))
        for row in active:
            row['name'] = names.get(row['sku'],row['sku'])
    title = '、'.join(ctx.site.stores[k]['name'] for k in branches)
    return Data(active,result,currency,title)


def prior_values(row, previous):
    for field in ('tickets','sales','margin','net','members','quantity'):
        now = row.get(field,0)
        before = previous.get(field,0)
        row['prior_'+field] = before
        row['delta_'+field] = now-before
        row['growth_'+field] = period.percentages(now-before,before)


def sales(ctx, span, view):
    fields = baskets.codes(view.get('dimensions')) or ['day']
    return reduce_table(ctx,span,view,fields,view.get('compare'))


def company(ctx, span, view):
    page = network.network(ctx)
    selection = view.get('level') or 'rows'
    if selection not in ('trend','rows','regions'):
        raise BusinessError('集团报表可按网点、地区或日期取数')
    fields = page[selection]
    if selection=='rows':
        rows = []
        for item in fields:
            amounts = {k[4:]:v for k,v in item.items() if k.startswith('cny_')}
            rows.append({**item,'local_net':item['net'],**amounts,'previous':item['previous_cny']})
    else:
        rows = fields
    description = '按期末汇率折算' if page['mode']=='closing' else '逐日折算人民币'
    return Data(rows,page['totals'],'CNY',description)


def stock(ctx, span, view):
    table = inventory.inventory(ctx)
    warehouse = table['warehouse_id']
    return Data(table['rows'],table['totals'],table['currency'],warehouse+' 在库余额 '+ctx.today)


def purchase(ctx, span, view):
    table = performance.report(ctx)
    currency = ctx.data.get('currency') or ctx.store['currency']
    rows = [r for r in table['rows'] if r['currency']==currency]
    totals = next((r for r in table['totals'] if r['currency']==currency),{})
    return Data(rows,totals,currency,'采购执行与交货率')


def member(ctx, span, view):
    listing = loyalty.customer_base(ctx)
    return Data(listing['groups'],listing['totals'],listing['currency'],'按期末最近到访和消费频次分层')


def cohort(ctx, span, view):
    page = clients.report(ctx)
    rows = []
    for row in page['rows']:
        basic = {k:row[k] for k in ('cohort','members','bought','converted_bp','repeat','repeat_bp','net')}
        for point in row['curve']:
            basic['period_'+str(point['index'])] = point['retention_bp']
        rows.append(basic)
    return Data(rows,{'members':page['people']},page['currency'],'各批会员自起始期起的实际到访比例')


def campaigns_table(ctx, span, view):
    data = campaigns.book(ctx,ctx.data)
    return Data(data['rows'],data['totals'],data['currency'],'活动单按 '+data['credit']+' 分配销售贡献')


def related(ctx, span, view):
    data = baskets.enrich(ctx,baskets.links(ctx,span,ctx.data))
    return Data(data['pairs'],data['sample'],data['currency'],'去重后共 %s 篮'%data['sample']['baskets'])


def performance_board(ctx, span, view):
    key, = ctx.fields('target')
    report = scorecard.board(ctx,key)
    return Data(report['rows'],{},report['currency'],report['name']+' '+report['as_of'])


def visitors(ctx, span, view):
    report = traffic.report(ctx)
    return Data(report['rows'],report['totals'],description='客流计校正后读数')


def staff_output(ctx, span, view):
    part = output.report(ctx)
    return Data(part['rows'],part['totals'],part['currency'],'按服务时间归集')


def staff_time(ctx, span, view):
    people = timecards.scan(ctx,span,ctx.data,ctx.store_id)
    records = []
    for row in people:
        if row['state'] not in ('confirmed','historical'):
            continue
        record = {k:row.get(k) for k in (
            'id','business_date','state','staff','role_at_work','start','finish','rest',
            'actual','paid','overtime','carry','late','early','absence','planned'
        )}
        record['paid'] = row['pay_minutes']
        records.append(record)
    return Data(records,description='已签工时和交班存根')


def product_group(ctx, span, view):
    report = assortment.matrix(ctx)
    return Data(report['rows'],{},report['currency'],'商品组合及实际评估范围')


def trial(ctx, span, view):
    listing = closing.balance_sheet(ctx)
    return Data(listing['lines'],listing['totals'],listing.get('currency',''),'借贷发生额及期末余额')


def concession(ctx, span, view):
    from services.concessions.analysis import performance
    table = performance(ctx)
    return Data(table['rows'],table['totals'],table['currency'],'按已签账的柜组日报归集')


def yields(ctx, span, view):
    from services.concessions.analysis import rental_value
    table = rental_value(ctx)
    return Data(table['rows'],table['totals'],table['currency'],'场租取报告期内各月份已审结的费用')


def accounts(ctx, span, view):
    from services.concessions import payables
    ledger = payables.compile_book(ctx,{**ctx.data,'as_of':span.end})
    table = payables.compare(ctx,ledger)
    return Data(table['rows'],table['totals'],table['currency'],'汇至 '+span.end+' 计入商户往来')


FETCH = {
    'concessions':concession,'premises':yields,'merchant':accounts,
    'sales':sales,'network':company,'inventory':stock,'buying':purchase,
    'customers':member,'cohort':cohort,'performance':performance_board,
    'promo':campaigns_table,'baskets':related,'attendance':staff_time,
    'visitors':visitors,'yield':staff_output,'products':product_group,'trial':trial
}


def read(ctx, view, window, options):
    series = view.get('source','sales')
    if series not in FETCH:
        raise BusinessError('未找到取数表 '+series)
    arguments = {**options,**view.get('options',{})}
    store = arguments.get('store_id') or ctx.store_id
    if store not in ctx.site.stores:
        raise BusinessError('未找到门店 '+store)
    request = Request(ctx.site,store,arguments,ctx.db)
    relative = view.get('period')
    span = window.prior(relative) if relative else window
    for name in ('month','range','days','from','to'):
        arguments.pop(name,None)
    arguments.update({'from':span.start,'to':span.end})
    block = FETCH[series](request,span,view)
    if not block.currency:
        block.currency = request.store['currency']
    return block
