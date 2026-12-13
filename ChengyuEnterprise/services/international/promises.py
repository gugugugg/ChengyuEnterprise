"""面向企业会员的锁价单。下单前先办汇兑承诺，再按提货单分次兑付。"""

from datetime import datetime, timedelta
from decimal import Decimal
from foundation import bridge
from infrastructure.runtime import BusinessError
from infrastructure.transport import get,post
from services.international import rates,quotefile


def select_quote(ctx,form):
    key=form.get('publication')
    source=rates.notation(form.get('source'))
    target=rates.notation(form.get('target') or ctx.store['currency'])
    if not key:
        return rates.pair_rates(ctx,form)
    board=quotefile.read(ctx,key)
    if board['state']!='published':
        raise BusinessError('请选择已挂牌报价')
    left=next(row for row in board['lines'] if row['currency']==source)
    right=next(row for row in board['lines'] if row['currency']==target)
    return {
        'source':source,'target':target,'source_rate':left['bid'],'target_rate':right['ask'],
        'source_ref':left['quote_id'],'target_ref':right['quote_id'],'side':'buy',
        'date':board['date'],'market':board['channel'],'rate':rates.amount(Decimal(left['bid'])/Decimal(right['ask']))
    }


def value(terms,amount):
    return bridge.convert(amount,terms['source'],terms['target'],terms['source_rate'],terms['target_rate'])


@post('/fx/locks')
def issue(ctx):
    source,total,customer=ctx.fields('source','amount','customer')
    terms=select_quote(ctx,ctx.data)
    effective=ctx.data.get('effective') or ctx.now
    expires=datetime.fromisoformat(effective)+timedelta(minutes=int(ctx.data.get('minutes',30)))
    until=ctx.data.get('until') or expires.isoformat(timespec='seconds')
    n=int(total)
    if n<=0:
        raise BusinessError('请填写本次锁定的外币金额')
    estimate=value(terms,n)
    key=ctx.serial('LK')
    ctx.db.execute(
        """INSERT INTO fx_rate_lock(id,store_id,customer,purpose,source,target,amount,estimate,
           publication,operation,mid_rate,source_rate,target_rate,source_ref,target_ref,created,
           effective,until,state,operator) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'open',?)""",
        (key,ctx.store_id,customer,ctx.data.get('purpose','团购'),terms['source'],terms['target'],n,estimate,
         ctx.data.get('publication'),terms['side'],terms['rate'],terms['source_rate'],terms['target_rate'],
         terms['source_ref'],terms['target_ref'],ctx.now,effective,until,rates.user(ctx)))
    rates.note(ctx,'lock',key,'issue',ctx.data.get('note'),terms)
    return read(ctx,key)


def choose(ctx,key):
    return ctx.one('SELECT * FROM fx_rate_lock WHERE id=?',(key,),missing='没有这份锁价单')


@get('/fx/locks/<key>')
def read(ctx,key):
    row=choose(ctx,key)
    row['uses']=ctx.rows('SELECT * FROM fx_taken WHERE contract=? ORDER BY seq',(key,))
    row['available']=row['amount']-row['spent']
    row['outstanding']=row['estimate']-row['delivered']
    row['expired']=row['until']<ctx.now and row['state']=='open'
    row['history']=ctx.rows('SELECT * FROM fx_log WHERE ref=? ORDER BY seq',(key,))
    return row


@get('/fx/locks')
def listing(ctx):
    sql="""SELECT *,amount-spent available,estimate-delivered outstanding
           FROM fx_rate_lock WHERE store_id=?"""
    args=[ctx.store_id]
    for field in ('customer','source','target','state','operator','publication','purpose'):
        if ctx.data.get(field):
            sql+=' AND '+field+'=?'
            args.append(ctx.data[field])
    if ctx.data.get('active'):
        sql+=" AND state='open' AND until>=?"
        args.append(ctx.now)
    return ctx.page(sql,args,order='created DESC,id DESC')


