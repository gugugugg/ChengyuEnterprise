"""换班或代岗。发起人、接班人、值班经理依次在换班联上办理。"""

from collections import Counter, defaultdict
from datetime import datetime, timedelta
import csv
from io import StringIO

from infrastructure.runtime import BusinessError
from infrastructure.transport import get, post
from services.reporting import period
from . import assignment, calendar, people, planning, patterns


def note(ctx, key, *states):
    row = ctx.one('SELECT * FROM duty_swap WHERE id=?',(key,),missing='找不到换班申请')
    if states and row['state'] not in states:
        raise BusinessError('本次换班已由其他人处理',409)
    return row


def get_job(ctx, key):
    current = planning.duty(ctx,key)
    planning.header(ctx,current['plan'],'published')
    if current['state']!='assigned' or not current['staff']:
        raise BusinessError('只有已发布的到人班次可以换班')
    return current


def preview(ctx, first, other, second=None):
    omitted = {first['id']}
    if second:
        omitted.add(second['id'])
    checking = [(first,other)]
    if second:
        checking.append((second,first['staff']))
    result = []
    for task,candidate in checking:
        plan = planning.header(ctx,task['plan'])
        engine = assignment.Planner(ctx,plan,skip=omitted)
        card = engine.people.get(candidate)
        if not card:
            problems = ['没有对应门店岗位']
            new_pay = None
        else:
            replacement = card.assess(task)
            problems = replacement['messages']
            new_pay = replacement['cost']
        result.append({
            'id':task['id'],'store_id':task['store_id'],'starts':task['starts'],'ends':task['ends'],
            'from':task['staff'],'to':candidate,'issues':problems,
            'before':task['allowance'],'after':new_pay,'title':task['title']
        })
    return result


@get('/roster/swaps')
def index(ctx):
    sql = """SELECT a.*,f.store_id,f.starts,f.ends,f.pattern,x.name AS applicant,y.name AS substitute
             FROM duty_swap a JOIN staffing_duty f ON a.first_duty=f.id
               JOIN roster x ON x.code=a.first_staff JOIN roster y ON y.code=a.second_staff
             WHERE f.store_id=?"""
    args = [ctx.store_id]
    if ctx.data.get('state'):
        sql += ' AND a.state=?'
        args.append(ctx.data['state'])
    if ctx.data.get('staff'):
        sql += ' AND (a.first_staff=? OR a.second_staff=?)'
        args.extend([ctx.data['staff']]*2)
    return ctx.page(sql,args,order='a.created DESC,a.id DESC')


@get('/roster/swaps/<key>')
def detail(ctx, key):
    data = note(ctx,key)
    data['first'] = planning.duty(ctx,data['first_duty'])
    data['second'] = planning.duty(ctx,data['second_duty']) if data['second_duty'] else None
    if data['state'] in ('asked','agreed'):
        data['preview'] = preview(ctx,data['first'],data['second_staff'],data['second'])
    return data


@post('/roster/swaps')
def apply(ctx):
    duty,reason = ctx.fields('first_duty','reason')
    first = get_job(ctx,duty)
    second = get_job(ctx,ctx.data['second_duty']) if ctx.data.get('second_duty') else None
    successor = second['staff'] if second else ctx.data.get('second_staff')
    if not successor or successor==first['staff']:
        raise BusinessError('请选取另一名同事代班或互换')
    people.identify(ctx,successor)
    key = ctx.serial('SW')
    ctx.db.execute(
        """INSERT INTO duty_swap(id,first_duty,second_duty,first_staff,second_staff,reason,created,state)
           VALUES(?,?,?,?,?,?,?,'asked')""",
        (key,duty,second and second['id'],first['staff'],successor,reason,ctx.now))
    planning.log(ctx,first['plan'],'swap',duty=duty,staff=successor,record={'application':key})
    return detail(ctx,key)


@post('/roster/swaps/<key>/respond')
def respond(ctx, key):
    data = note(ctx,key,'asked')
    accept, = ctx.fields('agree')
    next_state = 'agreed' if accept else 'declined'
    ctx.db.execute(
        'UPDATE duty_swap SET state=?,confirmation=?,advice=? WHERE id=?',
        (next_state,ctx.now,ctx.data.get('message'),data['id']))
    return detail(ctx,key)


@post('/roster/swaps/<key>/cancel')
def cancel(ctx, key):
    note(ctx,key,'asked','agreed')
    ctx.db.execute(
        "UPDATE duty_swap SET state='cancelled',advice=?,operator=? WHERE id=?",
        (ctx.data.get('reason'),calendar.user(ctx),key))
    return detail(ctx,key)


@post('/roster/swaps/<key>/approve')
def approve(ctx, key):
    request = note(ctx,key,'agreed')
    first = get_job(ctx,request['first_duty'])
    other = get_job(ctx,request['second_duty']) if request['second_duty'] else None
    changes = preview(ctx,first,request['second_staff'],other)
    if any(row['issues'] for row in changes) and not ctx.data.get('reason'):
        raise BusinessError('请核对人选和到岗条件，填写例外原因')
    for row in changes:
        task = planning.duty(ctx,row['id'])
        planning.assign(ctx,task,row['to'],locked=True)
        planning.revise(ctx,task['plan'])
        planning.log(ctx,task['plan'],'substitute',duty=task['id'],staff=row['to'],record={'swap':key})
    ctx.db.execute(
        "UPDATE duty_swap SET state='approved',operator=?,approved=?,advice=? WHERE id=?",
        (calendar.user(ctx),ctx.now,ctx.data.get('reason'),key))
    return detail(ctx,key)


