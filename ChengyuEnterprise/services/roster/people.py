"""门店人员名册、兼岗和班次条件。"""

from collections import Counter, defaultdict
from dataclasses import dataclass
import json

from infrastructure.runtime import BusinessError, encode
from infrastructure.transport import get, post
from services.reporting import period
from . import calendar


ROLES = {
    '柜台':('收银','退换','交班'),
    '卖场':('陈列','理货'),
    '服务台':('退换','发票','会员'),
    '收货':('验货','理货'),
    '拣货':('拣选','理货'),
    '店长':('交班','盘点','开闭店')
}
TERMS = ('kind','till_name','max_week','max_day','target_week','break_after',
         'premium_bp','commission_bp','available_from','available_until',
         'days','last_day','contact','supervisor','progress')


def defaults(db, site, person, now):
    staff = person['code']
    place = person['store_id']
    db.execute(
        """INSERT OR IGNORE INTO staff_terms(staff,kind,till_name,max_week,max_day,target_week,
              break_after,premium_bp,commission_bp,available_from,available_until,days,progress,modified_at)
           VALUES(?,'常勤',?,2880,540,2400,300,10000,0,'00:00','00:00',?,'在岗',?)""",
        (staff,person['name'],encode(calendar.WEEK),now))
    db.execute(
        """INSERT OR IGNORE INTO staff_assignment(id,staff,store_id,role,area,starts,state,reference)
           VALUES(?,?,?,?,?,?,'active','本店')""",
        ('BASE-'+staff,staff,place,person['role'],person['area'],person['since']))
    db.execute(
        """INSERT OR IGNORE INTO staff_rate(id,staff,since,hourly,premium_bp,commission_bp,currency,reason,submitted)
           VALUES(?,?,?,?,10000,0,?,'入职',?)""",
        ('START-'+staff,staff,person['since'],person['hourly'],site.stores[place]['currency'],now))
    skills = list(ROLES.get(person['role'],()))
    if person['area']=='生鲜':
        skills.append('鲜品')
    if person['job_grade']=='主管':
        skills.extend(['开闭店','盘点'])
    for i,skill in enumerate(skills,1):
        db.execute(
            """INSERT OR IGNORE INTO staff_grade(id,staff,skill,level,granted,issuer,enabled)
               VALUES(?,?,?,?,?,'门店营运',1)""",
            ('AP-%s-%d'%(staff,i),staff,skill,2 if person['job_grade']=='主管' else 1,person['since']))


def identify(ctx, code):
    return ctx.one('SELECT * FROM roster WHERE code=?',(code,),missing='未登记此工号')


def terms(ctx, code):
    values = ctx.one('SELECT * FROM staff_terms WHERE staff=?',(code,),missing='未登记班次条件')
    values['days'] = json.loads(values['days'])
    return values


def decode(data):
    conditions = {}
    for name in TERMS:
        if name not in data:
            continue
        value = data[name]
        if name=='days':
            value = encode([int(k) for k in value])
        elif name in ('max_week','max_day','target_week','break_after','premium_bp','commission_bp'):
            value = int(value)
        conditions[name] = value
    return conditions


def service_on(records, day):
    return [r for r in records if r['starts']<=day and (not r['ends'] or r['ends']>=day)
            and r['state']=='active']


def available_skills(records, day):
    result = {}
    for row in records:
        if not row['enabled'] or row['granted']>day:
            continue
        if row['expires'] and row['expires']<day:
            continue
        result[row['skill']] = max(result.get(row['skill'],0),row['level'])
    return result


def rate_on(records, day):
    selected = [r for r in records if r['since']<=day]
    return max(selected,key=lambda r:(r['since'],r['submitted'],r['id'])) if selected else None


def rate(ctx, code, day):
    return ctx.one(
        """SELECT * FROM staff_rate WHERE staff=? AND since<=?
           ORDER BY since DESC,submitted DESC,id DESC LIMIT 1""",(code,day),
        missing='该日期没有对应的时薪档案')


