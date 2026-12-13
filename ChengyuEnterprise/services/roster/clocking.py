"""考勤机交接。门店可用打卡机、班次交接联和主管补录确认实际工时。"""

from collections import defaultdict
from datetime import datetime, timedelta, timezone
import csv
import io
import json

from infrastructure.runtime import BusinessError, encode
from infrastructure.transport import get, post
from services.reporting import period
from . import calendar, people, planning


EVENTS = {'in':'到岗','out':'离岗','pause':'休息','resume':'返岗','briefing':'班会','return':'散会'}
FILES = ('工号','到店时刻','动作','班次','打卡机','流水号','备注')


def instant(ctx, value, day=None, store=None):
    stamp = calendar.at(day or ctx.today,value)
    zone = calendar.local(ctx,store)
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=zone)
    wall = stamp.astimezone(zone)
    return (stamp.astimezone(timezone.utc).isoformat(timespec='seconds'),
            wall.replace(tzinfo=None).isoformat(timespec='seconds'))


def find(ctx, code, date, stamp, event):
    query = """SELECT d.* FROM staffing_duty d JOIN staffing_plan p ON p.id=d.plan
               WHERE d.staff=? AND d.store_id=? AND d.day BETWEEN ? AND ?
               AND d.state='assigned' AND p.stage='published'"""
    first = period.date_of(date)-period.DAY
    duties = ctx.rows(query,(code,ctx.store_id,first.isoformat(),date))
    if not duties:
        return None
    target = datetime.fromisoformat(stamp)
    def distance(row):
        a,b = (datetime.fromisoformat(row[k]) for k in ('starts','ends'))
        if event=='in':
            return abs(calendar.minutes(target,a))
        if event=='out':
            return abs(calendar.minutes(target,b))
        if a<=target<=b:
            return 0
        return min(abs(calendar.minutes(target,t)) for t in (a,b))
    chosen = min(duties,key=distance)
    return chosen['id']


def get_clock(ctx, key):
    return ctx.one('SELECT * FROM clock_record WHERE id=?',(key,),missing='未查到打卡流水')


def punch(ctx, input, replacement=None):
    token = input.get('token')
    source = input.get('channel') or '班组台'
    if token and not replacement:
        saved = ctx.one(
            'SELECT * FROM clock_record WHERE channel=? AND token=? AND effective=1',(source,token))
        if saved:
            return saved
    code = input['staff']
    people.identify(ctx,code)
    event = input['event']
    if event not in EVENTS:
        raise BusinessError('打卡类别未登记')
    task_id = input.get('duty')
    stamp = input.get('at') or ctx.now
    if task_id:
        row = planning.duty(ctx,task_id)
        if row['staff']!=code:
            raise BusinessError('值班人员和打卡工号不一致')
        work_date = row['day']
        location = row['store_id']
        if event!='in' and 'T' not in stamp and stamp<row['starts'][11:]:
            work_date = row['ends'][:10]
        at,local = instant(ctx,stamp,work_date,location)
    else:
        location = ctx.store_id
        at,local = instant(ctx,stamp,input.get('day'))
        task_id = find(ctx,code,local[:10],local,event)
    key = ctx.serial('AT')
    ctx.db.execute(
        """INSERT INTO clock_record(id,store_id,staff,duty,token,event,at,local,channel,
               effective,correction_of,reason,clerk,created)
           VALUES(?,?,?,?,?,?,?,?,?,1,?,?,?,?)""",
        (key,location,code,task_id,token,event,at,local,source,replacement,
         input.get('reason'),calendar.user(ctx),ctx.now))
    return get_clock(ctx,key)


@post('/roster/punches')
def post_time(ctx):
    if ctx.data.get('entries'):
        return [punch(ctx,r) for r in ctx.data['entries']]
    ctx.fields('staff','event')
    return punch(ctx,ctx.data)


@post('/roster/punches/<key>/correct')
def revise(ctx, key):
    reason, = ctx.fields('reason')
    old = get_clock(ctx,key)
    if not old['effective']:
        raise BusinessError('这条打卡已停用')
    ctx.db.execute('UPDATE clock_record SET effective=0 WHERE id=?',(key,))
    if ctx.data.get('void'):
        ctx.db.execute('UPDATE clock_record SET reason=?,clerk=? WHERE id=?',(reason,calendar.user(ctx),key))
        return get_clock(ctx,key)
    form = {field:old[field] for field in ('staff','event','token','at','channel','duty')}
    return punch(ctx,{**form,**ctx.data},key)


@get('/roster/punches')
def readings(ctx):
    span = period.selection(ctx)
    query = """SELECT c.*,r.name FROM clock_record c JOIN roster r ON r.code=c.staff
               WHERE c.store_id=? AND c.local>=? AND c.local<?"""
    args = [ctx.store_id,span.start,(span.last+period.DAY).isoformat()]
    if not ctx.data.get('history'):
        query += ' AND c.effective'
    for k in ('event','channel','staff','duty'):
        if ctx.data.get(k):
            query += ' AND c.'+k+'=?'
            args.append(ctx.data[k])
    if ctx.data.get('unmatched'):
        query += ' AND c.duty IS NULL'
    return ctx.page(query,args,order='c.local DESC,c.id DESC')


@post('/roster/punches/file')
def import_file(ctx):
    raw, = ctx.fields('text')
    rows = csv.DictReader(io.StringIO(raw.lstrip('\ufeff')))
    processed = []
    names = {title:action for action,title in EVENTS.items()}
    for row in rows:
        record = {
            'staff':row['工号'],'at':row['到店时刻'].replace(' ','T',1),
            'event':names.get(row['动作'],row['动作']),'duty':row.get('班次') or None,
            'channel':row.get('打卡机') or '门店考勤','token':row.get('流水号'),
            'reason':row.get('备注')
        }
        processed.append(punch(ctx,record))
    return {
        'records':processed,'employees':len(set(r['staff'] for r in processed)),
        'unmatched':[r['id'] for r in processed if not r['duty']]
    }


