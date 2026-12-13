"""周排班表。岗位需求、分配、发布与公告记录。"""

from collections import Counter, defaultdict
from datetime import datetime
import json

from infrastructure.runtime import BusinessError, encode
from infrastructure.transport import get, post
from services.reporting import period
from . import assignment, patterns, calendar, people


PHASES = {'draft':'草拟','submitted':'待确认','published':'已发布','archived':'已归档','cancelled':'撤销'}


def header(ctx, key, *stages):
    row = ctx.one('SELECT * FROM staffing_plan WHERE id=?',(key,),missing='班表未建档')
    if stages and row['stage'] not in stages:
        raise BusinessError('班表'+PHASES[row['stage']]+'，不在可操作状态',409)
    return row


def log(ctx, key, action, *, duty=None, staff=None, note=None, record=None):
    ctx.db.execute(
        """INSERT INTO staffing_log(plan,duty,event,staff,by_user,stamp,message,record)
           VALUES(?,?,?,?,?,?,?,?)""",
        (key,duty,action,staff,calendar.user(ctx),ctx.now,note or ctx.data.get('reason'),encode(record or {})))


def duty(ctx, task):
    record = ctx.one(
        """SELECT d.*,p.name AS staff_name,p.store_id AS home FROM staffing_duty d
           LEFT JOIN roster p ON p.code=d.staff WHERE d.id=?""",(task,),missing='未找到排班任务')
    return assignment.decode(record)


def duties(ctx, key):
    rows = ctx.rows(
        """SELECT d.*,p.name AS staff_name,p.store_id AS home FROM staffing_duty d
           LEFT JOIN roster p ON p.code=d.staff WHERE d.plan=? AND d.state!='cancelled'
           ORDER BY d.day,d.starts,d.priority DESC,d.id""",(key,))
    return [assignment.decode(row) for row in rows]


def insert(ctx, plan, block, source='pattern', staff=None):
    key = ctx.serial('DU')
    if not plan['begins']<=block['day']<=plan['ends']:
        raise BusinessError('新班次不在本表的营业日期内')
    row = {
        **block,'id':key,'plan':plan['id'],'store_id':plan['store_id'],'staff':None,
        'breaks':encode(block['breaks']),'skills':encode(block['skills']),'source':source,
        'state':'unfilled','locked':0,'operator':calendar.user(ctx),'stamp':ctx.now,'allowance':0
    }
    ctx.db.execute(
        'INSERT INTO staffing_duty('+','.join(row)+') VALUES ('+','.join(':'+k for k in row)+')',row)
    if staff:
        assign(ctx,duty(ctx,key),staff,locked=True)
    return key


def costs(ctx, code, item):
    if not code:
        return None,0
    base = people.rate(ctx,code,item['day'])
    return base['hourly'],assignment.pay_for(base,item)


def assign(ctx, item, code, *, locked=False, human=True):
    hourly,amount = costs(ctx,code,item)
    status = 'assigned' if code else 'unfilled'
    ctx.db.execute(
        """UPDATE staffing_duty SET staff=?,hourly=?,allowance=?,locked=?,state=?,stamp=?,operator=?
           WHERE id=?""",(code,hourly,amount,int(locked),status,ctx.now,calendar.user(ctx),item['id']))
    if human:
        log(ctx,item['plan'],'assign',duty=item['id'],staff=code,record={
            'from':item['staff'],'to':code,'cost':amount,'locked':bool(locked)})


