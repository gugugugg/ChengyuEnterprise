"""到店叫号、分次领取及服务台日报。"""

from datetime import datetime
from statistics import mean
from collections import defaultdict
from infrastructure.runtime import BusinessError
from infrastructure.transport import get, post
from services.commerce import lockers, pickup, gateway
from services.commerce.lockers import actor


def seconds(first,last):
    return round((datetime.fromisoformat(last)-datetime.fromisoformat(first)).total_seconds())


def visit(ctx,key):
    return ctx.one('SELECT * FROM pickup_visit WHERE id=?',(key,),missing='叫号单不存在')


@post('/pickups/jobs/<key>/queue')
def arrive(ctx,key):
    job=pickup.entry(ctx,key,True)
    point=lockers.station(ctx,job['station'])
    if point['status']=='closed':
        raise BusinessError('该站已退班，请向客服转点')
    if job['on_hold']:
        raise BusinessError('此单暂缓领取，请联系值班柜员')
    prior=ctx.one("SELECT * FROM pickup_visit WHERE job=? AND state IN ('queued','called')",(key,))
    if prior:
        return prior
    ref=ctx.serial('QV')
    number=ctx.value(
        'SELECT MAX(number) FROM pickup_visit WHERE station=? AND business_day=?',
        (point['id'],ctx.today),0)+1
    ctx.db.execute(
        """INSERT INTO pickup_visit(id,job,station,number,business_day,state,queued,notes)
           VALUES(?,?,?,?,?,'queued',?,?)""",
        (ref,key,point['id'],number,ctx.today,ctx.now,ctx.data.get('note')))
    ctx.db.execute('UPDATE pickup_job SET position=? WHERE id=?',(number,key))
    pickup.event(ctx,job,'queue',data={'visit':ref,'number':number})
    return visit(ctx,ref)


@get('/pickups/queue')
def queue(ctx):
    point=pickup.destination(ctx)
    day=ctx.data.get('date',ctx.today)
    rows=ctx.rows(
        '''SELECT q.*,j.customer,j.order_id,j.due,j.on_hold,
           (SELECT COUNT(*) FROM pickup_piece p WHERE p.job=q.job AND p.collected IS NULL) packages
           FROM pickup_visit q JOIN pickup_job j ON q.job=j.id
           WHERE q.station=? AND q.business_day=? ORDER BY q.number''',(point['id'],day))
    waiting=[]
    desks=[]
    for row in rows:
        if row['state']=='queued':
            row['elapsed_seconds']=seconds(row['queued'],ctx.now)
            waiting.append(row)
        elif row['state']=='called':
            row['elapsed_seconds']=seconds(row['called'],ctx.now)
            desks.append(row)
    return {
        'station':point,'date':day,'waiting':waiting,'serving':desks,
        'last_number':rows[-1]['number'] if rows else 0,
        'longest':max([r['elapsed_seconds'] for r in waiting],default=0),
        'processed':sum(r['state']=='served' for r in rows)
    }


@post('/pickups/call')
def announce(ctx):
    counter,=ctx.fields('counter')
    point=pickup.destination(ctx)
    request=ctx.data.get('visit')
    if request:
        row=visit(ctx,request)
        if row['station']!=point['id']:
            raise BusinessError('请在正确的提货点叫号')
    else:
        row=ctx.one(
            """SELECT * FROM pickup_visit WHERE station=? AND state='queued' AND business_day=?
               ORDER BY number LIMIT 1""",(point['id'],ctx.today))
        if not row:
            return {'station':point['id'],'state':'idle'}
    if row['state'] not in ('queued','called'):
        raise BusinessError('本次排队已经结束')
    job=pickup.entry(ctx,row['job'],True)
    ctx.db.execute(
        """UPDATE pickup_visit SET state='called',caller=?,called=?,counter=?,
           waiting_seconds=? WHERE id=?""",
        (actor(ctx),ctx.now,counter,seconds(row['queued'],ctx.now),row['id']))
    pickup.event(ctx,job,'call',data={'id':row['id'],'counter':counter,'number':row['number']})
    result=visit(ctx,row['id'])
    result['announcement']='请 %03d 号顾客到 %s 号台领取商品'%(row['number'],counter)
    return result


