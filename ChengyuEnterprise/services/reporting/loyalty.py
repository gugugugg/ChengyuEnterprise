"""澄友会经营分层与客群变化。"""

from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from dataclasses import dataclass

from infrastructure.runtime import BusinessError, Request
from infrastructure.transport import get, post
from services.marketing import segments
from services.merchandise import baskets
from . import period, clients


SEGMENTS = {
    'champion':'高频高贡献','regular':'常客','first':'新到店','rising':'成长中',
    'ordinary':'一般到店','returning':'回流','watch':'关注','slowing':'减少到访',
    'quiet':'沉睡','unvisited':'未首购'
}


@dataclass
class Scale:
    recency: list
    visits: list
    net: list

    @classmethod
    def defaults(cls, currency):
        money = {
            'CNY':[10000,30000,80000,150000],'JPY':[2000,6000,16000,30000],
            'USD':[1500,4000,11000,20000]
        }
        return cls([7,21,45,90],[2,4,7,12],money[currency])

    @staticmethod
    def bounds(numbers):
        samples = sorted(numbers)
        if not samples:
            return [0]*4
        return [samples[round((len(samples)-1)*j/5)] for j in (1,2,3,4)]

    @classmethod
    def distribution(cls, rows):
        paid = [row for row in rows if row['visits']]
        return cls(*(cls.bounds(row[k] for row in paid) for k in ('recency','visits','net')))

    def assign(self, record):
        last = record['recency']
        r = 0 if last is None else 5-bisect_left(self.recency,last)
        f = (1+bisect_right(self.visits,record['visits'])) if record['visits'] else 0
        m = (1+bisect_right(self.net,record['net'])) if record['net'] else 0
        tag = self.label(record,r,f,m)
        weighted = 8*r+6*f+6*m
        return {
            **record,'r':r,'f':f,'m':m,'rfm':str(r)+str(f)+str(m),'score':weighted,
            'segment':tag,'title':SEGMENTS[tag]
        }

    def label(self, row, r, f, m):
        if r==0:
            return 'unvisited'
        if f==0:
            return 'quiet'
        if r>=4 and f>=4 and m>=4:
            return 'champion'
        if r>=3 and f>=3:
            return 'regular'
        if r<=2 and f>=3:
            return 'slowing'
        if r<=2:
            return 'watch'
        if row['previous'] and row['since']:
            days = (period.date_of(row['since'])-period.date_of(row['previous'])).days
            if days>=self.recency[-1]:
                return 'returning'
        if not row['previous'] and row['visits']==1:
            return 'first'
        if r>=4 and m>=3:
            return 'rising'
        return 'ordinary'


def build(directory, span, data, rating=None):
    people = directory.records(span)
    if not rating:
        if data.get('scale')=='relative':
            rating = Scale.distribution(people)
        else:
            rating = Scale.defaults(directory.currency)
        for axis in ('recency','visits','net'):
            if data.get(axis+'_bounds'):
                limits = sorted(int(s) for s in baskets.codes(data[axis+'_bounds']))
                if len(limits)!=4:
                    raise BusinessError('每一维请填写四个分界值')
                setattr(rating,axis,limits)
    return [rating.assign(row) for row in people],rating


def selected(rows, data):
    for property_name,column in (('classification','segment'),('grade','rfm'),('preferred','preferred'),
                                 ('channel','channel'),('first_shop','first_shop')):
        values = baskets.codes(data.get(property_name))
        if values:
            rows = [entry for entry in rows if entry[column] in values]
    for field in ('score','net','visits','recency','balance','points'):
        low = data.get('min_'+field)
        high = data.get('max_'+field)
        if low is not None:
            rows = [r for r in rows if r[field] is not None and r[field]>=int(low)]
        if high is not None:
            rows = [r for r in rows if r[field] is not None and r[field]<=int(high)]
    return rows


