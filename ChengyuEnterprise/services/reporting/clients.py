"""会籍消费视图。用门店记录追踪首购、再访、同店留存和商圈流向。"""

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date
from statistics import median

from infrastructure.runtime import BusinessError, Request, encode
from infrastructure.transport import get, post
from services.marketing import segments
from services.merchandise import baskets
from . import period


@dataclass(frozen=True,slots=True)
class Purchase:
    ref: str
    store: str
    member: str
    day: date
    at: str
    source: str
    sales: int
    discount: int
    refunded: int
    points: int
    coupon: str
    units: int

    @classmethod
    def read(cls, row):
        return cls(
            row['id'],row['store_id'],row['member_id'],period.date_of(row['business_date']),
            row['created_at'],row['source'],row['net'],row['discount'],row['refunded'] or 0,
            row['points_used'],row['coupon'],row['units'] or 0
        )

    @property
    def net(self):
        return self.sales-self.refunded


@dataclass
class Account:
    code: str
    name: str
    shop: str
    tier: str
    joined: str
    source: str
    favorite: str
    status: str
    balance: int
    points: int
    sales: list = field(default_factory=list)
    adjustments: list = field(default_factory=list)

    def record(self, purchase):
        if purchase.net>0:
            self.sales.append(purchase)
        else:
            self.adjustments.append(purchase)

    def in_range(self, first, last):
        return [r for r in self.sales if first<=r.day<=last]

    @property
    def dates(self):
        return sorted({r.day for r in self.sales})

    @property
    def first(self):
        return self.sales[0] if self.sales else None

    def values(self, window):
        visits = self.in_range(window.first,window.last)
        prior = [r for r in self.sales if r.day<window.first]
        previous = prior[-1] if prior else None
        records = visits or prior
        most_recent = records[-1] if records else None
        recency = (window.last-most_recent.day).days if most_recent else None
        days = Counter()
        stores = Counter()
        channels = Counter()
        for row in visits:
            days[row.day] += row.net
            channels[row.source] += row.net
            stores[row.store] += row.net
        dates = sorted(days)
        gaps = [(b-a).days for a,b in zip(dates,dates[1:])]
        net = sum(days.values())
        return {
            'member':self.code,'name':self.name,'home':self.shop,'level':self.tier,
            'status':self.status,'joined':self.joined,'enrolment':self.source,
            'visits':len(dates),'receipts':len(visits),'recency':recency,'prior_tickets':len(prior),
            'last':most_recent.day.isoformat() if most_recent else None,
            'since':dates[0].isoformat() if dates else None,
            'first_shop':self.first.store if self.first else None,
            'first':self.first.day.isoformat() if self.first else None,
            'previous':previous.day.isoformat() if previous else None,'shops':len(stores),
            'preferred':stores.most_common(1)[0][0] if stores else self.favorite,
            'channel':channels.most_common(1)[0][0] if channels else None,
            'channels':len(channels),'net':net,'average':period.ratio(net,len(visits)),
            'per_visit':period.ratio(net,len(dates)),'usual_gap':median(gaps) if gaps else None,
            'longest_gap':max(gaps,default=None),'balance':self.balance,'points':self.points,
            'coupons':sum(bool(r.coupon) for r in visits),'savings':sum(r.discount for r in visits),
            'units':sum(r.units for r in visits),'redeemed':sum(r.points for r in visits),
            'refunds':sum(r.refunded for r in visits)+sum(
                r.refunded for r in self.adjustments if window.first<=r.day<=window.last)
        }


def accounts(ctx, currency, data):
    sql = """SELECT id,name,store_id,tier,joined_at,source,favorite_store,status,balance,points
             FROM customer WHERE currency=?"""
    args = [currency]
    for option,column in (('tier','tier'),('home','store_id'),('enrolment','source'),
                          ('member_id','id'),('status','status')):
        if data.get(option):
            sql += ' AND '+column+'=?'
            args.append(data[option])
    if data.get('segment'):
        document = segments.segment(ctx,data['segment'])
        rule,values = segments.construct(ctx,document['member_filter'])
        sql += ' AND id IN (SELECT id FROM ('+rule+'))'
        args.extend(values)
    if data.get('members'):
        sql += ' AND id IN (SELECT value FROM json_each(?))'
        args.append(encode(baskets.codes(data['members'])))
    for row in ctx.db.execute(sql,args):
        yield Account(
            row['id'],row['name'],row['store_id'],row['tier'],row['joined_at'][:10],row['source'],
            row['favorite_store'],row['status'],row['balance'],row['points']
        )


