"""受理店先记本班实付。区域柜面的回执可跟随当班传送，也可按日归还。"""

import json

from infrastructure.runtime import BusinessError,encode
from infrastructure.transport import get,post
from services.orders import returns,desk,history
from . import links,requests,inspection


def postmark(ctx,key):
    row=ctx.one('SELECT * FROM agency_post WHERE id=? AND store_id=?',(key,ctx.store_id),
                missing='未找到本店递送记录')
    row['payload']=json.loads(row['payload'])
    if row['answer']:
        row['answer']=json.loads(row['answer'])
    return row


def enqueue(ctx,kind,document,ref,amount,payload):
    key=ctx.serial('CM')
    ctx.db.execute(
        """INSERT INTO agency_post(id,store_id,kind,number,reference,amount,payload,status,
           operator,created_at) VALUES(?,?,?,?,?,?,?,'waiting',?,?)""",
        (key,ctx.store_id,kind,document,ref,amount,encode(payload),links.operator(ctx),ctx.now))
    return key


def deliver(ctx,key):
    row=postmark(ctx,key)
    if row['status']=='sent':
        return row
    try:
        if row['kind']=='refund':
            result=links.connect(ctx,'pay',**row['payload'])
            requests.store(ctx,result)
            ctx.db.execute('UPDATE agency_copy SET transmitted=? WHERE id=?',(ctx.now,row['number']))
            summary=requests.load(ctx,result['id'])
            answer=dict(id=result['id'],state=result['state'],paid=result['paid_amount'],
                        receipt=summary['refund_id'],voucher=summary['voucher'])
        else:
            sheet=links.connect(ctx,'book',**row['payload'])
            answer=dict(id=sheet['id'],state=sheet['status'],pending=sheet['outstanding'])
    except BusinessError as error:
        ctx.db.execute(
            "UPDATE agency_post SET status='returned',sends=sends+1,comments=? WHERE id=?",
            (str(error),key))
    else:
        ctx.db.execute(
            """UPDATE agency_post SET status='sent',sent_at=?,sends=sends+1,answer=?,comments=NULL
               WHERE id=?""",(ctx.now,encode(answer),key))
    return postmark(ctx,key)


def forward(ctx,key):
    if links.available(ctx) and not ctx.data.get('defer'):
        return deliver(ctx,key)
    return postmark(ctx,key)


def issue(ctx,key,form):
    draft=form['document']
    original=draft['ticket']
    service=draft['local_case']
    batch=ctx.data.get('inspection')
    if batch:
        lines=inspection.payable(ctx,key,batch)
    else:
        lines=requests.receipt_lines(draft)
    method=draft.get('method')
    if method=='mixed':
        method='original'
    user=links.operator(ctx)
    refund=returns.process(ctx,original,{
        'reason':draft['reason'],'service_id':service,'lines':lines,'method':method,'operator':user,
        'disposition':draft['disposition']
    })
    receipt=refund['id']
    voucher=ctx.value("SELECT id FROM voucher WHERE ref=? AND kind='refund'",(receipt,))
    if service:
        resolution='会办 '+key+' · 已退货 '+receipt
        ctx.db.execute(
            'UPDATE service_case SET refund_id=?,resolution=? WHERE id=?',
            (receipt,resolution,service))
        desk.event(ctx,service,'resolved','refund',resolution)
    history.record(ctx,original,'agency-receipt',reference=receipt,tag=key,
                   description='会办店实付登记',operator=user)
    ctx.db.execute(
        "UPDATE agency_copy SET status='paid',refund_id=?,voucher=? WHERE id=?",(receipt,voucher,key))
    if batch:
        inspection.completed(ctx,batch,receipt)
    body=dict(id=key,receipt=refund,voucher=voucher,invoice=ctx.data.get('invoice'),operator=user)
    mark=enqueue(ctx,'refund',key,receipt,refund['amount'],body)
    links.action(ctx,'cashier',form['original'],original,key,receipt,draft['reason'],
                 dict(refund=receipt,voucher=voucher,mark=mark,batch=batch))
    delivery=forward(ctx,mark)
    return dict(id=key,ticket=original,refund=refund,voucher=voucher,service=service,
                inspection=batch,dispatch=delivery['id'],delivery=delivery['status'],
                regional=delivery['answer'])


