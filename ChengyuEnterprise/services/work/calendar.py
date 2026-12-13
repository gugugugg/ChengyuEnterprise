"""作业日历。各门店按本地营业日登记排班，营运中心只需发一个班次计划。"""

from __future__ import annotations

import calendar as gregorian
from datetime import date,datetime,timedelta,time
import json
from zoneinfo import ZoneInfo
from infrastructure.runtime import BusinessError, Request, encode
from infrastructure.transport import get,post
from services.work import records,catalogue


def load(ctx,key):
    doc=ctx.one('SELECT * FROM work_schedule WHERE id=?',(key,),missing='此日程尚未建立')
    for column in ('params','weekdays'):
        doc[column]=json.loads(doc[column])
    return doc


def start_of(day,when,zone):
    return datetime.combine(date.fromisoformat(day),time.fromisoformat(when),ZoneInfo(zone))


def open_for(ctx,day):
    mark=ctx.one('SELECT * FROM work_calendar WHERE store_id=? AND business_date=?',
                 (ctx.store_id,day.isoformat()))
    if mark:
        return bool(mark['working'])
    return day.weekday()<5


def next_cycle(ctx,doc,after):
    routine=doc['repeat_mode']
    count=int(doc.get('repeat_value') or 1)
    if count<=0:
        raise BusinessError('间隔应大于零')
    if routine=='once':
        return None
    if routine=='minutes':
        return after+timedelta(minutes=count)
    if routine=='day':
        return after+timedelta(days=count)
    if routine=='week':
        days=set(doc['weekdays'] or [after.isoweekday()])
        for i in range(1,8):
            test=after+timedelta(days=i)
            if test.isoweekday() in days:
                return test
        raise BusinessError('星期选项应为 1 至 7')
    if routine=='business':
        candidate=after+timedelta(days=1)
        while not open_for(ctx,candidate.date()):
            candidate+=timedelta(days=1)
        return candidate
    if routine=='month':
        linear=after.year*12+after.month-1+count
        year,month=divmod(linear,12)
        month+=1
        last=gregorian.monthrange(year,month)[1]
        return after.replace(year=year,month=month,day=min(last,after.day))
    raise BusinessError('没有此种周期')


def first(ctx,doc):
    anchor=start_of(doc['begin_date'],doc['first_at'],doc['zone'])
    if doc['repeat_mode']=='business' and not open_for(ctx,anchor.date()):
        return next_cycle(ctx,doc,anchor)
    if doc['repeat_mode']=='week' and doc['weekdays'] and anchor.isoweekday() not in doc['weekdays']:
        return next_cycle(ctx,doc,anchor)
    return anchor


def upcoming(ctx,doc,begin,*,through=None,count=None):
    current=begin
    issued=0
    until=date.fromisoformat(doc['end_date']) if doc.get('end_date') else None
    while current is not None:
        if through and current>through:
            break
        if until and current.date()>until:
            break
        if count is not None and issued>=count:
            break
        yield current
        issued+=1
        current=next_cycle(ctx,doc,current)


def work_day(ctx,doc,at,*,skip=False):
    stamp=at.isoformat(timespec='milliseconds')
    form={
        'kind':doc['kind'],'title':doc['title'],'params':doc['params'],'lane':doc['lane'],
        'priority':doc['priority'],'operator':doc['operator'],'source':'schedule'
    }
    if doc['kind']=='form_report':
        form['output_name']=doc['title']
    task=None
    if not skip:
        task=records.add(ctx,form,plan=doc['id'],queued=stamp)['id']
    ctx.db.execute(
        '''INSERT INTO work_tick(schedule,due,dispatched,task,store_id,local_date,result)
           VALUES(?,?,?,?,?,?,?)''',
        (doc['id'],stamp,ctx.now,task,doc['store_id'],at.date().isoformat(),'skipped' if skip else 'issued'))
    return task


def release(ctx,key,now):
    doc=load(ctx,key)
    if not doc['active'] or not doc['next_tick']:
        return []
    start=datetime.fromisoformat(doc['next_tick']).astimezone(ZoneInfo(doc['zone']))
    slots=list(upcoming(ctx,doc,start,through=now))
    if not slots:
        return []
    created=[]
    mode=doc['catch_up']
    for i,slot in enumerate(slots):
        omit=(mode=='latest' and i+1<len(slots)) or (mode=='today' and slot.date()!=now.date())
        task=work_day(ctx,doc,slot,skip=omit)
        if task:
            created.append(task)
    follow=next_cycle(ctx,doc,slots[-1])
    active=bool(follow and (not doc['end_date'] or follow.date().isoformat()<=doc['end_date']))
    carry=follow.isoformat(timespec='milliseconds') if active else None
    ctx.db.execute(
        '''UPDATE work_schedule SET last_tick=?,last_task=?,issued=issued+?,next_tick=?,active=?
           WHERE id=?''',
        (slots[-1].isoformat(),created[-1] if created else None,len(created),carry,int(active),key))
    return created


def tick(site):
    with site.connect('CN01') as db:
        ready=db.execute(
            '''SELECT id,store_id,zone FROM work_schedule
               WHERE active=1 AND julianday(next_tick)<=julianday(?)''',(site.clock.iso(),)).fetchall()
        due=db.execute(
            """SELECT DISTINCT lane FROM work_item
               WHERE status='queued' AND due_at IS NOT NULL AND julianday(due_at)<=julianday(?)""",
            (site.clock.iso(),)).fetchall()
    for row in ready:
        with records.transaction(site,row['store_id']) as ctx:
            release(ctx,row['id'],site.clock.local(ZoneInfo(row['zone'])))
    for row in due:
        site.scheduler.wake(row['lane'])