def capacity(ctx, day, profiles, shifts, periods):
    groups = defaultdict(list)
    for duty in shifts:
        if not duty['staff']:
            continue
        groups[duty['role']].append(duty)
    available = Counter()
    assignments = []
    for block in periods:
        first = datetime.fromisoformat(block['start'])
        last = datetime.fromisoformat(block['end'])
        minutes = calendar.minutes(first,last)
        staff = []
        totals = Counter()
        for role,rows in groups.items():
            for item in rows:
                contributed = patterns.active_minutes(item,first,last)
                if not contributed:
                    continue
                totals[role] += contributed
                staff.append({
                    'staff':item['staff'],'name':item.get('name') or item.get('staff_name'),
                    'role':role,'area':item['area'],'minutes':contributed,'duty':item['id']
                })
        actual = totals[block['role']]
        required = block['heads']*minutes
        gap = max(0,required-actual)
        available.update(periods=1,position_minutes=required,active=actual,
                         gap=gap,under=int(gap>0),over=max(0,actual-required))
        assignments.append({
            **block,'minutes':minutes,'served':actual,'needed':required,'uncovered':gap,
            'effective_bp':period.percentages(actual,required),'workers':staff,'available':len(staff)
        })
    return {'day':day,'periods':assignments,'totals':dict(available)}


def windows(ctx, working):
    first,last = working.timestamps()
    duration = int(ctx.data.get('interval',60))
    if duration<=0:
        raise BusinessError('请指定营业时段分钟数')
    role = ctx.data.get('role','柜台')
    required = int(ctx.data.get('heads',1))
    result = []
    time = first
    while time<last:
        end = min(last,time+timedelta(minutes=duration))
        result.append({
            'start':time.isoformat(timespec='minutes'),'end':end.isoformat(timespec='minutes'),
            'heads':required,'role':role
        })
        time = end
    return result


@get('/roster/plans/<key>/coverage')
def coverage(ctx, key):
    plan = planning.header(ctx,key)
    span = period.Interval(period.date_of(plan['begins']),period.date_of(plan['ends']))
    days = calendar.daily(ctx,span,plan['store_id'])
    duty_list = planning.duties(ctx,key)
    rows = []
    totals = Counter()
    for day,hours in days.items():
        if not hours.trading:
            continue
        sample = windows(ctx,hours)
        line = capacity(ctx,day,hours,duty_list,sample)
        rows.append(line)
        totals.update(line['totals'])
    totals['service_bp'] = period.percentages(totals['position_minutes']-totals['gap'],totals['position_minutes'])
    return {'plan':key,'store_id':plan['store_id'],'summary':dict(totals),'days':rows}


@get('/roster/plans/<key>/sheet')
def sheet(ctx, key):
    head = planning.header(ctx,key)
    scope = period.Interval(period.date_of(head['begins']),period.date_of(head['ends']))
    names = {}
    hours = Counter()
    rota = defaultdict(list)
    rows = planning.duties(ctx,key)
    for duty in rows:
        staff = duty['staff'] or 'open'
        names[staff] = duty['staff_name'] or '待补'
        label = duty['title']+' '+duty['starts'][11:]+'–'+duty['ends'][11:]
        if duty['ends'][:10]!=duty['starts'][:10]:
            label += ' 次日'
        rota[staff,duty['day']].append(label)
        hours[staff] += duty['paid']
    out = StringIO()
    writer = csv.writer(out)
    writer.writerow([ctx.site.stores[head['store_id']]['name'],head['name'],'第 %d 次'%head['revision']])
    writer.writerow(['工号','同事',*(day.isoformat() for day in scope),'分钟数'])
    for code,name in sorted(names.items()):
        writer.writerow([code,name,*['、'.join(rota[code,d.isoformat()]) for d in scope],hours[code]])
    return {'name':key+'-岗位表.csv','text':out.getvalue(),'rows':len(names),'revision':head['revision']}
def vacancies(days):
    for day in days:
        current = None
        for slot in day['periods']:
            if not slot['uncovered']:
                if current:
                    yield current
                    current = None
                continue
            missing = (slot['uncovered']+slot['minutes']-1)//slot['minutes']
            if current and current['count']==missing and current['ends']==slot['start']:
                current['ends'] = slot['end']
                current['uncovered'] += slot['uncovered']
            else:
                if current:
                    yield current
                current = {
                    'day':day['day'],'starts':slot['start'],'ends':slot['end'],'role':slot['role'],
                    'count':missing,'uncovered':slot['uncovered']
                }
        if current:
            yield current


@post('/roster/plans/<key>/relief')
def relief(ctx, key):
    head = planning.header(ctx,key,'draft')
    chart = coverage(ctx,key)
    slot = patterns.record(ctx,ctx.data.get('pattern','T'),head['store_id'])
    pending = list(vacancies(chart['days']))
    if ctx.data.get('preview'):
        return {'plan':key,'calls':pending,'summary':chart['summary']}
    for task in planning.duties(ctx,key):
        if task['staff'] and not task['locked']:
            ctx.db.execute('UPDATE staffing_duty SET locked=1 WHERE id=?',(task['id'],))
    created = []
    for vacancy in pending:
        shift = patterns.make(vacancy['day'],slot,{
            'starts':vacancy['starts'],'ends':vacancy['ends'],'role':vacancy['role'],
            'title':ctx.data.get('title','轮休替岗'),'rest':[]
        })
        for _ in range(vacancy['count']):
            created.append(planning.insert(ctx,head,shift,'relief'))
    planning.log(ctx,key,'relief',record={'created':created})
    planning.revise(ctx,key)
    if ctx.data.get('assign',True):
        return planning.fill(ctx,key)
    return planning.detail(ctx,key)
