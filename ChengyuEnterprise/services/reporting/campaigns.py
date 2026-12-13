"""市场部活动复盘。按促销参与、共同购买和正常销售分别核算。"""

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime

from foundation import sales_cube, sales_plan, summary
from infrastructure.runtime import BusinessError, encode
from infrastructure.transport import get
from services.marketing import campaigns
from services.merchandise import baskets
from . import facts, period


def qualified(ctx, branches, data, interval):
    sql = """SELECT DISTINCT p.* FROM campaign p LEFT JOIN campaign_store s ON s.campaign_id=p.id
             WHERE p.starts<=? AND p.ends>=? AND
               (p.store_id IS NULL OR p.store_id IN (SELECT value FROM json_each(?))
                OR s.store_id IN (SELECT value FROM json_each(?)))"""
    codes = encode(branches)
    args = [interval.end,interval.start,codes,codes]
    for field in ('kind','category','sku','tier'):
        if data.get(field):
            sql += ' AND p.'+field+'=?'
            args.append(data[field])
    if data.get('promotion_id'):
        sql += ' AND p.id=?'
        args.append(data['promotion_id'])
    return ctx.rows(sql+' ORDER BY p.starts,p.id',args)


def reductions(ctx, branches, window):
    return ctx.rows(
        """SELECT b.promotion_id,b.order_id,b.amount,b.rollback,b.coupon,b.store_id,b.member_id,
                  t.business_date,t.net,t.refunded,t.source,t.created_at
           FROM benefit b JOIN ticket t ON b.order_id=t.id
           WHERE t.business_date BETWEEN ? AND ? AND t.store_id IN (SELECT value FROM json_each(?))
           ORDER BY b.order_id,b.amount DESC,b.promotion_id""",(*window.values,encode(branches)))


def shares(rows, method):
    net = rows[0]['net']-rows[0]['refunded']
    if method=='proportional':
        weight = [max(0,row['amount']-row['rollback']) for row in rows]
        return sales_plan.shares(net,weight)
    if method=='first':
        return [net]+[0]*(len(rows)-1)
    if method=='equal':
        return sales_plan.shares(net,[1]*len(rows))
    if method=='all':
        return [net]*len(rows)
    raise BusinessError('请选择按让利比例、主活动、平均或全部关联计算')


def charges(ctx, branches, span, method):
    ledger = defaultdict(list)
    for record in reductions(ctx,branches,span):
        ledger[record['order_id']].append(record)
    result = defaultdict(list)
    for ticket,rows in ledger.items():
        count = len(rows)
        for row,share in zip(rows,shares(rows,method)):
            key = row['promotion_id']
            portion = row['amount']-row['rollback']
            result[key].append({
                'id':ticket,'member':row['member_id'],'store_id':row['store_id'],'day':row['business_date'],
                'source':row['source'],'at':row['created_at'],'coupon':row['coupon'],
                'gross':row['net'],'ticket':row['net']-row['refunded'],'benefit':row['amount'],
                'recovered':row['rollback'],'expense':portion,'attributed':share,'coexist':count
            })
    return result


def aggregate(records):
    values = Counter()
    members,visits,branches,dates = set(),set(),set(),set()
    for line in records:
        visits.add(line['id'])
        if line['member']:
            members.add(line['member'])
        branches.add(line['store_id'])
        dates.add(line['day'])
        values['overlap'] += int(line['coexist']>1)
        for field in ('ticket','benefit','recovered','expense','attributed'):
            values[field] += line[field]
    return {
        'tickets':len(visits),'members':len(members),'stores':len(branches),'days':len(dates),
        'discount_bp':period.percentages(values['expense'],values['attributed']+values['expense']),
        'per_order':period.ratio(values['attributed'],len(visits)),
        'return_bp':period.percentages(values['attributed'],values['expense']),
        'ticket':values['ticket'],'benefit':values['benefit'],'recovered':values['recovered'],
        'expense':values['expense'],'attributed':values['attributed'],'overlap':values['overlap']
    }


def book(ctx, criteria):
    shops,currency = baskets.branches_in(ctx,criteria)
    focus = period.selection(ctx,criteria)
    method = criteria.get('credit','proportional')
    pages = charges(ctx,shops,focus,method)
    programs = qualified(ctx,shops,criteria,focus)
    results = []
    covered = []
    for promo in programs:
        records = pages[promo['id']]
        if not records and baskets.switches(criteria,'used'):
            continue
        current = aggregate(records)
        covered.extend(records)
        limit = promo['budget']
        results.append({
            'id':promo['id'],'name':promo['name'],'kind':promo['kind'],'category':promo['category'],
            'starts':promo['starts'],'ends':promo['ends'],'budget':limit,'booked':promo['spent'],
            'committed_bp':period.percentages(promo['spent'],limit),'priority':promo['priority'],
            'balance':limit-promo['spent'] if limit else None,'status':campaigns.resolve_status(promo,focus.end),
            **current
        })
    return {
        'currency':currency,'branches':shops,**focus.fields,'credit':method,
        'totals':aggregate(covered),'campaigns':len(results),'rows':results
    }


