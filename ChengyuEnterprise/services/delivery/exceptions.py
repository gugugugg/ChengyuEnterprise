"""未妥投、短少、破损和温层异常的营业协调。"""

from infrastructure.runtime import BusinessError
from infrastructure.transport import get,post
from services.delivery import fleet,rounds,waybills


def entry(ctx,key):
    return ctx.one('SELECT * FROM freight_case WHERE id=?',(key,),missing='未找到异常交接单')


def history(ctx,key,phase,comment,amount=None):
    ctx.db.execute(
        '''INSERT INTO freight_event(report_id,stage,business_date,recorded,actor,memo,amount)
           VALUES(?,?,?,?,?,?,?)''',(key,phase,ctx.today,ctx.now,ctx.data.get('operator','配载员'),
                                      comment,amount))


def open_case(ctx,trip,station,reason):
    key=ctx.serial('INC')
    order=waybills.drop(ctx,station['note'])
    ctx.db.execute(
        '''INSERT INTO freight_case(id,store_id,round_id,stop_id,order_id,note,driver,
           reason,description,reported,opened_by,status) VALUES(?,?,?,?,?,?,?,?,?,?,?,'open')''',
        (key,ctx.store_id,trip['id'],station['id'],order['order_id'],station['note'],
         trip['driver'],reason,ctx.data.get('description'),ctx.now,ctx.data.get('operator',trip['driver'])))
    history(ctx,key,'report',reason)
    return key


@get('/delivery/incidents')
def incidents(ctx):
    sql='SELECT * FROM freight_case WHERE store_id=?'
    params=[ctx.store_id]
    for col in ('status','owner','driver','responsibility','round_id','order_id','note'):
        if ctx.data.get(col):
            sql+=' AND '+col+'=?'
            params.append(ctx.data[col])
    return ctx.page(sql,params,order='reported DESC,id DESC')


@get('/delivery/incidents/<key>')
def detail(ctx,key):
    row=entry(ctx,key)
    row['history']=ctx.rows('SELECT * FROM freight_event WHERE report_id=? ORDER BY seq',(key,))
    row['crates']=ctx.rows('SELECT * FROM route_box WHERE exception=? ORDER BY parcel_no',(key,))
    return row


@post('/delivery/incidents/<key>/assign')
def accept(ctx,key):
    owner,=ctx.fields('owner')
    row=entry(ctx,key)
    if row['status']=='closed':
        raise BusinessError('该项协调已经归档')
    ctx.db.execute("UPDATE freight_case SET status='working',owner=? WHERE id=?",(owner,key))
    history(ctx,key,'assign',ctx.data.get('remarks') or ('转 '+owner))
    return detail(ctx,key)


@post('/delivery/incidents/<key>/contact')
def telephone(ctx,key):
    message,=ctx.fields('message')
    row=entry(ctx,key)
    history(ctx,key,'contact',message)
    return detail(ctx,key)


@post('/delivery/incidents/<key>/intake')
def receive(ctx,key):
    report=entry(ctx,key)
    ids=ctx.data.get('boxes') or []
    boxes=ctx.rows("SELECT * FROM route_box WHERE exception=? AND load_state='return'",(key,))
    accepted=[]
    for box in boxes:
        if ids and box['id'] not in ids:
            continue
        accepted.append(box['id'])
        ctx.db.execute(
            """UPDATE route_box SET load_state='returned',unloaded=? WHERE round_id=? AND id=?""",
            (ctx.now,report['round_id'],box['id']))
    history(ctx,key,'intake','到站验收 '+','.join(accepted))
    return detail(ctx,key)


def reschedule(ctx,row):
    promised,=ctx.fields('promised')
    note=waybills.drop(ctx,row['note'])
    ctx.db.execute(
        """UPDATE delivery_note SET status='waiting',route_id=NULL WHERE id=?""",(row['note'],))
    ctx.db.execute(
        '''UPDATE delivery_drop SET opens=?,shuts=?,promised=?,priority=?,version=version+1
           WHERE note_id=?''',(ctx.data.get('opens',note['opens']),ctx.data.get('shuts',note['shuts']),
                               promised,ctx.data.get('priority',8),row['note']))
    ctx.db.execute('UPDATE round_stop SET rescheduled=? WHERE id=?',(promised,row['stop_id']))
    waybills.log(ctx,'redelivery',trip=row['round_id'],stop=row['stop_id'],note=row['note'],
                 details={'day':promised,'origin':row['id']})
    return row['note']


@post('/delivery/incidents/<key>/resolve')
def resolve(ctx,key):
    item=entry(ctx,key)
    method,conclusion=ctx.fields('action','conclusion')
    if item['status']=='closed':
        raise BusinessError('该项协调已经归档')
    pending=ctx.value(
        "SELECT COUNT(*) FROM route_box WHERE exception=? AND load_state='return'",(key,))
    if pending:
        raise BusinessError('还有未完成交回的周转箱')
    if method=='redeliver':
        follow=reschedule(ctx,item)
    elif method in ('collect','claim','service'):
        follow=ctx.data.get('reference')
        status={'collect':'held','claim':'disputed','service':'working'}[method]
        ctx.db.execute('UPDATE delivery_note SET status=? WHERE id=?',(status,item['note']))
    else:
        raise BusinessError('请选择改约、改为领取、承运赔付或转售后')
    amount=int(ctx.data.get('settlement',0))
    ctx.db.execute(
        """UPDATE freight_case SET action=?,conclusion=?,status='closed',closed_at=?,
           promised_on=?,follow_up=?,responsibility=?,settlement=? WHERE id=?""",
        (method,conclusion,ctx.now,ctx.data.get('promised'),follow,
         ctx.data.get('responsibility','门店'),amount,key))
    history(ctx,key,'close',conclusion,amount)
    return detail(ctx,key)
