"""车班及周转箱交接。"""

from __future__ import annotations

import json
from datetime import datetime,timedelta

from infrastructure.runtime import BusinessError,encode
from infrastructure.transport import get,post
from services.delivery import fleet,routing,waybills


def header(ctx,key):
    row=ctx.one(
        '''SELECT r.*,d.name AS driver_name,d.mobile,v.plate,c.name AS carrier_name
           FROM delivery_round r JOIN driver d ON r.driver=d.id
           JOIN delivery_van v ON v.id=r.van JOIN delivery_carrier c ON c.id=r.carrier_id
           WHERE r.id=?''',(key,),missing='配送班次不存在')
    row['pauses']=json.loads(row['pauses'])
    return row


def stop(ctx,key):
    return ctx.one('SELECT * FROM round_stop WHERE id=?',(key,),missing='配送站点未登记')


def visits(ctx,key):
    return ctx.rows(
        '''SELECT s.*,n.tracking,n.order_id,n.weight_grams,n.warehouse_id,n.fee,
                  d.opens,d.shuts,d.crates,d.ambient,d.cold,d.frozen,d.contactless,d.priority
           FROM round_stop s JOIN delivery_note n ON s.note=n.id JOIN delivery_drop d ON n.id=d.note_id
           WHERE s.round_id=? ORDER BY s.position''',(key,))


def boxes(ctx,key):
    return ctx.rows(
        '''SELECT p.*,s.load_order,s.address,s.sequence_label,s.position
           FROM route_box p JOIN round_stop s ON p.stop_id=s.id
           WHERE p.round_id=? ORDER BY s.load_order,p.parcel_no''',(key,))


def accepting(ctx,key,states):
    row=header(ctx,key)
    if row['state'] not in states:
        raise BusinessError('车班当前状态 '+row['state']+'，暂不能办理')
    return row


def card(ctx,key):
    row=header(ctx,key)
    row['stops']=visits(ctx,key)
    row['boxes']=boxes(ctx,key)
    row['events']=waybills.trace(ctx,'round_id=?',(key,))
    row['delivered']=sum(s['status']=='delivered' for s in row['stops'])
    row['issues']=sum(s['status']=='exception' for s in row['stops'])
    row['loaded']=sum(p['load_state'] in ('loaded','received') for p in row['boxes'])
    return row


def assign(ctx,record,visit):
    round_id=record['id']
    key=ctx.serial('DST')
    code='%s-%02d'%(record['manifest'],visit['position'])
    source=waybills.drop(ctx,visit['note'])
    ctx.db.execute(
        '''INSERT INTO round_stop(id,round_id,position,note,address,customer,phone,east,north,
           leg_meters,drive_minutes,pause_minutes,planned_in,planned_out,late_minutes,status,
           load_order,sequence_label) VALUES(:id,:round_id,:position,:note,:address,:customer,
           :phone,:east,:north,:leg_meters,:drive_minutes,:pause_minutes,:planned_in,:planned_out,
           :late_minutes,'scheduled',:load_order,:label)''',
        {**visit,'id':key,'round_id':round_id,'label':code})
    ctx.db.execute(
        "UPDATE delivery_note SET status='scheduled',route_id=? WHERE id=?",
        (round_id,source['id']))
    parts=waybills.parcels(ctx,source['order_id'])
    for carton in parts:
        ctx.db.execute(
            '''INSERT INTO route_box(id,note,stop_id,round_id,parcel_no,sku_count,grams,class,
               seal,load_state) VALUES(?,?,?,?,?,?,?,?,?,'yard')''',
            (carton['id'],source['id'],key,round_id,carton['parcel_no'],carton['piece_count'],
             carton['weight_grams'],carton['area'],carton['seal']))
    waybills.log(ctx,'assign',trip=round_id,stop=key,note=source['id'],driver=record['driver'],
                 details={'position':visit['position'],'label':code})
    return key


def plan_conflict(route):
    if route['conflicts']:
        first=route['conflicts'][0]
        raise BusinessError('请重新配载，'+first['label']+'不符')
    if not route['stops']:
        raise BusinessError('无可派车货单')


