"""现金室签收外币封袋、编制缴款清单，到账后核算汇兑损益。"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime,date
from decimal import Decimal

from foundation import forex, cash_fx
from infrastructure.runtime import BusinessError
from infrastructure.transport import get,post
from infrastructure.regional import office
from services.international import rates,drawer,calendar
from services.finance import journal


def pouch(ctx,key,*states):
    row=ctx.one('SELECT * FROM fx_pouch WHERE id=?',(key,),missing='没有此封袋记录')
    if states and row['state'] not in states:
        raise BusinessError('封袋已经完成交接或进入缴存流程')
    return row


@get('/money/pouches')
def pending(ctx):
    sql='SELECT * FROM fx_pouch WHERE store_id=?'
    args=[ctx.store_id]
    for field in ('state','day','currency','drawer','batch','handler'):
        if ctx.data.get(field):
            sql+=' AND '+field+'=?'
            args.append(ctx.data[field])
    if ctx.data.get('available'):
        sql+=" AND state='received' AND actual>transferred"
    return ctx.page(sql,args,order='day DESC,sealed DESC,id DESC')


@get('/money/pouches/<key>')
def read(ctx,key):
    row=pouch(ctx,key)
    row['difference']=(row['actual']-row['pledged']) if row['actual'] is not None else None
    row['available']=(row['actual'] or 0)-row['transferred']
    row['drawer_note']=drawer.detail(ctx,row['drawer'])
    row['applications']=ctx.rows(
        """SELECT p.*,m.day submitted,m.bank,m.state,m.settlement_ref FROM fx_origin p
           JOIN fx_remit m ON p.settlement=m.id WHERE p.ref=? AND p.kind='pouch' ORDER BY m.created""",(key,))
    row['history']=ctx.rows("SELECT * FROM fx_log WHERE ref=? AND entity='pouch' ORDER BY seq",(key,))
    return row


@post('/money/pouches/<key>/receive')
def receive(ctx,key):
    row=pouch(ctx,key,'sealed','recount')
    if 'amount' in ctx.data or 'notes' in ctx.data:
        lines,n=drawer.bill_count(ctx.data)
    else:
        lines,n=[],row['pledged']
    status='received' if n==row['pledged'] else 'recount'
    ctx.db.execute(
        'UPDATE fx_pouch SET actual=?,received=?,received_by=?,state=?,note=? WHERE id=?',
        (n,ctx.now,rates.user(ctx),status,ctx.data.get('note'),key))
    drawer.notes(ctx,row['drawer'],'receipt',lines)
    rates.note(ctx,'pouch',key,'receive',ctx.data.get('note'),{'actual':n,'pledged':row['pledged']})
    return read(ctx,key)


@post('/money/pouches/<key>/confirm')
def accept(ctx,key):
    row=pouch(ctx,key,'recount')
    reason,=ctx.fields('reason')
    diff=row['actual']-row['pledged']
    quote=rates.quote(ctx,{'source':row['currency'],'amount':abs(diff)})
    booked=quote['booked'] if diff>=0 else -quote['booked']
    voucher=journal.Voucher('foreign-variance',key,reason,rates.user(ctx),origin='exchange')
    voucher.line('1003',booked,'现金室实收差异',row['currency'])
    voucher.line('6302' if diff>=0 else '6711',-booked,'收银交接长短款',row['drawer'])
    posting=voucher.post(ctx)
    ctx.db.execute("UPDATE fx_pouch SET state='received',note=? WHERE id=?",(reason,key))
    rates.note(ctx,'pouch',key,'variance',reason,{'amount':diff,'voucher':posting,'local':booked})
    return read(ctx,key)


@post('/money/pouches/<key>/repack')
def repack(ctx,key):
    base=pouch(ctx,key,'received')
    reason,amount=ctx.fields('reason','amount')
    part=int(amount)
    if part<=0 or part>=base['actual']-base['transferred']:
        raise BusinessError('请按未缴存余额拆出一部分现金')
    new=ctx.serial('FBD')
    ctx.db.execute(
        '''INSERT INTO fx_pouch(id,store_id,drawer,day,currency,pledged,actual,retained,sealed,handler,
           received,received_by,state,note,original) VALUES(?,?,?,?,?,?,?,0,?,?,?,?,'received',?,?)''',
        (new,ctx.store_id,base['drawer'],ctx.today,base['currency'],part,part,ctx.now,rates.user(ctx),
         ctx.now,rates.user(ctx),reason,key))
    ctx.db.execute('UPDATE fx_pouch SET actual=actual-? WHERE id=?',(part,key))
    rates.note(ctx,'pouch',key,'split',reason,{'new':new,'amount':part})
    return read(ctx,new)


def value_of_bag(ctx,envelope):
    payments=ctx.one(
        """SELECT SUM(CASE WHEN s.kind='sale' THEN p.amount ELSE -p.amount END) foreign_total,
                  SUM(CASE WHEN s.kind='sale' THEN p.booked ELSE -p.booked END) carrying
           FROM fx_payment p JOIN fx_slip s ON p.slip=s.id WHERE p.drawer=?""",(envelope['drawer'],))
    unused=envelope['actual']-envelope['transferred']
    if payments['foreign_total']:
        return int((Decimal(payments['carrying'])*unused/payments['foreign_total']).quantize(1))
    return rates.quote(ctx,{'source':envelope['currency'],'date':envelope['day'],'amount':unused})['booked']


def eligible(ctx):
    if ctx.data.get('pouches'):
        return [pouch(ctx,key,'received') for key in ctx.data['pouches']]
    code,=ctx.fields('currency')
    return ctx.rows(
        """SELECT * FROM fx_pouch WHERE store_id=? AND state='received' AND actual>transferred
           AND currency=? AND day<=? ORDER BY day,sealed""",(ctx.store_id,code,ctx.data.get('through',ctx.today)))


@post('/money/remittances/preview')
def preview(ctx):
    envelopes=eligible(ctx)
    if not envelopes:
        raise BusinessError('请先接收需要缴存的封袋')
    code=envelopes[0]['currency']
    if any(p['currency']!=code for p in envelopes):
        raise BusinessError('不同币种分开缴存')
    bank=ctx.data.get('bank','云浦商业银行')
    origin=ctx.store['region']
    department=ctx.data.get('calendar',origin)
    parts=[{
        'ref':b['id'],'day':b['day'],'currency':b['currency'],'amount':b['actual']-b['transferred'],
        'value':value_of_bag(ctx,b),'kind':'pouch'
    } for b in envelopes]
    amount=sum(item['amount'] for item in parts)
    price=rates.quote(ctx,{
        'date':ctx.data.get('date',ctx.today),'stream':'treasury',
        'source':code,'target':ctx.store['currency'],'amount':amount,'side':'buy',
        'fee_bp':int(ctx.data.get('fee_bp',0)),'minimum':int(ctx.data.get('minimum',0)),
        'fixed':int(ctx.data.get('fixed',0))
    })
    due=calendar.due(ctx,ctx.now,origin,department,int(ctx.data.get('days',1)))
    value=sum(r['value'] for r in parts)
    return {
        'parts':parts,'currency':code,'target':ctx.store['currency'],'bank':bank,'day':ctx.today,
        'account':ctx.data.get('account','区域运营户'),'store_id':ctx.store_id,
        'amount':amount,'valuation':value,'agreed':price['booked'],'fees':price['fee'],
        'proceeds':price['credited'],'rate':price['rate'],'rate_ref':price['source_ref'],
        'group_rate':price['source_rate'],'expected':due['due'],'calendar':due,'gain':price['booked']-value
    }


@post('/money/remittances')
def submit(ctx):
    doc=preview(ctx)
    key=ctx.serial('RB')
    ctx.db.execute(
        """INSERT INTO fx_remit(id,store_id,bank,account,day,created,operator,state,currency,target,
           amount,valuation,agreed,fees,rate,rate_ref,group_rate,expected,customer_ref,comment)
           VALUES(:id,:store_id,:bank,:account,:day,:created,:operator,'sent',:currency,:target,
           :amount,:valuation,:agreed,:fees,:rate,:rate_ref,:group_rate,:expected,:ref,:note)""",
        {**doc,'id':key,'created':ctx.now,'operator':rates.user(ctx),'ref':ctx.data.get('ref'),
         'note':ctx.data.get('note')})
    for part in doc['parts']:
        ctx.db.execute(
            '''INSERT INTO fx_origin(settlement,ref,kind,currency,amount,value,day)
               VALUES(:id,:ref,:kind,:currency,:amount,:value,:day)''',{**part,'id':key})
        ctx.db.execute(
            "UPDATE fx_pouch SET transferred=transferred+?,batch=?,state='sent' WHERE id=?",
            (part['amount'],key,part['ref']))
    voucher=journal.Voucher('exchange-in-transit',key,'外币现钞送存',rates.user(ctx),origin='exchange')
    voucher.line('1004',doc['valuation'],'外币在途',doc['account'],doc['bank'])
    voucher.line('1003',-doc['valuation'],'封袋缴存',doc['currency'])
    source=voucher.post(ctx)
    rates.note(ctx,'remit',key,'dispatch',ctx.data.get('note'),{'journal':source,'due':doc['expected']})
    return detail(ctx,key)
def info(ctx,key):
    return ctx.one('SELECT * FROM fx_remit WHERE id=?',(key,),missing='缴存单不存在')


@get('/money/remittances')
def register(ctx):
    sql='SELECT * FROM fx_remit WHERE store_id=?'
    args=[ctx.store_id]
    for col in ('state','currency','account','bank','operator','day','expected'):
        if ctx.data.get(col):
            sql+=' AND '+col+'=?'
            args.append(ctx.data[col])
    if ctx.data.get('late'):
        sql+=" AND state='sent' AND expected<?"
        args.append(ctx.today)
    return ctx.page(sql,args,order='created DESC,id DESC')


@get('/money/remittances/<key>')
def detail(ctx,key):
    data=info(ctx,key)
    data['lines']=ctx.rows('SELECT * FROM fx_origin WHERE settlement=? ORDER BY ref',(key,))
    data['trail']=ctx.rows('SELECT * FROM fx_log WHERE ref=? ORDER BY seq',(key,))
    data['vouchers']=ctx.rows('SELECT * FROM voucher WHERE ref=? ORDER BY created_at,id',(key,))
    data['proceeds']=data['agreed']-data['fees']
    data['variance']=data['received']-data['proceeds'] if data['state']=='settled' else None
    return data


@post('/money/remittances/<key>/confirm')
def confirm(ctx,key):
    form=info(ctx,key)
    if form['state']!='sent':
        raise BusinessError('请选择在途缴款单')
    reference,=ctx.fields('reference')
    fees=int(ctx.data.get('fees',form['fees']))
    received=int(ctx.data.get('received',form['agreed']-fees))
    difference=received+fees-form['valuation']
    post=journal.Voucher('exchange-settlement',key,'现钞缴存到账',rates.user(ctx),origin='exchange')
    post.line('1002',received,'结汇到账',form['account'],form['bank'])
    post.line('6603',fees,'结汇服务费',form['account'],form['bank'])
    post.line('6101',-difference,'实际汇兑差额',form['currency'])
    post.line('1004',-form['valuation'],'外币缴款销账',form['account'],form['bank'])
    voucher=post.post(ctx)
    ctx.db.execute(
        """UPDATE fx_remit SET state='settled',settled_at=?,received=?,settlement_ref=?,
           fees=?,journal=?,comment=? WHERE id=?""",
        (ctx.now,received,reference,fees,voucher,ctx.data.get('note'),key))
    ctx.db.execute("UPDATE fx_pouch SET state='settled' WHERE batch=?",(key,))
    rates.note(ctx,'remit',key,'receive',ctx.data.get('note'),{'journal':voucher,'gain':difference})
    return detail(ctx,key)


@post('/money/remittances/<key>/recall')
def recall(ctx,key):
    old=info(ctx,key)
    reason,=ctx.fields('reason')
    if old['state']!='sent':
        raise BusinessError('已到账的缴款单请联系财务')
    voucher=journal.Voucher('exchange-recall',key,reason,rates.user(ctx),origin='exchange')
    voucher.line('1004',-old['valuation'],'缴存退回',old['account'],old['bank'])
    voucher.line('1003',old['valuation'],'现金室收回',old['currency'])
    source=voucher.post(ctx)
    ctx.db.execute("UPDATE fx_remit SET state='recalled',comment=? WHERE id=?",(reason,key))
    ctx.db.execute("UPDATE fx_pouch SET state='received',batch=NULL WHERE batch=?",(key,))
    rates.note(ctx,'remit',key,'recall',reason,{'journal':source})
    return detail(ctx,key)


@get('/money/cash-position')
def position(ctx):
    result=[]
    for code in rates.DISPLAY:
        if code==ctx.store['currency']:
            continue
        drawers=ctx.one(
            """SELECT COUNT(*) drawers,COALESCE(SUM(expected),0) amount FROM fx_desk
               WHERE store_id=? AND currency=? AND state IN ('open','counting')""",(ctx.store_id,code))
        bags=ctx.one(
            """SELECT COUNT(*) bags,COALESCE(SUM(COALESCE(actual,pledged)-transferred),0) cash
               FROM fx_pouch WHERE store_id=? AND currency=? AND state IN ('sealed','received','recount')""",
            (ctx.store_id,code))
        deposits=ctx.one(
            """SELECT COUNT(*) deposits,COALESCE(SUM(amount),0) remitted,COALESCE(SUM(valuation),0) carrying
               FROM fx_remit WHERE store_id=? AND currency=? AND state='sent'""",(ctx.store_id,code))
        physical=drawers['amount']+bags['cash']
        total=physical+deposits['remitted']
        price=rates.quote(ctx,{'source':code,'amount':total,'stream':'treasury'})
        result.append({
            **drawers,**bags,**deposits,'currency':code,'current_rate':price['rate'],
            'physical':physical,'gross':total,'value':price['booked']
        })
    return {'store_id':ctx.store_id,'date':ctx.today,'currency':ctx.store['currency'],'rows':result,
            'value':sum(item['value'] for item in result)}


@get('/money/float-suggestion')
def recommend(ctx):
    code,=ctx.fields('currency')
    first=ctx.data.get('from',ctx.today[:7]+'-01')
    last=ctx.data.get('to',ctx.today)
    events=ctx.rows(
        """SELECT d.business_day day,e.moment,e.amount FROM fx_cash_event e
           JOIN fx_desk d ON e.drawer=d.id WHERE d.store_id=? AND d.currency=?
           AND e.category IN ('sale','refund') AND d.business_day BETWEEN ? AND ?
           ORDER BY d.business_day,e.seq""",(ctx.store_id,code,first,last))
    periods=['清晨','上午','午间','下午','晚间','闭店前']
    trend={}
    for row in events:
        hour=int(row['moment'][11:13])
        index=sum(hour>=hour_start for hour_start in [8,11,14,17,21])
        data=trend.setdefault(row['day'],{'day':row['day'],'incoming':[0]*6,'outgoing':[0]*6})
        dest='incoming' if row['amount']>=0 else 'outgoing'
        data[dest][index]+=abs(row['amount'])
    if not trend:
        return {'currency':code,'days':[],'suggestion':None}
    sample=list(trend.values())
    result=cash_fx.cash_profile(sample,periods,int(ctx.data.get('opening',0)),int(ctx.data.get('reserve',0)),
                                int(ctx.data.get('percentile',90)),int(ctx.data.get('step',1)))
    return {'currency':code,'days':sample,'suggestion':result}
