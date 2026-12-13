"""跨区收单对账。按商户合同及币种生成渠道结算申请，银行回执单独保留。"""

from __future__ import annotations

from collections import defaultdict
from datetime import date,timedelta
from io import StringIO
import csv

from foundation import forex
from infrastructure.runtime import BusinessError
from infrastructure.transport import get,post
from services.international import rates,calendar
from services.finance import journal
from services.finance.accounts import TENDER_ACCOUNTS


def route(ctx,key):
    return ctx.one('SELECT * FROM fx_route WHERE id=?',(key,),missing='商户合同未登记')


def statement(ctx,key,*states):
    row=ctx.one('SELECT * FROM fx_clear WHERE id=?',(key,),missing='未找到外币清算单')
    if states and row['state'] not in states:
        raise BusinessError('请核对清算单办理状态')
    return row


def price_terms(ctx,form):
    return {
        'fee_bp':int(form.get('fee_bp',40)),'fixed':int(form.get('fixed',0)),
        'minimum':int(form.get('minimum',0)),'maximum':int(form.get('maximum',0)),
        'refund_bp':int(form.get('refund_bp',10000)),
        'interval':int(form.get('interval',2)),'calendar':form.get('calendar',ctx.store['region'])
    }


@get('/money/contracts')
def contracts(ctx):
    sql='SELECT * FROM fx_route WHERE store_id=?'
    params=[ctx.store_id]
    for field in ('currency','method','code','provider','contract','bank','enabled'):
        if ctx.data.get(field) is not None:
            sql+=' AND '+field+'=?'
            params.append(ctx.data[field])
    if ctx.data.get('on'):
        sql+=' AND enabled AND starts<=? AND (until IS NULL OR until>=?)'
        params.extend([ctx.data['on']]*2)
    return ctx.page(sql,params,order='starts DESC,id DESC')


@post('/money/contracts')
def register(ctx):
    provider,code,bank,currency=ctx.fields('provider','code','bank','currency')
    key=ctx.serial('IR')
    body={
        **price_terms(ctx,ctx.data),'id':key,'store_id':ctx.store_id,'provider':provider,
        'code':code,'currency':rates.notation(currency),'bank':bank,'method':ctx.data.get('method','card'),
        'contract':ctx.data.get('contract',key),'starts':ctx.data.get('starts',ctx.today),
        'until':ctx.data.get('until'),'updated':ctx.now,'author':rates.user(ctx)
    }
    ctx.db.execute(
        '''INSERT INTO fx_route(id,store_id,provider,contract,code,bank,currency,method,
           fee_bp,minimum,maximum,fixed,refund_bp,interval,calendar,starts,until,updated,author)
           VALUES(:id,:store_id,:provider,:contract,:code,:bank,:currency,:method,:fee_bp,
           :minimum,:maximum,:fixed,:refund_bp,:interval,:calendar,:starts,:until,:updated,:author)''',body)
    rates.note(ctx,'contract',key,'register',data=body)
    return route(ctx,key)


@post('/money/contracts/<key>/end')
def terminate(ctx,key):
    reason,=ctx.fields('reason')
    row=route(ctx,key)
    end=ctx.data.get('until',ctx.today)
    ctx.db.execute('UPDATE fx_route SET until=?,enabled=0,updated=? WHERE id=?',(end,ctx.now,key))
    rates.note(ctx,'contract',key,'stop',reason,{'before':row['until'],'until':end})
    return route(ctx,key)


@post('/money/contracts/<key>/renew')
def renew(ctx,key):
    row=route(ctx,key)
    start,=ctx.fields('starts')
    original=ctx.data
    last=(date.fromisoformat(start)-timedelta(days=1)).isoformat()
    ctx.db.execute('UPDATE fx_route SET until=?,updated=? WHERE id=?',(last,ctx.now,key))
    try:
        ctx.data={**row,'until':None,**original}
        current=register(ctx)
    finally:
        ctx.data=original
    rates.note(ctx,'contract',key,'renew',ctx.data.get('reason'),{'new':current['id'],'end':last})
    return current


