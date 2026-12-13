"""商品结构月评。把来客、品类、陈列与库存放在一张评审表上。"""

from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from math import sqrt

from foundation import sales_cube
from infrastructure.runtime import BusinessError
from infrastructure.transport import get, post
from services.planning import demand
from services.reporting import facts, period
from services.retail import catalog
from services.stock.book import as_money
from . import baskets, floor


@dataclass
class Policy:
    contribution: str = 'margin'
    main_bp: int = 7500
    middle_bp: int = 9300
    stable_bp: int = 4200
    volatile_bp: int = 9000
    min_weeks: int = 5
    slow_days: int = 35
    max_supply: int = 60
    margin_bp: int = 1800
    min_visits: int = 4
    top_score: int = 78
    bottom_score: int = 24

    @classmethod
    def read(cls, values):
        args = {}
        for key in cls.__dataclass_fields__:
            if key in values:
                args[key] = values[key] if key=='contribution' else int(values[key])
        result = cls(**args)
        if result.contribution not in baskets.ABC:
            raise BusinessError('选择净销售、毛利、销量、笔数、会员贡献或成交单价')
        return result

    def grade(self, contribution_before):
        if contribution_before<self.main_bp:
            return 'A'
        if contribution_before<self.middle_bp:
            return 'B'
        return 'C'

    def consistency(self, periods):
        n = len(periods)
        if n<self.min_weeks:
            return 'U',None
        average = sum(periods)/n
        if average<=0:
            return 'Z',None
        deviation = sqrt(sum((x-average)**2 for x in periods)/n)
        cv = round(10000*deviation/average)
        if cv<=self.stable_bp:
            return 'X',cv
        if cv<=self.volatile_bp:
            return 'Y',cv
        return 'Z',cv

    def decision(self, row):
        if not row['active']:
            return 'restore' if row['tickets'] and row['score']>self.top_score else 'hold'
        if row['locked']:
            return 'protect'
        if row['tickets']==0 and row['available_milli']>0 and row['aged']:
            return 'clear'
        if row['margin']<0 and row['tickets']>=self.min_visits:
            return 'terms'
        if row['score']>=self.top_score:
            return 'expand' if row['count'] else 'introduce'
        if row['score']<=self.bottom_score and row['aged']:
            return 'remove'
        if row['cover'] and row['cover']>self.max_supply:
            return 'reduce'
        if row['tickets'] and row['score']>=50 and row['available_milli']<=0:
            return 'replenish'
        return 'keep'


ACTIONS = {
    'hold':'维持停销','protect':'固定保留','clear':'清货','terms':'重谈条件',
    'expand':'扩大排面','introduce':'安排陈列','remove':'门店退市','reduce':'缩小排面',
    'replenish':'优先补货','keep':'维持原状','restore':'恢复销售'
}


def rank(values, number, contribution, policy):
    ordered = sorted(values,key=lambda r:(-(r.get(contribution) or 0),r['sku']))
    base = sum(max(0,r.get(contribution) or 0) for r in ordered)
    cumulative = 0
    for index,row in enumerate(ordered,1):
        score = max(0,row.get(contribution) or 0)
        label = policy.grade(period.percentages(cumulative,base) or 0) if score else 'C'
        cumulative += score
        row.update(position=index,sample_size=number,abc=label,percentage=period.percentages(score,base),
                   accumulated=period.percentages(cumulative,base))
    return ordered


def percentile(rows, column, name):
    order = sorted(rows,key=lambda row:row[column] or 0)
    sample = len(order)
    for n,entry in enumerate(order,1):
        entry[name] = period.percentages(n,sample) if entry[column] and entry[column]>0 else 0


