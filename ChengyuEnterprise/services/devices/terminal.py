"""柜台收单终端。

收单端的交易流水、清算日和柜台单号分开记录。联机销售可自动出单。
独立收款时，收银员凭终端签购单录入参考号，日终对账按该号码核对。
"""

from __future__ import annotations

from collections import Counter
from datetime import date, timedelta
from infrastructure.runtime import BusinessError
from infrastructure.transport import get,post
from services.devices import registry
from services.replication import station


def machine(ctx):
    return registry.device(ctx,'terminal')


def can_submit(ctx,device):
    return device['status']=='ready' and (
        device['profile']['network']=='direct' or station.online(ctx))


def gateway_entry(ctx, request, *, action, result='approved', original=None):
    approval=ctx.serial('AP')
    trace=ctx.serial('GT')
    data={
        'id':trace,'origin':ctx.store_id,'transaction_id':request['id'],
        'reference':approval,'channel':request['method'],
        'currency':ctx.store['currency'],'amount':request['amount'],
        'kind':action,'result':result,'at_time':ctx.now
    }
    ctx.db.execute(
        '''INSERT INTO hub.gateway(id,origin,transaction_id,reference,channel,currency,
           amount,kind,result,at_time) VALUES(:id,:origin,:transaction_id,:reference,
           :channel,:currency,:amount,:kind,:result,:at_time)''',data)
    return data


def ticket_request(ctx, device, amount, method, action, operator, original=None, ticket=None):
    key=ctx.serial('PM')
    form={
        'id':key,'order_id':ticket,'method':method,'amount':int(amount),'action':action,
        'local_state':'created','device':device['id'],'received':0,
        'request_time':ctx.now,'operator':operator,'original_id':original
    }
    ctx.db.execute(
        '''INSERT INTO till.settlement_request(id,order_id,method,amount,action,local_state,device,
           received,request_time,operator,original_id) VALUES(:id,:order_id,:method,:amount,
           :action,:local_state,:device,:received,:request_time,:operator,:original_id)''',form)
    return form


def request_by(ctx,key):
    return ctx.one('SELECT * FROM till.settlement_request WHERE id=?',(key,),missing='收单流水不存在')


def confirm(ctx, unit, request, outcome):
    state=outcome['result']
    ctx.db.execute(
        '''UPDATE till.settlement_request SET local_state=?,authorisation=?,
           finish_time=?,received=1 WHERE id=?''',
        (state,outcome['reference'],ctx.now,request['id']))
    registry.event(ctx,unit,request['action'],state,request['id'],
                   {'channel':request['method'],'amount':request['amount']})
    return request_by(ctx,request['id'])


def send(ctx,device,request,mode):
    if not can_submit(ctx,device):
        raise BusinessError('请检查终端连接',409)
    if request['method'] not in device['profile']['methods']:
        raise BusinessError('该终端不支持此收单渠道')
    state='declined' if mode=='decline' else 'approved'
    record=gateway_entry(ctx,request,action=request['action'],result=state)
    if mode=='later':
        ctx.db.execute(
            "UPDATE till.settlement_request SET local_state='waiting' WHERE id=?",
            (request['id'],))
        registry.event(ctx,device,request['action'],'waiting',request['id'])
        return request_by(ctx,request['id'])
    return confirm(ctx,device,request,record)


@post('/devices/terminal/collect')
def collect(ctx):
    method,amount=ctx.fields('method','amount')
    device=machine(ctx)
    if int(amount)<=0:
        raise BusinessError('请填写收款金额')
    entry=ticket_request(ctx,device,amount,method,'pay',ctx.data.get('operator','收银员'),
                         ticket=ctx.data.get('order_id'))
    return send(ctx,device,entry,ctx.data.get('receipt','direct'))


@get('/devices/payments')
def list_requests(ctx):
    sql='SELECT * FROM till.settlement_request WHERE 1=1'
    values=[]
    for key in ('order_id','method','action','authorisation','operator','original_id','local_state'):
        if ctx.data.get(key):
            sql+=' AND '+key+'=?'
            values.append(ctx.data[key])
    if ctx.data.get('date'):
        sql+=' AND request_time LIKE ?'
        values.append(ctx.data['date']+'%')
    return ctx.page(sql,values,order='request_time DESC,id DESC')