def metrics(records):
    totals = Counter()
    firsts = 0
    best = 0
    seen = 0
    for row in records:
        seen += 1
        for k in ('receipts','net','visits','balance','points','savings','coupons','redeemed','score','units'):
            totals[k] += row[k] or 0
        best += int(row['score']>=80)
        totals['active'] += int(row['visits']>0)
        totals['multiple'] += int(row['visits']>1)
        totals['cross_store'] += int(row['shops']>1)
        totals['multi_channel'] += int(row['channels']>1)
        firsts += int(row['previous'] is None and row['visits']>0)
    return {
        **totals,'count':seen,'new':firsts,'high':best,
        'repeat_bp':period.percentages(totals['multiple'],totals['active']),
        'multishop_bp':period.percentages(totals['cross_store'],totals['active']),
        'average_score':period.ratio(totals['score'],seen),
        'amount_per_person':period.ratio(totals['net'],totals['active']),
        'amount_per_ticket':period.ratio(totals['net'],totals['receipts']),
        'visits_per_100':period.ratio(totals['visits']*100,totals['active'])
    }


def compare(rows, group):
    groupings = defaultdict(list)
    for record in rows:
        groupings[record[group]].append(record)
    combined = metrics(rows)
    groups = []
    for key,entries in groupings.items():
        result = metrics(entries)
        groups.append({
            'code':key,'name':SEGMENTS.get(key,key) or '其他',**result,
            'share_bp':period.percentages(result.get('net',0),combined.get('net',0)),
            'reach_bp':period.percentages(len(entries),len(rows))
        })
    return combined,sorted(groups,key=lambda d:-d['count'])


def ranked(rows, data):
    field = data.get('sort','score')
    if field not in ('score','recency','visits','net','average','per_visit','shops','last','balance','points'):
        raise BusinessError('请选择分值、频次、消费、最近到店或可用余额')
    available = [r for r in rows if r[field] is not None]
    missing = [r for r in rows if r[field] is None]
    reverse = data.get('order','desc')=='desc'
    return sorted(available,key=lambda r:r[field],reverse=reverse)+missing


def view(ctx, data):
    span = period.selection(ctx,data,days=180)
    register = clients.Directory(ctx,span.end,data)
    rows,marks = build(register,span,data)
    selected_rows = selected(rows,data)
    return register,span,marks,selected_rows


@get('/reports/loyalty')
def customer_base(ctx):
    data = ctx.data
    register,span,rating,rows = view(ctx,data)
    group = data.get('group','segment')
    if group not in ('segment','rfm','r','f','m','home','preferred','channel','level','enrolment','status'):
        raise BusinessError('请选择客群、RFM、门店或会籍等级')
    total,groups = compare(rows,group)
    return {
        **register.stats,**span.fields,'bounds':vars(rating),'group':group,'groups':groups,
        'totals':total,**baskets.sliced(ranked(rows,data),data)
    }


@post('/reports/loyalty/segment')
def create(ctx):
    title, = ctx.fields('title')
    registry,span,marks,rows = view(ctx,ctx.data)
    qualified = [row for row in ranked(rows,ctx.data) if row['status']=='active']
    if ctx.data.get('top'):
        qualified = qualified[:int(ctx.data['top'])]
    if not qualified:
        raise BusinessError('所选结果没有可用会籍')
    name = ctx.data.get('description') or '%s 至 %s · %d 人'%(span.start,span.end,len(qualified))
    opts = {
        'title':title,'description':name,'operator':ctx.data.get('operator','会员部'),
        'member_filter':{'ids':[row['member'] for row in qualified]}
    }
    request = Request(ctx.site,ctx.store_id,opts,ctx.db)
    return {**segments.create(request),'count':len(qualified),'bounds':vars(marks),'branches':registry.shops}