class SalesHistory:
    def __init__(self, ctx, window, filters, branches=None):
        self.window = window
        self.periods = list(window.parts('week'))
        self.series = defaultdict(Counter)
        self.last = {}
        self.start = {}
        self.days = defaultdict(set)
        self.visitors = defaultdict(set)
        self.calendar = {day.isoformat():i for i,week in enumerate(self.periods) for day in week}
        source = facts.rows(ctx,window,branches,form=filters)
        self.table = sales_cube.sales_table(self.consume(source),['sku'])
        self.index = {r['sku']:r for r in self.table['items']}

    def consume(self, source):
        for record in source:
            code = record['sku']
            day = record['day']
            self.series[code][self.calendar[day]] += record['quantity']
            if record['action']=='sale':
                if record['member']:
                    self.visitors[code].add(record['member'])
                self.days[code].add(day)
                self.last[code] = max(self.last.get(code,day),day)
                self.start[code] = min(self.start.get(code,day),day)
            yield record

    def product(self, product):
        sku = product['sku']
        row = self.index.get(sku,{})
        volumes = [self.series[sku][i] for i in range(len(self.periods))]
        first = self.start.get(sku)
        last = self.last.get(sku)
        pause = (self.window.last-period.date_of(last)).days if last else self.window.days
        return {
            'quantity':row.get('quantity',0),'cost':row.get('cost',0),'margin':row.get('margin',0),
            'net':row.get('net',0),'tickets':row.get('tickets',0),'margin_bp':row.get('margin_bp'),
            'unit_price':row.get('unit_price'),'refunds':row.get('refunds',0),'return_bp':row.get('return_bp'),
            'members':len(self.visitors[sku]),'member_sales':row.get('member_sales',0),
            'first_sale':first,'last_sale':last,'inactive_days':pause,'active_days':len(self.days[sku]),
            'volume':volumes,'active_weeks':sum(1 for v in volumes if v>0)
        }


def inventory(ctx, data):
    conditions = {k:data[k] for k in ('supplier','brand','sku','skus','category','bin','q') if k in data}
    conditions['include_inactive'] = baskets.switches(data,'include_inactive',True)
    return demand.items(ctx,ctx.store['warehouse_id'],conditions)


def evaluate(ctx, window, sales, row, policy, placements, availability):
    code = row['sku']
    details = sales.product(row)
    seen = placements[code]
    floor_space = floor.load(seen)
    available = row['on_hand_milli']-row['reserved_milli']-row['blocked_milli']
    stock = as_money(row['cost'],row['on_hand_milli'])
    average = period.ratio(details['quantity'],window.days)
    last_days = details['inactive_days']
    turns = period.percentages(details['cost'],stock)
    holding = period.ratio(available,average) if average and average>0 else None
    age = window.days
    if row.get('created_on'):
        age = max(0,(window.last-period.date_of(row['created_on'][:10])).days)
    expired = age>=policy.slow_days and last_days>=policy.slow_days
    typical,cv = policy.consistency(details['volume'])
    facing = floor_space['facing']
    return {
        'sku':code,'name':row['name'],'brand':row['brand'],'supplier':row['supplier'],
        'category':row['category'],'unit':row['unit'],'pack':row['sale_pack'],
        'active':bool(row['active'] and availability.get(code,True)),**details,
        'stock_value':stock,'available_milli':available,'qty_milli':row['on_hand_milli'],
        'cost_turns_bp':turns,'yield_bp':period.percentages(details['margin'],stock),
        'xyz':typical,'cv_bp':cv,'days':age,'aged':expired,'cover':holding,'per_day':average,
        'count':len(seen),'faces':facing,'capacity':floor_space['units'],
        'locked':any(p['pinned'] for p in seen),'positions':[r['fixture'] for r in seen],
        'margin_per_face':period.ratio(details['margin'],facing),'sales_per_face':period.ratio(details['net'],facing)
    }


def scoring(records, policy):
    percentile(records,'margin','gain_rank')
    percentile(records,'tickets','popularity')
    percentile(records,'quantity','volume_rank')
    percentile(records,'members','member_rank')
    for row in records:
        reasons = []
        base = row['gain_rank']*35+row['popularity']*25+row['volume_rank']*20+row['member_rank']*10
        value = round(base/10000)
        if row['abc']=='A':
            value += 5
            reasons.append('核心贡献')
        if row['xyz']=='X':
            value += 5
            reasons.append('周销稳定')
        if row['margin_bp'] is not None and row['margin_bp']<policy.margin_bp:
            value -= 8
            reasons.append('毛利偏低')
        if row['aged']:
            value -= 12
            reasons.append('长期无动销')
        if row['return_bp'] and row['return_bp']>2000:
            value -= 10
            reasons.append('退货偏高')
        if row['cover'] and row['cover']>policy.max_supply:
            value -= 6
            reasons.append('库存超期')
        if not row['tickets'] and not row['aged']:
            reasons.append('观察期')
        if row['locked']:
            reasons.append('专柜固定')
        row['score'] = min(100,max(0,value))
        row['description'] = '、'.join(reasons) if reasons else '正常销售'
        row['suggestion'] = policy.decision(row)
        row['choice_name'] = ACTIONS[row['suggestion']]
        row['group'] = row['abc']+row['xyz']


