"""车班费用及承运方交账。起步、站点、公里与吨位按当日承运价格单计算。"""

from __future__ import annotations

from datetime import date,timedelta
from decimal import Decimal, ROUND_HALF_UP
from collections import defaultdict
import calendar

from infrastructure.runtime import BusinessError
from infrastructure.transport import get,post
from services.delivery import fleet,rounds,waybills
from services.finance import journal


def amount(cost,quantity,divisor):
    exact=Decimal(cost)*Decimal(quantity)/Decimal(divisor)
    return int(exact.to_integral_value(rounding=ROUND_HALF_UP))


def contract(ctx,carrier,on):
    return ctx.one(
        '''SELECT * FROM delivery_permit WHERE carrier_id=? AND store_id=?
           AND starts<=? AND (ends IS NULL OR ends>=?) ORDER BY starts DESC,id DESC LIMIT 1''',
        (carrier,ctx.store_id,on,on),missing='配送账期没有可用费率')


@post('/freight/rates')
def issue(ctx):
    carrier,starts=ctx.fields('carrier_id','starts')
    company=fleet.company(ctx,carrier)
    values={'trip_fee':0,'stop_fee':0,'distance_fee':0,'tonne_fee':0,'temperature_fee':0,
            'minimum':0,'return_bp':5000,'redelivery_bp':7500,'late_credit':0}
    key=ctx.serial('RC')
    values.update({key:int(ctx.data[key]) for key in values if key in ctx.data})
    ctx.db.execute(
        '''INSERT INTO delivery_permit(id,carrier_id,store_id,starts,ends,currency,trip_fee,
           stop_fee,distance_fee,tonne_fee,temperature_fee,minimum,return_bp,redelivery_bp,late_credit,
           created_at,actor) VALUES(:id,:carrier,:store_id,:starts,:ends,:currency,:trip_fee,:stop_fee,
           :distance_fee,:tonne_fee,:temperature_fee,:minimum,:return_bp,:redelivery_bp,:late_credit,
           :created,:operator)''',
        {**values,'id':key,'carrier':carrier,'store_id':ctx.store_id,'starts':starts,
         'ends':ctx.data.get('ends'),'currency':ctx.store['currency'],'created':ctx.now,
         'operator':ctx.data.get('operator','运配部')})
    return ctx.one('SELECT * FROM delivery_permit WHERE id=?',(key,))


@get('/freight/rates')
def rates(ctx):
    sql='SELECT * FROM delivery_permit WHERE store_id=?'
    args=[ctx.store_id]
    if ctx.data.get('carrier_id'):
        sql+=' AND carrier_id=?'
        args.append(ctx.data['carrier_id'])
    return ctx.page(sql,args,order='starts DESC,id DESC')


def due_on(company,day):
    d=date.fromisoformat(day)
    interval=company['settlement']
    end=calendar.monthrange(d.year,d.month)[1]
    if interval=='旬结':
        return d.replace(day=10 if d.day<=10 else 20 if d.day<=20 else end).isoformat()
    if interval=='月结':
        goal=company.get('cutoff_day') or end
        return d.replace(day=min(goal,end)).isoformat()
    if interval=='周结':
        return (d+timedelta(days=6-d.weekday())).isoformat()
    return day


def rates_for(ctx,trip):
    record=contract(ctx,trip['carrier_id'],trip['day'])
    carrier=fleet.company(ctx,trip['carrier_id'])
    due=due_on(carrier,trip['day'])
    return record,due


def components(ctx,trip,rate):
    rows=[]
    def add(name,basis,units,value,ref=None):
        if value or units:
            rows.append({'item':name,'basis':basis,'units':units,'amount':value,'reference':ref})
    distance=trip['actual_meters'] or trip['planned_meters']
    add('基础班费','趟',1,rate['trip_fee'])
    add('配送里程','米',distance,amount(rate['distance_fee'],distance,1000))
    add('装车重量','克',trip['load_grams'],amount(rate['tonne_fee'],trip['load_grams'],1000000))
    if trip['cold_grams'] or trip['frozen_grams']:
        add('温控附加','趟',1,rate['temperature_fee'])
    for visit in rounds.visits(ctx,trip['id']):
        key=visit['note']
        first_try=ctx.value('SELECT count(*) FROM round_stop WHERE note=?',(key,))==1
        if visit['status']=='exception':
            add('返程交接','站',1,amount(rate['stop_fee'],rate['return_bp'],10000),key)
        elif not first_try:
            add('二次配送','站',1,amount(rate['stop_fee'],rate['redelivery_bp'],10000),key)
        else:
            add('站点交付','站',1,rate['stop_fee'],key)
        if visit['late_minutes']:
            add('迟到扣费','分钟',visit['late_minutes'],-rate['late_credit'],key)
    claims=ctx.rows(
        '''SELECT id,settlement FROM freight_case WHERE round_id=? AND status='closed'
           AND responsibility='承运商' AND settlement>0''',(trip['id'],))
    for case in claims:
        add('货损赔付','笔',1,-case['settlement'],case['id'])
    gross=sum(r['amount'] for r in rows)
    if gross<rate['minimum']:
        add('最低收费补差','趟',1,rate['minimum']-gross)
    return rows


