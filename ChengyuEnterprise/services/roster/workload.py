"""客流排班。把多周相同星期的收银工作量折算成下期的分时岗位需求。"""

from collections import Counter, defaultdict
from datetime import datetime, timedelta
import json
from math import ceil
from statistics import mean, median

from infrastructure.runtime import BusinessError, encode
from infrastructure.transport import get, post
from services.reporting import period
from . import output, patterns, planning, calendar


def sample_span(ctx, target):
    until = period.date_of(ctx.data.get('history_to') or ctx.today)
    if 'history_to' not in ctx.data:
        until = min(until,target.first-period.DAY)
    if ctx.data.get('history_from'):
        first = period.date_of(ctx.data['history_from'])
    else:
        count = int(ctx.data.get('weeks',4))*7
        first = until-(count-1)*period.DAY
    return period.Interval(first,until)


def quantile(samples, method):
    if not samples:
        return 0
    if method=='average':
        return round(mean(samples))
    if method=='median':
        return round(median(samples))
    if method=='peak':
        return max(samples)
    if method=='p80':
        return sorted(samples)[ceil(len(samples)*0.8)-1]
    if method=='last':
        return samples[-1]
    if method=='weighted':
        coefficient = sum(range(1,len(samples)+1))
        return round(sum(i*v for i,v in enumerate(samples,1))/coefficient)
    raise BusinessError('取值可选日均、中值、高峰、八成分位、最近一次与加权平均')


class DemandBook:
    def __init__(self, ctx, scope, rule):
        self.ctx = ctx
        self.scope = scope
        self.days = calendar.daily(ctx,scope,ctx.store_id)
        self.form = rule
        self.minutes = int(rule.get('interval',60))
        self.seconds = int(rule.get('service_seconds',135))
        self.leeway = int(rule.get('headroom_bp',1500))
        self.min = int(rule.get('minimum',1))
        self.max = int(rule.get('maximum',0))
        self.growth = int(rule.get('growth_bp',10000))
        self.convert = rule.get('conversion_bp')
        self.aggregate = rule.get('basis','median')
        self.role = rule.get('role','柜台')
        self.activity = defaultdict(list)
        self.demand = []
        if self.minutes<=0 or self.seconds<=0 or self.leeway>=10000:
            raise BusinessError('请复核每段时长、服务秒数和预留比例')

    def observe(self, sample):
        result = output.analyze(self.ctx,sample,{'interval':self.minutes})
        for row in result['intervals']:
            dt = datetime.fromisoformat(row['start'])
            self.activity[dt.weekday(),dt.strftime('%H:%M')].append(row)
        return output.combine(result['days'])

    def need(self, day, starts, ends):
        records = self.activity[starts.weekday(),starts.strftime('%H:%M')]
        tickets = quantile([r['tickets'] for r in records],self.aggregate)
        parties = quantile([r['parties'] for r in records],self.aggregate)
        present = quantile([r['staff'] for r in records],self.aggregate)
        predicted = tickets if self.convert is None else round(parties*int(self.convert)/10000)
        work = round(predicted*self.growth/10000)
        capacity = int(calendar.minutes(starts,ends)*60*(10000-self.leeway)/10000)
        seats = max(self.min,ceil(work*self.seconds/max(1,capacity)))
        offer = seats if not self.max else min(seats,self.max)
        return {
            'seq':len(self.demand)+1,'day':day,'role':self.role,
            'opens':starts.isoformat(timespec='minutes'),'closes':ends.isoformat(timespec='minutes'),
            'base':tickets,'transactions':work,'parties':parties,'load':work*self.seconds,
            'available':capacity,'requested':seats,'assigned':offer,'actual':present,
            'overridden':0,'note':None
        }

    def project(self):
        for day,work in self.days.items():
            if not work.trading:
                continue
            first,end = work.timestamps()
            while first<end:
                last = min(first+timedelta(minutes=self.minutes),end)
                self.demand.append(self.need(day,first,last))
                first = last
        return self.demand


def totals(periods):
    days = defaultdict(Counter)
    all_dates = Counter()
    for row in periods:
        length = calendar.minutes(datetime.fromisoformat(row['opens']),datetime.fromisoformat(row['closes']))
        values = {
            'slots':1,'transactions':row['transactions'],'parties':row['parties'],
            'observer_minutes':length*row['actual'],'work':row['load'],
            'demand_minutes':length*row['requested'],'scheduled_minutes':length*row['assigned'],
            'short_minutes':length*max(0,row['requested']-row['assigned']),
            'peak_demand':row['requested'],'peak':row['assigned']
        }
        for group in (all_dates,days[row['day']]):
            for key,value in values.items():
                if key.startswith('peak'):
                    group[key] = max(group[key],value)
                else:
                    group[key] += value
    return {
        'totals':dict(all_dates),'days':[{'day':day,**count} for day,count in days.items()]
    }


def weekly(ctx):
    target = planning.span_for(ctx)
    sources = sample_span(ctx,target)
    model = DemandBook(ctx,target,ctx.data)
    sample = model.observe(sources)
    slots = model.project()
    return {
        'store_id':ctx.store_id,'source':sources.fields,'history':sample,'target':target.fields,
        'periods':slots,**totals(slots)
    }