@post('/money/contracts/<key>/estimate')
def estimate(ctx,key):
    contract=route(ctx,key)
    n,=ctx.fields('amount')
    terms=rates.pair_rates(ctx,{'source':contract['currency'],'side':'buy','date':ctx.data.get('date',ctx.today)})
    quote=forex.fee_quote(
        int(n),contract['currency'],ctx.store['currency'],terms['source_rate'],terms['target_rate'],
        fee_bp=contract['fee_bp'],fixed=contract['fixed'],minimum=contract['minimum'],maximum=contract['maximum'],
        refund=bool(ctx.data.get('refund')),recovery_bp=contract['refund_bp'])
    date_info=calendar.due(ctx,ctx.data.get('at',ctx.now),ctx.store['region'],contract['calendar'],contract['interval'])
    return {'contract':contract,'rate':terms,'settlement':quote,'payment':date_info}


def outside(ctx,contract,first,last):
    raw=ctx.rows(
        """SELECT p.*,s.ticket_id,s.kind,s.business_day,s.moment,s.store_id FROM fx_payment p
           JOIN fx_slip s ON s.id=p.slip WHERE s.store_id=? AND p.provider=? AND p.method=?
           AND p.currency=? AND s.business_day BETWEEN ? AND ? AND p.state='open'
           ORDER BY s.business_day,s.id,p.position""",
        (ctx.store_id,contract['provider'],contract['method'],contract['currency'],first,last))
    result=[]
    for item in raw:
        factor=1 if item['kind']=='sale' else -1
        result.append({
            'payment':item['id'],'slip':item['slip'],'ticket_id':item['ticket_id'],'kind':item['kind'],
            'day':item['business_day'],'currency':item['currency'],'amount':factor*item['amount'],
            'booked':factor*item['booked'],'fee':factor*item['bank_fee'],'ref':item['pay_ref'],
            'estimated':factor*item['net'],'rate':item['rate']
        })
    return result


@get('/money/open-payments')
def movements(ctx):
    first=ctx.data.get('from',ctx.today[:7]+'-01')
    last=ctx.data.get('to',ctx.today)
    contracts=ctx.rows('SELECT * FROM fx_route WHERE store_id=? AND starts<=? ORDER BY provider,starts DESC',
                       (ctx.store_id,last))
    result=[]
    for contract in contracts:
        if ctx.data.get('route') and ctx.data['route']!=contract['id']:
            continue
        rows=outside(ctx,contract,first,last)
        if not rows:
            continue
        result.append({
            'route':contract['id'],'provider':contract['provider'],'code':contract['code'],
            'currency':contract['currency'],'payments':sum(r['amount'] for r in rows),
            'count':len(rows),'booked':sum(r['booked'] for r in rows),
            'fees':sum(r['fee'] for r in rows),'expected':sum(r['estimated'] for r in rows)
        })
    return {'from':first,'to':last,'rows':result,'unsettled':sum(r['booked'] for r in result)}


@post('/money/clearing/preview')
def simulate(ctx):
    key,=ctx.fields('route')
    contract=route(ctx,key)
    first=ctx.data.get('from',ctx.today[:7]+'-01')
    last=ctx.data.get('to',ctx.today)
    rows=outside(ctx,contract,first,last)
    wanted=ctx.data.get('payments')
    if wanted:
        rows=[r for r in rows if r['payment'] in wanted]
    schedule=calendar.due(ctx,ctx.now,ctx.store['region'],contract['calendar'],contract['interval'])
    return {
        'store_id':ctx.store_id,'provider':contract['provider'],'merchant':contract['code'],'route':key,
        'start_day':first,'end_day':last,'currency':contract['currency'],'domestic':ctx.store['currency'],
        'payments':sum(r['kind']=='sale' for r in rows),'reversals':sum(r['kind']=='refund' for r in rows),
        'foreign_net':sum(r['amount'] for r in rows),'local_net':sum(r['booked'] for r in rows),
        'charges':sum(r['fee'] for r in rows),'payable':sum(r['estimated'] for r in rows),
        'expected':schedule['due'],'schedule':schedule,'lines':rows
    }


