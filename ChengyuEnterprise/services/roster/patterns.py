"""班型与作业时段。排班表记营业日，班次仍保留完整起止时刻。"""

from datetime import datetime, timedelta
import json

from infrastructure.runtime import BusinessError, encode
from infrastructure.transport import get, post
from services.reporting import period
from . import calendar


def parse(raw):
    for field in ('skills','rest','weekdays'):
        raw[field] = json.loads(raw[field])
    return raw


def record(ctx, key, store=None):
    return parse(ctx.one('SELECT * FROM shift_pattern WHERE store_id=? AND code=?',
                         (store or ctx.store_id,key),missing='找不到指定班型'))


def interval(day, start, end, rests):
    begin,finish = calendar.bounds(day,start,end)
    duration = calendar.minutes(begin,finish)
    segments = []
    for item in rests:
        offset = item.get('offset')
        if offset is not None:
            one = begin+timedelta(minutes=int(offset))
        else:
            one = calendar.at(day,item['start'])
            if one<begin:
                one += period.DAY
        if item.get('minutes') is not None:
            two = one+timedelta(minutes=int(item['minutes']))
        else:
            two = calendar.at(day,item['end'])
            if two<=one:
                two += period.DAY
        if not begin<=one<two<=finish:
            raise BusinessError('休息时段请安排在本班内')
        segments.append({
            'start':one.isoformat(timespec='minutes'),'end':two.isoformat(timespec='minutes'),
            'minutes':calendar.minutes(one,two),'kind':item.get('kind','休息'),'paid':bool(item.get('paid'))
        })
    segments.sort(key=lambda x:x['start'])
    for left,right in zip(segments,segments[1:]):
        if left['end']>right['start']:
            raise BusinessError('同一班次的休息时间有重叠')
    off = sum(r['minutes'] for r in segments if not r['paid'])
    return {
        'starts':begin.isoformat(timespec='minutes'),'ends':finish.isoformat(timespec='minutes'),
        'minutes':duration,'paid':duration-off,'breaks':segments
    }


def make(day, pattern, patch=None):
    data = patch or {}
    slots = []
    if 'rest' in data:
        slots = data['rest']
    elif 'breaks' in data:
        slots = data['breaks']
    else:
        slots = pattern['rest']
    window = interval(day,data.get('starts',pattern['starts']),data.get('ends',pattern['ends']),slots)
    return {
        'day':day,'title':data.get('title',pattern['name']),'role':data.get('role',pattern['role']),
        'area':data.get('area',pattern['area']),'skills':data.get('skills',pattern['skills']),
        'pattern':pattern['code'],'priority':int(data.get('priority',pattern['priority'])),
        'fixed':int(data.get('fixed',pattern['fixed'])),'premium_bp':int(data.get('premium_bp',pattern['premium_bp'])),
        **window
    }


@get('/roster/patterns')
def index(ctx):
    results = ctx.rows('SELECT * FROM shift_pattern WHERE store_id=? ORDER BY priority DESC,code',(ctx.store_id,))
    day = ctx.data.get('day') or ctx.today
    for row in results:
        parse(row)
        row['example'] = make(day,row)
    return results


@post('/roster/patterns')
def save(ctx):
    key,name,role,starts,ends = ctx.fields('code','name','role','starts','ends')
    pauses = ctx.data.get('rest',[])
    interval(ctx.today,starts,ends,pauses)
    row = {
        'store_id':ctx.store_id,'code':key,'name':name,'role':role,'area':ctx.data.get('area','前厅'),
        'starts':starts,'ends':ends,'rest':encode(pauses),'skills':encode(ctx.data.get('skills',[])),
        'capacity':int(ctx.data.get('capacity',1)),'fixed':int(ctx.data.get('fixed',0)),
        'premium_bp':int(ctx.data.get('premium_bp',10000)),'closes_till':int(ctx.data.get('closes_till',0)),
        'weekdays':encode(ctx.data.get('weekdays',calendar.WEEK)),'priority':int(ctx.data.get('priority',10)),
        'enabled':int(ctx.data.get('enabled',1))
    }
    ctx.db.execute(
        'INSERT OR REPLACE INTO shift_pattern('+','.join(row)+') VALUES ('+','.join(':'+k for k in row)+')',
        row)
    return record(ctx,key)


@post('/roster/patterns/<key>/status')
def status(ctx, key):
    visible, = ctx.fields('enabled')
    ctx.db.execute(
        'UPDATE shift_pattern SET enabled=? WHERE store_id=? AND code=?',(int(visible),ctx.store_id,key))
    return record(ctx,key)


def required(ctx, window, choices=None, options=None):
    days = calendar.daily(ctx,window,ctx.store_id)
    active = [p for p in index(ctx) if p['enabled'] and (not choices or p['code'] in choices)]
    overrides = options or {}
    for date in window:
        stamp = date.isoformat()
        if not days[stamp].trading:
            continue
        for role in active:
            if date.isoweekday() not in role['weekdays']:
                continue
            number = int(overrides.get(role['code'],role['capacity']))
            for shift in range(number):
                yield make(stamp,role),shift+1


def overlaps(left, right):
    return left['starts']<right['ends'] and right['starts']<left['ends']


def difference(row, other):
    first = datetime.fromisoformat(row['starts'])
    last = datetime.fromisoformat(row['ends'])
    start = datetime.fromisoformat(other['starts'])
    end = datetime.fromisoformat(other['ends'])
    if last<=start:
        return calendar.minutes(last,start)
    if end<=first:
        return calendar.minutes(end,first)
    return -calendar.covered(first,last,start,end)


def active_minutes(row, start, end):
    begins = datetime.fromisoformat(row['starts'])
    finishes = datetime.fromisoformat(row['ends'])
    include = calendar.covered(begins,finishes,start,end)
    if not include:
        return 0
    periods = row['breaks']
    pauses = json.loads(periods) if isinstance(periods,str) else periods
    for rest in pauses:
        first = datetime.fromisoformat(rest['start'])
        last = datetime.fromisoformat(rest['end'])
        include -= calendar.covered(first,last,start,end)
    return include