def migrations(current, previous, group):
    old = {row['member']:row for row in previous}
    fresh = {row['member']:row for row in current}
    cells = defaultdict(Counter)
    members = []
    for code in sorted(set(old)|set(fresh)):
        prior = old.get(code,{})
        recent = fresh.get(code,{})
        left = prior.get(group) or 'unvisited'
        right = recent.get(group) or 'unvisited'
        before = prior.get('net',0)
        after = recent.get('net',0)
        change = recent.get('score',0)-prior.get('score',0)
        cells[left,right].update(
            count=1,previous=before,current=after,change=after-before,
            gains=int(change>0),losses=int(change<0),movement=change)
        members.append({
            'member':code,'name':(recent or prior)['name'],'before':left,'after':right,'change':change,
            'previous_amount':before,'current_amount':after,'delta':after-before,
            'last':recent.get('last'),'home':(recent or prior)['home'],'inner':left==right
        })
    return cells,members


@get('/reports/loyalty/movements')
def flows(ctx):
    span = period.selection(ctx,days=90)
    prior = period.reference(ctx,span)
    until = max(span.end,prior.end)
    directory = clients.Directory(ctx,until)
    group = ctx.data.get('group','segment')
    if group not in ('segment','rfm','preferred','channel'):
        raise BusinessError('分层变化支持客群、分值、偏好门店与渠道')
    before,ratings = build(directory,prior,ctx.data)
    after,_ = build(directory,span,ctx.data,ratings)
    cells,members = migrations(after,before,group)
    source,destination = Counter(),Counter()
    stable = 0
    for (a,b),values in cells.items():
        source[a] += values['count']
        destination[b] += values['count']
        if a==b:
            stable += values['count']
    rows = []
    for (a,b),values in cells.items():
        rows.append({
            'before':a,'after':b,**values,'movement_bp':period.percentages(values['count'],source[a]),
            'origin_bp':period.percentages(values['count'],destination[b])
        })
    for k in ('before','after'):
        if ctx.data.get(k):
            members = [r for r in members if r[k]==ctx.data[k]]
    if baskets.switches(ctx.data,'changed'):
        members = [r for r in members if not r['inner']]
    return {
        **directory.stats,'period':span.fields,'previous':prior.fields,'group':group,
        'stable':stable,'before':dict(source),'after':dict(destination),
        'cells':sorted(rows,key=lambda row:-row['count']),**baskets.sliced(members,ctx.data)
    }


def itinerary(parties, interval):
    pathways = defaultdict(Counter)
    visitors = defaultdict(set)
    stores = defaultdict(set)
    timeline = []
    for customer in parties:
        events = customer.in_range(interval.first,interval.last)
        if not events:
            continue
        previous = None
        for sale in events:
            stores[sale.store].add(customer.code)
            if previous and previous.store!=sale.store:
                key = previous.store,sale.store
                visitors[key].add(customer.code)
                elapsed = (sale.day-previous.day).days
                pathways[key].update(
                    count=1,days=elapsed,sales=sale.net,first_sales=previous.net,
                    same_day=int(elapsed==0),home=int(sale.store==customer.shop))
                timeline.append({
                    'member':customer.code,'home':customer.shop,'origin':previous.store,'to':sale.store,
                    'left':previous.ref,'right':sale.ref,'since':previous.day.isoformat(),
                    'until':sale.day.isoformat(),'days':elapsed,'net':sale.net
                })
            previous = sale
    result = []
    for (source,target),details in pathways.items():
        number = len(visitors[source,target])
        result.append({
            'origin':source,'to':target,**details,'members':number,
            'switch_bp':period.percentages(number,len(stores[source])),
            'incoming_bp':period.percentages(number,len(stores[target])),
            'usual_days':period.ratio(details['days'],details['count'])
        })
    return sorted(result,key=lambda row:-row['members']),timeline


@get('/reports/loyalty/itinerary')
def branches(ctx):
    span = period.selection(ctx,days=90)
    directory = clients.Directory(ctx,span.end)
    paths,steps = itinerary(directory.audience(span.end),span)
    for key,field in (('origin','origin'),('destination','to')):
        if ctx.data.get(key):
            paths = [r for r in paths if r[field]==ctx.data[key]]
            steps = [r for r in steps if r[field]==ctx.data[key]]
    return {**directory.stats,**span.fields,'paths':paths,**baskets.sliced(steps,ctx.data)}
