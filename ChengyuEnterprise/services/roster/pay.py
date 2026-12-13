"""人事成本单。以确认的考勤卡为基础滚算，签字后转门店运营费。"""

from collections import defaultdict, Counter
from datetime import datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
from io import StringIO
import csv
import json

from infrastructure.runtime import BusinessError, encode
from infrastructure.transport import get, post
from services.finance import journal
from services.reporting import period
from . import assignment, calendar, people, timecards


DETAILS = ('minutes','overtime','basic','premium','allowances','commission','amendments','total')
STATUSES = {'draft':'试算','signed':'已签','posted':'已入账','cancelled':'作废'}


def percentage(amount, bp):
    return int((Decimal(amount)*bp/10000).quantize(1,rounding=ROUND_HALF_UP))


def normal(ctx, day):
    return datetime.fromisoformat(day).replace(tzinfo=None).isoformat(timespec='seconds')


def turnover(ctx, item, operator):
    args = (item['store_id'],operator,normal(ctx,item['start']),normal(ctx,item['finish']))
    sales = ctx.one(
        """SELECT SUM(net) AS turnover,COUNT(*) AS tickets FROM ticket
           WHERE store_id=? AND operator=? AND substr(created_at,1,19)>=?
             AND substr(created_at,1,19)<?""",args)
    refunds = ctx.value(
        """SELECT SUM(amount) FROM refund WHERE store_id=? AND operator=?
           AND substr(created_at,1,19)>=? AND substr(created_at,1,19)<?""",args,0)
    return {
        'sales':sales['turnover'] or 0,'refunds':refunds,'tickets':sales['tickets'],
        'commission_base':(sales['turnover'] or 0)-refunds
    }


def posted_items(ctx, duty_id):
    if not duty_id:
        return {}
    return ctx.one('SELECT * FROM staffing_duty WHERE id=?',(duty_id,))


def entered(ctx, key):
    return ctx.one('SELECT * FROM wage_sheet WHERE id=?',(key,),missing='找不到成本单')


def expect(ctx, key, *states):
    doc = entered(ctx,key)
    if doc['state'] not in states:
        raise BusinessError('本单已处于'+STATUSES[doc['state']]+'阶段')
    return doc


def modifications(ctx, key):
    return ctx.rows('SELECT * FROM wage_amendment WHERE sheet=? ORDER BY created,id',(key,))


