"""配送交接清单和签收依据。"""

from datetime import date,time,datetime,timedelta
import json

from infrastructure.runtime import BusinessError,encode
from infrastructure.transport import get,post
from services.delivery import locations


def register(ctx,key,order):
    match=locations.appointment(ctx,order)
    classes={'ambient':0,'cold':0,'frozen':0}
    parts=order['parcels']
    for parcel in parts:
        compartment={'冷藏':'cold','冷冻':'frozen'}.get(parcel['area'],'ambient')
        classes[compartment]+=parcel['weight_grams']
    row={
        'note_id':key,'store_id':order['store_id'],'customer':order.get('member_id'),
        'location':order.get('location_code'),'postcode':order.get('postcode'),
        'area':match['area'],'east':match['east'],'north':match['north'],
        'opens':match['opens'],'shuts':match['shuts'],'service_minutes':match['service_minutes'],
        **classes,'crates':len(parts),'insured':order['net'],'priority':int(ctx.data.get('priority',4)),
        'contactless':int(bool(order.get('contactless'))),'cash_due':0,'remark':order.get('note'),
        'zone':match['zone'],'promised':match['promised'],'planned_at':ctx.now
    }
    columns=','.join(row)
    params=','.join(':'+k for k in row)
    ctx.db.execute('INSERT INTO delivery_drop('+columns+') VALUES('+params+')',row)
    log(ctx,'new',note=key,details={'reference':order['tracking'],'crates':len(parts)})
    return row


