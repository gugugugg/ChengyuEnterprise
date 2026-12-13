"""调休、事假与外训。请假记录在人事台和各店排班表中使用同一个工号。"""

from datetime import datetime

from infrastructure.runtime import BusinessError
from infrastructure.transport import get, post
from . import calendar, people


PAID = {'annual':1,'training':1,'rest':1,'personal':0,'unavailable':0,'other':0}


def row(ctx, key):
    return ctx.one(
        """SELECT a.*,r.name,r.role FROM staff_absence a JOIN roster r ON r.code=a.staff
           WHERE a.id=?""",(key,),missing='请假单不存在')


def conflicts(ctx, staff, start, end):
    return ctx.rows(
        """SELECT d.id,d.plan,d.day,d.store_id,d.starts,d.ends,d.role,d.title,p.stage AS status
           FROM staffing_duty d JOIN staffing_plan p ON p.id=d.plan
           WHERE d.staff=? AND d.starts<? AND d.ends>? AND d.state!='cancelled'
           AND p.stage IN ('published','submitted','draft') ORDER BY d.starts""",
        (staff,end,start))


@get('/roster/leave')
def index(ctx):
    query = """SELECT l.*,r.name,r.job_grade FROM staff_absence l JOIN roster r ON r.code=l.staff
               WHERE l.store_id=?"""
    args = [ctx.store_id]
    for field in ('state','kind','staff'):
        if ctx.data.get(field):
            query += ' AND l.'+field+'=?'
            args.append(ctx.data[field])
    if ctx.data.get('from'):
        query += ' AND l.ends>?'
        args.append(ctx.data['from'])
    if ctx.data.get('to'):
        query += ' AND substr(l.starts,1,10)<=?'
        args.append(ctx.data['to'])
    return ctx.page(query,args,order='l.starts,l.id')


@get('/roster/leave/<key>')
def detail(ctx, key):
    data = row(ctx,key)
    data['covers'] = conflicts(ctx,data['staff'],data['starts'],data['ends'])
    start,end = (datetime.fromisoformat(data[k]) for k in ('starts','ends'))
    data['minutes'] = calendar.minutes(start,end)
    return data


@post('/roster/leave')
def apply(ctx):
    code,kind,first,last,reason = ctx.fields('staff','kind','starts','ends','reason')
    person = people.identify(ctx,code)
    if kind not in PAID:
        raise BusinessError('请选用登记的假别')
    if len(first)==10:
        first += 'T00:00'
    if len(last)==10:
        last = last+'T00:00'
        last = (datetime.fromisoformat(last)+calendar.period.DAY).isoformat(timespec='minutes')
    if first>=last:
        raise BusinessError('请核对起休和到岗时刻')
    key = ctx.serial('LV')
    ctx.db.execute(
        """INSERT INTO staff_absence(id,staff,store_id,kind,starts,ends,paid,reason,created,state)
           VALUES(?,?,?,?,?,?,?,?,?,'pending')""",
        (key,person['code'],ctx.store_id,kind,first,last,int(ctx.data.get('paid',PAID[kind])),reason,ctx.now))
    return detail(ctx,key)


@post('/roster/leave/<key>/decide')
def decide(ctx, key):
    result, = ctx.fields('decision')
    if result not in ('approved','declined','withdrawn'):
        raise BusinessError('请选择批准、退回或撤销')
    before = row(ctx,key)
    if before['state']!='pending' and result!='withdrawn':
        raise BusinessError('本单已作处理')
    ctx.db.execute(
        """UPDATE staff_absence SET state=?,response=?,approver=?,processed=? WHERE id=?""",
        (result,ctx.data.get('response'),calendar.user(ctx),ctx.now,key))
    return detail(ctx,key)
