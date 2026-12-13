"""多币种营业台。小票和收单单据均按本店币种入账，分格钱包点收原币。"""

from __future__ import annotations

from collections import Counter
from datetime import datetime
from decimal import Decimal
from foundation import cash_fx, forex
from infrastructure.runtime import BusinessError
from infrastructure.transport import get,post
from services.commerce.baskets import application
from services.international import rates, drawer, promises
from services.retail import counter,trade
from services.orders import returns
from services.finance import journal


def route(ctx,form):
    provider=form.get('provider')
    if provider:
        row=ctx.one(
            """SELECT * FROM fx_route WHERE store_id=? AND provider=? AND currency=? AND enabled
               AND starts<=? AND (until IS NULL OR until>=?) ORDER BY starts DESC,id DESC LIMIT 1""",
            (ctx.store_id,provider,form['currency'],ctx.today,ctx.today),missing='收款渠道未签约')
        return row
    return {}


def conversion(ctx,form,payment):
    source=rates.notation(payment['currency'])
    target=ctx.store['currency']
    if target==source:
        raise BusinessError('本币请直接登记 payments')
    n=int(payment['amount'])
    if n<=0:
        raise BusinessError('请填写实际外币收取金额')
    method=payment.get('method','cash')
    if method not in ('cash','card','wallet'):
        raise BusinessError('外币收单仅支持现钞、银行卡和手机钱包')
    receipt=route(ctx,payment)
    lock_id=payment.get('lock_id')
    card=payment.get('publication') or form.get('publication')
    if lock_id:
        terms=promises.choose(ctx,lock_id)
        if source!=terms['source'] or target!=terms['target']:
            raise BusinessError('锁价币种不符')
        if terms['state']!='open' or n>terms['amount']-terms['spent']:
            raise BusinessError('剩余锁价额度不足')
        mid=terms['mid_rate']
    else:
        opts={'source':source,'target':target,'date':ctx.today,'publication':card,
              'side':'buy','stream':'retail'}
        terms=promises.select_quote(ctx,opts)
        mid=terms['rate']
    fees=forex.fee_quote(
        n,source,target,terms['source_rate'],terms['target_rate'],
        fee_bp=int(receipt.get('fee_bp',0)),minimum=int(receipt.get('minimum',0)),
        maximum=int(receipt.get('maximum',0)),fixed=int(receipt.get('fixed',0)))
    return {
        'method':method,'currency':source,'target':target,'amount':n,'booked':fees['booked'],
        'rate':mid,'left_rate':terms['source_rate'],'right_rate':terms['target_rate'],
        'bank_fee':fees['fee'],'net':fees['credited'],'provider':payment.get('provider'),
        'pay_ref':payment.get('reference'),'lock_id':lock_id,'quotation':card or terms['source_ref'],
        'drawer':None,'original':None
    }


@post('/money/preview')
def preview(ctx):
    provided,=ctx.fields('foreign')
    sale=trade.quote(ctx)
    rows=[conversion(ctx,ctx.data,row) for row in provided]
    local=ctx.data.get('payments') or []
    local_amount=sum(int(row['amount']) for row in local)
    converted=sum(x['booked'] for x in rows)
    change=converted+local_amount-sale['net']
    return {
        'sale':sale,'currency':ctx.store['currency'],'foreign':rows,'payments':local,
        'foreign_total':converted,'domestic':local_amount,'change':max(0,change),'missing':max(0,-change),
        'fee':sum(r['bank_fee'] for r in rows),'due':sale['net'],'paid':local_amount+converted
    }


def identifier(ctx,key):
    return ctx.one('SELECT * FROM fx_slip WHERE id=?',(key,),missing='没有这张外币收款联')


def payment(ctx,key):
    return ctx.one('SELECT * FROM fx_payment WHERE id=?',(key,),missing='没有这张外币付款明细')


