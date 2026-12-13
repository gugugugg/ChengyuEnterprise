"""外币分格钱箱。营业中按原币核签纸钞，交班后将封袋移交现金室。"""

from __future__ import annotations

from collections import Counter
from datetime import datetime,timedelta
import json

from foundation import cash_fx,forex
from infrastructure.runtime import BusinessError,encode
from infrastructure.transport import get,post
from services.international import rates
from services.retail import counter


NOTES={
    'CNY':[10000,5000,2000,1000,500,100,50,10,5,2,1],
    'USD':[10000,5000,2000,1000,500,200,100,50,25,10,5,1],
    'JPY':[10000,5000,2000,1000,500,100,50,10,5,1]
}


def locate(ctx,key,*states):
    drawer=ctx.one('SELECT * FROM fx_desk WHERE id=?',(key,),missing='分格钱箱尚未登记')
    if states and drawer['state'] not in states:
        raise BusinessError('该钱箱已交接或正在复点')
    return drawer


def opened(ctx,currency):
    shift=counter.require_shift(ctx)
    row=ctx.one(
        """SELECT * FROM fx_desk WHERE shift_id=? AND currency=? AND state='open'
           ORDER BY opened DESC LIMIT 1""",(shift['id'],currency))
    if not row:
        raise BusinessError('请先领取 '+currency+' 分格钱箱')
    return row


def bill_count(form):
    rows=form.get('notes')
    if not rows:
        return [],int(form.get('amount',0))
    if isinstance(rows,dict):
        counts=[{'value':int(key),'pieces':int(n)} for key,n in rows.items() if int(n)]
    else:
        counts=[{'value':int(row['value']),'pieces':int(row['pieces'])} for row in rows]
    totals=Counter()
    for row in counts:
        if row['pieces']<0:
            raise BusinessError('张数或枚数不能填负数')
        totals[row['value']]+=row['pieces']
    return [{'value':v,'pieces':n} for v,n in sorted(totals.items(),reverse=True)],sum(v*n for v,n in totals.items())


def notes(ctx,drawer,stage,content):
    ctx.db.execute('DELETE FROM fx_denom WHERE drawer=? AND stage=?',(drawer,stage))
    ctx.db.executemany(
        'INSERT INTO fx_denom(drawer,denomination,stage,pieces,amount,operator,moment) VALUES(?,?,?,?,?,?,?)',
        [(drawer,p['value'],stage,p['pieces'],p['value']*p['pieces'],rates.user(ctx),ctx.now) for p in content])


def movement(ctx,key,ref,category,delta,reason):
    row=locate(ctx,key,'open')
    total=row['expected']+delta
    if total<0:
        raise BusinessError('当前外币柜存不足，请先办理调入')
    title={'sale':'incoming','refund':'outgoing','receive':'cash_in','send':'cash_out'}[category]
    ctx.db.execute('UPDATE fx_desk SET expected=?,'+title+'='+title+'+? WHERE id=?',(total,abs(delta),key))
    ctx.db.execute(
        """INSERT INTO fx_cash_event(drawer,ref,category,amount,balance,currency,operator,moment,reason)
           VALUES(?,?,?,?,?,?,?,?,?)""",
        (key,ref,category,delta,total,row['currency'],rates.user(ctx),ctx.now,reason))
    return total


@get('/money/denominations')
def denominations(ctx):
    code=rates.notation(ctx.data.get('currency',ctx.store['currency']))
    return {
        'currency':code,'minor':rates.UNITS[code],
        'values':[{'value':amount,'label':forex.money(amount,code)} for amount in NOTES[code]]
    }


@post('/money/count')
def count(ctx):
    currency,=ctx.fields('currency')
    entries,total=bill_count(ctx.data)
    return {'currency':currency,'amount':total,'money':forex.money(total,currency),
            'pieces':sum(r['pieces'] for r in entries),'notes':entries}


@post('/money/drawers')
def issue(ctx):
    shift=counter.require_shift(ctx)
    code=rates.notation(ctx.data.get('currency'))
    if code==ctx.store['currency']:
        raise BusinessError('本币请按收银班次登记备用金')
    existing=ctx.one(
        "SELECT * FROM fx_desk WHERE shift_id=? AND currency=? AND state IN ('open','counting')",
        (shift['id'],code))
    if existing:
        raise BusinessError('本班已有 '+code+' 钱箱')
    key=ctx.serial('FC')
    lines,amount=bill_count(ctx.data)
    person=ctx.data.get('operator',shift['operator'])
    ctx.db.execute(
        """INSERT INTO fx_desk(id,shift_id,store_id,business_day,operator,currency,
           opening,expected,state,opened,memo) VALUES(?,?,?,?,?,?,?,?,'open',?,?)""",
        (key,shift['id'],ctx.store_id,ctx.today,person,code,amount,amount,ctx.now,ctx.data.get('memo')))
    notes(ctx,key,'open',lines)
    rates.note(ctx,'drawer',key,'open',data={'currency':code,'amount':amount})
    return detail(ctx,key)