@get('/reports/campaigns')
def portfolio(ctx):
    sheet = book(ctx,ctx.data)
    by = ctx.data.get('sort','expense')
    if by not in ('expense','tickets','members','ticket','benefit','recovered','attributed','budget','balance'):
        raise BusinessError('请指定费用、票数、会员数、销售额或预算余额')
    rows = sorted(sheet.pop('rows'),key=lambda r:-(r[by] or 0))
    return {**sheet,**baskets.sliced(rows,ctx.data)}


def sample(ctx, key):
    program = campaigns.details(ctx,key)
    span = period.selection(ctx) if any(
        word in ctx.data for word in ('from','month','range','days','to')
    ) else period.Interval(period.date_of(program['starts']),period.date_of(program['ends']))
    data = dict(ctx.data)
    if not data.get('branches'):
        data['branches'] = program['stores'] or [program['store_id'] or ctx.store_id]
    shops,currency = baskets.branches_in(ctx,data)
    return program,span,shops,currency


@get('/reports/campaigns/<key>/receipts')
def receipts(ctx, key):
    program,span,shops,currency = sample(ctx,key)
    detail = charges(ctx,shops,span,ctx.data.get('credit','proportional'))[key]
    for field in ('member','source','day','coupon'):
        if ctx.data.get(field):
            detail = [r for r in detail if r[field]==ctx.data[field]]
    group = ctx.data.get('group','day')
    if group not in ('day','member','store_id','source'):
        raise BusinessError('请选择日期、门店、会员或渠道')
    partitions = defaultdict(list)
    for row in detail:
        partitions[row[group] or '散客'].append(row)
    return {
        'name':program['name'],'id':key,'currency':currency,**span.fields,'totals':aggregate(detail),
        'rows':[{'key':name,**aggregate(chunk)} for name,chunk in sorted(partitions.items())],
        **baskets.sliced(sorted(detail,key=lambda r:r['at'],reverse=True),ctx.data)
    }


def filters(program):
    codes = {r['sku'] for r in program['products'] if r['relation']!='exclude'}
    if program['sku']:
        codes.add(program['sku'])
    blocked = {r['sku'] for r in program['products'] if r['relation']=='exclude'}
    def included(row):
        if row['sku'] in blocked:
            return False
        if codes and row['sku'] not in codes:
            return False
        if program['category'] and row['category']!=program['category']:
            return False
        return True
    return included


@dataclass
class Window:
    period: object
    activity: list
    belongs: object
    offers: set
    main: list = field(default_factory=list)
    side: list = field(default_factory=list)
    regular: list = field(default_factory=list)
    unrelated: list = field(default_factory=list)

    def __post_init__(self):
        for row in self.activity:
            target = self.belongs(row)
            if row['original'] in self.offers:
                if target:
                    self.main.append(row)
                else:
                    self.side.append(row)
            elif target:
                self.regular.append(row)
            else:
                self.unrelated.append(row)

    def margin(self, fields):
        result = {}
        for part in ('main','side','regular','unrelated'):
            rows = getattr(self,part)
            result[part] = sales_cube.sales_table(rows,fields)
        return result

    def segments(self):
        data = self.margin([])
        selected = sales_cube.sales_table(self.main+self.regular,[])['total']
        associated = sales_cube.sales_table(self.main+self.side,[])['total']
        all_shop = sales_cube.sales_table(self.activity,[])['total']
        return {
            **self.period.fields,'eligible':selected,'participating':associated,'full':all_shop,
            **{name:result['total'] for name,result in data.items()}
        }


def record(ctx, focus, branches, program, tickets):
    prices = list(facts.rows(ctx,focus,branches))
    return Window(focus,prices,filters(program),tickets)


def regulars(prior, current):
    left = {row['member'] for row in prior.activity if row['member'] and row['action']=='sale'}
    right = {row['member'] for row in current.main if row['member'] and row['action']=='sale'}
    gained = right-left
    retained = right & left
    visits = defaultdict(set)
    amounts = Counter()
    for line in current.main+current.side:
        key = line['member']
        if key:
            visits[key].add(line['original'])
            amounts[key] += line['net']
    output = []
    for label,cohort in (('new',gained),('returning',retained)):
        spending = sum(amounts[k] for k in cohort)
        output.append({
            'class':label,'size':len(cohort),'net':spending,'average':period.ratio(spending,len(cohort)),
            'repeats':sum(1 for k in cohort if len(visits[k])>=2)
        })
    return output