def total(entries):
    gross=sum(max(0,row['amount']) for row in entries)
    reduction=sum(-min(0,row['amount']) for row in entries)
    return {'gross':gross,'reduction':reduction,'net':gross-reduction}


@get('/delivery/rounds/<key>/charges')
def preview(ctx,key):
    trip=rounds.header(ctx,key)
    rate,maturity=rates_for(ctx,trip)
    rows=components(ctx,trip,rate)
    return {
        'round_id':key,'store_id':trip['store_id'],'carrier_id':trip['carrier_id'],
        'permit':rate['id'],'due_on':maturity,'currency':rate['currency'],
        'day':trip['day'],'rows':rows,**total(rows)
    }


@post('/delivery/rounds/<key>/price')
def record(ctx,key):
    trip=rounds.accepting(ctx,key,('returned',))
    report=preview(ctx,key)
    for line in report['rows']:
        ref=ctx.serial('FR')
        ctx.db.execute(
            '''INSERT INTO dispatch_charge(id,round_id,store_id,carrier_id,permit,item,basis,
               units,amount,currency,invoiced,due_on,state,raised_by,reference)
               VALUES(:id,:round_id,:store_id,:carrier_id,:permit,:item,:basis,:units,
               :amount,:currency,:created,:due_on,'ready',:actor,:reference)''',
            {**report,**line,'id':ref,'created':ctx.now,'actor':ctx.data.get('operator','配送核算')})
        line['id']=ref
    ctx.db.execute(
        "UPDATE delivery_round SET state='priced',cost_estimate=?,modified_at=? WHERE id=?",
        (report['net'],ctx.now,key))
    waybills.log(ctx,'billing',trip=key,driver=trip['driver'],
                 details={'net':report['net'],'rate':report['permit']})
    return report


@get('/freight/charges')
def entries(ctx):
    sql='SELECT * FROM dispatch_charge WHERE store_id=?'
    values=[ctx.store_id]
    for k in ('carrier_id','round_id','reference','permit','batch','item','state'):
        if ctx.data.get(k):
            sql+=' AND '+k+'=?'
            values.append(ctx.data[k])
    if ctx.data.get('from'):
        sql+=' AND due_on>=?'
        values.append(ctx.data['from'])
    if ctx.data.get('to'):
        sql+=' AND due_on<=?'
        values.append(ctx.data['to'])
    return ctx.page(sql,values,order='due_on DESC,id DESC')


def unbilled(ctx,carrier,first,last):
    return ctx.rows(
        '''SELECT l.*,r.day,r.manifest FROM dispatch_charge l
           JOIN delivery_round r ON l.round_id=r.id WHERE l.store_id=? AND l.carrier_id=?
           AND l.state='ready' AND r.day BETWEEN ? AND ? ORDER BY l.id''',
        (ctx.store_id,carrier,first,last))


@get('/freight/open')
def open_balances(ctx):
    day=ctx.data.get('date',ctx.today)
    rows=ctx.rows(
        '''SELECT d.carrier_id,c.name,d.currency,d.state,SUM(d.amount) AS net,
                  COUNT(DISTINCT d.round_id) AS trips,COUNT(*) AS entries,
                  SUM(CASE WHEN d.due_on<=? THEN d.amount ELSE 0 END) AS due
             FROM dispatch_charge d JOIN delivery_carrier c ON c.id=d.carrier_id
            WHERE d.store_id=? AND d.state!='paid'
            GROUP BY d.carrier_id,d.state,d.currency ORDER BY c.name,d.state''',(day,ctx.store_id))
    return {'day':day,'rows':rows,'net':sum(r['net'] for r in rows),'due':sum(r['due'] for r in rows)}