def table(ctx, data):
    span = period.selection(ctx,data,days=90)
    policy = Policy.read(data)
    sales = SalesHistory(ctx,span,data)
    layout = defaultdict(list)
    for position in floor.positions(ctx,span.end):
        layout[position['sku']].append(position)
    availability = catalog.branch_status(ctx,span.end)
    rows = inventory(ctx,data)
    groups = defaultdict(list)
    by = data.get('within','category')
    if by not in ('category','supplier','brand','store'):
        raise BusinessError('请指定分类、品牌、厂商或整店')
    for product in rows:
        group = ctx.store_id if by=='store' else product[by]
        groups[group].append(evaluate(ctx,span,sales,product,policy,layout,availability))
    results = []
    for name,entries in groups.items():
        ranked = rank(entries,len(entries),policy.contribution,policy)
        scoring(ranked,policy)
        results.extend(ranked)
    for field in ('abc','xyz','group','suggestion'):
        if data.get(field):
            selected = baskets.codes(data[field])
            results = [r for r in results if r[field] in selected]
    return {
        **span.fields,'periods':[s.fields for s in sales.periods],'store_id':ctx.store_id,
        'currency':ctx.store['currency'],'within':by,'policy':asdict(policy),
        'scanned':len(rows),'analyzed':len(sales.index),'results':results
    }


def summary(rows):
    grades = defaultdict(Counter)
    actions = defaultdict(Counter)
    totals = Counter()
    for row in rows:
        stats = {
            'count':1,'listed':int(row['active']),'displayed':int(row['count']>0),
            'faces':row['faces'],'net':row['net'],'margin':row['margin'],'quantity':row['quantity'],
            'sales_count':int(row['tickets']>0),'stock':row['stock_value']
        }
        totals.update(stats)
        grades[row['group']].update(stats)
        actions[row['suggestion']].update(stats)
    def enrich(fields):
        return {**fields,'profit_bp':period.percentages(fields['margin'],fields['net']),
                'assortment_bp':period.percentages(fields['count'],totals['count']),
                'coverage_bp':period.percentages(fields['sales_count'],fields['count']),
                'sales_bp':period.percentages(fields['net'],totals['net'])}
    return {
        'totals':enrich(totals),'grid':[{'type':code,**enrich(data)} for code,data in sorted(grades.items())],
        'actions':[{'action':code,'title':ACTIONS[code],**enrich(data)} for code,data in sorted(actions.items())]
    }


def sort_rows(rows, data):
    field = data.get('sort','score')
    if field not in ('score','available_milli','inactive_days','margin_per_face','faces','stock_value','sku',
                     'margin_bp','margin','net','cover','position','sales_per_face','cost_turns_bp'):
        raise BusinessError('请选择商品评审表中的排序栏目')
    reverse = data.get('order','desc')=='desc'
    known = [r for r in rows if r[field] is not None]
    blank = [r for r in rows if r[field] is None]
    return sorted(known,key=lambda item:item[field],reverse=reverse)+blank


@get('/reports/range')
def report(ctx):
    data = table(ctx,ctx.data)
    selected = sort_rows(data.pop('results'),ctx.data)
    return {**data,**summary(selected),**baskets.sliced(selected,ctx.data)}


@get('/reports/range/portfolio')
def matrix(ctx):
    data = table(ctx,ctx.data)
    group = ctx.data.get('group_by','category')
    if group not in ('category','supplier','brand','abc','xyz','suggestion'):
        raise BusinessError('请指定品类、品牌、供应商、评级或处理建议')
    values = defaultdict(list)
    for row in data.pop('results'):
        values[row[group]].append(row)
    entries = []
    for name,articles in values.items():
        shares = summary(articles)
        stat = shares['totals']
        entries.append({
            'key':name,**stat,'main':sum(s['count'] for s in shares['grid'] if s['type'][0]=='A'),
            'pending':sum(1 for r in articles if r['suggestion'] not in ('hold','keep','protect')),
            'slow':sum(1 for r in articles if r['aged']),
            'sales_per_face':period.ratio(stat['net'],stat['faces']),
            'margin_per_article':period.ratio(stat['margin'],stat['count'])
        })
    return {**data,'group_by':group,'rows':sorted(entries,key=lambda r:-r['net'])}