def bills(ctx, branches, until, data):
    sql = """SELECT t.id,t.member_id,t.store_id,t.business_date,t.created_at,t.source,t.net,
               t.discount,t.refunded,t.points_used,t.coupon,
               (SELECT sum(qty_milli-returned_milli) FROM receipt_row r WHERE r.ticket_id=t.id) AS units
             FROM ticket t WHERE t.member_id IS NOT NULL AND t.business_date<=?
             AND t.store_id IN (SELECT value FROM json_each(?))"""
    params = [until,encode(branches)]
    if data.get('member_id'):
        sql += ' AND t.member_id=?'
        params.append(data['member_id'])
    if data.get('source'):
        sql += ' AND t.source=?'
        params.append(data['source'])
    selected = []
    if data.get('category'):
        selected.append('i.category=?')
        params.append(data['category'])
    if data.get('sku'):
        selected.append('r.sku=?')
        params.append(data['sku'])
    if selected:
        sql += """ AND EXISTS(SELECT 1 FROM receipt_row r JOIN item i ON i.sku=r.sku
                  WHERE t.id=r.ticket_id AND r.qty_milli>r.returned_milli AND """+' AND '.join(selected)+')'
    for row in ctx.db.execute(sql+' ORDER BY t.business_date,t.created_at,t.id',params):
        yield Purchase.read(row)


class Directory:
    def __init__(self, ctx, when, data=None):
        self.options = data if data is not None else ctx.data
        self.shops,self.currency = baskets.branches_in(ctx,self.options)
        self.book = {x.code:x for x in accounts(ctx,self.currency,self.options)}
        self.count = 0
        for ticket in bills(ctx,self.shops,when,self.options):
            if ticket.member in self.book:
                self.book[ticket.member].record(ticket)
                self.count += 1

    def audience(self, when, include_unvisited=False):
        for account in self.book.values():
            if account.joined>when and not account.sales:
                continue
            if not include_unvisited and not account.sales:
                continue
            if not account.sales and account.shop not in self.shops:
                continue
            yield account

    def records(self, span):
        result = []
        empty = baskets.switches(self.options,'inactive',True)
        for account in self.audience(span.end,empty):
            row = account.values(span)
            if row['receipts'] or empty:
                result.append(row)
        return result

    @property
    def stats(self):
        return {'branches':self.shops,'currency':self.currency,'receipts_read':self.count}


def offset(current, original):
    return (current.year-original.year)*12+current.month-original.month