def average(table, field):
    return period.ratio(table['eligible'].get(field,0),table['days']) or 0


@get('/reports/campaigns/<key>/impact')
def impact(ctx, key):
    plan,span,shops,tender = sample(ctx,key)
    previous = period.reference(ctx,span)
    included = charges(ctx,shops,span,ctx.data.get('credit','proportional'))[key]
    old = record(ctx,previous,shops,plan,set())
    fresh = record(ctx,span,shops,plan,{r['id'] for r in included})
    prior = old.segments()
    now = fresh.segments()
    measures = []
    for field in ('quantity','net','margin','tickets','members','discount','cost','refunds'):
        before = average(prior,field)
        after = average(now,field)
        measures.append({'field':field,**summary.compare(after,before)})
    delta = average(now,'margin')-average(prior,'margin')
    recovery = int(ctx.data.get('supplier',0))
    fees = int(ctx.data.get('fixed_cost',0))
    return {
        'id':key,'name':plan['name'],'currency':tender,'branches':shops,'previous':prior,'current':now,
        'daily':measures,'customers':regulars(old,fresh),'attribution':aggregate(included),
        'support':recovery,'fees':fees,'incremental_margin':delta*span.days,
        'net_gain':delta*span.days+recovery-fees
    }


@get('/reports/campaigns/<key>/mix')
def mix(ctx, key):
    program,span,shops,tender = sample(ctx,key)
    records = charges(ctx,shops,span,ctx.data.get('credit','proportional'))[key]
    current = record(ctx,span,shops,program,{r['id'] for r in records})
    group = ctx.data.get('group','sku')
    if group not in ('category','sku','brand','store','source','supplier','day'):
        raise BusinessError('选择货号、品牌、品类、门店、渠道、供应商或日期')
    table = current.margin([group])
    mix = defaultdict(dict)
    for category,data in table.items():
        for row in data['items']:
            mix[row[group]][category] = row
    visible = []
    for name,parts in mix.items():
        sales = sum(r['net'] for r in parts.values())
        main = parts.get('main',{}).get('net',0)
        additional = parts.get('side',{}).get('net',0)
        visible.append({
            'key':name,'sales':sales,'main':main,'attached':additional,'regular':sales-main-additional,
            'share_bp':period.percentages(main+additional,sales),
            'profit':sum(r['margin'] for r in parts.values()),'parts':parts
        })
    return {
        'id':key,'name':program['name'],'currency':tender,**span.fields,'group':group,
        'totals':{k:v['total'] for k,v in table.items()},
        **baskets.sliced(sorted(visible,key=lambda r:-(r['main']+r['attached'])),ctx.data)
    }


@get('/reports/campaigns/<key>/coupons')
def coupons(ctx, key):
    program,span,branches,tender = sample(ctx,key)
    rows = ctx.rows(
        """SELECT c.*,t.net,t.refunded,t.source AS channel FROM coupon c
           LEFT JOIN ticket t ON t.id=c.order_id
           WHERE c.promotion_id=? AND c.store_id IN (SELECT value FROM json_each(?))
           AND substr(c.issued_at,1,10) BETWEEN ? AND ? ORDER BY c.issued_at""",
        (key,encode(branches),*span.values))
    summaries = defaultdict(Counter)
    members = defaultdict(set)
    by = ctx.data.get('group','source')
    delays = Counter()
    states = Counter()
    for row in rows:
        group = row['issued_at'][:10] if by=='day' else row.get(by) or '门店'
        states[row['status']] += 1
        counts = summaries[group]
        if row['member_id']:
            members[group].add(row['member_id'])
        counts['issued'] += 1
        if row['used_at']:
            counts['used'] += 1
            counts['sales'] += (row['net'] or 0)-(row['refunded'] or 0)
            days = (period.date_of(row['used_at'][:10])-period.date_of(row['issued_at'][:10])).days
            label = '当日' if days==0 else '一周内' if days<=7 else '一月内' if days<=30 else '更久'
            delays[label] += 1
        elif row['expires'] and row['expires']<span.end:
            counts['expired'] += 1
        else:
            counts['open'] += 1
    summary_rows = []
    for ident,counts in summaries.items():
        summary_rows.append({
            'key':ident,'people':len(members[ident]),**counts,
            'conversion_bp':period.percentages(counts['used'],counts['issued']),
            'per_use':period.ratio(counts['sales'],counts['used'])
        })
    return {
        'id':program['id'],'currency':tender,'issued':len(rows),'states':dict(states),
        'waiting':dict(delays),'rows':summary_rows,**span.fields
    }