@post('/money/clearing')
def submit(ctx):
    data=simulate(ctx)
    if not data['lines']:
        raise BusinessError('本期没有可清算的外币收单记录')
    key=ctx.serial('FCL')
    ctx.db.execute(
        """INSERT INTO fx_clear(id,store_id,provider,route,merchant,start_day,end_day,currency,domestic,
           payments,reversals,foreign_net,charges,local_net,payable,expected,state,posted,by_user)
           VALUES(:id,:store_id,:provider,:route,:merchant,:start_day,:end_day,:currency,:domestic,
           :payments,:reversals,:foreign_net,:charges,:local_net,:payable,:expected,'prepared',:posted,:author)""",
        {**data,'id':key,'posted':ctx.now,'author':rates.user(ctx)})
    ctx.db.executemany(
        """INSERT INTO fx_clear_line(batch,payment,slip,day,currency,amount,booked,estimated,fee,bank_ref,state)
           VALUES(:id,:payment,:slip,:day,:currency,:amount,:booked,:estimated,:fee,:ref,'open')""",
        ({**r,'id':key} for r in data['lines']))
    ctx.db.executemany(
        "UPDATE fx_payment SET state='pending',clearance=? WHERE id=?",
        ((key,r['payment']) for r in data['lines']))
    rates.note(ctx,'clearing',key,'submit',data={'payable':data['payable'],'expected':data['expected']})
    return detail(ctx,key)
@get('/money/clearing')
def settlements(ctx):
    sql='SELECT * FROM fx_clear WHERE store_id=?'
    args=[ctx.store_id]
    for col in ('state','route','provider','merchant','currency','expected','reference'):
        if ctx.data.get(col):
            sql+=' AND '+col+'=?'
            args.append(ctx.data[col])
    return ctx.page(sql,args,order='posted DESC,id DESC')


@get('/money/clearing/<key>')
def detail(ctx,key):
    doc=statement(ctx,key)
    doc['lines']=ctx.rows('SELECT * FROM fx_clear_line WHERE batch=? ORDER BY day,payment',(key,))
    doc['issues']=sum(row['state']=='mismatch' for row in doc['lines'])
    doc['waiting']=sum(row['state']=='open' for row in doc['lines'])
    doc['bank_net']=sum((r['bank_amount'] or 0)-(r['fee_claimed'] or 0) for r in doc['lines'])
    doc['history']=ctx.rows("SELECT * FROM fx_log WHERE entity='clearing' AND ref=? ORDER BY seq",(key,))
    doc['contract']=route(ctx,doc['route'])
    return doc


@get('/money/clearing/<key>/file')
def bank_export(ctx,key):
    doc=detail(ctx,key)
    output=StringIO()
    writer=csv.writer(output)
    writer.writerow(['商户号','批次','收单号','渠道参考号','交易日','币种','原币','本币','手续费','净额'])
    for row in doc['lines']:
        writer.writerow([doc['merchant'],key,row['payment'],row['bank_ref'],row['day'],row['currency'],
                         row['amount'],row['booked'],row['fee'],row['estimated']])
    return {'text':output.getvalue(),'name':key+'.csv','rows':len(doc['lines']),'merchant':doc['merchant']}


def import_rows(form):
    if form.get('lines'):
        return form['lines']
    if not form.get('text'):
        raise BusinessError('请选择渠道回执')
    stream=StringIO(form['text'].lstrip('\ufeff'))
    rows=[]
    for line in csv.DictReader(stream):
        rows.append({
            'payment':line.get('收单号'),'reference':line.get('渠道参考号'),
            'booked':int(line['本币']),'fee':int(line['手续费']),'day':line.get('交易日')
        })
    return rows


@post('/money/clearing/<key>/receive')
def reconcile(ctx,key):
    statement(ctx,key,'prepared','checking')
    items=detail(ctx,key)['lines']
    by_key={r['payment']:r for r in items}
    by_reference={r['bank_ref']:r for r in items if r['bank_ref']}
    unmatched=[]
    loaded=[]
    for record in import_rows(ctx.data):
        candidate=by_key.get(record.get('payment')) or by_reference.get(record.get('reference'))
        if not candidate:
            unmatched.append(record)
            continue
        posted=int(record['booked'])
        fee=int(record.get('fee',0))
        claims=[]
        if posted!=candidate['booked']:
            claims.append('收单金额')
        if fee!=candidate['fee']:
            claims.append('手续费')
        if record.get('day') and record['day']!=candidate['day']:
            claims.append('交易日')
        state='mismatch' if claims else 'matched'
        ctx.db.execute(
            """UPDATE fx_clear_line SET imported=?,bank_amount=?,fee_claimed=?,issue=?,state=?,
               bank_ref=COALESCE(?,bank_ref) WHERE batch=? AND payment=?""",
            (ctx.now,posted,fee,','.join(claims),state,record.get('reference'),key,candidate['payment']))
        loaded.append(candidate['payment'])
    ctx.db.execute("UPDATE fx_clear SET state='checking',revision=revision+1 WHERE id=?",(key,))
    rates.note(ctx,'clearing',key,'import',data={'accepted':len(loaded),'missing':len(unmatched)})
    return {**detail(ctx,key),'matched':loaded,'unmatched':unmatched}