def persist(ctx,route):
    plan_conflict(route)
    key=ctx.serial('TRIP')
    ref=ctx.serial('MF')
    current={**route,'id':key,'manifest':ref,'pauses':encode(route['pauses']),
             'created_at':ctx.now,'dispatcher':ctx.data.get('operator','车队调度'),
             'name':ctx.data.get('name',route['day']+' '+route['plate']),
             'predecessor':ctx.data.get('predecessor'),'remark':ctx.data.get('remark')}
    ctx.db.execute(
        '''INSERT INTO delivery_round(id,store_id,carrier_id,van,driver,roster,day,name,manifest,
           objective,pauses,start_at,planned_end,schedule_minutes,planned_meters,load_grams,
           cold_grams,frozen_grams,crates,drops,late_minutes,state,created_at,modified_at,
           dispatcher,predecessor,remark)
           VALUES(:id,:store_id,:carrier_id,:van,:driver,:roster,:day,:name,:manifest,:objective,
                  :pauses,:start_at,:planned_end,:schedule_minutes,:planned_meters,:load_grams,
                  :cold_grams,:frozen_grams,:crates,:drops,:late_minutes,'scheduled',:created_at,
                  :created_at,:dispatcher,:predecessor,:remark)''',current)
    for visit in route['stops']:
        assign(ctx,current,visit)
    return key


@post('/delivery/rounds')
def create(ctx):
    route=routing.plan(ctx,ctx.data)
    return card(ctx,persist(ctx,route))


@get('/delivery/rounds')
def index(ctx):
    sql='''SELECT r.*,d.name AS driver_name,v.plate,c.name AS carrier_name,
           (SELECT COUNT(*) FROM round_stop s WHERE s.round_id=r.id AND s.status='delivered') AS delivered
           FROM delivery_round r JOIN driver d ON d.id=r.driver JOIN delivery_van v ON v.id=r.van
           JOIN delivery_carrier c ON r.carrier_id=c.id WHERE r.store_id=?'''
    args=[ctx.store_id]
    for k in ('state','driver','van','day','roster','carrier_id'):
        if ctx.data.get(k):
            sql+=' AND r.'+k+'=?'
            args.append(ctx.data[k])
    if ctx.data.get('q'):
        sql+=' AND (r.id LIKE ? OR r.manifest LIKE ? OR r.name LIKE ? OR v.plate LIKE ? OR d.name LIKE ?)'
        args.extend(['%'+ctx.data['q']+'%']*5)
    return ctx.page(sql,args,order='r.day DESC,r.start_at,r.id')


@get('/delivery/rounds/<key>')
def show(ctx,key):
    return card(ctx,key)


@post('/delivery/rounds/<key>/amend')
def revise(ctx,key):
    row=accepting(ctx,key,('scheduled',))
    before=visits(ctx,key)
    old=[s['note'] for s in before]
    changes={
        'notes':old,'van':row['van'],'driver':row['driver'],'roster':row['roster'],'day':row['day'],
        'starts':row['start_at'][11:16],'objective':row['objective'],'pauses':row['pauses'],**ctx.data
    }
    updated=routing.plan(ctx,changes,current=key)
    plan_conflict(updated)
    ctx.db.execute("UPDATE delivery_note SET route_id=NULL,status='ready' WHERE route_id=?",(key,))
    ctx.db.execute("DELETE FROM route_box WHERE round_id=?",(key,))
    ctx.db.execute("DELETE FROM round_stop WHERE round_id=?",(key,))
    fields={**updated,'id':key,'pauses':encode(updated['pauses']),'modified_at':ctx.now}
    ctx.db.execute(
        '''UPDATE delivery_round SET driver=:driver,van=:van,roster=:roster,day=:day,
           objective=:objective,pauses=:pauses,start_at=:start_at,planned_end=:planned_end,
           schedule_minutes=:schedule_minutes,planned_meters=:planned_meters,load_grams=:load_grams,
           cold_grams=:cold_grams,frozen_grams=:frozen_grams,crates=:crates,drops=:drops,
           late_minutes=:late_minutes,revision=revision+1,modified_at=:modified_at WHERE id=:id''',fields)
    current=header(ctx,key)
    for order in updated['stops']:
        assign(ctx,current,order)
    waybills.log(ctx,'revise',trip=key,driver=current['driver'],
                 details={'before':old,'after':changes['notes'],'revision':current['revision']})
    return card(ctx,key)


@post('/delivery/rounds/<key>/cancel')
def cancel(ctx,key):
    row=accepting(ctx,key,('scheduled','loading'))
    reason,=ctx.fields('reason')
    ctx.db.execute(
        "UPDATE delivery_note SET route_id=NULL,status='ready' WHERE route_id=?",(key,))
    ctx.db.execute("UPDATE round_stop SET status='cancelled',problem=? WHERE round_id=?",(reason,key))
    ctx.db.execute("UPDATE delivery_round SET state='cancelled',modified_at=? WHERE id=?",(ctx.now,key))
    waybills.log(ctx,'cancel',trip=key,driver=row['driver'],explanation=reason)
    return card(ctx,key)


