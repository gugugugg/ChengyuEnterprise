"""区域交割日。门店营业和银行办理各有日历，工作台保留交易发生时的当地时刻。"""

from __future__ import annotations

from calendar import monthrange
from datetime import date, datetime, timedelta, time, timezone
from zoneinfo import ZoneInfo
from collections import Counter

from infrastructure.runtime import BusinessError
from infrastructure.transport import get, post
from services.international import rates


OFFICES={
    'CN':('Asia/Shanghai','09:00','17:00','16:00','上海资金室'),
    'US':('America/Los_Angeles','09:00','16:30','15:30','西岸资金室'),
    'JP':('Asia/Tokyo','08:30','16:00','14:45','关西资金室')
}
WEEK=['一','二','三','四','五','六','日']


def zone(code):
    if code not in OFFICES:
        raise BusinessError('未登记该资金室')
    return ZoneInfo(OFFICES[code][0])


def local(stamp,region):
    value=datetime.fromisoformat(stamp) if isinstance(stamp,str) else stamp
    return value.astimezone(zone(region)) if value.tzinfo else value.replace(tzinfo=zone(region))


def at(day,hour,region):
    return datetime.combine(day,time.fromisoformat(hour),zone(region))


def iso(moment):
    return moment.isoformat(timespec='seconds')


def working(ctx,day,region):
    code,start,end,last,title=OFFICES[region]
    override=ctx.one('SELECT * FROM fx_bank_day WHERE region=? AND date=?',(region,day.isoformat()))
    off=day.isoweekday()>5
    if override:
        status=override['mode']
        label=override['name']
        start=override['starts'] or start
        end=override['ends'] or end
        last=override['cutoff'] or last
    else:
        status='closed' if off else 'open'
        label='周休' if off else '正常办理'
    return {
        'date':day.isoformat(),'region':region,'zone':code,'office':title,'weekday':WEEK[day.weekday()],
        'mode':status,'available':status!='closed','custom':bool(override),'name':label,
        'starts':start,'ends':end,'cutoff':last,
        'first':iso(at(day,start,region)),'last':iso(at(day,end,region)),'until':iso(at(day,last,region))
    }


def locate(ctx,region,day):
    current=working(ctx,day,region)
    while not current['available']:
        day+=timedelta(days=1)
        current=working(ctx,day,region)
    return current


def due(ctx,stamp,origin,target,days):
    ordered=local(stamp,origin)
    order_day=ordered.date()
    counter=working(ctx,order_day,origin)
    skip=[]
    if not counter['available'] or ordered>=at(order_day,counter['cutoff'],origin):
        skip.append({'reason':'origin','date':counter['date'],'region':origin})
        start=order_day+timedelta(days=1)
        counter=locate(ctx,origin,start)
        first=local(counter['first'],origin)
    else:
        first=max(ordered,local(counter['first'],origin))
    handed=first.astimezone(zone(target))
    day=handed.date()
    start=working(ctx,day,target)
    if not start['available'] or handed>=at(day,start['cutoff'],target):
        skip.append({'reason':'target','date':start['date'],'region':target})
        start=locate(ctx,target,day+timedelta(days=1))
        day=date.fromisoformat(start['date'])
    accepted=max(handed,local(start['first'],target))
    current=start
    interval=int(days)
    counted=0
    while counted<interval:
        day+=timedelta(days=1)
        current=working(ctx,day,target)
        if current['available']:
            counted+=1
        else:
            skip.append({'reason':current['name'],'date':current['date'],'region':target})
    return {
        'origin':origin,'target':target,'ordered':iso(ordered),'released':iso(first),
        'received':iso(handed),'accepted':iso(accepted),'days':interval,'started':start['date'],
        'due':current['date'],'cutoff':current['until'],'unavailable':skip,
        'source_time':iso(local(current['until'],origin))
    }


@get('/fx/calendar')
def month(ctx):
    which=ctx.data.get('region') or ctx.store['region']
    tag=ctx.data.get('month') or local(ctx.now,which).strftime('%Y-%m')
    first=date.fromisoformat(tag+'-01')
    size=monthrange(first.year,first.month)[1]
    rows=[working(ctx,first+timedelta(days=i),which) for i in range(size)]
    return {'region':which,'month':tag,'days':rows,'working':sum(r['available'] for r in rows),
            'custom':sum(r['custom'] for r in rows),'weekends':sum(r['weekday'] in ('六','日') for r in rows)}