@post('/money/clearing/<key>/resolve')
def resolve(ctx,key):
    statement(ctx,key,'checking')
    ref,action,reason=ctx.fields('payment','action','reason')
    row=ctx.one('SELECT * FROM fx_clear_line WHERE batch=? AND payment=?',(key,ref),missing='请核对收款记录')
    if action=='internal':
        accepted=row['booked']
        fee=row['fee']
    elif action=='provider':
        accepted=row['bank_amount']
        fee=row['fee_claimed']
    elif action=='negotiated':
        accepted,fee=ctx.fields('booked','fee')
    else:
        raise BusinessError('请选择柜台数、机构数或双方协商数')
    ctx.db.execute(
        """UPDATE fx_clear_line SET state='resolved',bank_amount=?,fee_claimed=?,note=?
           WHERE batch=? AND payment=?""",(accepted,fee,reason,key,ref))
    rates.note(ctx,'clearing',key,'resolve',reason,{'payment':ref,'approach':action})
    return detail(ctx,key)


@post('/money/clearing/<key>/confirm')
def approve(ctx,key):
    statement(ctx,key,'checking')
    doc=detail(ctx,key)
    if doc['issues'] or doc['waiting']:
        raise BusinessError('请先确认差异及未到账回执')
    fee=sum(row['fee_claimed'] for row in doc['lines'])
    ctx.db.execute(
        """UPDATE fx_clear SET state='confirmed',fees=?,received=?,confirmed=?,explanation=? WHERE id=?""",
        (fee,doc['bank_net'],ctx.now,ctx.data.get('note'),key))
    rates.note(ctx,'clearing',key,'confirm',ctx.data.get('note'),{'net':doc['bank_net'],'fee':fee})
    return detail(ctx,key)


@post('/money/clearing/<key>/post')
def pay(ctx,key):
    data=statement(ctx,key,'confirmed')
    ref,=ctx.fields('reference')
    received=int(ctx.data.get('received',data['received']))
    difference=data['local_net']-data['fees']-received
    if difference and not ctx.data.get('reason'):
        raise BusinessError('请登记入账差额原因')
    contract=route(ctx,data['route'])
    tender=TENDER_ACCOUNTS[contract['method']]
    voucher=journal.Voucher('fx-bank',key,'外币收单结算',rates.user(ctx),origin='exchange')
    voucher.line('1002',received,'渠道实际到账',data['merchant'],contract['bank'])
    voucher.line('6603',data['fees'],'手续费',data['merchant'],data['provider'])
    voucher.line('6101',difference,'差额调整',data['merchant'],data['provider'])
    voucher.line(tender,-data['local_net'],'清算冲回',data['merchant'],data['provider'])
    posted=voucher.post(ctx)
    ctx.db.execute(
        """UPDATE fx_clear SET state='settled',received=?,reference=?,settled_at=?,journal=?
           WHERE id=?""",(received,ref,ctx.now,posted,key))
    ctx.db.execute("UPDATE fx_payment SET state='settled' WHERE clearance=?",(key,))
    rates.note(ctx,'clearing',key,'settled',ctx.data.get('reason'),{'received':received,'voucher':posted})
    return detail(ctx,key)


@post('/money/clearing/<key>/void')
def void(ctx,key):
    statement(ctx,key,'prepared','checking','confirmed')
    reason,=ctx.fields('reason')
    ctx.db.execute("UPDATE fx_payment SET state='open',clearance=NULL WHERE clearance=?",(key,))
    ctx.db.execute("UPDATE fx_clear SET state='void',explanation=? WHERE id=?",(reason,key))
    rates.note(ctx,'clearing',key,'void',reason)
    return detail(ctx,key)
