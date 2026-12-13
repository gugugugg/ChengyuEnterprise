"""商品需求回顾。回顾使用当时已经发生的出库记录，并保留每次取数的预测曲线。"""

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from math import sqrt
from statistics import median
import json

from foundation.abi import RegisterError
from foundation.forecast import stock_sheet, SalesWindow, TradingDay
from infrastructure.runtime import BusinessError, Request, encode
from infrastructure.transport import get, post
from services.reporting import period
from services.stock.layout import site_of
from . import rules, demand


@dataclass
class Score:
    observations: int = 0
    sold: int = 0
    asked: int = 0
    reference: int = 0
    zero: int = 0
    shortage: int = 0
    surplus: int = 0
    misses: int = 0
    lost_days: int = 0
    absolute: list = field(default_factory=list)
    relative: list = field(default_factory=list)

    def add(self, expected, sold, effective):
        self.observations += 1
        self.sold += sold
        self.asked += expected
        if effective is None:
            self.lost_days += 1
            return
        self.reference += effective
        deviation = expected-effective
        self.absolute.append(abs(deviation))
        if effective:
            self.relative.append(abs(deviation)/effective)
        else:
            self.zero += 1
        if deviation<0:
            self.misses += 1
            self.shortage -= deviation
        else:
            self.surplus += deviation

    def report(self):
        count = len(self.absolute)
        bias = self.surplus-self.shortage
        series = sorted(self.absolute)
        error = sum(self.absolute)
        return {
            'observations':self.observations,'accepted':count,'skipped':self.lost_days,
            'actual':self.sold,'forecast':self.asked,'compared':self.reference,'zero':self.zero,
            'error':error,'bias':bias,'wape_bp':period.percentages(error,self.reference),
            'bias_bp':period.percentages(bias,self.reference),
            'mae':period.ratio(error,count),'median':round(median(series)) if count else None,
            'p90':series[(count*9-1)//10] if count else None,
            'rmse':round(sqrt(sum(v*v for v in series)/count)) if count else None,
            'mape_bp':round(sum(self.relative)*10000/len(self.relative)) if self.relative else None,
            'short_milli':self.shortage,'over_milli':self.surplus,'under_days':self.misses,
            'short_days_bp':period.percentages(self.misses,count),
            'fill_bp':period.percentages(self.reference-self.shortage,self.reference)
        }


def day_values(history):
    for row in history:
        if isinstance(row,int):
            yield TradingDay(row)
        else:
            yield TradingDay(**row)


def training(record, first, date, data, choices):
    settings = {
        'trend_bp':record['trend_bp'],'season_bp':record['season_bp'],
        'review_days':len(choices),'lead_days':0,'safety_bp':0,'on_hand':0,
        'pack_size':1
    }
    for method in data:
        try:
            forecast = stock_sheet(date.isoformat(),first,{**settings,'method':method})
        except (RegisterError,ValueError) as exc:
            raise BusinessError('回看时段的有效营业记录不足或预测参数不适用') from exc
        yield method,forecast['calendar']


def methods_for(data):
    requested = data.get('methods') or list(rules.METHODS)
    if isinstance(requested,str):
        requested = requested.split(',')
    result = list(dict.fromkeys(requested))
    for name in result:
        if name not in rules.METHODS:
            raise BusinessError('不支持的订货口径 '+name)
    return result


class Playback:
    def __init__(self, ctx, data):
        self.ctx = ctx
        self.form = data
        self.warehouse = site_of(ctx,data.get('warehouse_id'))
        self.period = period.selection(ctx,data,days=14)
        self.rows = demand.items(ctx,self.warehouse,data)
        self.methods = methods_for(data)
        self.horizon = int(data.get('step',1))
        self.tally = {name:Score() for name in self.methods}
        self.profiles = []
        self.benchmark = data.get('metric','mae')
        if self.horizon<1:
            raise BusinessError('请指定正数的复盘间隔')
        if self.benchmark not in ('mae','rmse','mape_bp','wape_bp','short_milli','over_milli','p90'):
            raise BusinessError('该指标不能用于选择模型')

    def prepare(self):
        if not self.rows:
            raise BusinessError('选定范围内没有在营货号')
        policies = rules.active(self.ctx,self.warehouse,self.period.start)
        params = {}
        for row in self.rows:
            active,_ = rules.effective(policies,row,self.warehouse,self.period.start,self.form)
            params[row['sku']] = active
        history = max(r['history_days'] for r in params.values())
        start = self.period.first-history*period.DAY
        until = self.period.last+period.DAY
        self.sales = demand.sale_units(self.ctx,self.warehouse,start.isoformat(),until.isoformat(),list(params))
        self.policy = params
        self.alerts = defaultdict(list)
        for change in rules.exceptions(self.ctx,self.warehouse,start.isoformat(),self.period.end):
            self.alerts[change['date']].append(change)

    def history(self, item, length):
        sku = item['sku']
        first = self.period.first-length*period.DAY
        dates = period.Interval(first,self.period.last)
        values = []
        for entry in dates:
            day = entry.isoformat()
            sold = self.sales[sku][day]
            if self.alerts[day]:
                adjusted,_ = rules.trading_day(self.alerts[day],item,day,sold)
                values.append(adjusted)
            else:
                values.append(sold)
        return values

    def observations(self, series):
        sample = SalesWindow(day_values(series),self.period.last+period.DAY).normalized()
        if self.form.get('basis','organic')=='posted':
            return [r['sold'] for r in sample]
        return [round(r['normalized']) if r['included'] else None for r in sample]

    def replay(self, row):
        sku = row['sku']
        policy = self.policy[sku]
        days = policy['history_days']
        points = self.history(row,days)
        metrics = {key:Score() for key in self.methods}
        for i in range(0,self.period.days,self.horizon):
            day = self.period.first+i*period.DAY
            window = points[i:i+days]
            measured = self.observations(points[i+days:i+days+self.horizon])
            for name,curve in training(policy,window,day,self.methods,measured):
                for value,forecast in zip(measured,curve):
                    date = forecast['date']
                    baseline = round(forecast['seasonal'])
                    actual = self.sales[sku][date]
                    metrics[name].add(baseline,actual,value)
                    self.tally[name].add(baseline,actual,value)
                    yield (sku,name,date,baseline,actual,value)
        standard = compare(metrics,self.benchmark)
        self.profiles.append({
            'sku':sku,'name':row['name'],'category':row['category'],'unit':row['unit'],
            'current':policy['method'],'history':days,**standard
        })

    def run(self, test):
        self.prepare()
        for row in self.rows:
            self.ctx.db.executemany(
                """INSERT INTO schedule_forecast(test_id,sku,method,date,request,sold,measured)
                   VALUES(?,?,?,?,?,?,?)""",((test,*point) for point in self.replay(row)))
        best = Counter(r['best'] for r in self.profiles if r['best'])
        return {
            **self.period.fields,'items':len(self.rows),'choices':dict(best),
            'metric':self.benchmark,'by_sku':self.profiles,**compare(self.tally,self.benchmark)
        }


def compare(entries, metric):
    rows = []
    for name,score in entries.items():
        rows.append({'method':name,'label':rules.METHODS[name],**score.report()})
    rows.sort(key=lambda r:(r[metric] is None,r[metric],r['error']))
    chosen = rows[0]
    return {'methods':rows,'best':chosen['method'] if chosen[metric] is not None else None}


def read_report(ctx, test, items=True):
    row = ctx.one('SELECT * FROM schedule_evaluation WHERE id=?',(test,),missing='未查到需求回顾')
    row['profile'] = json.loads(row['profile'])
    row['summary'] = json.loads(row['summary'])
    if not items:
        row['summary'].pop('by_sku',None)
    return row


@post('/planning/evaluations')
def create(ctx):
    playback = Playback(ctx,ctx.data)
    key = ctx.serial('EV')
    title = ctx.data.get('name') or playback.period.start+' 至 '+playback.period.end+' 需求回顾'
    ctx.db.execute(
        """INSERT INTO schedule_evaluation(id,warehouse_id,name,starts,ends,profile,author,created,summary)
           VALUES(?,?,?,?,?,?,?,?,?)""",
        (key,playback.warehouse,title,*playback.period.values,encode(ctx.data),rules.user(ctx),ctx.now,'{}'))
    totals = playback.run(key)
    ctx.db.execute(
        'UPDATE schedule_evaluation SET method=?,summary=? WHERE id=?',(totals['best'],encode(totals),key))
    return read_report(ctx,key)


@get('/planning/evaluations')
def index(ctx):
    query = """SELECT id,warehouse_id,name,starts,ends,method,author,created
               FROM schedule_evaluation WHERE warehouse_id=?"""
    params = [site_of(ctx)]
    for k in ('method','author'):
        if ctx.data.get(k):
            query += ' AND '+k+'=?'
            params.append(ctx.data[k])
    return ctx.page(query,params,order='created DESC,id DESC')


@get('/planning/evaluations/<test>')
def detail(ctx, test):
    return read_report(ctx,test)


@get('/planning/evaluations/<test>/curve')
def curve(ctx, test):
    report = read_report(ctx,test,False)
    sku, = ctx.fields('sku')
    rows = ctx.rows(
        """SELECT * FROM schedule_forecast WHERE test_id=? AND sku=? ORDER BY date,method""",(test,sku))
    graph = {}
    for row in rows:
        date = row['date']
        actual = row['measured']
        series = graph.setdefault(date,{
            'date':date,'observed':row['sold'],'target':actual,'predicted':{},'residual':{}
        })
        name = row['method']
        series['predicted'][name] = row['request']
        series['residual'][name] = row['request']-actual if actual is not None else None
    return {'test':test,'sku':sku,'method':report['method'],'rows':list(graph.values())}
@get('/planning/evaluations/<test>/breakdown')
def accuracy(ctx, test):
    report = read_report(ctx,test)
    group = ctx.data.get('group','category')
    choices = {r['sku']:r for r in report['summary']['by_sku']}
    if group not in ('sku','date','weekday','month','category','unit'):
        raise BusinessError('请选择日期、星期、月份、货号、部门或计量单位')
    method = ctx.data.get('method') or report['method']
    entries = defaultdict(Score)
    for row in ctx.db.execute(
        'SELECT * FROM schedule_forecast WHERE test_id=? AND method=? ORDER BY date,sku',(test,method)):
        info = choices[row['sku']]
        if ctx.data.get('category') and info['category']!=ctx.data['category']:
            continue
        if group=='date':
            bucket = row['date']
        elif group=='weekday':
            bucket = period.WEEKDAYS[period.date_of(row['date']).weekday()]
        elif group=='month':
            bucket = row['date'][:7]
        else:
            bucket = info[group]
        entries[bucket].add(row['request'],row['sold'],row['measured'])
    rows = [{'key':key,**score.report()} for key,score in entries.items()]
    if group=='weekday':
        rows.sort(key=lambda r:period.WEEKDAYS.index(r['key']))
    elif group in ('sku','category'):
        rows.sort(key=lambda r:-r['error'])
    return {'test':test,'method':method,'group':group,'rows':rows}


@post('/planning/evaluations/<test>/promote')
def choose(ctx, test):
    report = read_report(ctx,test)
    common = report['profile']
    selected = ctx.data.get('skus')
    chosen = []
    for row in report['summary']['by_sku']:
        if selected and row['sku'] not in selected:
            continue
        winner = ctx.data.get('method') or row['best']
        if not winner:
            continue
        if ctx.data.get('changes_only',True) and winner==row['current']:
            continue
        entry = {k:common[k] for k in ('trend_bp','season_bp') if k in common}
        entry.update(
            title=report['name']+' '+row['name'],warehouse_id=report['warehouse_id'],method=winner,
            history_days=row['history'],sku=row['sku'],comment=test,operator=rules.user(ctx),
            starts=ctx.data.get('starts',ctx.today),ends=ctx.data.get('ends')
        )
        saved = rules.publish(Request(ctx.site,ctx.store_id,entry,ctx.db))
        chosen.append({'sku':row['sku'],'before':row['current'],'after':winner,'rule':saved['id']})
    return {'test':test,'changed':len(chosen),'rules':chosen}
