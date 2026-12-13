"""收货班组的日排车表。月台按温层、设备和车长派位。"""

from collections import Counter, defaultdict

from foundation.slotting import schedule_bays
from infrastructure.runtime import BusinessError
from infrastructure.transport import get, post
from services.stock.layout import site_of
from services.reporting import period
from . import office


def on(ctx):
    return period.date_of(ctx.data.get('day') or ctx.today).isoformat()


def lanes(ctx):
    results = []
    for row in office.roster(ctx):
        if row['status']!='open':
            continue
        results.append({k:row[k] for k in ('code','area','trailer_max','opens','closes','lift','cleanup')})
    return results


def holds(ctx, day):
    return ctx.rows(
        """SELECT id AS ref,bay,starts AS start,ends AS end,reason FROM lane_closure
           WHERE warehouse_id=? AND day=? AND state='active' ORDER BY bay,starts""",(site_of(ctx),day))


def guests(ctx, day):
    sql = """SELECT * FROM receiving_visit WHERE warehouse_id=? AND day=?
             AND stage NOT IN ('absent','void')"""
    params = [site_of(ctx),day]
    if ctx.data.get('area'):
        sql += ' AND area=?'
        params.append(ctx.data['area'])
    return [office.annotate(row) for row in ctx.rows(sql+' ORDER BY created,id',params)]


def constraints(row):
    return {
        'ref':row['id'],'earliest':row['earliest'],'latest':row['latest'],
        'duration':row['duration'],'trailer':row['trailer'],'area':row['area'],
        'lift':row['lift'],'urgency':row['urgency']
    }


def intervals(row):
    return {
        'ref':row['id'],'bay':row['bay'],'start':row['appointment'],'end':row['planned_end'],
        'kind':'reservation','who':row['sender']
    }


def book(ctx, entry):
    ctx.db.execute(
        """UPDATE receiving_visit SET bay=:bay,appointment=:start,planned_end=:finish,
              release_at=:release,stage='booked',modified=:now,booked=booked+1 WHERE id=:ref""",
        {**entry,'now':ctx.now})
    office.timeline(ctx,entry['ref'],'booked',entry)


def arrange(ctx, commit):
    calendar = lanes(ctx)
    day = on(ctx)
    working = {l['code'] for l in calendar}
    occupied = [r for r in holds(ctx,day) if r['bay'] in working]
    new = []
    lookup = {}
    chosen = ctx.data.get('visits')
    for record in guests(ctx,day):
        key = record['id']
        submit = record['stage']=='pending' and (not chosen or key in chosen)
        if submit:
            new.append(constraints(record))
            lookup[key] = record
        elif record['bay'] in working and record['appointment'] is not None:
            occupied.append(intervals(record))
    result = schedule_bays(calendar,new,occupied)
    for row in result['calendar']:
        if commit:
            book(ctx,row)
        record = lookup[row['ref']]
        row.update(
            sender=record['sender'],waybill=record['waybill'],plate=record['plate'],
            arrival=office.display(row['start']),departure=office.display(row['release'])
        )
    result['waiting'] = [lookup[r] for r in result['backlog']]
    result['count'] = len(result['calendar'])
    result['date'] = day
    result['warehouse_id'] = site_of(ctx)
    return result


@post('/inbound/preview')
def preview(ctx):
    return arrange(ctx,False)


@post('/inbound/schedule')
def apply(ctx):
    return arrange(ctx,True)


@post('/inbound/visits/<key>/appoint')
def fix(ctx, key):
    code,start = ctx.fields('bay','start')
    head = office.header(ctx,key,'pending','booked','waiting')
    start = office.minute(start)
    lane = office.depot(ctx,code)
    if lane['warehouse_id']!=head['warehouse_id']:
        raise BusinessError('指定的月台不在收货仓')
    params = constraints(head)
    params.update(earliest=start,latest=start)
    settings = {k:lane[k] for k in ('code','area','trailer_max','opens','closes','lift','cleanup')}
    occupied = [r for r in holds(ctx,head['day']) if r['bay']==code]
    for other in guests(ctx,head['day']):
        if other['id']!=key and other['bay']==code and other['appointment'] is not None:
            occupied.append(intervals(other))
    result = schedule_bays([settings],[params],occupied)
    if not result['calendar']:
        raise BusinessError('该时段已占用，或车型和温层与月台不匹配')
    book(ctx,result['calendar'][0])
    if head['stage']=='waiting':
        ctx.db.execute("UPDATE receiving_visit SET stage='waiting' WHERE id=?",(key,))
    return office.detail(ctx,key)


def gaps(lane, visits, pauses):
    calendar = [(r['appointment'],r['release_at'],'unload',r['id']) for r in visits]
    calendar.extend((p['start'],p['end'],'break',p['ref']) for p in pauses)
    duration = 0
    earliest = lane['opens']
    available = []
    collisions = []
    previous = None
    for first,last,kind,key in sorted(calendar):
        if first<earliest:
            collisions.append({'first':previous,'second':key,'minutes':earliest-first})
        if first>earliest:
            available.append({'start':office.display(earliest),'end':office.display(first),
                              'minutes':first-earliest})
        if kind=='unload':
            duration += last-first
        earliest = max(earliest,last)
        previous = key
    if earliest<lane['closes']:
        available.append({'start':office.display(earliest),'end':office.display(lane['closes']),
                          'minutes':lane['closes']-earliest})
    return {
        'utilization_bp':period.percentages(duration,lane['closes']-lane['opens']),
        'used':duration,'gaps':available,'open_minutes':sum(r['minutes'] for r in available),
        'longest':max((r['minutes'] for r in available),default=0),'overlaps':collisions
    }


@get('/inbound/diary')
def day_plan(ctx):
    day = on(ctx)
    reservations = defaultdict(list)
    breaks = defaultdict(list)
    pending = []
    totals = Counter()
    for visit in guests(ctx,day):
        totals[visit['stage']] += 1
        if visit['bay']:
            reservations[visit['bay']].append(visit)
        else:
            pending.append(visit)
    for pause in holds(ctx,day):
        breaks[pause['bay']].append(pause)
    rows = []
    for lane in office.roster(ctx):
        code = lane['code']
        arrivals = sorted(reservations[code],key=lambda r:r['appointment'])
        use = gaps(lane,arrivals,breaks[code])
        rows.append({**lane,**use,'arrivals':arrivals,'closures':breaks[code]})
    return {
        'warehouse_id':site_of(ctx),'date':day,'lanes':rows,'pending':pending,
        'total':sum(totals.values()),'stages':dict(totals),'overlaps':sum(len(r['overlaps']) for r in rows)
    }
