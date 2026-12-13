"""楼面经营月报。源表按日清单、已生效合同和资金实付汇总。"""

from collections import Counter,defaultdict
from dataclasses import dataclass, field

from infrastructure.runtime import BusinessError
from infrastructure.transport import get
from services.merchandise.baskets import branches_in
from services.reporting import period
from . import daily, closing, agreements, payables, rent, tenancy


BRANCH_KEYS = ('store','zone','floor','category','tenant','unit','lease','plan','day','month')
NAMES = {
    'store':'网点','floor':'楼层','zone':'区域','tenant':'商户','category':'业态',
    'unit':'铺位','lease':'专柜','plan':'合同类别','day':'营业日','month':'月份'
}


def postings(ctx, span, selected, data):
    for store in selected:
        branch = rent.subsidiary(ctx,store)
        register = ctx.rows(
            """SELECT id FROM mall.mall_folio WHERE store_id=? AND business_date BETWEEN ? AND ?
               AND status='approved' ORDER BY business_date,cycle""",(store,*span.values))
        for signed in register:
            record = daily.show(branch,signed['id'])
            day = record['business_date']
            schedule = closing.calculation(branch,record)
            for row,review in zip(record['rows'],schedule['lines']):
                if any(data.get(k) and data[k]!=row[k] for k in ('tenant','lease','counter','contract')):
                    continue
                fixed = review['estimate']
                yield {
                    'store':store,'tenant':row['tenant'],'counter':row['counter'],'label':row['trade_name'],
                    'lease':row['lease'],'day':day,'month':day[:7],'contract':row['contract'],
                    'sales':row['sales'],'refunds':row['refunds'],'tickets':row['tickets'],
                    'return_tickets':row['return_tickets'],'cost':row['cost'],'tax':row['tax'],
                    'quantity':row['quantity'],'net':row['net'],'commission':fixed['fee'],
                    'service':fixed['service'],'due':fixed['payable'],'retained':fixed['retention'],
                    'discrepancy':fixed['payable']-row['payable'],'folio':record['id']
                }


@dataclass
class Segment:
    key: str
    title: str
    values: Counter = field(default_factory=Counter)
    counters: set = field(default_factory=set)
    stores: set = field(default_factory=set)
    tenants: set = field(default_factory=set)
    dates: set = field(default_factory=set)
    activity: set = field(default_factory=set)

    def add(self, record, layout):
        self.counters.add(record['lease'])
        self.stores.add(record['store'])
        self.tenants.add(record['tenant'])
        self.dates.add(record['day'])
        key = (record['lease'],record['day'])
        if key not in self.activity:
            self.values['space_days'] += layout['space']
            self.activity.add(key)
        for k in ('sales','net','refunds','tickets','return_tickets','tax','quantity','cost',
                  'commission','service','due','retained','discrepancy'):
            self.values[k] += record[k]

    def summarize(self, basis):
        v = self.values
        income = v['commission']+v['service']
        return {
            'key':self.key,'title':self.title,**v,'income':income,
            'days':len(self.dates),'counters':len(self.counters),'stores':len(self.stores),
            'tenants':len(self.tenants),'counter_days':len(self.activity),
            'share_bp':period.percentages(v['net'],basis),
            'products':period.ratio(v['quantity'],v['tickets']),
            'commission_bp':period.percentages(v['commission'],v['net']),
            'fee_bp':period.percentages(income,v['net']),
            'return_bp':period.percentages(v['refunds'],v['sales']),
            'per_sale':period.ratio(v['net'],v['tickets']),
            'daily':period.ratio(v['net'],len(self.dates)),
            'per_meter_day':period.ratio(v['net']*100,v['space_days']),
            'income_per_area':period.ratio(income*100,v['space_days'])
        }


def sections(ctx, span, selected, options):
    by = options.get('group','tenant')
    if by not in BRANCH_KEYS:
        raise BusinessError('请选择报表分组')
    summary = Segment('*','合计')
    panels = {}
    information = {}
    agreements_used = {}
    for movement in postings(ctx,span,selected,options):
        lease = movement['lease']
        clause = movement['contract']
        if lease not in information:
            information[lease] = ctx.one(
                '''SELECT l.space,l.unit,l.trade_name,u.zone,u.floor,t.name,t.category
                   FROM mall.counter_right l JOIN mall.mall_unit u ON l.store_id=u.store_id AND l.unit=u.code
                   JOIN mall.tenant t ON t.id=l.tenant WHERE l.id=?''',(lease,))
        if clause not in agreements_used:
            agreements_used[clause] = agreements.load(ctx,clause)
        layout = information[lease]
        attrs = {**layout,**movement,'plan':agreements_used[clause]['plan']}
        if any(options.get(k) and options[k]!=attrs[k] for k in ('zone','floor','plan','unit','category')):
            continue
        key = attrs[by]
        label = {
            'store':ctx.site.stores[movement['store']]['name'],'tenant':layout['name'],
            'lease':layout['trade_name']+' · '+layout['unit']
        }.get(by,key)
        if key not in panels:
            panels[key] = Segment(key,label)
        summary.add(movement,layout)
        panels[key].add(movement,layout)
    overall = summary.summarize(summary.values['net'])
    records = [p.summarize(summary.values['net']) for p in panels.values()]
    return {**span.fields,'group':by,'name':NAMES[by],'totals':overall,
            'rows':sorted(records,key=lambda r:-r['net'])}