@get('/work/schedules')
def entries(ctx):
    query='SELECT * FROM work_schedule WHERE store_id=?'
    values=[ctx.store_id]
    for col in ('lane','kind','active','repeat_mode'):
        if ctx.data.get(col) is not None:
            query+=' AND '+col+'=?'
            values.append(ctx.data[col])
    return ctx.page(query,values,order='active DESC,next_tick,id')


def input_fields(ctx,source):
    kind=source['kind']
    card=catalogue.lookup(kind)
    return {
        'store_id':ctx.store_id,'title':source.get('title') or card.title,'kind':kind,
        'lane':source.get('lane') or card.lane,'params':source.get('params') or {},
        'priority':int(source.get('priority') or card.default_priority),
        'repeat_mode':source.get('repeat_mode','day'),'repeat_value':int(source.get('repeat_value',1)),
        'weekdays':source.get('weekdays') or [], 'begin_date':source.get('begin_date') or ctx.today,
        'end_date':source.get('end_date'),'first_at':source.get('first_at','08:00'),
        'zone':source.get('zone',ctx.store['zone']),'catch_up':source.get('catch_up','latest'),
        'operator':source.get('operator','排班员'),'active':int(source.get('active',True))
    }


@post('/work/schedules/preview')
def forecast(ctx):
    ctx.fields('kind')
    doc=input_fields(ctx,ctx.data)
    n=int(ctx.data.get('count',12))
    return {'store_id':ctx.store_id,'items':[{
        'local':slot.isoformat(),'branch':slot.astimezone(ctx.zone).isoformat(),
        'working':open_for(ctx,slot.date()),'day':slot.strftime('%u'),
    } for slot in upcoming(ctx,doc,first(ctx,doc),count=n)]}


@post('/work/schedules')
def create(ctx):
    ctx.fields('kind')
    doc=input_fields(ctx,ctx.data)
    key=ctx.serial('CAL')
    stamp=first(ctx,doc)
    doc.update({
        'next_tick':stamp.isoformat(timespec='milliseconds'),'created':ctx.now,
        'updated':ctx.now,'id':key,'weekdays':encode(doc['weekdays']),'params':encode(doc['params'])
    })
    fields=','.join(doc)
    markers=','.join(':'+key for key in doc)
    ctx.db.execute('INSERT INTO work_schedule('+fields+') VALUES('+markers+')',doc)
    if ctx.site.scheduler:
        ctx.after_commit.append(ctx.site.scheduler.due.set)
    return load(ctx,key)


@get('/work/schedules/<key>')
def plan(ctx,key):
    doc=load(ctx,key)
    doc['recent']=ctx.rows(
        '''SELECT e.*,w.status,w.progress,w.error FROM work_tick e
           LEFT JOIN work_item w ON e.task=w.id WHERE e.schedule=?
           ORDER BY e.seq DESC LIMIT 30''',(key,))
    return doc


@post('/work/schedules/<key>/activate')
def active(ctx,key):
    flag,=ctx.fields('active')
    doc=load(ctx,key)
    due=doc['next_tick']
    if flag and not due:
        due=first(ctx,doc).isoformat(timespec='milliseconds')
    ctx.db.execute(
        'UPDATE work_schedule SET active=?,updated=?,next_tick=? WHERE id=?',
        (int(flag),ctx.now,due,key))
    if flag and ctx.site.scheduler:
        ctx.after_commit.append(ctx.site.scheduler.due.set)
    return load(ctx,key)


@post('/work/schedules/<key>/dispatch')
def send(ctx,key):
    doc=load(ctx,key)
    stamp=ctx.data.get('through',ctx.now)
    cursor=datetime.fromisoformat(stamp)
    if not cursor.tzinfo:
        cursor=cursor.replace(tzinfo=ctx.zone)
    ids=release(ctx,key,cursor.astimezone(ZoneInfo(doc['zone'])))
    return {'id':key,'tasks':ids,'count':len(ids),'next_tick':load(ctx,key)['next_tick']}


@get('/work/calendar')
def months(ctx):
    month=ctx.data.get('month',ctx.today[:7])
    first=date.fromisoformat(month+'-01')
    length=gregorian.monthrange(first.year,first.month)[1]
    rows=ctx.rows(
        'SELECT * FROM work_calendar WHERE store_id=? AND business_date LIKE ?',
        (ctx.store_id,month+'%'))
    indexed={r['business_date']:r for r in rows}
    days=[]
    for n in range(length):
        day=first+timedelta(days=n)
        record=indexed.get(day.isoformat())
        days.append({'date':day.isoformat(),'weekday':day.isoweekday(),'working':open_for(ctx,day),
                     'info':record})
    return {'month':month,'business_days':sum(r['working'] for r in days),'days':days}


@post('/work/calendar')
def mark(ctx):
    day,day_type=ctx.fields('date','working')
    ctx.db.execute(
        '''INSERT OR REPLACE INTO work_calendar VALUES(?,?,?,?,?,?,?)''',
        (ctx.store_id,day,int(day_type),ctx.data.get('title'),ctx.data.get('opens'),
         ctx.data.get('shuts'),ctx.data.get('operator','营运中心')))
    return {'date':day,'working':open_for(ctx,date.fromisoformat(day))}