@get('/devices/payments/<key>')
def history(ctx,key):
    row=request_by(ctx,key)
    row['changes']=ctx.rows(
        'SELECT * FROM till.settlement_request WHERE original_id=? ORDER BY request_time,id',(key,))
    row['gateway']=ctx.rows(
        'SELECT * FROM hub.gateway WHERE origin=? AND transaction_id=? ORDER BY at_time,id',
        (ctx.store_id,key))
    return row


@post('/devices/payments/<key>/check')
def refresh(ctx,key):
    request=request_by(ctx,key)
    if request['local_state']!='waiting':
        return request
    unit=registry.device(ctx,request['device'],True)
    row=ctx.one(
        '''SELECT * FROM hub.gateway WHERE origin=? AND transaction_id=?
           ORDER BY at_time DESC LIMIT 1''',(ctx.store_id,key))
    if not row:
        raise BusinessError('尚未收到支付机构回执')
    return confirm(ctx,unit,request,row)


@post('/devices/payments/<key>/retry')
def retry(ctx,key):
    request=request_by(ctx,key)
    if request['local_state'] not in ('waiting','declined'):
        raise BusinessError('当前流水已处理')
    return send(ctx,machine(ctx),request,ctx.data.get('receipt','direct'))


@post('/devices/payments/<key>/cancel')
def void(ctx,key):
    source=request_by(ctx,key)
    if source['action']!='pay' or source['local_state']!='approved':
        raise BusinessError('请选取成功的原收款')
    if source['request_time'][:10]!=ctx.today:
        raise BusinessError('跨日请操作原路退款')
    if ctx.value(
            "SELECT count(*) FROM till.settlement_request WHERE original_id=? AND local_state='approved'",
            (key,)):
        raise BusinessError('已办理过撤销或退款')
    unit=machine(ctx)
    entry=ticket_request(ctx,unit,-source['amount'],source['method'],'void',
                         ctx.data.get('operator',source['operator']),original=key,ticket=source['order_id'])
    outcome=send(ctx,unit,entry,ctx.data.get('receipt','direct'))
    if outcome['local_state']=='approved':
        ctx.db.execute("UPDATE till.settlement_request SET local_state='voided' WHERE id=?",(key,))
    return outcome


@post('/devices/payments/<key>/refund')
def pay_back(ctx,key):
    source=request_by(ctx,key)
    if source['local_state']!='approved' or source['action']!='pay':
        raise BusinessError('原单未收款')
    payments=ctx.value(
        """SELECT SUM(amount) FROM till.settlement_request WHERE original_id=?
           AND action='refund' AND local_state='approved'""",(key,),0)
    available=source['amount']+payments
    amount=int(ctx.data.get('amount',available))
    if amount<=0 or amount>available:
        raise BusinessError('超过原路可退金额')
    device=machine(ctx)
    record=ticket_request(ctx,device,-amount,source['method'],'refund',
                          ctx.data.get('operator',source['operator']),original=key,
                          ticket=source['order_id'])
    return send(ctx,device,record,ctx.data.get('receipt','direct'))


def assign_payment(ctx,receipt):
    for p in receipt['payments']:
        if not p.get('reference'):
            continue
        saved=ctx.one(
            'SELECT * FROM till.settlement_request WHERE authorisation=?',(p['reference'],))
        if not saved:
            continue
        if saved['local_state']!='approved' or saved['amount']!=p['amount']:
            raise BusinessError('收款金额与终端回执不一致')
        ctx.db.execute('UPDATE till.settlement_request SET order_id=? WHERE id=?',
                       (receipt['id'],saved['id']))


@get('/devices/gateway')
def gateway(ctx):
    sql='SELECT * FROM hub.gateway WHERE origin=?'
    params=[ctx.store_id]
    for col in ('batch','reference','channel','kind','result','transaction_id'):
        if ctx.data.get(col):
            sql+=' AND '+col+'=?'
            params.append(ctx.data[col])
    if ctx.data.get('date'):
        sql+=' AND at_time LIKE ?'
        params.append(ctx.data['date']+'%')
    return ctx.page(sql,params,order='at_time DESC,id DESC')