def profile(ctx, code, day):
    result = identify(ctx,code)
    record = terms(ctx,code)
    grades = ctx.rows('SELECT * FROM staff_grade WHERE staff=? ORDER BY granted DESC',(code,))
    stores = ctx.rows('SELECT * FROM staff_assignment WHERE staff=? ORDER BY starts DESC',(code,))
    rates = ctx.rows('SELECT * FROM staff_rate WHERE staff=? ORDER BY since DESC,submitted DESC',(code,))
    result.update(
        terms=record,grades=grades,skills=available_skills(grades,day),posts=stores,
        active_posts=service_on(stores,day),rates=rates,current=rate_on(rates,day),as_of=day)
    return result


@get('/roster/staff')
def register(ctx):
    day = ctx.data.get('as_of') or ctx.today
    query = """SELECT r.*,t.kind,t.till_name,t.supervisor,t.progress,t.last_day FROM roster r
               JOIN staff_terms t ON t.staff=r.code WHERE 1=1"""
    args = []
    if ctx.data.get('scope')!='all':
        query += """ AND r.code IN (SELECT staff FROM staff_assignment
                     WHERE store_id=? AND starts<=? AND COALESCE(ends,?)>=? AND state='active')"""
        args.extend((ctx.store_id,day,day,day))
    if not ctx.data.get('all_status'):
        query += ' AND r.active AND (t.last_day IS NULL OR t.last_day>=?)'
        args.append(day)
    for field in ('area','role','job_grade'):
        if ctx.data.get(field):
            query += ' AND r.'+field+'=?'
            args.append(ctx.data[field])
    if ctx.data.get('skill'):
        query += """ AND r.code IN (SELECT staff FROM staff_grade WHERE enabled AND skill=?
                     AND granted<=? AND COALESCE(expires,?)>=?)"""
        args.extend((ctx.data['skill'],day,day,day))
    if ctx.data.get('q'):
        query += ' AND (r.name LIKE ? OR r.code LIKE ? OR t.till_name LIKE ?)'
        args.extend(['%'+ctx.data['q']+'%']*3)
    return ctx.page(query,args,order='r.store_id,r.code')


@get('/roster/staff/<code>')
def detail(ctx, code):
    return profile(ctx,code,ctx.data.get('as_of') or ctx.today)


def save_terms(ctx, code):
    params = decode(ctx.data)
    params['modified_at'] = ctx.now
    updates = ','.join(k+'=:'+k for k in params)
    ctx.db.execute('UPDATE staff_terms SET '+updates+' WHERE staff=:staff',{**params,'staff':code})


@post('/roster/staff')
def add(ctx):
    name,role,area,hourly = ctx.fields('name','role','area','hourly')
    key = ctx.data.get('code') or ctx.serial('HR')
    since = period.date_of(ctx.data.get('since') or ctx.today).isoformat()
    ctx.db.execute(
        """INSERT INTO roster(code,store_id,name,role,area,since,job_grade,hourly,active)
           VALUES(?,?,?,?,?,?,?,?,1)""",
        (key,ctx.store_id,name,role,area,since,ctx.data.get('grade','初级'),int(hourly)))
    defaults(ctx.db,ctx.site,identify(ctx,key),ctx.now)
    save_terms(ctx,key)
    ctx.db.execute(
        'UPDATE staff_rate SET commission_bp=?,premium_bp=? WHERE id=?',
        (int(ctx.data.get('commission_bp',0)),int(ctx.data.get('premium_bp',10000)),'START-'+key))
    return detail(ctx,key)


@post('/roster/staff/<code>/conditions')
def modify(ctx, code):
    identify(ctx,code)
    save_terms(ctx,code)
    for key in ('name','job_grade','active','role','area'):
        if key in ctx.data:
            ctx.db.execute('UPDATE roster SET '+key+'=? WHERE code=?',(ctx.data[key],code))
    return detail(ctx,code)


@post('/roster/staff/<code>/skills')
def qualify(ctx, code):
    identify(ctx,code)
    skill, = ctx.fields('skill')
    grade = int(ctx.data.get('level',1))
    granted = period.date_of(ctx.data.get('granted') or ctx.today).isoformat()
    expires = ctx.data.get('expires')
    key = ctx.serial('SK')
    ctx.db.execute(
        """INSERT INTO staff_grade(id,staff,skill,level,granted,expires,issuer,evidence,enabled)
           VALUES(?,?,?,?,?,?,?,?,1)""",
        (key,code,skill,grade,granted,expires,calendar.user(ctx),ctx.data.get('evidence')))
    return ctx.one('SELECT * FROM staff_grade WHERE id=?',(key,))