class Calculation:
    def __init__(self, ctx, form):
        self.ctx = ctx
        self.form = form
        self.period = period.selection(ctx,form)
        self.people = {}
        self.rates = {}
        self.cards = defaultdict(list)
        self.changes = defaultdict(list)
        self.account = Counter()
        self.by_date = defaultdict(Counter)
        self.teams = defaultdict(Counter)
        self.factor = int(form.get('overtime_bp',15000))

    def person(self, code):
        if code not in self.people:
            self.people[code] = {
                **people.identify(self.ctx,code),'conditions':people.terms(self.ctx,code)
            }
            self.rates[code] = self.ctx.rows('SELECT * FROM staff_rate WHERE staff=?',(code,))
        return self.people[code]

    def compute(self, row):
        code = row['staff']
        person = self.person(code)
        day = row['business_date']
        basis = people.rate_on(self.rates[code],day)
        if not basis:
            raise BusinessError(person['name']+' 在 '+day+' 没有工时成本档案')
        duty = posted_items(self.ctx,row['duty_id'])
        grade = max(basis['premium_bp'],duty.get('premium_bp',10000))
        ordinary = row['pay_minutes']-row['overtime']
        fixed = duty.get('fixed',0)
        standard = assignment.cost(basis['hourly'],ordinary,grade)
        extra = assignment.cost(basis['hourly'],row['overtime'],self.factor)
        pay_rate = basis['commission_bp']
        activity = {}
        if pay_rate:
            activity = turnover(self.ctx,row,person['conditions']['till_name'])
        commission = percentage(activity.get('commission_base',0),pay_rate)
        return {
            'card':row['id'],'duty':row['duty'],'post':row['role_at_work'],'rate_ref':basis['id'],
            'date':day,'starts':row['start'],'ends':row['finish'],'hourly':basis['hourly'],
            'minutes':row['pay_minutes'],'overtime':row['overtime'],'rate_bp':grade,
            'basic':standard,'premium':extra,'allowances':fixed,'commission':commission,
            'commission_bp':pay_rate,'total':standard+extra+fixed+commission,**activity
        }

    def load(self, sheet=None):
        for item in timecards.scan(self.ctx,self.period,self.form):
            if item['state'] not in ('historical','confirmed'):
                continue
            if item['sheet'] and item['sheet']!=sheet:
                continue
            line = self.compute(item)
            self.cards[item['staff']].append(line)
            for component in DETAILS:
                self.by_date[item['business_date']][component] += line.get(component,0)
        if sheet:
            for change in modifications(self.ctx,sheet):
                self.changes[change['staff']].append(change)

    def summarize(self):
        rows = []
        for code,cards in sorted(self.cards.items()):
            person = self.person(code)
            detail = {col:sum(r.get(col,0) for r in cards) for col in DETAILS}
            adjustment = sum(r['amount'] for r in self.changes[code])
            detail.update(amendments=adjustment,total=detail['total']+adjustment,
                          workdays=len({r['date'] for r in cards}),attendance=len(cards))
            self.account.update(detail)
            team = self.teams[person['area']]
            team.update(detail)
            team['employees'] += 1
            rows.append({
                'staff':code,'name':person['name'],'department':person['area'],'role':person['role'],
                'position':len(rows)+1,'details':cards,'changes':self.changes[code],**detail
            })
        daily = [{'day':day,**values} for day,values in self.by_date.items()]
        sections = [{'area':area,**values} for area,values in self.teams.items()]
        return {
            **self.period.fields,'store_id':self.ctx.store_id,'currency':self.ctx.store['currency'],
            'employees':len(rows),'rows':rows,'totals':dict(self.account),'daily':daily,'sections':sections
        }


@post('/roster/pay/preview')
def preview(ctx):
    calc = Calculation(ctx,ctx.data)
    calc.load()
    return calc.summarize()


def save(ctx, key, report):
    ctx.db.execute('DELETE FROM wage_person WHERE sheet=?',(key,))
    for person in report['rows']:
        ctx.db.execute(
            """INSERT INTO wage_person(sheet,staff,position,workdays,minutes,basic,premium,
                       allowances,commission,amendments,total,details)
               VALUES(:sheet,:staff,:position,:workdays,:minutes,:basic,:premium,
                      :allowances,:commission,:amendments,:total,:details)""",
            {**person,'sheet':key,'details':encode(person['details'])})
    ctx.db.execute('UPDATE wage_sheet SET amount=? WHERE id=?',(report['totals'].get('total',0),key))


def recalculate(ctx, key):
    row = expect(ctx,key,'draft')
    calc = Calculation(ctx,json.loads(row['content']))
    calc.load(key)
    report = calc.summarize()
    save(ctx,key,report)
    return detail(ctx,key)


@post('/roster/pay')
def prepare(ctx):
    scope = period.selection(ctx)
    title = ctx.data.get('title') or scope.start+' 至 '+scope.end+' 人事成本'
    key = ctx.serial('PR')
    profile = {**ctx.data,**scope.fields}
    ctx.db.execute(
        """INSERT INTO wage_sheet(id,store_id,starts,ends,title,prepared,creator,state,content,amount,currency)
           VALUES(?,?,?,?,?,?,?,'draft',?,0,?)""",
        (key,ctx.store_id,*scope.values,title,ctx.now,calendar.user(ctx),encode(profile),ctx.store['currency']))
    return recalculate(ctx,key)


@get('/roster/pay')
def index(ctx):
    sql = 'SELECT * FROM wage_sheet WHERE store_id=?'
    args = [ctx.store_id]
    for key in ('state','creator','approver'):
        if ctx.data.get(key):
            sql += ' AND '+key+'=?'
            args.append(ctx.data[key])
    return ctx.page(sql,args,order='prepared DESC,id DESC')


