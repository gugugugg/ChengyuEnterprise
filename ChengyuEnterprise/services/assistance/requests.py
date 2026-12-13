"""收银服务岗沿用原退换货工单，区域留存申请单、授权额度和办理意见。"""

from datetime import datetime
import json

from infrastructure.runtime import BusinessError,encode
from infrastructure.transport import get,post
from services.orders import returns,desk,history
from . import links,lookup


ACTIVE=('approved','inspected')
TERMINAL=('paid','declined','cancelled','expired')


def load(ctx,key):
    row=ctx.one('SELECT * FROM agency_copy WHERE id=? AND store_id=?',(key,ctx.store_id),
                missing='请先在受理店领取本单')
    row['document']=json.loads(row['document'])
    return row


def store(ctx,document):
    if document['outlet']==ctx.store_id:
        ctx.db.execute(
            '''INSERT INTO agency_copy(id,store_id,original,mandate,ticket,local_case,operator,
               created_at,status,checked_at,valid_through,amount,currency,document,refund_id,voucher)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
               ON CONFLICT(id) DO UPDATE SET status=excluded.status,checked_at=excluded.checked_at,
               valid_through=excluded.valid_through,amount=excluded.amount,document=excluded.document,
               refund_id=coalesce(excluded.refund_id,agency_copy.refund_id),
               voucher=coalesce(excluded.voucher,agency_copy.voucher)''',
            (document['id'],document['outlet'],document['sale_store'],document['mandate'],document['ticket'],
             document['local_case'],document['operator'],document['created_at'],document['state'],ctx.now,
             document['expires_at'],document['amount'],document['currency'],encode(document),
             document.get('refund_no'),document.get('voucher')))
    return document


def receipt_lines(form):
    return [dict(sku=r['sku'],position=r['original'],qty_milli=r['qty_milli'],kind=r['disposition'])
            for r in form['lines']]


def check_payment(ctx,record):
    if record['refund_id']:
        raise BusinessError('本申请已经退款，请核对 '+record['refund_id'])
    if record['status'] not in ACTIVE:
        raise BusinessError('本申请尚未取得可用的联办回执')
    if datetime.fromisoformat(record['valid_through'])<datetime.fromisoformat(ctx.now):
        raise BusinessError('会办回执已到期，请联系经办人续期')


def request_lines(ctx,key):
    return ctx.rows(
        '''SELECT sku,original_position AS position,qty_milli,condition AS kind
           FROM service_line WHERE case_id=? ORDER BY position''',(key,))


def order(ctx):
    service=ctx.data.get('local_case')
    if not service:
        ticket,lines,reason=ctx.fields('ticket','lines','reason')
    else:
        row=desk.case(ctx,service,('open','assigned','waiting'))
        ticket=row['order_id']
        lines=request_lines(ctx,service)
        reason=ctx.data.get('reason',row['reason'])
    return ticket,lines,reason


@post('/agency/requests/quote')
def appraise(ctx):
    ticket,lines,reason=order(ctx)
    original=lookup.origin(ctx,ticket)
    data=returns.prepare(ctx,ticket,{**ctx.data,'lines':lines,'reason':reason})
    occupied=[]
    amount=0
    if original['in_service']:
        available={r['position']:r['available_milli'] for r in original['receipt']['lines']}
        for row in data['lines']:
            position=row['original_position']
            available[position]=available.get(position,0)-row['qty_milli']
            if available[position]<0:
                occupied.append(dict(line=position,sku=row['sku'],missing=-available[position]))
            amount+=row['amount']
    return dict(source=original['source'],outlet=ctx.store_id,proposed=data,
                owner=original['sale_name'],interbranch=not original['same_store'],
                ready=original['in_service'] and not occupied,short=occupied,
                regional_amount=amount,desk=original['center'],agent=original['assigned'])


def counter_case(ctx,ticket,lines,reason):
    if ctx.data.get('local_case'):
        return desk.detail(ctx,ctx.data['local_case'])
    body={
        'reason':reason,'kind':'return','source':'agency','order_id':ticket,'lines':lines,
        'operator':links.operator(ctx),'assigned':links.operator(ctx)
    }
    for key in ('contact','customer'):
        if ctx.data.get(key):
            body[key]=ctx.data[key]
    return desk.register(links.local_context(ctx,body))


@post('/agency/requests')
def register(ctx):
    ticket,lines,reason=order(ctx)
    proposal=returns.prepare(ctx,ticket,{**ctx.data,'lines':lines,'reason':reason})
    support=counter_case(ctx,ticket,lines,reason)
    result=links.connect(ctx,'request',offer=proposal,local_case=support['id'],
                         contact=support['contact'],customer=support['customer'],
                         category=ctx.data.get('category',support['kind']))
    store(ctx,result)
    text=result['id']+' · '+result['reason']
    desk.event(ctx,support['id'],'waiting','agency',text)
    history.record(ctx,ticket,'agency',reference=result['id'],description='提交联合柜面退货申请')
    links.action(ctx,'request',result['sale_store'],ticket,result['id'],support['id'],reason,
                 {'amount':result['amount'],'state':result['state']})
    return result


