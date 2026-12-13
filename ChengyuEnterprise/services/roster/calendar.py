"""营业主管维护的门店班历。开闭店时间按当地墙钟填写。"""

from contextlib import closing
from dataclasses import asdict
from datetime import datetime, time, timedelta
import json
from zoneinfo import ZoneInfo

from foundation import sales_plan
from infrastructure.runtime import BusinessError, encode, install, open_database
from infrastructure.transport import get, post
from services.archives.calendar import register
from services.reporting import period


HOURS = {
    '综合店':('07:00','22:00',3600,12),'社区店':('07:00','22:00',1860,7),
    '旗舰店':('07:00','22:00',5700,17),'精品店':('07:00','22:00',2400,9)
}
WEEK = [1,2,3,4,5,6,7]
DAILY = [49,59,69,83,90,91,86,72,70,84,111,135,121,88,59]
MULTIPLIER = [94,89,91,96,108,136,129]
ACTIONS = {'close':'歇业','open':'加开','promote':'推广','change':'调整营业时段'}
DUTIES = (
    ('A','开店班','柜台','前厅','07:00','14:30',240,30,['收银'],1,1,20),
    ('B','关店班','柜台','前厅','14:30','22:00',180,30,['收银'],1,1,20),
    ('D','日班','卖场','百货','09:00','17:30',210,45,['陈列'],1,0,10),
    ('F','鲜品','卖场','生鲜','07:00','15:00',270,45,['鲜品'],1,0,15),
    ('T','午峰','柜台','前厅','10:30','13:30',0,0,['收银'],0,0,5),
    ('L','晚峰','柜台','前厅','16:30','20:30',0,0,['收银'],0,0,5)
)


def user(ctx):
    return ctx.data.get('operator','门店营运')


def initialize(db, site):
    now = site.clock.iso()
    for store,info in site.stores.items():
        opens,closes,area,size = HOURS[info['format']]
        manager = db.execute('SELECT name FROM roster WHERE code=?',(store+'-01',)).fetchone()
        db.execute(
            """INSERT OR IGNORE INTO branch_calendar(store,opens,closes,weekdays,area,manager,
                   weights,profile,unit,updated) VALUES(?,?,?,?,?,?,?,?,?,?)""",
            (store,opens,closes,encode(WEEK),area,manager[0],encode(MULTIPLIER),encode(DAILY),size,now))
        db.execute(
            """INSERT OR IGNORE INTO entry_meter(store_id,entrance,style,incoming,outgoing,
                 employee_bp,group_bp,modulus,active,source,updated) VALUES(?,'正门','period',0,0,
                 0,10000,0,1,'门楣计数器',?)""",(store,now))
        for line in DUTIES:
            code,name,role,section,first,last,offset,minutes,skills,count,till,priority = line
            intervals = [{'offset':offset,'minutes':minutes,'paid':False,'kind':'就餐'}] if minutes else []
            db.execute(
                """INSERT OR IGNORE INTO shift_pattern(store_id,code,name,role,area,starts,ends,rest,
                     skills,capacity,fixed,premium_bp,closes_till,weekdays,priority,enabled)
                   VALUES(?,?,?,?,?,?,?,?,?,?,0,10000,?,?,?,1)""",
                (store,code,name,role,section,first,last,encode(intervals),encode(skills),
                 count,till,encode(WEEK),priority))
    from . import people
    for member in db.execute('SELECT * FROM roster'):
        people.defaults(db,site,dict(member),now)


def setup(site):
    with closing(open_database(site.master)) as db:
        install(db,'roster.sql')
        if not db.execute('SELECT store FROM branch_calendar LIMIT 1').fetchone():
            with db:
                db.execute('BEGIN')
                register(db,site,site.clock.date())
                initialize(db,site)


def branches(ctx, options=None):
    form = ctx.data if options is None else options
    selected = form.get('branches')
    if selected:
        result = selected.split(',') if isinstance(selected,str) else list(selected)
    elif form.get('region') or form.get('scope')=='all':
        result = [key for key,data in ctx.site.stores.items()
                  if not form.get('region') or form['region']==data['region']]
    else:
        result = [ctx.store_id]
    if not result or any(key not in ctx.site.stores for key in result):
        raise BusinessError('请指定在营门店')
    return list(dict.fromkeys(result))


def local(ctx, store=None):
    return ZoneInfo(ctx.site.stores[store or ctx.store_id]['zone'])


def at(day, value):
    if isinstance(value,datetime):
        return value
    if 'T' in value:
        return datetime.fromisoformat(value)
    return datetime.combine(period.date_of(day),time.fromisoformat(value))