@get('/roster/pay/<key>')
def detail(ctx, key):
    doc = entered(ctx,key)
    doc['content'] = json.loads(doc['content'])
    rows = ctx.rows(
        """SELECT w.*,r.name,r.role,r.area FROM wage_person w JOIN roster r ON r.code=w.staff
           WHERE w.sheet=? ORDER BY w.position""",(key,))
    totals = Counter()
    for row in rows:
        row['details'] = json.loads(row['details'])
        row['overtime'] = sum(r['overtime'] for r in row['details'])
        for field in DETAILS:
            totals[field] += row[field]
    return {
        **doc,'rows':rows,'totals':dict(totals),'changes':modifications(ctx,key),
        'headcount':len(rows),'status':STATUSES[doc['state']]
    }


@post('/roster/pay/<key>/adjust')
def correct(ctx, key):
    expect(ctx,key,'draft')
    code,amount,reason = ctx.fields('staff','amount','reason')
    ctx.one(
        'SELECT * FROM wage_person WHERE sheet=? AND staff=?',(key,code),missing='工号不在本期清单中')
    ctx.db.execute(
        """INSERT INTO wage_amendment(id,sheet,staff,reason,amount,clerk,created,kind)
           VALUES(?,?,?,?,?,?,?,?)""",
        (ctx.serial('WA'),key,code,reason,int(amount),calendar.user(ctx),ctx.now,ctx.data.get('kind','extra')))
    return recalculate(ctx,key)


@post('/roster/pay/<key>/refresh')
def refresh(ctx, key):
    return recalculate(ctx,key)


@post('/roster/pay/<key>/confirm')
def confirm(ctx, key):
    expect(ctx,key,'draft')
    statement = detail(ctx,key)
    if not statement['rows']:
        raise BusinessError('本期没有已确认的工时')
    for row in statement['rows']:
        ctx.db.executemany(
            'UPDATE timecard SET sheet=? WHERE id=?',((key,item['card']) for item in row['details']))
    ctx.db.execute(
        "UPDATE wage_sheet SET state='signed',confirmed=?,approver=? WHERE id=?",
        (ctx.now,calendar.user(ctx),key))
    return detail(ctx,key)


@post('/roster/pay/<key>/cancel')
def discard(ctx, key):
    expect(ctx,key,'draft','signed')
    ctx.db.execute('UPDATE timecard SET sheet=NULL WHERE sheet=?',(key,))
    ctx.db.execute("UPDATE wage_sheet SET state='cancelled' WHERE id=?",(key,))
    return detail(ctx,key)


@post('/roster/pay/<key>/post')
def transfer(ctx, key):
    sheet = expect(ctx,key,'signed')
    statement = detail(ctx,key)
    day = ctx.data.get('day') or sheet['ends']
    journal.ensure_open(ctx,day)
    voucher = journal.Voucher('labor',key,sheet['title'],calendar.user(ctx),day,'roster')
    for row in statement['rows']:
        voucher.line('6601',row['total'],'营业人工 '+row['name'],row['area'],row['staff'])
    voucher.line('2242',-sheet['amount'],'应付人工成本','人事部')
    document = voucher.post(ctx)
    ctx.db.execute(
        "UPDATE wage_sheet SET state='posted',posted=?,expense=? WHERE id=?",(ctx.now,document,key))
    return detail(ctx,key)


@get('/roster/pay/<key>/file')
def export(ctx, key):
    report = detail(ctx,key)
    buffer = StringIO()
    output = csv.writer(buffer)
    output.writerow(['工号','姓名','岗位','区域','出勤天数','计薪分钟','其中延时','基本','延时费','津贴',
                     '提成','调整','合计','币种'])
    for r in report['rows']:
        output.writerow([r['staff'],r['name'],r['role'],r['area'],r['workdays'],
                         *(r[k] for k in DETAILS),report['currency']])
    return {'name':key+' 费用清单.csv','text':buffer.getvalue(),'lines':len(report['rows'])}
