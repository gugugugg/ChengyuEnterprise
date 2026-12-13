"""店务逐班实绩。到岗、休息、确认工时与计费采用同一份考勤联。"""

from collections import Counter, defaultdict
from datetime import datetime, timedelta
import json

from infrastructure.runtime import BusinessError, encode
from infrastructure.transport import get, post
from services.reporting import period
from . import planning, calendar, clocking, people


SELECT = """SELECT a.*,t.duty AS duty_id,t.role AS role_at_work,r.name,r.role,r.area,
              t.source AS clock_entries,t.breaks,t.planned,t.actual,t.overtime,t.carry,t.adjustment,
              t.arriving,t.leaving,t.late,t.early,COALESCE(t.state,'historical') AS state,
              t.confirmed,t.confirmed_by,t.reason,t.sheet
              FROM attendance a JOIN roster r ON a.staff=r.code LEFT JOIN timecard t ON a.id=t.id"""


def unpack(row):
    if row['duty_id']:
        row['breaks'] = json.loads(row['breaks'])
        row['clock_entries'] = json.loads(row['clock_entries'])
    else:
        row.update(
            breaks=[],clock_entries=[],actual=row['pay_minutes'],planned=row['pay_minutes'],
            overtime=0,carry=0,adjustment=0,role_at_work=row['role'])
    return row


def header(ctx, key, *allowed):
    row = ctx.one(SELECT+' WHERE a.id=?',(key,),missing='未查询到工时单')
    if allowed and row['state'] not in allowed:
        raise BusinessError('当前工时单不能办理此操作')
    return unpack(row)


def query(ctx, span, profile, branch=None):
    sql = SELECT+' WHERE a.store_id=? AND a.business_date BETWEEN ? AND ?'
    args = [branch or ctx.store_id,*span.values]
    for name,column in (('role','r.role'),('area','r.area'),('staff','a.staff'),('origin','a.origin'),
                        ('shift','a.shift_id'),('duty_id','t.duty'),('sheet','t.sheet')):
        if profile.get(name):
            sql += ' AND '+column+'=?'
            args.append(profile[name])
    if profile.get('state'):
        sql += " AND COALESCE(t.state,'historical')=?"
        args.append(profile['state'])
    else:
        sql += " AND COALESCE(t.state,'historical')!='void'"
    if profile.get('unsettled'):
        sql += ' AND t.sheet IS NULL'
    return sql,args


def scan(ctx, span, profile, branch=None):
    sql,args = query(ctx,span,profile,branch)
    for row in ctx.db.execute(sql+' ORDER BY a.business_date,a.start,a.id',args):
        yield unpack(dict(row))


@get('/roster/timecards')
def index(ctx):
    return ctx.page(*query(ctx,period.selection(ctx),ctx.data),
                    order='a.business_date DESC,a.start DESC',convert=unpack)


@get('/roster/timecards/<key>')
def detail(ctx, key):
    row = header(ctx,key)
    if row['duty_id']:
        row['plan'] = planning.duty(ctx,row['duty_id'])
        row['clock'] = clocking.calculate(ctx,row['plan'])
        row['changed'] = [r['id'] for r in row['clock']['events']]!=row['clock_entries']
    row['rate'] = people.rate(ctx,row['staff'],row['business_date'])
    return row


def estimates(ctx, task, form):
    current = planning.duty(ctx,task)
    planning.header(ctx,current['plan'],'published','archived')
    result = clocking.calculate(ctx,current)
    if result['exceptions']:
        reasons = '、'.join(r['issue'] for r in result['exceptions'])
        raise BusinessError(current['staff_name']+' '+reasons+'，请补齐记录再确认')
    accepted = int(form.get('overtime',result['overtime']))
    carry = int(form.get('carry',0))
    if accepted+carry>result['overtime'] or min(accepted,carry)<0:
        raise BusinessError('确认和调休合计超过实际延时')
    adjust = int(form.get('adjustment',0))
    paid = min(result['planned'],result['actual'])+accepted+adjust
    if paid<0:
        raise BusinessError('计薪分钟数不可为负')
    if adjust and not form.get('reason'):
        raise BusinessError('手工调整工时请填写理由')
    values = {
        'day':current['day'],'staff':current['staff'],'store_id':current['store_id'],
        'scheduled':current['starts'],'title':current['title'],'duty':task,
        'role':current['role'],'start':result['start'],'finish':result['finish'],
        'rest':result['rest'],'pay':paid,'planned':result['planned'],'actual':result['actual'],
        'overtime':accepted,'carry':carry,'adjustment':adjust,'late':result['late'],'early':result['early'],
        'arriving':max(0,calendar.minutes(datetime.fromisoformat(result['start']),
                                          datetime.fromisoformat(current['starts']))),
        'leaving':max(0,calendar.minutes(datetime.fromisoformat(current['ends']),
                                         datetime.fromisoformat(result['finish']))),
        'breaks':encode(result['breaks']),'source':encode([r['id'] for r in result['events']]),
        'reason':form.get('reason'),'shift':form.get('shift')
    }
    if not values['shift']:
        values['shift'] = next(
            (r['token'].rsplit('-',1)[0] for r in result['events'] if r['channel']=='收银交接'),None)
    return values