def summarize(rows):
    total = Counter()
    by_day = defaultdict(Counter)
    by_staff = defaultdict(Counter)
    by_role = defaultdict(Counter)
    for row in rows:
        allocated = int(bool(row['staff']))
        counted = {
            'shifts':1,'minutes':row['minutes'],'filled':allocated,'open':1-allocated,
            'paid':row['paid']*allocated,'attendance':row['minutes']*allocated,
            'hours_needed':row['paid'],'cost':row['allowance'],'fixed':row['fixed']*allocated,
            'locked':int(bool(row['locked']))
        }
        total.update(counted)
        by_day[row['day']].update(counted)
        by_role[row['role']].update(counted)
        if row['staff']:
            by_staff[row['staff']].update(counted)
    total['employees'] = len(by_staff)
    total['coverage_bp'] = period.percentages(total['paid'],total['hours_needed'])
    return {
        'summary':dict(total),'days':[{'day':k,**v} for k,v in by_day.items()],
        'staff':[{'staff':k,**v} for k,v in by_staff.items()],
        'roles':[{'role':k,**v} for k,v in by_role.items()]
    }


@get('/roster/plans')
def index(ctx):
    sql = """SELECT p.*,(SELECT count(*) FROM staffing_duty d WHERE d.plan=p.id
             AND d.state!='cancelled') AS duties FROM staffing_plan p WHERE p.store_id=?"""
    args = [ctx.store_id]
    for key in ('stage','clerk','method'):
        if ctx.data.get(key):
            sql += ' AND p.'+key+'=?'
            args.append(ctx.data[key])
    if ctx.data.get('day'):
        sql += ' AND p.begins<=? AND p.ends>=?'
        args.extend([ctx.data['day']]*2)
    return ctx.page(sql,args,order='p.begins DESC,p.id DESC')


@get('/roster/plans/<key>')
def detail(ctx, key):
    main = header(ctx,key)
    rows = duties(ctx,key)
    view = summarize(rows)
    if main['target'] is not None:
        view['available'] = main['target']-view['summary'].get('cost',0)
    return {**main,'stage_name':PHASES[main['stage']],'duties':rows,**view}


@get('/roster/plans/<key>/log')
def history(ctx, key):
    values = ctx.rows('SELECT * FROM staffing_log WHERE plan=? ORDER BY seq',(key,))
    for row in values:
        row['record'] = json.loads(row['record'])
    return values


def document(ctx, scope, source='calendar'):
    key = ctx.serial('WS')
    name = ctx.data.get('name') or ctx.store['name']+' '+scope.start+' 班表'
    method = ctx.data.get('method','balance')
    ctx.db.execute(
        """INSERT INTO staffing_plan(id,store_id,name,begins,ends,revision,method,clerk,
           created,target,currency,stage,source) VALUES(?,?,?,?,?,1,?,?,?,?,?,'draft',?)""",
        (key,ctx.store_id,name,scope.start,scope.end,method,calendar.user(ctx),ctx.now,
         ctx.data.get('target'),ctx.store['currency'],source))
    log(ctx,key,'create',record=scope.fields)
    return header(ctx,key)


def span_for(ctx):
    first = period.date_of(ctx.data.get('from') or ctx.today)
    last = period.date_of(ctx.data['to']) if ctx.data.get('to') else first+6*period.DAY
    return period.Interval(first,last)


@post('/roster/plans')
def create(ctx):
    scope = span_for(ctx)
    plan = document(ctx,scope)
    if not ctx.data.get('blank'):
        blocks = patterns.required(ctx,scope,ctx.data.get('patterns'),ctx.data.get('counts'))
        for task,_ in blocks:
            insert(ctx,plan,task)
    if ctx.data.get('assign'):
        return fill(ctx,plan['id'])
    return detail(ctx,plan['id'])


def revise(ctx, key):
    ctx.db.execute('UPDATE staffing_plan SET revision=revision+1 WHERE id=?',(key,))


@post('/roster/plans/<key>/duties')
def more(ctx, key):
    plan = header(ctx,key,'draft')
    day,code = ctx.fields('day','pattern')
    base = patterns.record(ctx,code,plan['store_id'])
    row = patterns.make(day,base,ctx.data)
    task = insert(ctx,plan,row,'manual',ctx.data.get('staff'))
    revise(ctx,key)
    log(ctx,key,'append',duty=task)
    return duty(ctx,task)


