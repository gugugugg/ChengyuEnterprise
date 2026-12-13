"""服务台寄存单。叫号和暂存分开，门店值班室负责跨日的取件协调。"""

from __future__ import annotations

from datetime import datetime,timedelta
import json
from infrastructure.runtime import BusinessError,encode
from infrastructure.transport import get,post
from services.commerce import gateway,lockers
from services.commerce.lockers import actor


def event(ctx,job,kind,*,piece=None,reason=None,data=None):
    ctx.db.execute(
        '''INSERT INTO pickup_event(job,moment,type,actor,station,box,reason,record)
           VALUES(?,?,?,?,?,?,?,?)''',
        (job['id'],ctx.now,kind,actor(ctx),job['station'],piece,reason,encode(data or {})))


def entry(ctx,key,open_only=False):
    row=ctx.one('SELECT * FROM pickup_job WHERE id=?',(key,),missing='没有这份提货寄存单')
    if open_only and row['state'] not in ('waiting','partial','late'):
        raise BusinessError('提货交接已结束')
    return row


def pieces(ctx,key,uncollected=True):
    sql='SELECT * FROM pickup_piece WHERE job=?'
    if uncollected:
        sql+=' AND collected IS NULL'
    return ctx.rows(sql+' ORDER BY line',(key,))


def boxes(doc):
    result=[]
    storage={v:k for k,v in lockers.AREAS.items()}
    for parcel in doc['parcels']:
        zone=storage.get(parcel['area'],'N')
        result.append({'box':parcel['id'],'grams':parcel['weight_grams'],'storage':zone})
    return result


def load_order(ctx):
    order,=ctx.fields('order_id')
    doc=gateway.detail(ctx,order)
    if doc['delivery']!='pickup' or doc['status']!='shipped':
        raise BusinessError('请选择已备妥的自提订单')
    if doc['store_id']!=ctx.store_id:
        raise BusinessError('请交接单门店寄存')
    claim=ctx.one("SELECT * FROM pickup_job WHERE order_id=? AND state!='returned'",(order,))
    if claim:
        raise BusinessError('订单在自提站已有寄存单 '+claim['id'])
    return doc


def destination(ctx):
    return lockers.station(ctx,ctx.data.get('station',ctx.store_id+'-D1'))


@get('/pickups/reception')
def reception(ctx):
    query="""SELECT r.id,r.contact,r.channel,r.issued,r.settlement,r.details
             FROM remote_order r WHERE r.stage='shipped' AND r.store_id=?
             AND json_extract(r.details,'$.delivery')='pickup'
             AND NOT EXISTS (SELECT 1 FROM pickup_job j WHERE j.order_id=r.id AND j.state!='returned')"""
    def item(row):
        doc=json.loads(row.pop('details'))
        return {**row,'recipient':doc['recipient'],'pickup':doc['pickup'],'boxes':boxes(doc)}
    return ctx.page(query,[ctx.store_id],order='r.issued,r.id',convert=item)


@post('/pickups/suggest')
def suggest(ctx):
    order=load_order(ctx)
    contents=boxes(order)
    if ctx.data.get('station'):
        options=[destination(ctx)]
    else:
        options=[s for s in lockers.stations(ctx) if s['status']=='open']
    matches=[lockers.fit(ctx,p,contents,ctx.data.get('cells')) for p in options]
    matches.sort(key=lambda m:(not m['complete'],len(m['unavailable']),-m['vacant']))
    return {'order_id':order['id'],'pieces':contents,'choices':matches}


def shelve(ctx,key,placement):
    for n,box in enumerate(placement['matches'],1):
        lockers.store(ctx,key,box)
        ctx.db.execute(
            """INSERT INTO pickup_piece(job,line,box,station,code,storage,grams,arrived,
               disposition) VALUES(?,?,?,?,?,?,?,?,'waiting')""",
            (key,n,box['box'],box['station'],box['code'],box['storage'],box['grams'],ctx.now))


def send_location(ctx,ref,point,placement):
    current=ctx.data
    try:
        labels=[p['code'] for p in placement['matches']]
        ctx.data={'store_id':ctx.store_id,'operator':actor(ctx),
                  'point':point['name'],'shelf':','.join(labels)}
        return gateway.place(ctx,ref)
    finally:
        ctx.data=current


@post('/pickups/jobs')
def register(ctx):
    doc=load_order(ctx)
    point=destination(ctx)
    plan=lockers.fit(ctx,point,boxes(doc),ctx.data.get('cells'))
    if not plan['complete']:
        raise BusinessError('本点不能存放全部包裹，请选择其他提货点')
    key=ctx.serial('PUJ')
    due=ctx.data.get('due',doc['pickup']['due_at'])
    deadline=ctx.data.get('expiry') or due
    ctx.db.execute(
        """INSERT INTO pickup_job(id,store_id,order_id,station,channel,customer,requested,
           due,state,placed,expiry,note) VALUES(?,?,?,?,?,?,?,?,'waiting',?,?,?)""",
        (key,ctx.store_id,doc['id'],point['id'],doc['channel'],doc['recipient'],
         doc['pickup']['available_at'],due,ctx.now,deadline,ctx.data.get('note')))
    shelve(ctx,key,plan)
    event(ctx,entry(ctx,key),'store',data=plan)
    send_location(ctx,doc['id'],point,plan)
    return detail(ctx,key)