def record(ctx,slip,rows):
    ctx.db.execute(
        '''INSERT INTO fx_slip(id,store_id,business_day,ticket_id,kind,currency,operator,shift_id,total,
           foreign_total,domestic,change,fee,source_ref,state,moment,voucher,comments)
           VALUES(:id,:store_id,:business_day,:ticket_id,:kind,:currency,:operator,:shift_id,:total,
           :foreign_total,:domestic,:change,:fee,:source_ref,:state,:moment,:voucher,:comments)''',slip)
    ctx.db.executemany(
        '''INSERT INTO fx_payment(id,slip,position,method,drawer,currency,amount,booked,rate,
           left_rate,right_rate,bank_fee,net,pay_ref,provider,state,lock_id,quotation,original)
           VALUES(:id,:slip,:position,:method,:drawer,:currency,:amount,:booked,:rate,:left_rate,
           :right_rate,:bank_fee,:net,:pay_ref,:provider,:state,:lock_id,:quotation,:original)''',
        ({**row,'slip':slip['id'],'position':pos,'state':'open' if row['provider'] else 'settled'}
         for pos,row in enumerate(rows,1)))
    rates.note(ctx,'money',slip['id'],slip['kind'],slip['comments'],
               {'receipt':slip['ticket_id'],'amount':slip['total']})


def adjust_drawer(ctx,shift,cash,ref,who):
    if not cash:
        return None
    ctx.db.execute(
        'UPDATE till.shift SET expected_cash=expected_cash-? WHERE id=?',(cash,shift))
    voucher=journal.Voucher('foreign-cash',ref,'外币分格调账',who,origin='exchange')
    voucher.line('1003',cash,'外币现钞入格',shift)
    voucher.line('1001',-cash,'冲回本币现金',shift)
    return voucher.post(ctx)


@post('/money/checkout')
def accept(ctx):
    shift=counter.require_shift(ctx)
    proposal=preview(ctx)
    if proposal['missing']:
        raise BusinessError('外币兑换后还有未结金额')
    local=list(proposal['payments'])
    key=ctx.serial('FS')
    cash=0
    for row in proposal['foreign']:
        row['id']=ctx.serial('FP')
        if row['method']=='cash':
            cell=drawer.opened(ctx,row['currency'])
            row['drawer']=cell['id']
            cash+=row['booked']
        local.append({'method':row['method'],'amount':row['booked'],'reference':row['id']})
        if row['lock_id']:
            promises.allocate(ctx,row['lock_id'],key,row['amount'],'收银台提用')
    with application(ctx,{**ctx.data,'payments':local}):
        ticket=trade.sell(ctx)
    for row in proposal['foreign']:
        if row['drawer']:
            drawer.movement(ctx,row['drawer'],key,'sale',row['amount'],ticket['id'])
    slip={
        'id':key,'ticket_id':ticket['id'],'kind':'sale','business_day':ctx.today,'moment':ctx.now,
        'operator':ticket['operator'],'store_id':ctx.store_id,'shift_id':shift['id'],'currency':ticket['currency'],
        'total':ticket['net'],'foreign_total':proposal['foreign_total'],'change':ticket['change'],
        'domestic':proposal['domestic'],'fee':proposal['fee'],'source_ref':None,'state':'paid',
        'voucher':adjust_drawer(ctx,shift['id'],cash,key,ticket['operator']),'comments':ctx.data.get('note')
    }
    record(ctx,slip,proposal['foreign'])
    return {**read(ctx,key),'ticket':ticket}


@get('/money/slips')
def index(ctx):
    query='SELECT * FROM fx_slip WHERE store_id=?'
    params=[ctx.store_id]
    for field in ('kind','state','ticket_id','business_day','shift_id','operator','source_ref'):
        if ctx.data.get(field):
            query+=' AND '+field+'=?'
            params.append(ctx.data[field])
    if ctx.data.get('currency'):
        query+=' AND EXISTS(SELECT 1 FROM fx_payment p WHERE p.slip=fx_slip.id AND currency=?)'
        params.append(ctx.data['currency'])
    if ctx.data.get('from'):
        query+=' AND business_day>=?'
        params.append(ctx.data['from'])
    if ctx.data.get('to'):
        query+=' AND business_day<=?'
        params.append(ctx.data['to'])
    return ctx.page(query,params,order='moment DESC,id DESC')