@post('/roster/plans/<key>/copy')
def copy(ctx, key):
    origin = header(ctx,key)
    first, = ctx.fields('from')
    window = period.Interval(period.date_of(origin['begins']),period.date_of(origin['ends']))
    change = period.date_of(first)-window.first
    span = period.Interval(window.first+change,window.last+change)
    new = document(ctx,span,source=key)
    days = calendar.daily(ctx,span,ctx.store_id)
    for line in duties(ctx,key):
        day = (period.date_of(line['day'])+change).isoformat()
        if not days[day].trading:
            continue
        basis = patterns.record(ctx,line['pattern'])
        info = patterns.make(day,basis)
        worker = line['staff'] if ctx.data.get('staff',True) else None
        insert(ctx,new,info,'copy',worker)
    log(ctx,new['id'],'copy',record={'source':key})
    return detail(ctx,new['id'])


@get('/roster/duties/<task>')
def show(ctx, task):
    return duty(ctx,task)


@get('/roster/duties/<task>/choices')
def candidates(ctx, task):
    current = duty(ctx,task)
    plan = header(ctx,current['plan'])
    engine = assignment.Planner(ctx,plan,skip={task})
    return {'duty':current,'options':engine.available(current)}


@post('/roster/duties/<task>/assign')
def appoint(ctx, task):
    current = duty(ctx,task)
    plan = header(ctx,current['plan'],'draft')
    code = ctx.data.get('staff')
    if code:
        engine = assignment.Planner(ctx,plan,skip={task})
        choice = next((r for r in engine.available(current) if r['staff']==code),None)
        if not choice:
            raise BusinessError('工号与岗位不符')
        if not choice['ok'] and not ctx.data.get('reason'):
            raise BusinessError('、'.join(choice['messages'])+'，请注明例外原因')
    assign(ctx,current,code,locked=ctx.data.get('locked',bool(code)))
    revise(ctx,current['plan'])
    return duty(ctx,task)


@post('/roster/duties/<task>/edit')
def edit(ctx, task):
    current = duty(ctx,task)
    plan = header(ctx,current['plan'],'draft')
    template = patterns.record(ctx,ctx.data.get('pattern',current['pattern']),plan['store_id'])
    new = patterns.make(ctx.data.get('day',current['day']),template,ctx.data)
    if not plan['begins']<=new['day']<=plan['ends']:
        raise BusinessError('班次不在排班周期内')
    hourly,paid = costs(ctx,current['staff'],new)
    changes = {**new,'breaks':encode(new['breaks']),'skills':encode(new['skills']),
               'stamp':ctx.now,'operator':calendar.user(ctx),'hourly':hourly,'allowance':paid,
               'note':ctx.data.get('note',current['note'])}
    names = ','.join(k+'=:'+k for k in changes)
    ctx.db.execute('UPDATE staffing_duty SET '+names+' WHERE id=:key',{**changes,'key':task})
    log(ctx,plan['id'],'change',duty=task,record={'old':current,'new':new})
    revise(ctx,plan['id'])
    return duty(ctx,task)


@post('/roster/duties/<task>/cancel')
def remove(ctx, task):
    current = duty(ctx,task)
    header(ctx,current['plan'],'draft')
    ctx.db.execute("UPDATE staffing_duty SET state='cancelled',stamp=? WHERE id=?",(ctx.now,task))
    log(ctx,current['plan'],'cancel',duty=task,staff=current['staff'])
    revise(ctx,current['plan'])
    return duty(ctx,task)
def calculate(ctx, key):
    plan = header(ctx,key,'draft')
    engine = assignment.Planner(ctx,plan,locked_only=True)
    return engine.schedule(duties(ctx,key))


@post('/roster/plans/<key>/preview')
def preview(ctx, key):
    return calculate(ctx,key)