@get('/mall/performance')
def performance(ctx):
    span = period.selection(ctx)
    shops,currency = branches_in(ctx,ctx.data)
    table = sections(ctx,span,shops,ctx.data)
    if ctx.data.get('comparison'):
        earlier = period.reference(ctx,span)
        prior = sections(ctx,earlier,shops,ctx.data)
        lookup = {r['key']:r for r in prior['rows']}
        lookup['*'] = prior['totals']
        for position in [*table['rows'],table['totals']]:
            old = lookup.get(position['key'],{})
            for key in ('net','income','tickets','counter_days'):
                before = old.get(key,0)
                position['prior_'+key] = before
                position['growth_'+key] = period.percentages(position.get(key,0)-before,before)
        table['previous'] = earlier.fields
    return {**table,'currency':currency,'branches':shops}


@get('/mall/floor-yield')
def rental_value(ctx):
    span = period.selection(ctx)
    sections_seen = sections(ctx,span,[ctx.store_id],{**ctx.data,'group':'unit'})
    by_unit = {x['key']:x for x in sections_seen['rows']}
    units = ctx.rows('SELECT * FROM mall.mall_unit WHERE store_id=? ORDER BY floor,zone,code',(ctx.store_id,))
    rows = []
    for unit in units:
        surface = tenancy.calendar(ctx,unit['code'],span.start,span.end)
        activity = by_unit.get(unit['code'],{})
        charge = ctx.value(
            """SELECT sum(s.portion) FROM mall.mall_share s JOIN mall.mall_rent r ON s.rent=r.id
               JOIN mall.counter_right l ON l.id=s.lease
               WHERE s.store_id=? AND l.unit=? AND r.month BETWEEN ? AND ? AND r.state='approved'""",
            (ctx.store_id,unit['code'],span.start[:7],span.end[:7]),0)
        amount = activity.get('net',0)
        paid = activity.get('income',0)
        area_days = span.days*unit['area']
        rows.append({
            'unit':unit['code'],'zone':unit['zone'],'floor':unit['floor'],'name':unit['name'],
            'area':unit['area'],'days':span.days,'leased_area_days':surface['leased_area_days'],
            'utilization_bp':surface['occupied_bp'],'revenue':amount,'income':paid,'rent':charge,
            'total':paid+charge,'meter_day':period.ratio(100*(paid+charge),area_days),
            'intensity':period.ratio(amount*100,surface['leased_area_days']),
            'days_open':activity.get('days',0),'shops':len(surface['leases'])
        })
    return {
        **span.fields,'store_id':ctx.store_id,'currency':ctx.store['currency'],'rows':rows,
        'totals':{k:sum(r[k] for r in rows) for k in ('area','leased_area_days','revenue','income','rent','total')}
    }


@get('/mall/customer-share')
def cross_selling(ctx):
    span = period.selection(ctx)
    tenant = ctx.data.get('tenant')
    association = ctx.rows(
        """SELECT h.business_date, l.ticket,d.tenant,l.net AS value,d.lease,l.sku,l.source,
               t.member_id,t.net-t.refunded AS net,t.operator
           FROM mall.mall_folio h JOIN mall.mall_line l ON h.id=l.folio
           JOIN mall.mall_day d ON l.folio=d.folio AND l.posting=d.seq
           JOIN ticket t ON t.id=l.ticket
           WHERE h.store_id=? AND h.status='approved' AND h.business_date BETWEEN ? AND ?
              AND l.action='sale' ORDER BY h.business_date,l.ticket""",(ctx.store_id,*span.values))
    groups = defaultdict(list)
    for row in association:
        groups[row['ticket']].append(row)
    table = defaultdict(Counter)
    people = defaultdict(set)
    partners = defaultdict(Counter)
    for key,events in groups.items():
        primary = events[0]
        contributions = Counter()
        for event in events:
            contributions[event['tenant']] += event['value']
        for code,value in contributions.items():
            if tenant and tenant!=code:
                continue
            member = primary['member_id']
            if member:
                people[code].add(member)
            attached = primary['net']-value
            shared = len(contributions)>1
            table[code].update(tickets=1,own=value,all=primary['net'],member_orders=int(bool(member)),
                               attached=attached,multi=int(shared),linked=int(attached>0))
            for other in contributions:
                if other!=code:
                    partners[code][other] += 1
    return {
        **span.fields,'tickets':len(groups),'currency':ctx.store['currency'],
        'rows':[{'tenant':name,**items,'members':len(people[name]),
                 'attach_bp':period.percentages(items['linked'],items['tickets']),
                 'together':[{'tenant':key,'tickets':n} for key,n in partners[name].most_common()]}
                for name,items in table.items()]
    }