def cohort_key(date, group):
    if group=='week':
        return date.strftime('%G-W%V')
    if group=='quarter':
        return '%d-Q%d'%(date.year,(date.month-1)//3+1)
    return date.isoformat()[:7]


def age(stage, first, group):
    if group=='week':
        return ((stage-period.DAY*stage.weekday())-(first-period.DAY*first.weekday())).days//7
    if group=='quarter':
        return (stage.year-first.year)*4+(stage.month-1)//3-(first.month-1)//3
    return offset(stage,first)


@dataclass
class Cohort:
    enrollment: str
    since: date
    members: set = field(default_factory=set)
    transacted: dict = field(default_factory=lambda:defaultdict(set))
    firsts: dict = field(default_factory=dict)
    repeats: set = field(default_factory=set)
    channels: Counter = field(default_factory=Counter)
    total: Counter = field(default_factory=Counter)
    visits: Counter = field(default_factory=Counter)

    def accept(self, account, first, limit, mode):
        code = account.code
        self.members.add(code)
        self.firsts[code] = first
        if account.first:
            self.channels[account.first.source] += 1
        dates = set()
        for event in account.sales:
            if event.day<first or event.day>limit:
                continue
            index = age(event.day,first,mode)
            self.transacted[index].add(code)
            self.total[index] += event.net
            self.visits[index] += 1
            dates.add(event.day)
        if len(dates)>1:
            self.repeats.add(code)

    def curve(self, until, group, maximum, detail):
        last = min(age(until,self.since,group),maximum)
        total = 0
        visitors = set()
        count = len(self.members)
        points = []
        for i in range(last+1):
            buyers = self.transacted[i]
            total += self.total[i]
            visitors.update(buyers)
            returning = buyers & self.transacted[i-1] if i else set()
            payment = self.total[i]
            points.append({
                'index':i,'buyers':len(buyers),'spent':payment,'receipts':self.visits[i],
                'continuing':len(returning),'reached':len(visitors),'retention_bp':period.percentages(len(buyers),count),
                'per_person':period.ratio(payment,count),'per_buyer':period.ratio(payment,len(buyers)),
                'lifetime_spend':total,'lifetime_average':period.ratio(total,count),
                'members':sorted(buyers) if detail else None
            })
        return {
            'cohort':self.enrollment,'first':self.since.isoformat(),'members':count,
            'bought':len(visitors),'converted_bp':period.percentages(len(visitors),count),
            'repeat':len(self.repeats),'repeat_bp':period.percentages(len(self.repeats),count),
            'origin':dict(self.channels),'net':total,'curve':points
        }


def cohorts(ctx, criteria, detail=False):
    span = period.selection(ctx,criteria,365)
    observed = period.date_of(criteria.get('as_of') or span.end)
    mode = criteria.get('group','month')
    segment = criteria.get('basis','purchase')
    max_index = int(criteria.get('periods') or 12)-1
    if mode not in ('month','week','quarter'):
        raise BusinessError('按首购或入会的月、周或季度划分客群')
    register = Directory(ctx,observed.isoformat(),criteria)
    groups = {}
    people = 0
    for card in register.audience(observed.isoformat(),segment=='joined'):
        when = period.date_of(card.joined) if segment=='joined' else card.first.day
        if not span.first<=when<=min(span.last,observed):
            continue
        tag = cohort_key(when,mode)
        if criteria.get('cohort') and criteria['cohort']!=tag:
            continue
        if tag not in groups:
            groups[tag] = Cohort(tag,when)
        group = groups[tag]
        group.since = min(group.since,when)
        group.accept(card,when,observed,mode)
        people += 1
    grid = [row.curve(observed,mode,max_index,detail) for _,row in sorted(groups.items())]
    curve = []
    for index in range(max((len(r['curve']) for r in grid),default=0)):
        complete = [r for r in grid if len(r['curve'])>index]
        count = sum(g['members'] for g in complete)
        points = [g['curve'][index] for g in complete]
        buyers = sum(row['buyers'] for row in points)
        spent = sum(row['spent'] for row in points)
        curve.append({
            'index':index,'eligible':count,'buyers':buyers,'retention_bp':period.percentages(buyers,count),
            'cohorts':len(points),'net':spent,'per_person':period.ratio(spent,count),
            'per_buyer':period.ratio(spent,buyers)
        })
    return {
        **register.stats,'basis':segment,'group':mode,'window':span.fields,
        'observed':observed.isoformat(),'people':people,'rows':grid,'curve':curve
    }


@get('/reports/cohorts')
def report(ctx):
    return cohorts(ctx,ctx.data)


@get('/reports/cohorts/buyers')
def buyers(ctx):
    cohort,index = ctx.fields('cohort','index')
    report = cohorts(ctx,ctx.data,True)
    code = int(index)
    customers = []
    for row in report['rows']:
        if row['cohort']==cohort and len(row['curve'])>code:
            customers = row['curve'][code]['members']
    data = ctx.rows(
        """SELECT id,name,store_id,tier,joined_at,source FROM customer
           WHERE id IN (SELECT value FROM json_each(?)) ORDER BY id""",(encode(customers),))
    return {'cohort':cohort,'index':code,**baskets.sliced(data,ctx.data)}


@get('/reports/cohorts/repurchase')
def repurchase(ctx):
    window = period.selection(ctx,days=365)
    observed = period.date_of(ctx.data.get('as_of') or window.end)
    registry = Directory(ctx,observed.isoformat())
    periods = [int(x) for x in baskets.codes(ctx.data.get('horizons'))] or [7,14,30,60,90,180]
    target = int(ctx.data.get('nth',2))
    horizon = sorted(periods)
    reached = Counter()
    eligible = Counter()
    amounts = Counter()
    firsts = defaultdict(list)
    customers = []
    for account in registry.audience(observed.isoformat()):
        dates = account.dates
        if not window.first<=dates[0]<=window.last:
            continue
        gap = (dates[target-1]-dates[0]).days if len(dates)>=target else None
        customers.append({
            'member':account.code,'name':account.name,'first':dates[0].isoformat(),
            'nth':dates[target-1].isoformat() if gap is not None else None,'interval':gap,'visits':len(dates)
        })
        if gap is not None:
            firsts[dates[0].strftime('%Y-%m')].append(gap)
        for k in horizon:
            if (observed-dates[0]).days<k:
                continue
            eligible[k] += 1
            if gap is not None and gap<=k:
                reached[k] += 1
                amounts[k] += sum(r.net for r in account.sales if (r.day-dates[0]).days<=k)
    return {
        **registry.stats,**window.fields,'observed':observed.isoformat(),'nth':target,
        'events':[{'cohort':k,'interval':median(gaps),'reached':len(gaps)} for k,gaps in sorted(firsts.items())],
        'horizons':[{'days':k,'eligible':eligible[k],'reached':reached[k],
                     'rate_bp':period.percentages(reached[k],eligible[k]),'sales':amounts[k]} for k in horizon],
        **baskets.sliced(customers,ctx.data)
    }