@post('/roster/plans/<key>/fill')
def fill(ctx, key):
    result = calculate(ctx,key)
    for decision in result['selected']+result['open']:
        task = duty(ctx,decision['id'])
        assign(ctx,task,decision['staff'],human=False)
    log(ctx,key,'fill',record=result)
    revise(ctx,key)
    return {**detail(ctx,key),'result':result}


@get('/roster/plans/<key>/review')
def review(ctx, key):
    plan = header(ctx,key)
    items = duties(ctx,key)
    engine = assignment.Planner(ctx,plan,skip={r['id'] for r in items})
    vacancies = []
    exceptions = []
    for item in items:
        key = item['staff']
        if not key:
            vacancies.append(item['id'])
            continue
        person = engine.people.get(key)
        if person is None:
            warnings = ['本店无该岗位']
        else:
            proposed = person.assess(item)
            warnings = proposed['messages']
            person.commit(item)
        if warnings:
            exceptions.append({
                'id':item['id'],'staff':key,'day':item['day'],'title':item['title'],'warnings':warnings
            })
    costs = sum(r['allowance'] for r in items)
    target = plan['target']
    return {
        'id':plan['id'],'revised':plan['revision'],'vacancies':vacancies,'exceptions':exceptions,
        'total':costs,'over_budget':target is not None and costs>target,'target':target
    }


@post('/roster/plans/<key>/submit')
def submit(ctx, key):
    header(ctx,key,'draft')
    verdict = review(ctx,key)
    if verdict['vacancies'] or verdict['exceptions'] or verdict['over_budget']:
        if not ctx.data.get('reason'):
            raise BusinessError('存在未补岗位、调度例外或预算差异，请填写处理意见')
    ctx.db.execute(
        "UPDATE staffing_plan SET stage='submitted',submitted=?,note=? WHERE id=?",
        (ctx.now,ctx.data.get('reason'),key))
    log(ctx,key,'submit',record=verdict)
    return detail(ctx,key)


@post('/roster/plans/<key>/publish')
def publish(ctx, key):
    plan = header(ctx,key,'submitted')
    ctx.db.execute(
        "UPDATE staffing_plan SET stage='published',approved=?,approver=? WHERE id=?",
        (ctx.now,calendar.user(ctx),key))
    log(ctx,key,'publish',record={'revision':plan['revision']})
    return detail(ctx,key)


@post('/roster/plans/<key>/return')
def send_back(ctx, key):
    reason, = ctx.fields('reason')
    header(ctx,key,'published','submitted')
    ctx.db.execute(
        """UPDATE staffing_plan SET stage='draft',submitted=NULL,approver=NULL,approved=NULL,note=?
           WHERE id=?""",(reason,key))
    log(ctx,key,'return')
    return detail(ctx,key)


@post('/roster/plans/<key>/close')
def end(ctx, key):
    before = header(ctx,key,'published','draft')
    stage = 'cancelled' if before['stage']=='draft' else 'archived'
    ctx.db.execute('UPDATE staffing_plan SET stage=? WHERE id=?',(stage,key))
    log(ctx,key,stage)
    return detail(ctx,key)


@get('/roster/calendar/duties')
def schedule(ctx):
    span = period.selection(ctx)
    sql = """SELECT d.*,r.name,r.store_id AS home,p.name AS plan_title,p.stage AS publication
             FROM staffing_duty d JOIN staffing_plan p ON p.id=d.plan LEFT JOIN roster r ON r.code=d.staff
             WHERE d.day BETWEEN ? AND ? AND p.stage IN ('published','archived') AND d.state!='cancelled'"""
    args = list(span.values)
    if ctx.data.get('scope')!='all':
        sql += ' AND d.store_id=?'
        args.append(ctx.store_id)
    for name in ('staff','role','area','pattern','plan'):
        if ctx.data.get(name):
            sql += ' AND d.'+name+'=?'
            args.append(ctx.data[name])
    timeline = [assignment.decode(r) for r in ctx.rows(sql+' ORDER BY d.starts,d.id',args)]
    return {**span.fields,'duties':timeline,**summarize(timeline)}