@get('/roster/punches/file')
def export(ctx):
    data = readings(ctx)
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(FILES)
    for row in data['items']:
        writer.writerow([row['staff'],row['local'],EVENTS[row['event']],row['duty'],
                         row['channel'],row['token'],row['reason']])
    return {'name':ctx.store_id+'-考勤.csv','text':output.getvalue(),'records':len(data['items'])}


@post('/roster/punches/terminal')
def from_register(ctx):
    shift, = ctx.fields('shift')
    day = ctx.one('SELECT * FROM till.shift WHERE id=?',(shift,),missing='无此收银班次')
    staff = ctx.data.get('staff')
    if not staff:
        staff = ctx.value(
            """SELECT r.code FROM roster r JOIN staff_terms t ON r.code=t.staff
               WHERE r.store_id=? AND r.active=1 AND t.till_name=?""",(ctx.store_id,day['operator']))
    if not staff:
        raise BusinessError('收银员需先关联门店工号')
    seen = []
    for source,action in (('opened_at','in'),('closed_at','out')):
        if day[source]:
            seen.append(punch(ctx,{'staff':staff,'at':day[source],'duty':ctx.data.get('duty'),
                                   'event':action,'token':shift+'-'+action,'channel':'收银交接'}))
    return {'shift':shift,'staff':staff,'events':seen}


def on_duty(ctx, task):
    return ctx.rows('SELECT * FROM clock_record WHERE duty=? AND effective ORDER BY at,id',(task,))


def spans(records):
    times = []
    pauses = []
    flags = []
    current = None
    resting = None
    for event in records:
        code = event['event']
        if code=='in':
            if current:
                flags.append({'id':event['id'],'issue':'重复到岗'})
            else:
                current = event
        elif code=='out':
            if not current:
                flags.append({'id':event['id'],'issue':'缺到岗卡'})
                continue
            if resting:
                flags.append({'id':resting['id'],'issue':'缺返岗卡'})
                resting = None
            times.append((current,event))
            current = None
        elif code in ('pause','briefing'):
            if current and not resting:
                resting = event
            else:
                flags.append({'id':event['id'],'issue':'请核对休息开始时刻'})
        elif code in ('resume','return'):
            if resting and current:
                pauses.append(segment(resting,event,resting['event']=='briefing'))
                resting = None
            else:
                flags.append({'id':event['id'],'issue':'查无对应的休息开始卡'})
    if current:
        flags.append({'id':current['id'],'issue':'缺离岗卡'})
    return times,pauses,flags


def segment(start, end, paid=False):
    elapsed = datetime.fromisoformat(end['at'])-datetime.fromisoformat(start['at'])
    return {
        'start':start['local'],'end':end['local'],'paid':paid,'kind':EVENTS[start['event']],
        'minutes':int(elapsed.total_seconds()/60),'source':[start['id'],end['id']]
    }


def duration(steps):
    if not steps:
        return 0
    return sum(segment(start,end)['minutes'] for start,end in steps)


def calculate(ctx, item):
    events = on_duty(ctx,item['id'])
    intervals,off,problems = spans(events)
    plan = datetime.fromisoformat(item['starts'])
    last = datetime.fromisoformat(item['ends'])
    paid_recess = sum(p['minutes'] for p in off if p['paid'])
    unpaid = sum(p['minutes'] for p in off if not p['paid'])
    basis = ctx.data.get('breaks','clock')
    if basis=='planned' or basis=='fallback' and not off:
        off = item['breaks']
        unpaid = sum(r['minutes'] for r in off if not r['paid'])
        paid_recess = sum(r['minutes'] for r in off if r['paid'])
    first = datetime.fromisoformat(intervals[0][0]['local']) if intervals else None
    finish = datetime.fromisoformat(intervals[-1][1]['local']) if intervals else None
    late = max(0,calendar.minutes(plan,first)) if first else 0
    early = max(0,calendar.minutes(finish,last)) if finish else 0
    at_work = duration(intervals)
    payable = max(0,at_work-unpaid)
    planned = item['paid']
    if not events:
        problems.append({'id':None,'issue':'无刷卡记录'})
    return {
        'duty':item['id'],'day':item['day'],'name':item['staff_name'],'staff':item['staff'],
        'store_id':item['store_id'],'planned':planned,'actual':payable,'service':payable-paid_recess,
        'late':late,'early':early,'on_site':at_work,'rest':unpaid,'paid_break':paid_recess,
        'overtime':max(0,payable-planned),'missing':max(0,planned-payable),
        'start':first and first.isoformat(),'finish':finish and finish.isoformat(),
        'events':events,'breaks':off,'exceptions':problems,
        'intervals':[segment(start,end) for start,end in intervals]
    }


@get('/roster/duties/<task>/clock')
def clock(ctx, task):
    return calculate(ctx,planning.duty(ctx,task))


@get('/roster/plans/<key>/attendance')
def review(ctx, key):
    plan = planning.header(ctx,key)
    rows = [calculate(ctx,row) for row in planning.duties(ctx,key) if row['staff']]
    fields = ('planned','actual','late','early','overtime','service','missing','rest')
    totals = {k:sum(r[k] for r in rows) for k in fields}
    return {
        'id':plan['id'],'days':[plan['begins'],plan['ends']],'employees':len(set(r['staff'] for r in rows)),
        'totals':totals,'rows':rows,'exceptions':sum(bool(r['exceptions']) for r in rows)
    }
