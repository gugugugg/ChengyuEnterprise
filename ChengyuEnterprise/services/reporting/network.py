"""营业快报。以门店营业日为准折算，网点、区域及集团分享同一份本位币日表。"""

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date

from foundation import summary
from foundation.forex import convert
from infrastructure.runtime import BusinessError
from infrastructure.transport import get
from services.international import rates
from . import period, sales


REGION_NAMES = {'CN':'华东','JP':'关西','US':'北美西部'}
TRANSLATED = ('sales','refunds','cost','gross','discount','tax')
COUNTED = ('tickets','refund_count','qty_milli','return_milli','paid_lines','returned_lines','members')


@dataclass
class CurrencyView:
    ctx: object
    mode: str
    closing: str
    cache: dict = field(default_factory=dict)

    def locate(self, region, source, day):
        if self.mode=='closing':
            day = self.closing
        key = region,source,day
        if key not in self.cache:
            self.cache[key] = rates.board(self.ctx,source,day,region,'report')
        return self.cache[key]

    def read(self, shop, row):
        code = shop['currency']
        day = row['code']
        quote = self.locate(shop['region'],code,day)
        measure = {field:row[field] for field in COUNTED}
        for field in TRANSLATED:
            number = row[field]
            measure[field] = number if code=='CNY' else convert(number,code,'CNY',quote['rate'],'1')
        return {
            **sales.derive(measure),'key':shop['id'],'date':day,'currency':code,
            'rate':quote['rate'],'rate_date':quote['date'],'rate_ref':quote['id'],
            'original':{name:row[name] for name in (*TRANSLATED,'net','margin')}
        }


def listing(ctx):
    stores = list(ctx.site.stores.values())
    for key in ('region','currency','warehouse_id','format'):
        if ctx.data.get(key):
            stores = [r for r in stores if r[key]==ctx.data[key]]
    if ctx.data.get('branches'):
        raw = ctx.data['branches']
        selected = set(raw.split(',') if isinstance(raw,str) else raw)
        stores = [r for r in stores if r['id'] in selected]
    return stores


def branch(ctx, store, window, view):
    records, values = sales.collect(ctx,store['id'],window,ctx.data,'day')
    converted = [view.read(store,line) for line in records]
    return converted,values,sales.totals(converted)


def compare(a,b):
    return summary.compare(a,b)['growth_bp']