def allocate(ctx,key,ref,n,note=None):
    lock=choose(ctx,key)
    if lock['state']!='open':
        raise BusinessError('锁价单已关闭')
    if ctx.now>lock['until'] or ctx.now<lock['effective']:
        raise BusinessError('不在承诺时段内')
    if n>lock['amount']-lock['spent'] or n<=0:
        raise BusinessError('请核对本次提用金额')
    exchanged=value(lock,n)
    spent=n+lock['spent']
    state='used' if spent==lock['amount'] else 'open'
    ctx.db.execute(
        '''INSERT INTO fx_taken(contract,ref,at,operator,source_amount,target_amount,reason)
           VALUES(?,?,?,?,?,?,?)''',(key,ref,ctx.now,rates.user(ctx),n,exchanged,note))
    ctx.db.execute(
        '''UPDATE fx_rate_lock SET spent=?,delivered=delivered+?,state=?,completed=?,voucher=?
           WHERE id=?''',(spent,exchanged,state,ctx.now if state=='used' else None,ref,key))
    rates.note(ctx,'lock',key,'apply',note,{'order':ref,'amount':n,'booked':exchanged})
    return exchanged


@post('/fx/locks/<key>/apply')
def use(ctx,key):
    ref,n=ctx.fields('ref','amount')
    applied=allocate(ctx,key,ref,int(n),ctx.data.get('note'))
    return {**read(ctx,key),'applied':applied}


@post('/fx/locks/<key>/return')
def reverse(ctx,key):
    ref,why=ctx.fields('ref','reason')
    source=ctx.one(
        '''SELECT SUM(source_amount) source,SUM(target_amount) settled FROM fx_taken
           WHERE contract=? AND ref=?''',(key,ref))
    if not source['source'] or source['source']<0:
        raise BusinessError('未找到该提货单本次提用额')
    ctx.db.execute(
        '''INSERT INTO fx_taken(contract,ref,at,operator,source_amount,target_amount,reason)
           VALUES(?,?,?,?,?,?,?)''',
        (key,ref,ctx.now,rates.user(ctx),-source['source'],-source['settled'],why))
    ctx.db.execute(
        """UPDATE fx_rate_lock SET spent=spent-?,delivered=delivered-?,state='open',completed=NULL
           WHERE id=?""",(source['source'],source['settled'],key))
    rates.note(ctx,'lock',key,'reverse',why,{'ref':ref,'restored':source['source']})
    return read(ctx,key)


@post('/fx/locks/<key>/close')
def finish(ctx,key):
    why,=ctx.fields('reason')
    row=choose(ctx,key)
    if row['state']!='open':
        raise BusinessError('该承诺单已关闭')
    ctx.db.execute("UPDATE fx_rate_lock SET state='cancelled',completed=? WHERE id=?",(ctx.now,key))
    rates.note(ctx,'lock',key,'cancel',why,{'remaining':row['amount']-row['spent']})
    return read(ctx,key)


@post('/fx/locks/<key>/extend')
def postpone(ctx,key):
    until,why=ctx.fields('until','reason')
    row=choose(ctx,key)
    if row['state']!='open':
        raise BusinessError('已关闭的承诺无法延期')
    if until<=row['until']:
        raise BusinessError('请选择延长后的使用截止时间')
    ctx.db.execute('UPDATE fx_rate_lock SET until=? WHERE id=?',(until,key))
    rates.note(ctx,'lock',key,'extend',why,{'original':row['until'],'until':until})
    return read(ctx,key)


@post('/fx/expiry')
def expire(ctx):
    stamp=ctx.data.get('through',ctx.now)
    rows=ctx.rows("SELECT * FROM fx_rate_lock WHERE store_id=? AND until<? AND state='open'",(ctx.store_id,stamp))
    for row in rows:
        ctx.db.execute("UPDATE fx_rate_lock SET state='expired',completed=? WHERE id=?",(ctx.now,row['id']))
        rates.note(ctx,'lock',row['id'],'expire',data={'at':stamp,'amount':row['amount']-row['spent']})
    return {'retired':[row['id'] for row in rows],'count':len(rows)}


@get('/fx/exposure')
def outstanding(ctx):
    due=ctx.data.get('as_of') or ctx.now
    rows=ctx.rows(
        """SELECT source,target,SUM(amount-spent) foreign_amount,SUM(estimate-delivered) payment,
           COUNT(*) transactions,MIN(until) closest,MAX(until) latest
           FROM fx_rate_lock WHERE store_id=? AND state='open' AND until>=?
           GROUP BY source,target""",(ctx.store_id,due))
    for row in rows:
        left=rates.board(ctx,row['source'],due[:10])
        right=rates.board(ctx,row['target'],due[:10])
        row['value']=bridge.convert(row['foreign_amount'],row['source'],row['target'],left['rate'],right['rate'])
        row['gap']=row['value']-row['payment']
    return {'as_of':due,'store_id':ctx.store_id,'rows':rows}