@post('/pickups/queue/<key>/leave')
def leave(ctx,key):
    row=visit(ctx,key)
    if row['state'] not in ('called','queued'):
        raise BusinessError('此叫号单已办理')
    reason,=ctx.fields('reason')
    ctx.db.execute("UPDATE pickup_visit SET state='left',notes=?,collected=? WHERE id=?",(reason,ctx.now,key))
    pickup.event(ctx,pickup.entry(ctx,row['job']),'leave',reason=reason,data={'id':key})
    return visit(ctx,key)


def complete(ctx,job,customer):
    data=ctx.data
    try:
        ctx.data={'store_id':ctx.store_id,'collector':customer,'operator':actor(ctx),
                  'proof':ctx.data.get('note','服务台领取')}
        return gateway.progress(ctx,job['order_id'],'complete')
    finally:
        ctx.data=data


def received(ctx,job,part):
    lockers.release(ctx,part)
    ctx.db.execute(
        """UPDATE pickup_piece SET collected=?,operator=?,disposition='collected'
           WHERE job=? AND line=?""",(ctx.now,actor(ctx),job['id'],part['line']))
    pickup.event(ctx,job,'out',piece=part['box'],data={'code':part['code'],'grams':part['grams']})


@post('/pickups/jobs/<key>/collect')
def handoff(ctx,key):
    job=pickup.entry(ctx,key,True)
    if job['on_hold']:
        raise BusinessError('主管暂缓交付')
    person=ctx.data.get('collector',job['customer'])
    ticket=ctx.one(
        "SELECT * FROM pickup_visit WHERE job=? AND state='called' ORDER BY called LIMIT 1",(key,))
    outstanding=pickup.pieces(ctx,key)
    pickup_set=ctx.data.get('boxes') or [r['box'] for r in outstanding]
    chosen=[r for r in outstanding if r['box'] in pickup_set]
    if not chosen:
        raise BusinessError('请核对包裹和箱签')
    for box in chosen:
        received(ctx,job,box)
    if len(chosen)==len(outstanding):
        doc=complete(ctx,job,person)
        ctx.db.execute(
            """UPDATE pickup_job SET state='collected',completed=?,claimant=?,closed_by=?
               WHERE id=?""",(ctx.now,person,actor(ctx),key))
        pickup.event(ctx,job,'complete',data={'claimant':person,'order':doc['id']})
    else:
        ctx.db.execute("UPDATE pickup_job SET state='partial',claimant=? WHERE id=?",(person,key))
    if ticket:
        ctx.db.execute(
            """UPDATE pickup_visit SET state='served',collected=?,service_seconds=? WHERE id=?""",
            (ctx.now,seconds(ticket['called'],ctx.now),ticket['id']))
    return pickup.detail(ctx,key)


def measure(rows):
    finished=[r for r in rows if r['state']=='served']
    contacts=[r for r in rows if r.get('waiting_seconds') is not None]
    delays=sorted(r['waiting_seconds'] for r in contacts)
    elapsed=[r['service_seconds'] for r in finished]
    return {
        'count':len(rows),'served':len(finished),'served_jobs':len({r['job'] for r in finished}),
        'left':sum(r['state']=='left' for r in rows),
        'waiting':sum(r['state']=='queued' for r in rows),'called':len(contacts),
        'average_wait':round(mean(delays),1) if delays else 0,
        'near_peak':delays[(len(delays)*9-1)//10] if delays else 0,
        'average_service':round(mean(elapsed),1) if elapsed else 0,
    }


@get('/pickups/performance')
def performance(ctx):
    point=pickup.destination(ctx)
    day=ctx.data.get('date',ctx.today)
    visits=ctx.rows('SELECT * FROM pickup_visit WHERE business_day=? AND station=? ORDER BY number',
                    (day,point['id']))
    jobs=ctx.rows(
        '''SELECT state,COUNT(*) count,MIN(placed) earliest,SUM(rescheduled) moved
           FROM pickup_job WHERE station=? AND substr(placed,1,10)=? GROUP BY state''',(point['id'],day))
    desks=defaultdict(list)
    hours=defaultdict(list)
    for row in visits:
        desks[row['counter'] or '尚未分配'].append(row)
        hours[row['queued'][11:13]].append(row)
    return {
        'station':point,'date':day,'totals':measure(visits),'storage':jobs,'load':lockers.occupancy(ctx,point['id']),
        'counters':[{'counter':k,**measure(rows)} for k,rows in desks.items()],
        'hours':[{'hour':k,**measure(rows)} for k,rows in sorted(hours.items())]
    }
