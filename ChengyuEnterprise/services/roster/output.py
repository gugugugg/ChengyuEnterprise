"""分时人效。将进店计数、发生销售的时点与同一时段正在服务的同事关联。"""

from collections import Counter, defaultdict
from datetime import datetime, timedelta
import json

from foundation import sales_traffic
from foundation.abi import RegisterError
from infrastructure.runtime import BusinessError
from infrastructure.transport import get, post
from services.reporting import period, facts
from . import calendar, traffic, timecards, people, assignment


def stamp(raw):
    return datetime.fromisoformat(raw).replace(tzinfo=None)


def recess(row):
    if row['breaks'] or not row['rest']:
        return row['breaks']
    opened = stamp(row['start'])
    closed = stamp(row['finish'])
    middle = opened+(closed-opened)/2
    start = middle-timedelta(minutes=row['rest']//2)
    end = start+timedelta(minutes=row['rest'])
    return [{'start':start.isoformat(),'end':end.isoformat(),'paid':False,'kind':'交接登记'}]


def applied(ctx, span, store):
    names = {}
    for row in timecards.scan(ctx,span,{},store):
        if row['state'] not in ('historical','confirmed'):
            continue
        code = row['staff']
        if code not in names:
            names[code] = people.terms(ctx,code)['till_name']
        rate = people.rate(ctx,code,row['business_date'])
        extra = timecards.header(ctx,row['id']) if row['duty_id'] else None
        yield {
            'store':store,'clerk':names[code],'start':stamp(row['start']).isoformat(),
            'end':stamp(row['finish']).isoformat(),'hourly':rate['hourly'],
            'role':row['role_at_work'],'breaks':recess(row),'commission_bp':rate['commission_bp'],
            'task':extra['duty_id'] if extra else row['id'],'premium_bp':rate['premium_bp']
        }


def projected(ctx, span, store, plan=None):
    sql = """SELECT d.*,s.till_name FROM staffing_duty d JOIN staff_terms s ON s.staff=d.staff
             JOIN staffing_plan p ON p.id=d.plan WHERE d.store_id=? AND d.day BETWEEN ? AND ?
               AND d.state='assigned'"""
    args = [store,*span.values]
    if plan:
        sql += ' AND p.id=?'
        args.append(plan)
    else:
        sql += " AND p.stage IN ('published','archived')"
    for item in ctx.rows(sql,args):
        yield {
            'store':store,'clerk':item['till_name'],'start':item['starts'],'end':item['ends'],
            'role':item['role'],'hourly':item['hourly'],'breaks':json.loads(item['breaks']),
            'commission_bp':people.rate(ctx,item['staff'],item['day'])['commission_bp'],
            'task':item['id'],'premium_bp':item['premium_bp'],'fixed':item['fixed']
        }


def analyze(ctx, span, data):
    branch = ctx.store_id
    active = [calendar.policy(ctx,branch)]
    changes = calendar.changes(ctx,span,[branch])
    kind = data.get('source_hours','actual')
    if kind=='schedule':
        staff = list(projected(ctx,span,branch,data.get('plan')))
    else:
        staff = list(applied(ctx,span,branch))
    meters = traffic.data(ctx,span,[branch])
    sold = list(facts.rows(ctx,span,[branch]))
    interval = int(data.get('interval',60))
    try:
        result = sales_traffic.store_yield(
            active,*span.values,sold,meters['entries'],staff,interval,changes,detail=True)
    except RegisterError as problem:
        raise BusinessError('请核对营业日历、分段时长和当日排班') from problem
    return {
        'store_id':branch,'currency':ctx.store['currency'],'from':span.start,'to':span.end,
        'source_hours':kind,'punches':len(staff),'merchants':len(meters['entrances']),**result
    }


def combine(rows):
    grouped = Counter()
    codes = set()
    days = set()
    for row in rows:
        days.add(row['day'])
        codes.update(r['clerk'] for r in row['employees'])
        for name in ('visitors','parties','minutes','tickets','net','margin','refunds','units',
                     'paid_seconds','service_seconds','wages','contribution'):
            grouped[name] += row[name]
    return {
        **grouped,'employees':len(codes),'trading_days':len(days),
        'conversion_bp':period.percentages(grouped['tickets'],grouped['parties']),
        'per_hour':period.ratio(grouped['net']*3600,grouped['paid_seconds']),
        'tickets_per_hour':period.ratio(grouped['tickets']*3600,grouped['service_seconds']),
        'visit_value':period.ratio(grouped['net'],grouped['visitors']),
        'efficiency_bp':period.percentages(grouped['service_seconds'],grouped['paid_seconds']),
        'labor_bp':period.percentages(grouped['wages'],grouped['net'])
    }


def timeline(result, dimension):
    periods = defaultdict(list)
    for row in result['intervals']:
        event = datetime.fromisoformat(row['start'])
        if dimension=='weekday':
            label = period.WEEKDAYS[event.weekday()]
        elif dimension=='day':
            label = row['day']
        elif dimension=='hour':
            label = event.strftime('%H:00')
        elif dimension=='week':
            label = event.strftime('%G-W%V')
        else:
            label = event.strftime('%H:%M')
        periods[label].append(row)
    series = [{'key':key,**combine(values)} for key,values in periods.items()]
    if dimension=='weekday':
        series.sort(key=lambda r:period.WEEKDAYS.index(r['key']))
    else:
        series.sort(key=lambda r:r['key'])
    return series


@get('/reports/yield')
def report(ctx):
    span = period.selection(ctx,days=7)
    result = analyze(ctx,span,ctx.data)
    result['totals'] = combine(result['days'])
    result['rows'] = timeline(result,ctx.data.get('group','period'))
    if not ctx.data.get('detail'):
        del result['intervals']
    return result


@get('/reports/yield/people')
def persons(ctx):
    span = period.selection(ctx,days=7)
    table = analyze(ctx,span,ctx.data)
    totals = defaultdict(Counter)
    sessions = defaultdict(set)
    members = defaultdict(set)
    for row in table['days']:
        for service in row['employees']:
            key = service['role'] if ctx.data.get('group')=='role' else service['clerk']
            sessions[key].add(row['day'])
            members[key].add(service['clerk'])
            for field in ('paid','seconds','serving','sales','wage','commission','allowance'):
                totals[key][field] += service[field]
    results = []
    for name,item in totals.items():
        results.append({
            'name':name,'workers':len(members[name]),'days':len(sessions[name]),**item,
            'sales_per_hour':period.ratio(item['sales']*3600,item['serving']),
            'charge_bp':period.percentages(item['wage'],item['sales']),
            'utilization_bp':period.percentages(item['serving'],item['paid'])
        })
    return {
        **span.fields,'store_id':ctx.store_id,'currency':ctx.store['currency'],
        'rows':sorted(results,key=lambda r:-r['sales'])
    }


@post('/reports/yield/staffing')
def simulation(ctx):
    span = period.selection(ctx,days=7)
    report = analyze(ctx,span,ctx.data)
    policies = ctx.data.get('alternatives') or [ctx.data.get('policy') or {}]
    rows = []
    for index,row in enumerate(policies,1):
        terms = {'service_seconds':100,'minimum':1,'hourly':3000,**row}
        label = terms.pop('name','排班方案 '+str(index))
        forecast = sales_traffic.staffing_demand(report,terms)
        rows.append({'name':label,'terms':terms,**forecast})
    return {**span.fields,'store_id':ctx.store_id,'scenarios':rows,'totals':combine(report['days'])}