def post_card(ctx, task, form):
    current = ctx.one(
        """SELECT t.* FROM timecard t WHERE t.duty=? AND t.state!='void'""",(task,))
    if current:
        if current['state'] not in ('prepared','returned'):
            raise BusinessError('该班次已确认工时')
        key = current['id']
    else:
        key = ctx.serial('TC')
    values = estimates(ctx,task,form)
    values['id'] = key
    ctx.db.execute(
        """INSERT INTO attendance(id,staff,store_id,business_date,scheduled,start,finish,pay_minutes,
               rest,duty,shift_id,origin,remark)
           VALUES(:id,:staff,:store_id,:day,:scheduled,:start,:finish,:pay,:rest,:title,:shift,'考勤台',:reason)
           ON CONFLICT(id) DO UPDATE SET staff=excluded.staff,business_date=excluded.business_date,
               scheduled=excluded.scheduled,start=excluded.start,finish=excluded.finish,
               pay_minutes=excluded.pay_minutes,rest=excluded.rest,duty=excluded.duty,
               shift_id=excluded.shift_id,remark=excluded.remark""",values)
    ctx.db.execute(
        """INSERT OR REPLACE INTO timecard(id,staff,duty,breaks,source,planned,actual,overtime,carry,
               adjustment,arriving,leaving,late,early,role,state,reason,store_id)
           VALUES(:id,:staff,:duty,:breaks,:source,:planned,:actual,:overtime,:carry,:adjustment,
                  :arriving,:leaving,:late,:early,:role,'prepared',:reason,:store_id)""",values)
    return header(ctx,key)


@post('/roster/timecards')
def create(ctx):
    if ctx.data.get('entries'):
        cards = [post_card(ctx,instruction['duty'],instruction) for instruction in ctx.data['entries']]
        return {'cards':cards,'total':len(cards),'minutes':sum(r['pay_minutes'] for r in cards)}
    task, = ctx.fields('duty')
    return post_card(ctx,task,ctx.data)


def approve(ctx, key):
    record = header(ctx,key,'prepared')
    ctx.db.execute(
        "UPDATE timecard SET state='confirmed',confirmed=?,confirmed_by=? WHERE id=?",
        (ctx.now,calendar.user(ctx),key))
    base = planning.duty(ctx,record['duty_id'])
    planning.log(ctx,base['plan'],'confirm',duty=base['id'],staff=record['staff'],
                 record={'minutes':record['pay_minutes'],'card':key})
    return header(ctx,key)


@post('/roster/timecards/<key>/confirm')
def confirm(ctx, key):
    return approve(ctx,key)


@post('/roster/confirmation')
def batch(ctx):
    keys, = ctx.fields('cards')
    confirmed = [approve(ctx,key) for key in keys]
    return {'total':len(confirmed),'minutes':sum(r['pay_minutes'] for r in confirmed)}


@post('/roster/timecards/<key>/return')
def reject(ctx, key):
    reason, = ctx.fields('reason')
    before = header(ctx,key,'prepared','confirmed')
    if before['sheet']:
        raise BusinessError('请先将该笔工时从结算批次中撤回')
    status = 'void' if ctx.data.get('void') else 'returned'
    ctx.db.execute('UPDATE timecard SET state=?,reason=? WHERE id=?',(status,reason,key))
    return header(ctx,key)


def counts(row):
    return Counter(
        shifts=1,planned=row['planned'],actual=row['actual'],paid=row['pay_minutes'],
        rest=row['rest'],overtime=row['overtime'],carry=row['carry'],adjustment=row['adjustment'],
        late=row['late'] or 0,early=row['early'] or 0,
        confirmed=int(row['state'] in ('confirmed','historical')),late_days=int(bool(row['late'])),
        hours_bp=period.percentages(row['pay_minutes'],60) or 0)


@get('/reports/attendance')
def report(ctx):
    scope = period.selection(ctx)
    group = ctx.data.get('group','staff')
    if group not in ('area','staff','duty','role','business_date','state','origin'):
        raise BusinessError('请选择人事档案或考勤联上的分组')
    data = defaultdict(Counter)
    total = Counter()
    presence = defaultdict(set)
    for row in scan(ctx,scope,ctx.data):
        key = row[group]
        entry = counts(row)
        data[key].update(entry)
        total.update(entry)
        presence[key].add(row['business_date'])
    rows = []
    for key,amounts in data.items():
        item = {'key':key,'days':len(presence[key]),**amounts}
        if group=='staff':
            item['name'] = people.identify(ctx,key)['name']
        item['attendance_bp'] = period.percentages(amounts['actual'],amounts['planned'])
        rows.append(item)
    return {**scope.fields,'store_id':ctx.store_id,'group':group,'rows':rows,'total':dict(total)}


@get('/roster/staff/<code>/balance')
def balance(ctx, code):
    requested = people.identify(ctx,code)
    span = period.selection(ctx,days=365)
    sources = ctx.rows(
        """SELECT a.business_date,c.carry,c.duty FROM timecard c JOIN attendance a ON a.id=c.id
           WHERE c.staff=? AND c.state='confirmed' AND c.carry>0 AND a.business_date BETWEEN ? AND ?
           ORDER BY a.business_date""",(code,*span.values))
    offsets = ctx.rows(
        """SELECT starts,ends,reason FROM staff_absence WHERE staff=? AND kind='rest'
           AND state='approved' AND starts>=? AND starts<? ORDER BY starts""",
        (code,span.start,(span.last+period.DAY).isoformat()))
    grants = sum(r['carry'] for r in sources)
    debits = 0
    for row in offsets:
        duration = calendar.minutes(datetime.fromisoformat(row['starts']),datetime.fromisoformat(row['ends']))
        row['minutes'] = min(duration,480) if duration<=1440 else (duration//1440)*480
        debits += row['minutes']
    return {
        'staff':code,'name':requested['name'],**span.fields,'grants':sources,'offsets':offsets,
        'granted':grants,'used':debits,'available':grants-debits
    }