@get('/money/slips/<key>')
def read(ctx,key):
    slip=identifier(ctx,key)
    slip['foreign']=ctx.rows('SELECT * FROM fx_payment WHERE slip=? ORDER BY position',(key,))
    slip['reversals']=ctx.rows('SELECT * FROM fx_slip WHERE source_ref=? ORDER BY moment,id',(key,))
    slip['collected']=slip['total']-sum(r['total'] for r in slip['reversals'])
    return slip


@get('/money/slips/<key>/print')
def printout(ctx,key):
    row=read(ctx,key)
    title='外币收款附联' if row['kind']=='sale' else '外币退回附联'
    currency=row['currency']
    printed=[ctx.site.stores[row['store_id']]['name'],title+'  '+key,'门店凭据 '+row['ticket_id'],row['moment']]
    for p in row['foreign']:
        printed.extend([
            trade.ACCEPTED[p['method']]+'  '+forex.money(p['amount'],p['currency']),
            '兑换率 '+p['rate']+'  折合 '+forex.money(p['booked'],currency),
            '收单号 '+(p['pay_ref'] or p['id'])
        ])
    printed.extend([
        '本币 '+forex.money(row['domestic'],currency),
        '找零 '+forex.money(row['change'],currency),
        '合计 '+forex.money(row['total'],currency),
        '柜员 '+row['operator']
    ])
    return {'id':key,'text':'\n'.join(printed)}
def distribution(ctx,sale,preview):
    available={p['id']:p for p in sale['foreign']}
    local=[]
    split=[]
    for t in preview['payments']:
        original=available.get(t.get('reference'))
        if not original:
            local.append(t)
            continue
        n=t['amount']
        paid=original['amount']
        price=original['booked']
        credit=cash_fx.credit_piece(
            paid,price,n,original['bank_fee'],original['credited'],original['paid_back'],original['fee_back'])
        split.append({
            'method':original['method'],'currency':original['currency'],'target':sale['currency'],
            'amount':credit['receive'],'booked':n,'rate':original['rate'],'left_rate':original['left_rate'],
            'right_rate':original['right_rate'],'bank_fee':credit['fee'],'net':n-credit['fee'],
            'pay_ref':original['pay_ref'],'provider':original['provider'],'lock_id':original['lock_id'],
            'quotation':original['quotation'],'original':original['id'],'drawer':None
        })
    return {
        'foreign':split,'domestic':sum(p['amount'] for p in local),'local':local,
        'foreign_total':sum(p['booked'] for p in split),'fee':sum(p['bank_fee'] for p in split),
        'sale':sale['id'],'refund':preview
    }


@post('/money/slips/<key>/estimate')
def estimate(ctx,key):
    sale=read(ctx,key)
    if sale['kind']!='sale':
        raise BusinessError('请从原销售附联发起退款')
    return distribution(ctx,sale,returns.prepare(ctx,sale['ticket_id'],{**ctx.data,'method':'original'}))


def payout(ctx,original,refund):
    proposal=distribution(ctx,original,refund)
    key=ctx.serial('FS')
    cash=0
    for row in proposal['foreign']:
        row['id']=ctx.serial('FP')
        if row['method']=='cash':
            box=drawer.opened(ctx,row['currency'])
            row['drawer']=box['id']
            drawer.movement(ctx,box['id'],key,'refund',-row['amount'],refund['id'])
            cash+=row['booked']
        ctx.db.execute(
            """UPDATE fx_payment SET paid_back=paid_back+?,credited=credited+?,fee_back=fee_back+?
               WHERE id=?""",(row['amount'],row['booked'],row['bank_fee'],row['original']))
    journal_id=adjust_drawer(ctx,refund['shift_id'],-cash,key,refund['operator'])
    slip={
        'id':key,'ticket_id':refund['id'],'kind':'refund','business_day':ctx.today,'moment':ctx.now,
        'operator':refund['operator'],'store_id':ctx.store_id,'shift_id':refund['shift_id'],
        'currency':refund['currency'],'total':refund['amount'],'foreign_total':proposal['foreign_total'],
        'change':0,'domestic':proposal['domestic'],'fee':proposal['fee'],'source_ref':original['id'],
        'state':'paid','voucher':journal_id,'comments':refund['reason']
    }
    record(ctx,slip,proposal['foreign'])
    if not refund['remaining']:
        ctx.db.execute("UPDATE fx_slip SET state='refunded' WHERE id=?",(original['id'],))
    return read(ctx,key)