def load_box(ctx,trip,carton):
    ctx.db.execute(
        """UPDATE route_box SET load_state='loaded',loaded=? WHERE id=? AND round_id=?""",
        (ctx.now,carton['id'],trip['id']))
    waybills.log(ctx,'load',trip=trip['id'],note=carton['note'],stop=carton['stop_id'],
                 box=carton['id'],driver=trip['driver'])


@post('/delivery/rounds/<key>/load')
def load(ctx,key):
    row=accepting(ctx,key,('scheduled','loading'))
    todos=boxes(ctx,key)
    ids=ctx.data.get('boxes')
    scan=ctx.data.get('scan')
    if ids:
        todos=[box for box in todos if box['id'] in ids]
    if scan:
        todos=[box for box in todos if scan in (box['id'],box['seal'],box['sequence_label'])]
    if not todos:
        raise BusinessError('此车班无匹配的周转箱')
    for carton in todos:
        if carton['load_state']=='yard':
            load_box(ctx,row,carton)
    ctx.db.execute("UPDATE delivery_round SET state='loading',modified_at=? WHERE id=?",(ctx.now,key))
    return card(ctx,key)


@post('/delivery/rounds/<key>/unload')
def unload(ctx,key):
    trip=accepting(ctx,key,('loading',))
    ids,reason=ctx.fields('boxes','reason')
    for box in boxes(ctx,key):
        if box['id'] not in ids:
            continue
        ctx.db.execute(
            "UPDATE route_box SET load_state='yard',unloaded=? WHERE id=? AND round_id=?",(ctx.now,box['id'],key))
        waybills.log(ctx,'unload',trip=key,stop=box['stop_id'],box=box['id'],note=box['note'],
                     driver=trip['driver'],explanation=reason)
    return card(ctx,key)


@post('/delivery/rounds/<key>/depart')
def depart(ctx,key):
    trip=accepting(ctx,key,('loading',))
    yard=ctx.value("SELECT COUNT(*) FROM route_box WHERE round_id=? AND load_state='yard'",(key,))
    if yard:
        raise BusinessError('尚有%d个周转箱没有上车'%yard)
    driver=fleet.operator(ctx,trip['driver'])
    truck=fleet.vehicle(ctx,trip['van'])
    if driver['status']!='available' or truck['state']!='ready':
        raise BusinessError('车辆或驾驶员尚未返回')
    now=ctx.data.get('happened',ctx.now)
    ctx.db.execute(
        "UPDATE delivery_round SET state='transit',started=?,modified_at=? WHERE id=?",
        (now,ctx.now,key))
    ctx.db.execute("UPDATE round_stop SET status='transit' WHERE round_id=?",(key,))
    ctx.db.execute("UPDATE delivery_note SET status='transit' WHERE route_id=?",(key,))
    ctx.db.execute("UPDATE delivery_van SET state='road' WHERE id=?",(truck['id'],))
    ctx.db.execute("UPDATE driver SET status='driving' WHERE id=?",(driver['id'],))
    waybills.log(ctx,'start',trip=key,driver=driver['id'],
                 details={'plate':truck['plate'],'crates':trip['crates']})
    return card(ctx,key)


@get('/delivery/rounds/<key>/manifest')
def manifest(ctx,key):
    plan=header(ctx,key)
    output=[
        plan['name']+'  派车交接单',plan['manifest']+'  '+plan['day'],
        plan['carrier_name']+' / '+plan['driver_name']+' / '+plan['plate'],
        '预计发车 '+plan['start_at']+'  回场 '+plan['planned_end'],
        '装载 '+str(plan['crates'])+' 箱  '+format(plan['load_grams']/1000,'.3f')+' kg','-'*38
    ]
    for visit in visits(ctx,key):
        output.append('%02d   %s    %s'%(visit['position'],visit['planned_in'][11:16],visit['customer']))
        output.append(visit['address'])
        output.append('%s  共%d箱  %s'%(visit['tracking'],visit['crates'],visit['sequence_label']))
        output.append('签收__________________  时间______')
    output+=['-'*38,'发车调度___________  司机__________']
    from foundation.bridge import print_layout
    lines=print_layout(chr(10).join(output),int(ctx.data.get('columns',42)),'utf-8')
    return {'id':key,'reference':plan['manifest'],'text':chr(10).join(lines),'lines':lines}