@post('/roster/workloads/preview')
def estimate(ctx):
    return weekly(ctx)


@post('/roster/workloads')
def create(ctx):
    table = weekly(ctx)
    ref = ctx.serial('WL')
    target = table['target']
    ctx.db.execute(
        """INSERT INTO demand_sheet(id,title,store_id,starts,ends,creation,author,conditions,rule,
               summary,source,stage) VALUES(?,?,?,?,?,?,?,?,?,?,?,'draft')""",
        (ref,ctx.data.get('title') or '客流排班 '+target['from'],ctx.store_id,target['from'],target['to'],
         ctx.now,calendar.user(ctx),encode(ctx.data),ctx.data.get('basis','median'),
         encode(table['history']),encode(table['source'])))
    ctx.db.executemany(
        """INSERT INTO demand_station(sheet,seq,day,opens,closes,role,base,transactions,parties,
               load,available,requested,assigned,actual,overridden)
           VALUES(:sheet,:seq,:day,:opens,:closes,:role,:base,:transactions,:parties,
                  :load,:available,:requested,:assigned,:actual,:overridden)""",
        ({**r,'sheet':ref} for r in table['periods']))
    return detail(ctx,ref)


@get('/roster/workloads')
def index(ctx):
    return ctx.page('SELECT * FROM demand_sheet WHERE store_id=?',(ctx.store_id,),order='creation DESC,id DESC')


def header(ctx, key, editable=False):
    line = ctx.one('SELECT * FROM demand_sheet WHERE id=?',(key,),missing='未查到分时需求单')
    if editable and line['stage']!='draft':
        raise BusinessError('已提交门店的需求单请在排班表内调整')
    for field in ('conditions','source','summary'):
        line[field] = json.loads(line[field])
    return line


@get('/roster/workloads/<key>')
def detail(ctx, key):
    sheet = header(ctx,key)
    values = ctx.rows('SELECT * FROM demand_station WHERE sheet=? ORDER BY seq',(key,))
    return {**sheet,'periods':values,**totals(values)}


@post('/roster/workloads/<key>/adjust')
def edit(ctx, key):
    header(ctx,key,True)
    edits, = ctx.fields('lines')
    for row in edits:
        ctx.db.execute(
            """UPDATE demand_station SET assigned=?,note=?,overridden=1 WHERE sheet=? AND seq=?""",
            (int(row['heads']),row.get('reason') or ctx.data.get('reason'),key,int(row['seq'])))
    return detail(ctx,key)


def contiguous(rows):
    by_slot = defaultdict(list)
    for period in rows:
        for seat in range(period['assigned']):
            by_slot[seat].append(period)
    for staff,slots in sorted(by_slot.items()):
        running = None
        for slot in slots:
            if running and slot['opens']==running['ends']:
                running['ends'] = slot['closes']
                running['slots'].append(slot['seq'])
            else:
                if running:
                    yield running
                running = {
                    'day':slot['day'],'seat':staff+1,'role':slot['role'],
                    'starts':slot['opens'],'ends':slot['closes'],'slots':[slot['seq']]
                }
        if running:
            yield running


def divide(block, maximum):
    total = calendar.minutes(datetime.fromisoformat(block['starts']),datetime.fromisoformat(block['ends']))
    shifts = ceil(total/maximum)
    each = total//shifts
    remainder = total%shifts
    prior = datetime.fromisoformat(block['starts'])
    for index in range(shifts):
        length = each+int(index<remainder)
        change = prior+timedelta(minutes=length)
        yield {**block,'starts':prior.isoformat(timespec='minutes'),'ends':change.isoformat(timespec='minutes')}
        prior = change


def draft(ctx, key):
    sheet = detail(ctx,key)
    days = defaultdict(list)
    for row in sheet['periods']:
        days[row['day']].append(row)
    maximum = int(ctx.data.get('max_shift',450))
    if maximum<=0:
        raise BusinessError('请指定班次最长分钟数')
    template = patterns.record(ctx,ctx.data.get('pattern') or 'T')
    proposals = []
    for day,slots in days.items():
        for group in contiguous(slots):
            for segment in divide(group,maximum):
                task = patterns.make(day,template,{
                    'starts':segment['starts'],'ends':segment['ends'],'role':segment['role'],
                    'rest':[],'title':'客流 '+str(segment['seat'])+' 岗'
                })
                proposals.append(task)
    return sheet,proposals


@post('/roster/workloads/<key>/draft')
def proposals(ctx, key):
    sheet,rows = draft(ctx,key)
    return {'id':key,'demand':sheet['totals'],'shifts':len(rows),'rows':rows}


@post('/roster/workloads/<key>/plan')
def promote(ctx, key):
    header(ctx,key,True)
    sheet,rows = draft(ctx,key)
    scope = period.Interval(period.date_of(sheet['starts']),period.date_of(sheet['ends']))
    created = planning.document(ctx,scope,source=key)
    for proposal in rows:
        planning.insert(ctx,created,proposal,'traffic')
    ctx.db.execute("UPDATE demand_sheet SET stage='assigned',plan=? WHERE id=?",(created['id'],key))
    if ctx.data.get('assign',True):
        return planning.fill(ctx,created['id'])
    return planning.detail(ctx,created['id'])