@post('/money/slips/<key>/refund')
def refund(ctx,key):
    original=read(ctx,key)
    if original['kind']!='sale':
        raise BusinessError('请提供外币销售附联')
    refund=returns.process(ctx,original['ticket_id'],{**ctx.data,'method':'original'})
    paid=payout(ctx,original,refund)
    return {**paid,'receipt':refund}


@get('/money/day')
def summary(ctx):
    day=ctx.data.get('date',ctx.today)
    rows=ctx.rows(
        """SELECT p.method,p.currency,s.kind,SUM(p.amount) amount,SUM(p.booked) booked,
           SUM(p.bank_fee) fee,COUNT(*) transactions
           FROM fx_payment p JOIN fx_slip s ON p.slip=s.id WHERE s.business_day=? AND s.store_id=?
           GROUP BY p.method,p.currency,s.kind ORDER BY p.currency,p.method,s.kind""",(day,ctx.store_id))
    by_currency={}
    for row in rows:
        code=row['currency']
        entry=by_currency.setdefault(code,{
            'currency':code,'receipts':0,'payments':0,'booked':0,'fee':0,'transactions':0})
        direction=1 if row['kind']=='sale' else -1
        entry['receipts' if direction==1 else 'payments']+=row['amount']
        entry['booked']+=row['booked']*direction
        entry['fee']+=row['fee']*direction
        entry['transactions']+=row['transactions']
    for code,entry in by_currency.items():
        entry['net']=entry['receipts']-entry['payments']
        live=rates.quote(ctx,{'source':code,'amount':entry['net'],'date':day})
        entry['revalued']=live['booked']
        entry['difference']=entry['revalued']-entry['booked']
    return {
        'date':day,'store_id':ctx.store_id,'currency':ctx.store['currency'],'channels':rows,
        'currencies':list(by_currency.values()),'booked':sum(r['booked'] for r in by_currency.values()),
        'fees':sum(r['fee'] for r in by_currency.values())
    }


@get('/money/foreign-turnover')
def analysis(ctx):
    first=ctx.data.get('from',ctx.today[:7]+'-01')
    end=ctx.data.get('to',ctx.today)
    rows=ctx.rows(
        """SELECT s.business_day day,s.kind,p.currency,p.amount,p.booked,p.method,s.operator,
                  p.bank_fee,p.rate,s.id,s.source_ref FROM fx_slip s JOIN fx_payment p ON p.slip=s.id
           WHERE s.store_id=? AND s.business_day BETWEEN ? AND ? ORDER BY day,s.id,p.position""",
        (ctx.store_id,first,end))
    groups={}
    receipts=set()
    periods={}
    for row in rows:
        key=row['currency']
        day=row['day']
        if ctx.data.get('currency') and ctx.data['currency']!=key:
            continue
        totals=groups.setdefault(key,Counter())
        line=periods.setdefault(day,Counter())
        factor=1 if row['kind']=='sale' else -1
        totals['foreign']+=factor*row['amount']
        for values in (totals,line):
            values['booked']+=factor*row['booked']
            values['fees']+=factor*row['bank_fee']
            values['credits' if factor==-1 else 'charged']+=row['booked']
            if row['id'] not in receipts:
                values['count']+=1
        receipts.add(row['id'])
    return {
        'store_id':ctx.store_id,'from':first,'to':end,'currency':ctx.store['currency'],
        'days':[{'day':day,**values} for day,values in periods.items()],
        'currencies':[{'currency':key,**values} for key,values in groups.items()],
        'booked':sum(v['booked'] for v in periods.values()),'receipts':len(receipts)
    }