@post('/fx/calendar')
def amend(ctx):
    region=ctx.data.get('region',ctx.store['region'])
    day,title,mode=ctx.fields('date','name','mode')
    stamp=date.fromisoformat(day)
    zone(region)
    if mode not in ('closed','open','early','remove'):
        raise BusinessError('未识别的营业日安排')
    before=working(ctx,stamp,region)
    if mode=='remove':
        ctx.db.execute('DELETE FROM fx_bank_day WHERE region=? AND date=?',(region,day))
    else:
        ctx.db.execute(
            """INSERT INTO fx_bank_day(region,date,name,mode,starts,ends,cutoff,entry,operator,changed)
               VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(region,date) DO UPDATE SET name=excluded.name,
               mode=excluded.mode,starts=excluded.starts,ends=excluded.ends,cutoff=excluded.cutoff,
               entry=excluded.entry,operator=excluded.operator,changed=excluded.changed""",
            (region,day,title,mode,ctx.data.get('starts'),ctx.data.get('ends'),ctx.data.get('cutoff'),
             ctx.data.get('notice'),rates.user(ctx),ctx.now))
    after=working(ctx,stamp,region)
    rates.note(ctx,'bank-day',region+day,'amend',title,{'before':before,'after':after})
    return after


@post('/fx/calendar/copy')
def copy(ctx):
    origin,region,first,last=ctx.fields('origin','region','from','to')
    rows=ctx.rows('SELECT * FROM fx_bank_day WHERE region=? AND date BETWEEN ? AND ?',(origin,first,last))
    changes=[]
    original=ctx.data
    try:
        for row in rows:
            ctx.data={**original,**row,'region':region,'operator':rates.user(ctx)}
            changes.append(amend(ctx))
    finally:
        ctx.data=original
    return {'from':first,'to':last,'count':len(changes),'days':changes}


@post('/fx/value-date')
def settle(ctx):
    return due(ctx,ctx.data.get('at',ctx.now),ctx.data.get('origin',ctx.store['region']),
               ctx.data.get('target','CN'),ctx.data.get('days',1))


@get('/fx/clocks')
def clocks(ctx):
    stamp=ctx.data.get('at',ctx.now)
    instant=local(stamp,ctx.store['region'])
    rows=[]
    for region in OFFICES:
        now=instant.astimezone(zone(region))
        day=now.date()
        business=working(ctx,day,region)
        opening=at(day,business['starts'],region)
        closing=at(day,business['cutoff'],region)
        live=business['available'] and opening<=now<closing
        first=locate(ctx,region,day+timedelta(days=1) if now>=closing else day)
        rows.append({
            **business,'now':iso(now),'accepting':live,'next':first['first'] if not live else iso(now),
            'currency':rates.TENDER[region],'difference':(day-instant.date()).days,
            'offset':int(now.utcoffset().total_seconds()/60),'summer':bool(now.dst())
        })
    return {'base':iso(instant),'utc':iso(instant.astimezone(timezone.utc)),'offices':rows}


@post('/fx/windows')
def windows(ctx):
    first,last=ctx.fields('from','to')
    source=ctx.data.get('origin',ctx.store['region'])
    partner=ctx.data.get('target','CN')
    start=date.fromisoformat(first)
    finish=date.fromisoformat(last)
    rows=[]
    while start<=finish:
        origin=working(ctx,start,source)
        if origin['available']:
            begin=local(origin['first'],partner)
            end=local(origin['until'],partner)
            target=working(ctx,begin.date(),partner)
            if target['available']:
                a=max(begin,local(target['first'],partner))
                b=min(end,local(target['until'],partner))
                if b>a:
                    rows.append({
                        'day':origin['date'],'local_start':iso(a.astimezone(zone(source))),
                        'local_end':iso(b.astimezone(zone(source))),'target_start':iso(a),'target_end':iso(b),
                        'minutes':int((b-a).total_seconds()//60)
                    })
        start+=timedelta(days=1)
    return {'origin':source,'target':partner,'windows':rows,'total':sum(r['minutes'] for r in rows)}