def log(ctx,action,*,trip=None,stop=None,note=None,box=None,driver=None,details=None,
        explanation='',outcome='ok',source=None,when=None):
    seq=ctx.db.execute(
        '''INSERT INTO driver_action(round_id,store_id,stop_id,note,box,action,explanation,
           terminal,driver,actor,happened,received,external_id,outcome,metadata)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
        (trip,ctx.store_id,stop,note,box,action,explanation,ctx.data.get('terminal','dispatch'),
         driver,ctx.data.get('operator','车队调度'),when or ctx.data.get('happened') or ctx.now,
         ctx.now,source or ctx.data.get('external_id'),outcome,encode(details or {})))
    return seq.lastrowid


def drop_sql():
    return '''SELECT n.*,d.store_id,d.customer,d.location,d.postcode,d.area,d.east,d.north,
                     d.opens,d.shuts,d.service_minutes,d.ambient,d.cold,d.frozen,d.crates,d.insured,
                     d.priority,d.contactless,d.cash_due,d.remark,d.version,d.zone,d.promised,
                     d.planned_at,a.title AS area_name,a.point,a.restricted
              FROM delivery_note n JOIN delivery_drop d ON d.note_id=n.id
              LEFT JOIN delivery_area a ON d.area=a.id'''


def drop(ctx,key):
    return ctx.one(drop_sql()+' WHERE n.id=?',(key,),missing='运配单未登记')


def parcels(ctx,key):
    saved=ctx.value('SELECT details FROM remote_order WHERE id=?',(key,))
    if not saved:
        return []
    return json.loads(saved)['parcels']


def trace(ctx,where,params):
    rows=ctx.rows('SELECT * FROM driver_action WHERE '+where+' ORDER BY received,seq',params)
    for row in rows:
        row['metadata']=json.loads(row['metadata'])
    return rows


def assignable(ctx,ids,trip=None):
    seen=set()
    result=[]
    for key in ids:
        if key in seen:
            continue
        seen.add(key)
        row=drop(ctx,key)
        if row['status'] not in ('ready','waiting') and (not trip or row['route_id']!=trip):
            raise BusinessError('运配单已交接 '+key)
        result.append(row)
    return result


def for_date(ctx,day,*,area=None):
    sql=drop_sql()+" WHERE n.origin=? AND d.promised=? AND n.status IN ('ready','waiting')"
    params=[ctx.store_id,day]
    if area:
        sql+=' AND d.area=?'
        params.append(area)
    return ctx.rows(sql+' ORDER BY d.priority DESC,d.shuts,n.id',params)


def plan_window(row,day):
    start=datetime.fromisoformat(day+'T'+row['opens'])
    close=datetime.fromisoformat(day+'T'+row['shuts'])
    if close<start:
        close+=timedelta(days=1)
    return start,close


@get('/delivery/notes')
def notes(ctx):
    sql=drop_sql()+' WHERE n.origin=?'
    params=[ctx.store_id]
    for field in ('status','order_id','warehouse_id','channel','tracking','route_id'):
        if ctx.data.get(field):
            sql+=' AND n.'+field+'=?'
            params.append(ctx.data[field])
    for field in ('area','customer','promised'):
        if ctx.data.get(field):
            sql+=' AND d.'+field+'=?'
            params.append(ctx.data[field])
    if ctx.data.get('unassigned'):
        sql+=' AND n.route_id IS NULL'
    if ctx.data.get('q'):
        sql+=' AND (n.id LIKE ? OR n.address LIKE ? OR n.recipient LIKE ? OR n.tracking LIKE ? OR n.receiver_phone LIKE ?)'
        params.extend(['%'+ctx.data['q']+'%']*5)
    return ctx.page(sql,params,order='n.issued DESC,n.id DESC')


@get('/delivery/notes/<key>')
def detail(ctx,key):
    row=drop(ctx,key)
    row['boxes']=parcels(ctx,row['order_id'])
    row['visits']=ctx.rows('SELECT * FROM round_stop WHERE note=? ORDER BY rowid',(key,))
    row['events']=trace(ctx,'note=?',(key,))
    row['proofs']=ctx.rows('SELECT * FROM drop_signature WHERE note=? ORDER BY occurred,id',(key,))
    row['cases']=ctx.rows('SELECT * FROM freight_case WHERE note=? ORDER BY reported,id',(key,))
    return row


@post('/delivery/notes/<key>/locate')
def revise(ctx,key):
    old=drop(ctx,key)
    if old['status'] not in ('ready','waiting','scheduled'):
        raise BusinessError('请在发车前确认配送位置')
    prepared={
        'postcode':old['postcode'],'address':old['address'],'district':old['destination'],
        'promised':old['promised'],**ctx.data
    }
    planned=locations.appointment(ctx,prepared)
    ctx.db.execute(
        '''UPDATE delivery_drop SET area=?,east=?,north=?,opens=?,shuts=?,service_minutes=?,
           priority=?,remark=?,promised=?,version=version+1,planned_at=? WHERE note_id=?''',
        (planned['area'],planned['east'],planned['north'],planned['opens'],planned['shuts'],
         planned['service_minutes'],int(ctx.data.get('priority',old['priority'])),
         ctx.data.get('remark',old['remark']),planned['promised'],ctx.now,key))
    log(ctx,'locate',note=key,trip=old['route_id'],
        details={'before':{'area':old['area'],'opens':old['opens'],'shuts':old['shuts']},'after':planned})
    return detail(ctx,key)


@post('/delivery/notes/<key>/hold')
def park(ctx,key):
    reason,=ctx.fields('reason')
    item=drop(ctx,key)
    if item['status'] not in ('ready','waiting'):
        raise BusinessError('已经交给车班，请从车班退回')
    ctx.db.execute("UPDATE delivery_note SET status='held' WHERE id=?",(key,))
    log(ctx,'hold',note=key,explanation=reason)
    return detail(ctx,key)


@post('/delivery/notes/<key>/release')
def unhold(ctx,key):
    item=drop(ctx,key)
    if item['status']!='held':
        raise BusinessError('该配送单没有暂缓发运')
    ctx.db.execute("UPDATE delivery_note SET status='ready' WHERE id=?",(key,))
    log(ctx,'release',note=key,explanation=ctx.data.get('reason','顾客确认'))
    return detail(ctx,key)


@get('/delivery/control')
def capacity(ctx):
    day=ctx.data.get('date',ctx.today)
    rows=ctx.rows(
        '''SELECT n.status,d.area,COUNT(*) drops,SUM(n.weight_grams) grams,SUM(d.crates) crates,
                  SUM(d.cold) cold,SUM(d.frozen) frozen,SUM(n.fee) fees
           FROM delivery_note n JOIN delivery_drop d ON n.id=d.note_id
           WHERE n.origin=? AND d.promised=? GROUP BY n.status,d.area ORDER BY d.area,n.status''',
        (ctx.store_id,day))
    groups={}
    for row in rows:
        label=row['area'] or '未分区'
        group=groups.setdefault(label,{'area':label,'stages':{},'drops':0,'crates':0,'grams':0})
        group['stages'][row['status']]=row['drops']
        for field in ('drops','crates','grams'):
            group[field]+=row[field]
    totals={field:sum(row[field] for row in rows) for field in ('drops','crates','grams','cold','frozen','fees')}
    return {'day':day,'store_id':ctx.store_id,'rows':rows,'areas':list(groups.values()),**totals}
