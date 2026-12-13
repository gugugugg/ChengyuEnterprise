"""司机交接台。本机登车后可在分拣站重新下发整趟清单。"""

from __future__ import annotations

from datetime import datetime,timedelta
from decimal import Decimal
import json

from infrastructure.runtime import BusinessError,encode
from infrastructure.transport import get,post
from services.delivery import rounds,waybills,fleet
from services.commerce import gateway


def active(ctx,stop_id):
    station=rounds.stop(ctx,stop_id)
    trip=rounds.accepting(ctx,station['round_id'],('transit',))
    if station['status'] not in ('transit','visiting','partial'):
        raise BusinessError('当前停靠点已交接')
    return station,trip


def actual(ctx):
    return ctx.data.get('happened',ctx.now)


def local(ctx,iso):
    moment=datetime.fromisoformat(iso)
    if moment.tzinfo is not None:
        moment=moment.astimezone(ctx.zone).replace(tzinfo=None)
    return moment


def assign_log(ctx,trip,station,event,details=None):
    return waybills.log(ctx,event,trip=trip['id'],note=station['note'],stop=station['id'],
                        driver=trip['driver'],when=actual(ctx),details=details)


def view(ctx,key):
    entry=rounds.stop(ctx,key)
    entry['parcel']=waybills.drop(ctx,entry['note'])
    entry['boxes']=ctx.rows('SELECT * FROM route_box WHERE stop_id=? ORDER BY parcel_no',(key,))
    entry['activity']=waybills.trace(ctx,'stop_id=?',(key,))
    entry['proofs']=ctx.rows('SELECT * FROM drop_signature WHERE stop_id=? ORDER BY occurred,id',(key,))
    return entry


@get('/delivery/runs/<driver>')
def active_runs(ctx,driver):
    worker=fleet.operator(ctx,driver)
    trips=ctx.rows(
        '''SELECT id,name,van,manifest,start_at,planned_end,state,day FROM delivery_round
           WHERE driver=? AND state IN ('scheduled','loading','transit')
           ORDER BY day,start_at''',(driver,))
    for row in trips:
        points=rounds.visits(ctx,row['id'])
        row['due']=sum(p['status'] in ('transit','visiting','partial') for p in points)
        row['finished']=sum(p['status']=='delivered' for p in points)
        row['exceptions']=sum(p['status']=='exception' for p in points)
        row['stops']=len(points)
    return {'driver':worker,'runs':trips}


@get('/delivery/stops/<key>')
def details(ctx,key):
    return view(ctx,key)


