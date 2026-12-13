"""澄友会积分簿，按批次管理到期日。"""

from datetime import date, timedelta
from infrastructure.runtime import BusinessError
from infrastructure.transport import get, post
from services.membership.profiles import member


def award(ctx, key, quantity, kind, reference, reason, expiry=None):
    count = int(quantity)
    if not count:
        return None
    row = member(ctx,key)
    move = ctx.serial('PT')
    total = row['points'] + count
    if total < 0:
        raise BusinessError('可用积分不足')
    if count > 0:
        expiry = expiry or (str(int(ctx.today[:4])+1)+'-12-31')
    else:
        expiry = None
    ctx.db.execute(
        '''INSERT INTO points_log(id,member_id,store_id,kind,delta,balance,
           reason,ref,created_at,operator,expiry) VALUES(?,?,?,?,?,?,?,?,?,?,?)''',
        (move,key,ctx.store_id,kind,count,total,reason,reference,ctx.now,
         ctx.data.get('operator','会籍部'),expiry))
    if count > 0:
        ctx.db.execute(
            '''INSERT INTO points_lot(id,member_id,amount,remaining,expiry,status)
               VALUES(?,?,?,?,?,'open')''', (move,key,count,count,expiry))
    else:
        consume(ctx,key,move,-count)
    ctx.db.execute('UPDATE customer SET points=?,updated_at=? WHERE id=?',(total,ctx.now,key))
    return ctx.one('SELECT * FROM points_log WHERE id=?',(move,))


def consume(ctx,key,move,requested):
    batches = ctx.rows(
        '''SELECT * FROM points_lot
           WHERE member_id=? AND remaining>0 AND status='open'
           ORDER BY expiry,id''',(key,))
    for batch in batches:
        part = min(batch['remaining'], requested)
        rest = batch['remaining'] - part
        ctx.db.execute('INSERT INTO points_spent(movement,lot_id,amount) VALUES(?,?,?)',
                       (move,batch['id'],part))
        ctx.db.execute('UPDATE points_lot SET remaining=?,status=? WHERE id=?',
                       (rest,'open' if rest else 'used',batch['id']))
        requested -= part
        if not requested:
            break


def spend(ctx,key,amount,ref):
    if amount <= 0:
        return None
    member(ctx,key,active=True)
    return award(ctx,key,-int(amount),'purchase',ref,'积分抵现金')


def earn(ctx,key,credit,ref):
    if credit > 0:
        return award(ctx,key,credit,'reward',ref,'购物积分')


@get('/members/<key>/points')
def ledger(ctx,key):
    sql = 'SELECT * FROM points_log WHERE member_id=?'
    args = [key]
    if ctx.data.get('kind'):
        sql += ' AND kind=?'
        args.append(ctx.data['kind'])
    if ctx.data.get('from'):
        sql += ' AND created_at>=?'
        args.append(ctx.data['from'])
    if ctx.data.get('to'):
        sql += ' AND created_at<=?'
        args.append(ctx.data['to'])
    return ctx.page(sql,args,order='created_at DESC,id DESC')


@post('/members/<key>/points')
def adjust(ctx,key):
    delta, reason = ctx.fields('delta','reason')
    member(ctx,key,active=True)
    if int(delta)==0:
        raise BusinessError('请调整非零积分')
    row = award(ctx,key,int(delta),'adjust',ctx.data.get('ref'),reason,ctx.data.get('expiry'))
    return {**row,'points':row['balance']}


@get('/members/<key>/expiry')
def aging(ctx,key):
    owner = member(ctx,key)
    days = int(ctx.data.get('days',90))
    end = (date.fromisoformat(ctx.today)+timedelta(days=days)).isoformat()
    rows = ctx.rows(
        '''SELECT expiry,SUM(remaining) AS amount FROM points_lot
           WHERE status='open' AND member_id=? GROUP BY expiry ORDER BY expiry''',(key,))
    return {'member_id':key,'points':owner['points'],'until':end,
            'expiring':sum(r['amount'] for r in rows if r['expiry']<=end),
            'batches':rows}


@post('/club/expire')
def expire(ctx):
    cutoff = ctx.data.get('date',ctx.today)
    members = ctx.rows(
        '''SELECT member_id,SUM(remaining) AS expired FROM points_lot
           WHERE status='open' AND remaining>0 AND expiry<=? GROUP BY member_id''',(cutoff,))
    changes = []
    for row in members:
        changes.append(award(ctx,row['member_id'],-row['expired'],'expiry',cutoff,'积分到期'))
    return {'date':cutoff,'members':len(changes),'points':sum(-m['delta'] for m in changes)}


@get('/club/points-balance')
def outstanding(ctx):
    rows = ctx.rows(
        """SELECT tier,COUNT(*) AS members,SUM(points) AS points FROM customer
           WHERE status='active' AND store_id=? GROUP BY tier""",(ctx.store_id,))
    total = sum(i['points'] for i in rows)
    return {'store_id':ctx.store_id,'points':total,'by_tier':rows}


@get('/club/points-movements')
def totals(ctx):
    start = ctx.data.get('from',ctx.today[:8]+'01')
    end = ctx.data.get('to',ctx.today)
    rows = ctx.rows(
        '''SELECT kind,COUNT(*) AS changes,SUM(CASE WHEN delta>0 THEN delta ELSE 0 END) AS earned,
                  SUM(CASE WHEN delta<0 THEN -delta ELSE 0 END) AS used,
                  SUM(delta) AS net FROM points_log WHERE store_id=?
           AND substr(created_at,1,10) BETWEEN ? AND ? GROUP BY kind ORDER BY kind''',
        (ctx.store_id,start,end))
    return {'from':start, 'to':end, 'rows':rows, 'net':sum(r['net'] for r in rows)}