def batch_totals(lines):
    payments=[r for r in lines if r['amount']>0]
    reversals=[r for r in lines if r['amount']<0]
    incoming=sum(r['amount'] for r in payments)
    outgoing=-sum(r['amount'] for r in reversals)
    return {
        'payment_count':len(payments),'payment_amount':incoming,
        'reverse_count':len(reversals),'reverse_amount':outgoing,
        'net':incoming-outgoing,
    }


@get('/devices/terminal/control')
def check(ctx):
    day=ctx.data.get('date',ctx.today)
    method=ctx.data.get('method','card')
    expected=ctx.rows(
        '''SELECT * FROM till.settlement_request WHERE method=? AND
           request_time LIKE ? AND local_state IN ('approved','voided')''',(method,day+'%'))
    confirmed=ctx.rows(
        """SELECT * FROM hub.gateway WHERE origin=? AND channel=? AND result='approved'
           AND at_time LIKE ?""",(ctx.store_id,method,day+'%'))
    register=batch_totals(expected)
    acquirer=batch_totals(confirmed)
    referenced={x['authorisation'] for x in expected}
    return {
        'store_id':ctx.store_id,'method':method,'date':day,'register':register,
        'acquirer':acquirer,'gap':acquirer['net']-register['net'],
        'unconfirmed':[r for r in confirmed if r['reference'] not in referenced],
        'unlinked':[r for r in expected if not r['order_id']]
    }


@post('/devices/terminal/settle')
def batch(ctx):
    unit=registry.device(ctx,'terminal',True)
    method=ctx.data.get('method','card')
    day=ctx.data.get('date',ctx.today)
    lines=ctx.rows(
        """SELECT * FROM hub.gateway WHERE origin=? AND channel=?
           AND result='approved' AND at_time LIKE ? AND batch IS NULL""",
        (ctx.store_id,method,day+'%'))
    if not lines:
        raise BusinessError('所选日期和渠道没有待结算交易')
    sums=batch_totals(lines)
    price_bp=int(ctx.data.get('commission_bp',60))
    fee=sum((r['amount']*price_bp+5000)//10000 for r in lines if r['amount']>0)
    key=ctx.serial('TC')
    ctx.db.execute(
        '''INSERT INTO hub.clearing_batch(id,store_id,method,business_date,issued,payment_count,
           payment_amount,reverse_count,reverse_amount,commission) VALUES(?,?,?,?,?,?,?,?,?,?)''',
        (key,ctx.store_id,method,day,ctx.now,sums['payment_count'],sums['payment_amount'],
         sums['reverse_count'],sums['reverse_amount'],fee))
    ctx.db.executemany(
        'UPDATE hub.gateway SET batch=?,settled_on=? WHERE id=?',
        [(key,ctx.today,r['id']) for r in lines])
    registry.event(ctx,unit,'settle','ok',key,detail=sums)
    return {**sums,'id':key,'commission':fee,'received':sums['net']-fee}


@get('/devices/terminal/batches')
def settlements(ctx):
    return ctx.page('SELECT * FROM hub.clearing_batch WHERE store_id=?',(ctx.store_id,),
                    order='issued DESC,id DESC')


@get('/devices/terminal/batches/<key>')
def settlement_entries(ctx,key):
    data=ctx.one('SELECT * FROM hub.clearing_batch WHERE id=?',(key,),missing='结算批次不存在')
    data['rows']=ctx.rows(
        '''SELECT g.*,t.order_id,t.local_state,t.action FROM hub.gateway g
           LEFT JOIN till.settlement_request t ON g.transaction_id=t.id
           WHERE batch=? ORDER BY at_time''',(key,))
    return data


@post('/devices/terminal/batches/<key>/forward')
def forward(ctx,key):
    from services.finance import settlement
    data=settlement_entries(ctx,key)
    previous=ctx.data
    try:
        ctx.data={
            'batch':key,'store_id':ctx.store_id,'method':data['method'],'source':'门店签购',
            'from':data['business_date'],'to':data['business_date'],
            'operator':previous.get('operator','收单岗'),
            'lines':[
                {'reference':r['reference'],'order_id':r['order_id'],'amount':r['amount'],
                 'fee':data['commission'] if idx==0 else 0,'settled_at':r['settled_on']}
                for idx,r in enumerate(data['rows'])
            ]
        }
        return settlement.load(ctx)
    finally:
        ctx.data=previous