def bounds(day, opening, closing):
    first = at(day,opening)
    last = at(day,closing)
    if last<=first:
        last += period.DAY
    return first,last


def minutes(begin, end):
    return round((end-begin).total_seconds()/60)


def split(first, last, changes):
    for value in sorted(set(changes)):
        if first<value<last:
            yield first,value
            first = value
    if first<last:
        yield first,last


def covered(begins, ends, first, last):
    return max(0,minutes(max(begins,first),min(ends,last)))


def policy(ctx, code):
    line = ctx.one('SELECT * FROM branch_calendar WHERE store=?',(code,),missing='无此营业日历')
    info = ctx.site.stores[code]
    for name in ('weekdays','weights','profile'):
        line[name] = json.loads(line[name])
    line.update(region=info['region'],format=info['format'])
    line.pop('updated')
    return line


def changes(ctx, span, stores):
    rows = ctx.rows(
        """SELECT day,store,region,action,through,opens,closes,weight,uplift_bp,reason
           FROM trading_notice WHERE state='published' AND day<=? AND coalesce(through,day)>=?
           ORDER BY approved_at,rowid""",(span.end,span.start))
    return [r for r in rows if not r['store'] or r['store'] in stores]


def schedule(ctx, span, stores):
    windows = [policy(ctx,key) for key in stores]
    return sales_plan.Schedule.create(windows,changes(ctx,span,stores))


def daily(ctx, span, code):
    hours = schedule(ctx,span,[code])
    return {r.day:r for r in hours.enumerate(*span.values)}


@get('/roster/calendar')
def chart(ctx):
    span = period.selection(ctx)
    shops = branches(ctx)
    meetings = [policy(ctx,key) for key in shops]
    table = sales_plan.trading_calendar(meetings,*span.values,changes(ctx,span,shops))
    return {**table,'windows':meetings}


@post('/roster/calendar')
def configure(ctx):
    row = policy(ctx,ctx.store_id)
    patch = {}
    for key in ('opens','closes','first','last','manager','unit','area','profile','weekdays','weights'):
        if key not in ctx.data:
            continue
        raw = ctx.data[key]
        if key in ('opens','closes'):
            raw = time.fromisoformat(raw).strftime('%H:%M')
        elif key in ('unit','area'):
            raw = int(raw)
        elif key in ('weekdays','weights','profile'):
            if key=='weights' and len(raw)!=7:
                raise BusinessError('一周需按周一到周日依次填七个系数')
            raw = encode([int(i) for i in raw])
        patch[key] = raw
    patch['updated'] = ctx.now
    names = ','.join(k+'=:'+k for k in patch)
    ctx.db.execute('UPDATE branch_calendar SET '+names+' WHERE store=:store',{**patch,'store':row['store']})
    return policy(ctx,ctx.store_id)


@get('/roster/notices')
def posted(ctx):
    info = ctx.store
    sql = """SELECT * FROM trading_notice WHERE (store=? OR store IS NULL)
             AND (region=? OR region IS NULL)"""
    args = [ctx.store_id,info['region']]
    for k in ('state','action','day'):
        if ctx.data.get(k):
            sql += ' AND '+k+'=?'
            args.append(ctx.data[k])
    return ctx.page(sql,args,order='day DESC,id DESC')


@post('/roster/notices')
def notice(ctx):
    day,action,reason = ctx.fields('day','action','reason')
    if action not in ACTIONS:
        raise BusinessError('请选用歇业、加开、推广或调整营业时段')
    start = period.date_of(day)
    through = period.date_of(ctx.data.get('through') or day)
    if through<start:
        raise BusinessError('结束日期请晚于或等于首日')
    scope = ctx.data.get('scope','store')
    key = ctx.serial('WN')
    region = ctx.data.get('region') or ctx.store['region']
    ctx.db.execute(
        """INSERT INTO trading_notice(id,store,region,day,through,action,opens,closes,
                   weight,uplift_bp,reason,approved_by,approved_at,state)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,'published')""",
        (key,ctx.store_id if scope=='store' else None,region if scope=='region' else None,
         start.isoformat(),through.isoformat(),action,ctx.data.get('opens') or '',ctx.data.get('closes') or '',
         ctx.data.get('weight'),int(ctx.data.get('uplift_bp',0)),reason,user(ctx),ctx.now))
    return ctx.one('SELECT * FROM trading_notice WHERE id=?',(key,))


@post('/roster/notices/<key>/withdraw')
def withdraw(ctx, key):
    ctx.db.execute("UPDATE trading_notice SET state='withdrawn' WHERE id=?",(key,))
    return ctx.one('SELECT * FROM trading_notice WHERE id=?',(key,),missing='未登记的营业通知')