@post('/delivery/stops/<key>/arrive')
def arrive(ctx,key):
    station,trip=active(ctx,key)
    moment=actual(ctx)
    note=waybills.drop(ctx,station['note'])
    opens,deadline=waybills.plan_window(note,trip['day'])
    late=max(0,int((local(ctx,moment)-deadline).total_seconds()//60))
    meters=int(ctx.data.get('meters',station['leg_meters']))
    ctx.db.execute(
        """UPDATE round_stop SET status='visiting',visited_at=?,late_minutes=?,actual_meters=?
           WHERE id=?""",(moment,late,meters,key))
    assign_log(ctx,trip,station,'arrive',{'meters':meters,'late':late})
    return view(ctx,key)


def make_signature(ctx,trip,station,selection):
    order=waybills.drop(ctx,station['note'])
    place=ctx.data.get('place')
    if not place and order['contactless']:
        raise BusinessError('请登记指定放置位置')
    name=ctx.data.get('recipient') or order['recipient']
    kind=ctx.data.get('relation','本人')
    paid=int(ctx.data.get('cash',0))
    if order['cash_due']>paid:
        raise BusinessError('本次交接尚有未代收货款')
    stamp=ctx.serial('POD')
    ctx.db.execute(
        '''INSERT INTO drop_signature(id,round_id,stop_id,note,customer,recipient,relation,crates,
           condition,place,received,cash,remarks,occurred,driver) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
        (stamp,trip['id'],station['id'],order['id'],order['recipient'],name,kind,len(selection),
         ctx.data.get('condition','完好'),place,1,paid,ctx.data.get('remarks'),actual(ctx),trip['driver']))
    return stamp


@post('/delivery/stops/<key>/sign')
def sign(ctx,key):
    station,trip=active(ctx,key)
    if station['status']=='transit':
        arrive(ctx,key)
        station=rounds.stop(ctx,key)
    cartons=ctx.rows("SELECT * FROM route_box WHERE stop_id=? AND load_state='loaded'",(key,))
    wanted=ctx.data.get('boxes')
    selection=[c for c in cartons if not wanted or c['id'] in wanted]
    if not selection:
        raise BusinessError('请选择本次签收的周转箱')
    proof=make_signature(ctx,trip,station,selection)
    for carton in selection:
        ctx.db.execute(
            "UPDATE route_box SET load_state='received',unloaded=? WHERE round_id=? AND id=?",
            (actual(ctx),trip['id'],carton['id']))
    complete=len(selection)==len(cartons)
    recipient=ctx.data.get('recipient',station['customer'])
    status='delivered' if complete else 'partial'
    closed=actual(ctx) if complete else None
    ctx.db.execute(
        'UPDATE round_stop SET status=?,received_by=?,completed_at=? WHERE id=?',
        (status,recipient,closed,key))
    assign_log(ctx,trip,station,'signature',{'id':proof,'boxes':[r['id'] for r in selection],
                                              'recipient':recipient,'complete':complete})
    note=waybills.drop(ctx,station['note'])
    if complete:
        gateway.progress(ctx,note['order_id'],'complete')
    else:
        ctx.db.execute("UPDATE delivery_note SET status='partial' WHERE id=?",(note['id'],))
    return view(ctx,key)


@post('/delivery/stops/<key>/incident')
def problem(ctx,key):
    from services.delivery import exceptions
    station,trip=active(ctx,key)
    reason,=ctx.fields('reason')
    case=exceptions.open_case(ctx,trip,station,reason)
    ctx.db.execute(
        "UPDATE round_stop SET status='exception',problem=?,completed_at=? WHERE id=?",
        (case,actual(ctx),key))
    ctx.db.execute("UPDATE delivery_note SET status='exception' WHERE id=?",(station['note'],))
    ctx.db.execute(
        """UPDATE route_box SET load_state='return',exception=? WHERE stop_id=?
           AND load_state='loaded'""",(case,key))
    assign_log(ctx,trip,station,'incident',{'id':case,'reason':reason})
    return view(ctx,key)


@post('/delivery/rounds/<key>/finish')
def done(ctx,key):
    trip=rounds.accepting(ctx,key,('transit',))
    unfinished=ctx.value(
        "SELECT count(*) FROM round_stop WHERE round_id=? AND status NOT IN ('delivered','exception')",
        (key,))
    if unfinished:
        raise BusinessError('还有 %d 个停靠点未交接'%unfinished)
    legs=ctx.value('SELECT SUM(actual_meters) FROM round_stop WHERE round_id=?',(key,),0)
    home=int(ctx.data.get('return_meters',0))
    distance=int(ctx.data.get('meters',legs+home or trip['planned_meters']))
    ctx.db.execute(
        """UPDATE delivery_round SET state='returned',actual_meters=?,finished=?,modified_at=?
           WHERE id=?""",(distance,actual(ctx),ctx.now,key))
    ctx.db.execute("UPDATE delivery_van SET state='ready',mileage=mileage+? WHERE id=?",
                   (distance//1000,trip['van']))
    ctx.db.execute("UPDATE driver SET status='available' WHERE id=?",(trip['driver'],))
    waybills.log(ctx,'return',trip=key,driver=trip['driver'],details={'distance':distance,'home':home})
    return rounds.card(ctx,key)


@get('/delivery/rounds/<key>/track')
def tracking(ctx,key):
    run=rounds.header(ctx,key)
    moments=waybills.trace(ctx,'round_id=?',(key,))
    visits=rounds.visits(ctx,key)
    timeline=[]
    for idx,stop in enumerate(visits):
        entered=stop['visited_at']
        left=stop['completed_at']
        arrival=local(ctx,entered) if entered else None
        departure=local(ctx,left) if left else None
        start=local(ctx,stop['planned_in'])
        minutes=int((departure-arrival).total_seconds()/60) if arrival and departure else None
        timeline.append({
            'id':stop['id'],'position':stop['position'],'order':stop['order_id'],
            'planned':stop['planned_in'],'arrived':entered,'completed':left,'minutes':minutes,
            'offset':int((arrival-start).total_seconds()/60) if arrival else None,
            'state':stop['status'],'crates':stop['crates'],'recipient':stop['received_by']
        })
    return {'id':key,'state':run['state'],'events':moments,'stops':timeline,
            'delivered':sum(1 for point in timeline if point['state']=='delivered')}


@get('/delivery/rounds/<key>/handover')
def takeover(ctx,key):
    trip=rounds.card(ctx,key)
    waiting=[]
    for stop in trip['stops']:
        if stop['status'] not in ('delivered','exception'):
            cartons=[c['id'] for c in trip['boxes'] if c['stop_id']==stop['id'] and c['load_state']!='received']
            waiting.append({**stop,'to_receive':cartons})
    return {'manifest':trip['manifest'],'revision':trip['revision'],'driver':trip['driver'],
            'trip':key,'day':trip['day'],'van':trip['plate'],'remaining':waiting}


def resend_event(ctx,key,line):
    ref=line.get('external_id')
    if ref:
        old=ctx.one(
            'SELECT seq,action FROM driver_action WHERE round_id=? AND external_id=? ORDER BY seq LIMIT 1',
            (key,ref))
        if old:
            return {'received':True,'existing':True,'sequence':old['seq']}
    station=rounds.stop(ctx,line['stop'])
    if station['round_id']!=key:
        raise BusinessError('装车单不属于本次车班')
    action=line['action']
    if action not in ('arrive','sign','incident'):
        raise BusinessError('交接记录无法识别')
    result={'arrive':arrive,'sign':sign,'incident':problem}[action](ctx,station['id'])
    return {'received':True,'status':result['status'],'stop':station['id'],'existing':False}


@post('/delivery/rounds/<key>/receive')
def accept_mobile(ctx,key):
    data=ctx.data
    items,=ctx.fields('events')
    saved=[]
    try:
        for n,item in enumerate(items,1):
            ctx.data={**data,**item}
            ctx.db.execute('SAVEPOINT mobile')
            try:
                result=resend_event(ctx,key,item)
                saved.append({'row':n,**result})
            except BusinessError as reason:
                ctx.db.execute('ROLLBACK TO mobile')
                saved.append({'row':n,'received':False,'reason':str(reason)})
            finally:
                ctx.db.execute('RELEASE mobile')
    finally:
        ctx.data=data
    return {'id':key,'items':saved,'success':sum(row['received'] for row in saved),
            'retry':sum(not row['received'] for row in saved)}