@post('/freight/statements')
def draft(ctx):
    carrier,=ctx.fields('carrier_id')
    first=ctx.data.get('from',ctx.today[:8]+'01')
    last=ctx.data.get('to',ctx.today)
    ready=unbilled(ctx,carrier,first,last)
    if not ready:
        raise BusinessError('指定账期没有待结费用')
    sums=total(ready)
    key=ctx.serial('FST')
    ctx.db.execute(
        '''INSERT INTO dispatch_statement(id,store_id,carrier_id,period_from,period_to,currency,
           gross,reduction,net,batch_size,created_at,created_by,status,note)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?, 'draft',?)''',
        (key,ctx.store_id,carrier,first,last,ctx.store['currency'],sums['gross'],sums['reduction'],
         sums['net'],len(ready),ctx.now,ctx.data.get('operator','承运会计'),ctx.data.get('note')))
    ctx.db.executemany(
        "UPDATE dispatch_charge SET state='reserved',batch=? WHERE id=?",
        [(key,row['id']) for row in ready])
    return detail(ctx,key)


def statement(ctx,key):
    return ctx.one('SELECT * FROM dispatch_statement WHERE id=?',(key,),missing='承运结算单不存在')


@get('/freight/statements')
def statements(ctx):
    sql='SELECT * FROM dispatch_statement WHERE store_id=?'
    args=[ctx.store_id]
    for col in ('status','carrier_id'):
        if ctx.data.get(col):
            sql+=' AND '+col+'=?'
            args.append(ctx.data[col])
    return ctx.page(sql,args,order='created_at DESC,id DESC')


@get('/freight/statements/<key>')
def detail(ctx,key):
    head=statement(ctx,key)
    head['carrier']=fleet.company(ctx,head['carrier_id'])
    head['items']=ctx.rows('SELECT * FROM dispatch_charge WHERE batch=? ORDER BY id',(key,))
    head['trips']=len(set(line['round_id'] for line in head['items']))
    return head


@post('/freight/statements/<key>/remove')
def omit(ctx,key):
    row=statement(ctx,key)
    if row['status']!='draft':
        raise BusinessError('请先撤销财务确认')
    trip,reason=ctx.fields('round_id','reason')
    ctx.db.execute(
        "UPDATE dispatch_charge SET batch=NULL,state='ready' WHERE batch=? AND round_id=?",(key,trip))
    remain=ctx.rows('SELECT * FROM dispatch_charge WHERE batch=?',(key,))
    sums=total(remain)
    ctx.db.execute(
        'UPDATE dispatch_statement SET net=?,batch_size=?,note=? WHERE id=?',
        (sums['net'],len(remain),reason,key))
    return detail(ctx,key)


@post('/freight/statements/<key>/confirm')
def confirm(ctx,key):
    doc=statement(ctx,key)
    if doc['status']!='draft':
        raise BusinessError('请先选择未确认单据')
    payable=int(ctx.data.get('approved',doc['net']))
    note=ctx.data.get('note')
    if payable!=doc['net'] and not note:
        raise BusinessError('差额请登记承运人确认意见')
    ctx.db.execute(
        """UPDATE dispatch_statement SET approved=?,status='confirmed',confirmed_at=?,
           confirmed_by=?,note=? WHERE id=?""",(payable,ctx.now,ctx.data.get('operator','主管会计'),note,key))
    ctx.db.execute("UPDATE dispatch_charge SET state='confirmed' WHERE batch=?",(key,))
    return detail(ctx,key)


@post('/freight/statements/<key>/post')
def payable(ctx,key):
    doc=statement(ctx,key)
    if doc['status']!='confirmed':
        raise BusinessError('请先确认承运对账单')
    journal.ensure_open(ctx,ctx.today)
    amount=doc['approved'] or doc['net']
    voucher=journal.Voucher('freight',key,'配送服务费',origin='delivery')
    voucher.line('6402',amount,dimension=ctx.store_id,counterpart=doc['carrier_id'])
    voucher.line('2202',-amount,dimension=ctx.store_id,counterpart=doc['carrier_id'])
    number=voucher.post(ctx)
    ctx.db.execute(
        "UPDATE dispatch_statement SET status='posted',posted_at=?,voucher=? WHERE id=?",
        (ctx.now,number,key))
    ctx.db.execute("UPDATE dispatch_charge SET state='payable' WHERE batch=?",(key,))
    return detail(ctx,key)


@post('/freight/statements/<key>/pay')
def pay(ctx,key):
    doc=statement(ctx,key)
    if doc['status']!='posted':
        raise BusinessError('请先登记应付')
    journal.ensure_open(ctx,ctx.today)
    amount=doc['approved']
    payment=journal.Voucher('transport-payment',key,'支付承运商',origin='delivery')
    payment.line('2202',amount,counterpart=doc['carrier_id'])
    payment.line('1002',-amount,counterpart=doc['carrier_id'])
    ref=payment.post(ctx)
    ctx.db.execute("UPDATE dispatch_statement SET status='paid' WHERE id=?",(key,))
    ctx.db.execute("UPDATE dispatch_charge SET state='paid' WHERE batch=?",(key,))
    return {'statement':detail(ctx,key),'payment':ref,'paid':amount}