@get('/money/drawers')
def index(ctx):
    sql='SELECT * FROM fx_desk WHERE store_id=?'
    args=[ctx.store_id]
    for key in ('shift_id','state','currency','operator','business_day'):
        if ctx.data.get(key):
            sql+=' AND '+key+'=?'
            args.append(ctx.data[key])
    return ctx.page(sql,args,order='opened DESC,id DESC')


@get('/money/drawers/<key>')
def detail(ctx,key):
    info=locate(ctx,key)
    info['notes']=ctx.rows('SELECT * FROM fx_denom WHERE drawer=? ORDER BY stage,denomination DESC',(key,))
    info['operations']=ctx.rows('SELECT * FROM fx_cash_event WHERE drawer=? ORDER BY seq',(key,))
    info['pouches']=ctx.rows('SELECT * FROM fx_pouch WHERE drawer=? ORDER BY sealed',(key,))
    info['cash_sales']=info['incoming']-info['outgoing']
    info['float_change']=info['cash_in']-info['cash_out']
    return info


@post('/money/drawers/<key>/float')
def adjust(ctx,key):
    kind,reason=ctx.fields('direction','reason')
    if kind not in ('in','out'):
        raise BusinessError('请选择调入或调出')
    counted,amount=bill_count(ctx.data)
    if amount<=0:
        raise BusinessError('请填写调拨金额或券别张数')
    ref=ctx.serial('FAD')
    if kind=='in':
        movement(ctx,key,ref,'receive',amount,reason)
    else:
        movement(ctx,key,ref,'send',-amount,reason)
    notes(ctx,key,ref,counted)
    return detail(ctx,key)


@post('/money/drawers/<key>/count')
def observe(ctx,key):
    row=locate(ctx,key,'open','counting')
    lines,actual=bill_count(ctx.data)
    difference=actual-row['expected']
    ctx.db.execute(
        """UPDATE fx_desk SET observed=?,difference=?,counted=?,cashier=?,state='counting',memo=? WHERE id=?""",
        (actual,difference,ctx.now,rates.user(ctx),ctx.data.get('memo'),key))
    notes(ctx,key,'close',lines)
    rates.note(ctx,'drawer',key,'count',ctx.data.get('memo'),
               {'expected':row['expected'],'observed':actual,'difference':difference})
    return detail(ctx,key)


@post('/money/drawers/<key>/resume')
def resume(ctx,key):
    locate(ctx,key,'counting')
    reason,=ctx.fields('reason')
    ctx.db.execute(
        """UPDATE fx_desk SET state='open',observed=NULL,difference=NULL,counted=NULL WHERE id=?""",(key,))
    rates.note(ctx,'drawer',key,'resume',reason)
    return detail(ctx,key)


@post('/money/drawers/<key>/close')
def close(ctx,key):
    box=locate(ctx,key,'counting')
    retained=int(ctx.data.get('retain',box['opening']))
    if retained>box['observed']:
        raise BusinessError('留存不能超过实点金额')
    if box['difference'] and not (box['memo'] or ctx.data.get('note')):
        raise BusinessError('请登记长短款的处理意见')
    handover=box['observed']-retained
    envelope=ctx.serial('FBD') if handover else None
    if envelope:
        inventory=ctx.rows(
            "SELECT denomination,pieces,amount FROM fx_denom WHERE drawer=? AND stage='close'",(key,))
        ctx.db.execute(
            """INSERT INTO fx_pouch(id,store_id,drawer,day,currency,pledged,retained,denomination,
               sealed,handler,state,note) VALUES(?,?,?,?,?,?,?,?,?,?,'sealed',?)""",
            (envelope,ctx.store_id,key,ctx.today,box['currency'],handover,retained,encode(inventory),
             ctx.now,rates.user(ctx),ctx.data.get('note')))
    ctx.db.execute(
        """UPDATE fx_desk SET state='closed',closed=?,declared=?,envelope=? WHERE id=?""",
        (ctx.now,handover,envelope,key))
    rates.note(ctx,'drawer',key,'close',ctx.data.get('note'),{'handover':handover,'retained':retained})
    return detail(ctx,key)


@get('/money/drawers/<key>/slip')
def slip(ctx,key):
    box=detail(ctx,key)
    def show(n):
        return '__________' if n is None else forex.money(n,box['currency'])
    parts=[
        ctx.store['name'],'外币交接联  '+box['id'],box['shift_id']+' / '+box['operator'],
        '开班  '+show(box['opening']),'营业  '+show(box['cash_sales']),'调入调出  '+show(box['float_change']),
        '账存  '+show(box['expected']),'实存  '+show(box['observed']),'差额  '+show(box['difference']),
        '上交  '+show(box['declared']),'封袋  '+(box['envelope'] or '无')
    ]
    for note in box['notes']:
        if note['stage']=='close':
            parts.append('%s × %s = %s'%(show(note['denomination']),note['pieces'],show(note['amount'])))
    parts+=['经手人 '+(box['cashier'] or ''),'接收人 __________']
    return {'id':key,'text':'\n'.join(parts)}