@get('/pickups/jobs')
def index(ctx):
    query='SELECT * FROM pickup_job WHERE store_id=?'
    args=[ctx.store_id]
    for field in ('station','channel','state','order_id','on_hold','customer'):
        if ctx.data.get(field) is not None:
            query+=' AND '+field+'=?'
            args.append(ctx.data[field])
    if ctx.data.get('q'):
        query+=' AND (customer LIKE ? OR id LIKE ? OR order_id LIKE ?)'
        args+=['%'+ctx.data['q']+'%']*3
    if ctx.data.get('due_before'):
        query+=' AND due<=?'
        args.append(ctx.data['due_before'])
    if ctx.data.get('waiting'):
        query+=" AND state IN ('waiting','late','partial')"
    return ctx.page(query,args,order='due,id')


@get('/pickups/jobs/<key>')
def detail(ctx,key):
    row=entry(ctx,key)
    row['pieces']=pieces(ctx,key,False)
    row['outstanding']=sum(not part['collected'] for part in row['pieces'])
    row['events']=ctx.rows('SELECT * FROM pickup_event WHERE job=? ORDER BY seq',(key,))
    row['visits']=ctx.rows('SELECT * FROM pickup_visit WHERE job=? ORDER BY queued,id',(key,))
    row['point']=lockers.station(ctx,row['station'])
    return row


@post('/pickups/jobs/<key>/move')
def move(ctx,key):
    job=entry(ctx,key,True)
    point=destination(ctx)
    cargo=pieces(ctx,key)
    layout=lockers.fit(ctx,point,cargo,ctx.data.get('cells'))
    if not layout['complete']:
        raise BusinessError('目标提货点缺少可用格口')
    for piece in layout['matches']:
        prior=next(p for p in cargo if p['box']==piece['box'])
        lockers.release(ctx,prior)
        lockers.store(ctx,key,piece)
        ctx.db.execute(
            'UPDATE pickup_piece SET station=?,code=?,arrived=? WHERE job=? AND line=?',
            (point['id'],piece['code'],ctx.now,key,piece['line']))
    ctx.db.execute('UPDATE pickup_job SET station=? WHERE id=?',(point['id'],key))
    event(ctx,job,'move',reason=ctx.data.get('reason'),data={'to':point['id'],'pieces':layout['matches']})
    send_location(ctx,job['order_id'],point,layout)
    return detail(ctx,key)


@post('/pickups/jobs/<key>/hold')
def hold(ctx,key):
    job=entry(ctx,key,True)
    hold,reason=ctx.fields('hold','reason')
    ctx.db.execute('UPDATE pickup_job SET on_hold=?,note=? WHERE id=?',(int(bool(hold)),reason,key))
    event(ctx,job,'hold' if hold else 'release',reason=reason)
    return detail(ctx,key)


@post('/pickups/jobs/<key>/extend')
def extend(ctx,key):
    job=entry(ctx,key,True)
    until,reason=ctx.fields('until','reason')
    if datetime.fromisoformat(until)<=datetime.fromisoformat(ctx.now):
        raise BusinessError('延期时间需晚于当前时间')
    ctx.db.execute(
        """UPDATE pickup_job SET due=?,rescheduled=rescheduled+1,note=?,state='waiting' WHERE id=?""",
        (until,reason,key))
    event(ctx,job,'extend',reason=reason,data={'original':job['due'],'until':until})
    return detail(ctx,key)


@post('/pickups/overdue')
def overdue(ctx):
    through=ctx.data.get('through',ctx.now)
    rows=ctx.rows(
        """SELECT * FROM pickup_job WHERE store_id=? AND state IN ('waiting','partial')
           AND on_hold=0 AND expiry<=? ORDER BY expiry""",(ctx.store_id,through))
    for job in rows:
        ctx.db.execute("UPDATE pickup_job SET state='late' WHERE id=?",(job['id'],))
        event(ctx,job,'late',data={'as_of':through})
    return {'count':len(rows),'jobs':[row['id'] for row in rows]}


@post('/pickups/jobs/<key>/return')
def give_back(ctx,key):
    row=entry(ctx,key,True)
    reason,=ctx.fields('reason')
    outstanding=pieces(ctx,key)
    for box in outstanding:
        lockers.release(ctx,box)
        ctx.db.execute(
            """UPDATE pickup_piece SET disposition='handover',operator=?
               WHERE job=? AND line=?""",(actor(ctx),key,box['line']))
    ctx.db.execute(
        """UPDATE pickup_job SET state='returned',completed=?,closed_by=?,note=?
           WHERE id=?""",(ctx.now,actor(ctx),reason,key))
    event(ctx,row,'hand-back',reason=reason,data={'boxes':[p['box'] for p in outstanding]})
    return detail(ctx,key)


@get('/pickups/jobs/<key>/card')
def label(ctx,key):
    job=detail(ctx,key)
    lines=[
        job['point']['name']+'  取件联',job['id'],'订单 '+job['order_id'],
        job['customer']+'  '+job['point']['location'],'请于 '+job['due'][:16].replace('T',' ')+' 前领取',
    ]
    for piece in job['pieces']:
        state='已领' if piece['collected'] else '待领'
        lines.append('%d  %s  %s  %dg  %s'%(piece['line'],piece['code'],piece['box'],piece['grams'],state))
    lines+=['当面点清，冷藏品请及时带回。','接待人 '+actor(ctx)]
    return {'id':key,'text':'\n'.join(lines)}