@post('/agency/requests/<key>/pay')
def pay(ctx,key):
    if links.available(ctx):
        requests.receive(ctx,key)
    form=requests.load(ctx,key)
    requests.check_payment(ctx,form)
    return issue(ctx,key,form)


@get('/agency/mail')
def office(ctx):
    sql="""SELECT id,store_id,kind,number,reference,amount,status,operator,
           created_at,sent_at,sends,comments FROM agency_post WHERE store_id=?"""
    args=[ctx.store_id]
    for field in ('kind','reference','status','number'):
        if ctx.data.get(field):
            sql+=' AND '+field+'=?'
            args.append(ctx.data[field])
    if ctx.data.get('waiting'):
        sql+=" AND status!='sent'"
    result=ctx.page(sql,args,order='created_at DESC,id DESC')
    result['totals']=ctx.rows(
        '''SELECT kind,status,count(*) AS receipts,sum(amount) AS amount,
           sum(sends) AS sends FROM ('''+sql+') GROUP BY kind,status',args)
    return result


@get('/agency/mail/<key>')
def detail(ctx,key):
    return postmark(ctx,key)


@post('/agency/mail/<key>/deliver')
def send(ctx,key):
    return deliver(ctx,key)


@post('/agency/dispatch')
def cycle(ctx):
    sql="SELECT id FROM agency_post WHERE store_id=? AND status<>'sent'"
    values=[ctx.store_id]
    if ctx.data.get('kind'):
        sql+=' AND kind=?'
        values.append(ctx.data['kind'])
    if ctx.data.get('through'):
        sql+=' AND substr(created_at,1,10)<=?'
        values.append(ctx.data['through'])
    pending=ctx.rows(sql+' ORDER BY created_at,id',values)
    results=[]
    for entry in pending:
        sent=deliver(ctx,entry['id'])
        results.append({k:sent[k] for k in ('id','number','sent_at','status','sends','comments')})
    count=sum(item['status']=='sent' for item in results)
    return dict(prepared=len(results),count=count,items=results,returned=len(results)-count)


@get('/agency/reconciliation')
def check(ctx):
    period=(ctx.data.get('from',ctx.today),ctx.data.get('to',ctx.today))
    query="""SELECT c.id,c.original,c.ticket,c.refund_id,c.voucher,c.local_case,
             c.amount AS face,c.status,r.amount AS actual,r.shift_id,c.transmitted,
             r.business_date,r.method,v.status AS posting,s.status AS followup,
             (SELECT sum(amount) FROM refund_channel p WHERE p.refund_id=r.id) AS tendered,
             (SELECT sum(debit-credit) FROM journal j WHERE j.voucher_id=v.id) AS gap
             FROM agency_copy c JOIN refund r ON c.refund_id=r.id LEFT JOIN voucher v ON c.voucher=v.id
             LEFT JOIN service_case s ON c.local_case=s.id
             WHERE c.store_id=? AND r.business_date BETWEEN ? AND ?"""
    args=[ctx.store_id,*period]
    for field in ('c.original','r.shift_id','r.method','c.refund_id','c.ticket'):
        if ctx.data.get(field[2:]):
            query+=' AND '+field+'=?'
            args.append(ctx.data[field[2:]])
    if ctx.data.get('pending'):
        query+=' AND c.transmitted IS NULL'
    result=ctx.page(query,args,order='r.created_at DESC,c.id DESC')
    result['totals']=ctx.one(
        """SELECT count(*) AS documents,ifnull(sum(face),0) AS authorized,
           ifnull(sum(actual),0) AS paid,ifnull(sum(tendered),0) AS tenders,
           ifnull(sum(gap),0) AS trial,ifnull(sum(transmitted IS NULL),0) AS unsent,
           ifnull(sum(posting='posted'),0) AS posted FROM ("""+query+')',args)
    return result
