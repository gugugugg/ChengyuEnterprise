"""客流岗。各入口的表底、读数和修正记录，与班结及交接存根一并计算。"""

from collections import Counter, defaultdict
from datetime import datetime
import csv
from io import StringIO

from foundation import sales_traffic
from infrastructure.runtime import BusinessError
from infrastructure.transport import get, post
from services.reporting import period
from . import calendar


INPUTS = ('incoming','outgoing','employee_bp','group_bp','modulus','active')
COUNT = ('incoming','outgoing','staff','visitors','parties')


def machine(ctx, store, entrance):
    return ctx.one(
        """SELECT * FROM entry_meter WHERE store_id=? AND entrance=?""",(store,entrance),
        missing='请登记入口和计数方式')


@get('/roster/meters')
def doors(ctx):
    return ctx.rows('SELECT * FROM entry_meter WHERE store_id=? ORDER BY entrance',(ctx.store_id,))


@post('/roster/meters')
def register(ctx):
    entrance, = ctx.fields('entrance')
    current = ctx.one('SELECT * FROM entry_meter WHERE store_id=? AND entrance=?',(ctx.store_id,entrance))
    if not current:
        current = {
            'entrance':entrance,'store_id':ctx.store_id,'style':'period','incoming':0,'outgoing':0,
            'employee_bp':0,'group_bp':10000,'modulus':0,'active':1,'source':None
        }
    for field in INPUTS:
        if field in ctx.data:
            current[field] = int(ctx.data[field])
    current.update(
        style=ctx.data.get('style',current['style']),updated=ctx.now,
        source=ctx.data.get('source',current['source']))
    if current['style'] not in ('cumulative','period'):
        raise BusinessError('客流计请选择累计表或时段数')
    ctx.db.execute(
        'INSERT OR REPLACE INTO entry_meter('+','.join(current)+') VALUES('+','.join(':'+k for k in current)+')',
        current)
    return machine(ctx,ctx.store_id,entrance)