def group_label(day, group):
    if group=='week':
        parts = period.date_of(day).isocalendar()
        return '%04d-W%02d' % (parts.year,parts.week)
    if group=='month':
        return day[:7]
    if group=='quarter':
        return day[:4]+'-Q'+str((int(day[5:7])-1)//3+1)
    if group=='year':
        return day[:4]
    return day


def trend(window, group, records, show_empty=True):
    grouped = defaultdict(list)
    if show_empty:
        for day in window:
            grouped[group_label(day.isoformat(),group)]
    for line in records:
        grouped[group_label(line['date'],group)].append(line)
    results = []
    for key,rows in sorted(grouped.items()):
        active = set(row['key'] for row in rows)
        results.append({'date':key,'active':len(active),**sales.totals(rows)})
    return results


def table(ctx, stores, window, previous, mode, group):
    by_store = []
    values = []
    prior = []
    regions = defaultdict(list)
    comparison = defaultdict(list)
    view = CurrencyView(ctx,mode,window.end)
    old_view = CurrencyView(ctx,mode,previous.end)
    for store in stores:
        shop = store['id']
        daily,local,converted = branch(ctx,store,window,view)
        before,raw,old = branch(ctx,store,previous,old_view)
        region = store['region']
        values.extend(daily)
        prior.extend(before)
        regions[region].extend(daily)
        comparison[region].extend(before)
        by_store.append({
            'store_id':shop, 'name':store['name'],'region':region,'format':store['format'],
            'currency':store['currency'],'warehouse_id':store['warehouse_id'],'open_days':len(daily),
            **local,**{'cny_'+k:converted[k] for k in sales.MONEY_COLUMNS},
            'previous':raw['net'],'previous_cny':old['net'],'change':converted['net']-old['net'],
            'growth_bp':compare(converted['net'],old['net']),
            'local_growth_bp':compare(local['net'],raw['net']),
            'daily_cny':period.ratio(converted['net'],len(daily))
        })
    total = sales.totals(values)
    last = sales.totals(prior)
    total['growth_bp'] = compare(total['net'],last['net'])
    total['active'] = sum(row['open_days']>0 for row in by_store)
    by_store.sort(key=lambda row:(-row['cny_net'],row['store_id']))
    last_value = place = None
    for index,row in enumerate(by_store,1):
        if row['cny_net']!=last_value:
            place = index
            last_value = row['cny_net']
        row['rank'] = place
        row['share_bp'] = period.percentages(row['cny_net'],total['net'])
    territory = []
    for code,daily in regions.items():
        combined = sales.totals(daily)
        old = sales.totals(comparison[code])
        territory.append({
            'region':code,'name':REGION_NAMES[code],'previous':old['net'],
            'growth_bp':compare(combined['net'],old['net']),
            'share_bp':period.percentages(combined['net'],total['net']),**combined
        })
    return {
        'currency':'CNY',**window.fields,'group':group,'mode':mode,'comparison':previous.fields,
        'rows':by_store,'regions':territory,'trend':trend(window,group,values),
        'previous_trend':trend(previous,group,prior),'totals':total,'previous':last
    }


@get('/reports/network')
def network(ctx):
    window = period.selection(ctx)
    previous = period.reference(ctx,window)
    return table(ctx,listing(ctx),window,previous,ctx.data.get('mode','daily'),ctx.data.get('group','day'))


@get('/reports/network/days')
def days(ctx):
    window = period.selection(ctx)
    view = CurrencyView(ctx,ctx.data.get('mode','daily'),window.end)
    rows = []
    for store in listing(ctx):
        daily, local, converted = branch(ctx,store,window,view)
        rows.extend(daily)
    rows.sort(key=lambda item:(item['date'],item['key']))
    return {**window.fields,'currency':'CNY','rows':rows,'totals':sales.totals(rows)}


@get('/reports/network/contribution')
def contribution(ctx):
    window = period.selection(ctx)
    previous = period.reference(ctx,window)
    stores = listing(ctx)
    data = table(ctx,stores,window,previous,'daily','day')
    basis = CurrencyView(ctx,'daily',previous.end)
    per_unit = {r['id']:r for r in stores}
    overall = data['totals']['net']-data['previous']['net']
    lines = []
    for row in data['rows']:
        store = per_unit[row['store_id']]
        old = basis.locate(store['region'],store['currency'],previous.end)
        constant = convert(row['net'],row['currency'],'CNY',old['rate'],'1')
        mix = constant-row['previous_cny']
        exchange = row['cny_net']-constant
        change = row['change']
        base_transaction = period.ratio(row['previous_cny'],row['tickets'])
        flow = ctx.value(
            'SELECT COUNT(*) FROM ticket WHERE store_id=? AND business_date BETWEEN ? AND ?',
            (row['store_id'],*previous.values),0)
        count_effect = (row['tickets']-flow)*(base_transaction or 0)
        price_effect = mix-count_effect
        lines.append({
            'store_id':row['store_id'],'name':row['name'],'currency':row['currency'],
            'previous':row['previous_cny'],'current':row['cny_net'],'constant_rate':old['rate'],
            'constant':constant,'exchange':exchange,'price':price_effect,'volume':count_effect,
            'change':change,'share_bp':period.percentages(change,overall),
            'current_tickets':row['tickets'],'previous_tickets':flow
        })
    return {
        'current':window.fields,'previous':previous.fields,'currency':'CNY','rows':lines,
        'net_change':overall,'fx_component':sum(x['exchange'] for x in lines)
    }


@get('/reports/network/timeslot')
def time_heatmap(ctx):
    window = period.selection(ctx)
    slot = int(ctx.data.get('interval',60))
    if slot not in (15,30,60,120):
        raise BusinessError('时段长度可选15分钟、半小时、1小时或2小时')
    day_groups = defaultdict(Counter)
    range_totals = defaultdict(Counter)
    for store in listing(ctx):
        records = ctx.rows(
            """SELECT strftime('%w',business_date) weekday,business_date,
                      (CAST(substr(created_at,12,2) AS INTEGER)*60+
                       CAST(substr(created_at,15,2) AS INTEGER))/? AS pos,
                      COUNT(*) AS tickets,SUM(net) AS sales,COUNT(member_id) AS member_visits
               FROM ticket WHERE store_id=? AND business_date BETWEEN ? AND ?
               GROUP BY business_date,pos ORDER BY business_date,pos""",
            (slot,store['id'],*window.values))
        view = CurrencyView(ctx,'daily',window.end)
        for r in records:
            quote = view.locate(store['region'],store['currency'],r['business_date'])
            key = int(r['weekday']),r['pos']
            money = convert(r['sales'],store['currency'],'CNY',quote['rate'],'1')
            for dest in (day_groups[key],range_totals[r['pos']]):
                dest.update({'tickets':r['tickets'],'sales':money,'members':r['member_visits']})
    def cells(section):
        return [{'tickets':counter['tickets'],'sales':counter['sales'],'members':counter['members'],
                 'average':period.ratio(counter['sales'],counter['tickets'])} for counter in section]
    columns = ['%02d:%02d'%divmod(n,60) for n in range(0,1440,slot)]
    rows = []
    for i,weekday in enumerate(period.WEEKDAYS):
        day = (i+1)%7
        rows.append({'name':weekday,'slots':cells(day_groups[day,j] for j in range(len(columns)))})
    return {
        **window.fields,'interval':slot,'currency':'CNY','rows':rows,'columns':columns,
        'totals':cells(range_totals[j] for j in range(len(columns)))
    }