@get('/agency/requests')
def queue(ctx):
    return links.call(ctx,'queue')


@get('/agency/requests/<key>')
def detail(ctx,key):
    if ctx.data.get('copy') or not links.available(ctx):
        local=load(ctx,key)
        return dict(local['document'],checked_at=local['checked_at'],state=local['status'],
                    refund_no=local['refund_id'],voucher=local['voucher'])
    return links.connect(ctx,'describe',id=key)


@get('/agency/requests/<key>/trace')
def trace(ctx,key):
    regional=links.connect(ctx,'trace',id=key)
    request=regional['document']
    regional['local']=history.references(ctx,request['ticket'])
    regional['register']=ctx.rows(
        '''SELECT * FROM agency_operation WHERE reference=? OR receipt=? ORDER BY seq''',
        (key,request['ticket']))
    regional['inspections']=ctx.rows(
        '''SELECT id,clerk,state,receive_at,closed_at,refund_no FROM agency_inspection
           WHERE document=? ORDER BY receive_at''',(key,))
    return regional


def update_service(ctx,doc,text):
    key=doc['local_case']
    if key and ctx.store_id==doc['outlet']:
        support=desk.case(ctx,key)
        if support['status'] in ('open','assigned','waiting'):
            status=doc['state']
            if status in ('expired','cancelled','declined'):
                ctx.db.execute('UPDATE service_case SET resolution=? WHERE id=?',(text,key))
                target='resolved'
            else:
                target='assigned' if status in ACTIVE else 'waiting'
            desk.event(ctx,key,target,'agency-receipt',text)


@post('/agency/requests/<key>/review')
def change(ctx,key):
    action,memo=ctx.fields('action','memo')
    doc=links.call(ctx,'decision',id=key)
    store(ctx,doc)
    links.action(ctx,action,doc['sale_store'],doc['ticket'],key,doc['mandate'],memo,
                 dict(status=doc['state']))
    update_service(ctx,doc,memo)
    return doc


@post('/agency/requests/<key>/receive')
def receive(ctx,key):
    result=links.connect(ctx,'describe',id=key)
    if result['outlet']!=ctx.store_id:
        raise BusinessError('回执发给 '+result['outlet']+'，请由该店办理')
    current=ctx.one('SELECT status,valid_through FROM agency_copy WHERE id=?',(key,))
    changed=not current or (current['status'],current['valid_through'])!=(result['state'],result['expires_at'])
    store(ctx,result)
    if changed:
        update_service(ctx,result,result['comment_text'] or '收到区域回执')
    links.action(ctx,'receive',result['sale_store'],result['ticket'],key,result['mandate'],
                 result.get('comment_text'),dict(status=result['state']))
    return detail(ctx,key) if ctx.data.get('copy') else result


@get('/agency/copies')
def copies(ctx):
    sql="""SELECT c.id,c.store_id,c.original,c.mandate,c.ticket,c.local_case,c.operator,c.created_at,c.status,
           c.checked_at,c.valid_through,c.amount,c.currency,c.refund_id,c.voucher,c.transmitted,
           s.customer,s.contact,s.reason FROM agency_copy c LEFT JOIN service_case s ON s.id=c.local_case
           WHERE c.store_id=?"""
    args=[ctx.store_id]
    for key in ('original','status','ticket','local_case','mandate','refund_id'):
        if ctx.data.get(key):
            sql+=' AND c.'+key+'=?'
            args.append(ctx.data[key])
    if ctx.data.get('waiting'):
        sql+=" AND c.status IN ('submitted','returned','assigned','approved','inspected')"
    if ctx.data.get('unreported'):
        sql+=" AND c.refund_id IS NOT NULL AND c.transmitted IS NULL"
    if ctx.data.get('q'):
        sql+=' AND (c.id LIKE ? OR c.ticket LIKE ? OR s.customer LIKE ?)'
        args.extend(['%'+ctx.data['q']+'%']*3)
    return ctx.page(sql,args,order='c.created_at DESC,c.id DESC')


@post('/agency/receive')
def delivery(ctx):
    pending=ctx.rows(
        """SELECT id,status FROM agency_copy WHERE store_id=?
           AND status NOT IN ('paid','cancelled','declined','expired')
           ORDER BY created_at,id""",(ctx.store_id,))
    changes=[]
    for row in pending:
        fresh=receive(ctx,row['id'])
        if fresh['state']!=row['status']:
            changes.append({'id':row['id'],'before':row['status'],'state':fresh['state']})
    return dict(inspected=len(pending),count=len(changes),changes=changes)


@post('/agency/expire')
def expire(ctx):
    results=links.call(ctx,'deadlines')
    for key in results['items']:
        receive(ctx,key)
    return results


@get('/agency/summary')
def summary(ctx):
    return links.call(ctx,'summary')