def add(ctx, row):
    station = machine(ctx,ctx.store_id,row['entrance'])
    day = row.get('day') or ctx.data.get('day') or ctx.today
    observed = calendar.at(day,row['at'])
    stamp = observed.isoformat(timespec='seconds')
    reference = (ctx.store_id,station['entrance'],stamp)
    latest = ctx.value(
        'SELECT max(revision) FROM meter_posting WHERE store_id=? AND entrance=? AND at=?',reference,0)
    number = int(row.get('revision',latest+1))
    code = ctx.serial('FC')
    ctx.db.execute(
        """INSERT INTO meter_posting(id,store_id,entrance,at,incoming,outgoing,staff,
               reset,revision,skip,memo,source,created)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (code,*reference,int(row['incoming']),int(row.get('outgoing',0)),row.get('staff'),
         int(row.get('reset',0)),number,int(row.get('skip',0)),row.get('memo'),
         row.get('source') or station['source'],ctx.now))
    return {'id':code,'revision':number,'at':stamp,'entrance':station['entrance']}


@post('/roster/footfall')
def capture(ctx):
    if ctx.data.get('entries'):
        records = [add(ctx,row) for row in ctx.data['entries']]
        return {'received':len(records),'entries':records}
    ctx.fields('entrance','at','incoming')
    return add(ctx,ctx.data)


@post('/roster/footfall/file')
def upload(ctx):
    text, = ctx.fields('text')
    source = csv.DictReader(StringIO(text.lstrip('\ufeff')))
    changes = []
    for line in source:
        item = {
            'entrance':line['入口'],'at':line['时刻'].replace(' ','T',1),
            'incoming':int(line['入场']),'outgoing':int(line.get('离场') or 0),
            'staff':int(line['员工']) if line.get('员工') else None,
            'reset':line.get('清零')=='是','skip':line.get('停用')=='是',
            'memo':line.get('说明'),'source':line.get('设备')
        }
        changes.append(add(ctx,item))
    return {'received':len(changes),'entries':changes}


@get('/roster/footfall')
def log(ctx):
    span = period.selection(ctx)
    query = 'SELECT * FROM meter_posting WHERE store_id=? AND at>=? AND at<?'
    values = [ctx.store_id,span.start,(span.last+period.DAY).isoformat()]
    if ctx.data.get('entrance'):
        query += ' AND entrance=?'
        values.append(ctx.data['entrance'])
    return ctx.page(query,values,order='at DESC,revision DESC')


def settings(ctx, store, entry, first):
    meter = {'store':store,'entrance':entry['entrance'],'style':entry['style'],
             **{k:entry[k] for k in INPUTS}}
    if meter['style']=='cumulative':
        prev = ctx.one(
            """SELECT incoming,outgoing FROM meter_posting WHERE store_id=? AND entrance=?
               AND at<? ORDER BY at DESC,revision DESC LIMIT 1""",(store,entry['entrance'],first))
        if prev:
            meter.update(prev)
    return meter


def devices(ctx, stores, first):
    for key in stores:
        for row in ctx.db.execute('SELECT * FROM entry_meter WHERE store_id=?',(key,)):
            yield settings(ctx,key,row,first)


def raw(ctx, span, store):
    archive = ctx.db.execute(
        """SELECT store_id AS store,room AS entrance,substr(stamp,1,19) AS at,
                  entered AS incoming,departed AS outgoing,employees AS staff,
                  0 AS reset,0 AS revision,0 AS skip,source AS memo
             FROM footfall WHERE store_id=? AND business_date BETWEEN ? AND ?""",
        (store,*span.values))
    for record in archive:
        yield dict(record)
    for record in ctx.db.execute(
        """SELECT store_id AS store,entrance,at,incoming,outgoing,staff,reset,revision,skip,memo
           FROM meter_posting WHERE store_id=? AND at>=? AND at<? ORDER BY created,rowid""",
        (store,span.start,(span.last+period.DAY).isoformat())):
        yield dict(record)


def data(ctx, span, stores):
    profiles = list(devices(ctx,stores,span.start))
    stream = [row for store in stores for row in raw(ctx,span,store)]
    return sales_traffic.footfall(profiles,stream)


def who(row, group):
    if group=='day':
        return row['at'][:10]
    if group=='hour':
        return row['at'][11:13]+':00'
    if group=='entrance':
        return row['store']+' / '+row['entrance']
    if group=='weekday':
        return period.WEEKDAYS[period.date_of(row['at'][:10]).weekday()]
    return row['store']


def aggregate(entries, group):
    groups = defaultdict(Counter)
    all_entries = Counter()
    active = defaultdict(set)
    for row in entries:
        values = {k:row[k] for k in COUNT}
        key = who(row,group)
        groups[key].update(values)
        all_entries.update(values)
        active[key].add(row['at'][:10])
    result = []
    for key,counts in sorted(groups.items()):
        result.append({
            'key':key,'days':len(active[key]),**counts,'daily':period.ratio(counts['visitors'],len(active[key])),
            'share_bp':period.percentages(counts['visitors'],all_entries['visitors'])
        })
    return result,dict(all_entries)


@get('/reports/traffic')
def report(ctx):
    span = period.selection(ctx)
    selected = calendar.branches(ctx)
    totals = data(ctx,span,selected)
    rows = totals['entries']
    if ctx.data.get('entrance'):
        rows = [r for r in rows if r['entrance']==ctx.data['entrance']]
    group = ctx.data.get('group','day')
    by,total = aggregate(rows,group)
    return {
        **span.fields,'group':group,'rows':by,'totals':total,'count':len(rows),
        'ignored':len(totals['unregistered']),'corrected':len(totals['superseded']),
        'entrances':totals['entrances'],'records':rows if ctx.data.get('detail') else []
    }


@get('/reports/traffic/path')
def curve(ctx):
    span = period.selection(ctx)
    branch = ctx.store_id
    flows = data(ctx,span,[branch])['entries']
    present = int(ctx.data.get('opening',0))
    lines = []
    extrema = Counter()
    days = defaultdict(list)
    for row in flows:
        days[row['at'][:10]].append(row)
    for key,rows in days.items():
        peak = present
        time = ''
        at_start = present
        timeline = []
        for row in rows:
            delta = row['incoming']-row['outgoing']
            present += delta
            if present>peak:
                peak = present
                time = row['at'][11:16]
            timeline.append({'time':row['at'],'entrance':row['entrance'],'balance':present,'change':delta})
        lines.append({
            'day':key,'high':peak,'at':time,'opening':at_start,'closing':present,'steps':timeline
        })
        extrema[key] = peak
    highest = extrema.most_common(1)
    return {
        'store_id':branch,'rows':lines,'closing':present,'peak':highest[0][1] if highest else 0,
        'peak_day':highest[0][0] if highest else None
    }