@post('/roster/skills/<key>/withdraw')
def revoke(ctx, key):
    ctx.db.execute('UPDATE staff_grade SET enabled=0 WHERE id=?',(key,))
    return ctx.one('SELECT * FROM staff_grade WHERE id=?',(key,),missing='未登记的技能记录')


@post('/roster/staff/<code>/assignment')
def assignment(ctx, code):
    staff = identify(ctx,code)
    location,starts = ctx.fields('branch','starts')
    if location not in ctx.site.stores:
        raise BusinessError('支援门店不存在')
    end = ctx.data.get('ends')
    ref = ctx.serial('PT')
    if ctx.data.get('transfer'):
        prior = (period.date_of(starts)-period.DAY).isoformat()
        ctx.db.execute(
            """UPDATE staff_assignment SET ends=? WHERE staff=? AND store_id=? AND state='active'
               AND (ends IS NULL OR ends>=?)""",(prior,code,staff['store_id'],starts))
        ctx.db.execute('UPDATE roster SET store_id=? WHERE code=?',(location,code))
    ctx.db.execute(
        """INSERT INTO staff_assignment(id,staff,store_id,role,area,starts,ends,reference,state,notes)
           VALUES(?,?,?,?,?,?,?,?,'active',?)""",
        (ref,code,location,ctx.data.get('role',staff['role']),ctx.data.get('area',staff['area']),
         starts,end,ctx.data.get('ref','支援'),ctx.data.get('notes')))
    return ctx.one('SELECT * FROM staff_assignment WHERE id=?',(ref,))


@post('/roster/assignments/<key>/end')
def conclude(ctx, key):
    ends, = ctx.fields('ends')
    ctx.db.execute('UPDATE staff_assignment SET ends=? WHERE id=?',(ends,key))
    return ctx.one('SELECT * FROM staff_assignment WHERE id=?',(key,),missing='兼岗登记不存在')


@post('/roster/staff/<code>/rates')
def adjust(ctx, code):
    staff = identify(ctx,code)
    reason,since = ctx.fields('reason','since')
    current = rate(ctx,code,since)
    values = {k:int(ctx.data.get(k,current[k])) for k in ('hourly','premium_bp','commission_bp')}
    ref = ctx.serial('WR')
    ctx.db.execute(
        """INSERT INTO staff_rate(id,staff,since,hourly,premium_bp,commission_bp,currency,reason,operator,submitted)
           VALUES(?,?,?,?,?,?,?,?,?,?)""",
        (ref,code,since,values['hourly'],values['premium_bp'],values['commission_bp'],
         ctx.site.stores[staff['store_id']]['currency'],reason,calendar.user(ctx),ctx.now))
    if since<=ctx.today:
        ctx.db.execute('UPDATE roster SET hourly=? WHERE code=?',(values['hourly'],code))
    return ctx.one('SELECT * FROM staff_rate WHERE id=?',(ref,))


@get('/roster/vacancies')
def qualification_table(ctx):
    when = ctx.data.get('as_of') or ctx.today
    jobs = ctx.rows(
        """SELECT a.*,r.name,r.job_grade FROM staff_assignment a JOIN roster r ON r.code=a.staff
           WHERE a.store_id=? AND a.starts<=? AND (a.ends IS NULL OR a.ends>=?)
             AND a.state='active' AND r.active""",(ctx.store_id,when,when))
    skill_set = defaultdict(Counter)
    counts = defaultdict(Counter)
    for job in jobs:
        earned = ctx.rows('SELECT * FROM staff_grade WHERE staff=?',(job['staff'],))
        abilities = available_skills(earned,when)
        counts[job['role']].update(heads=1,senior=int(job['job_grade']=='主管'))
        for name,level in abilities.items():
            skill_set[name].update(available=1,senior=int(level>1))
    return {'store_id':ctx.store_id,'as_of':when,'roles':dict(counts),'skills':dict(skill_set)}
