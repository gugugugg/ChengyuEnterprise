"""储值专户和地区对账。每笔资金变化都对应门店业务单号。"""

from infrastructure.runtime import BusinessError
from infrastructure.transport import get, post
from services.finance import journal
from services.finance.accounts import TENDER_ACCOUNTS
from services.membership.profiles import member


def move(ctx,key,delta,kind,reason,ref,method):
    owner = member(ctx,key)
    if owner['currency'] != ctx.store['currency']:
        raise BusinessError('储值余额仅在原币种营业区域使用')
    balance = owner['balance'] + delta
    if balance < 0:
        raise BusinessError('储值余额不足，需另选支付方式补差',409)
    value = ctx.serial('PV')
    ctx.db.execute(
        '''INSERT INTO purse(id,member_id,store_id,kind,method,currency,delta,balance,reason,
           ref,created_at,operator) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)''',
        (value,key,ctx.store_id,kind,method,owner['currency'],delta,balance,reason,ref,ctx.now,
         ctx.data.get('operator','收银员'))
    )
    ctx.db.execute('UPDATE customer SET balance=?,updated_at=? WHERE id=?',(balance,ctx.now,key))
    return ctx.one('SELECT * FROM purse WHERE id=?',(value,))


def charge(ctx,person,rows,ticket):
    due = sum(row['amount'] for row in rows if row['method']=='balance')
    if due:
        if not person:
            raise BusinessError('请先选择储值会员')
        member(ctx,person,active=True)
        return move(ctx,person,-due,'purchase','门店消费',ticket,'balance')


def credit(ctx,person,rows,refund):
    amount = sum(row['amount'] for row in rows if row['method']=='balance')
    if not amount:
        return
    if not person:
        raise BusinessError('该交易没有关联会籍')
    return move(ctx,person,amount,'refund','原储值款退回',refund,'balance')


@get('/members/<key>/wallet')
def details(ctx,key):
    query = 'SELECT * FROM purse WHERE member_id=?'
    args = [key]
    for column in ('method','kind','ref'):
        if ctx.data.get(column):
            query += ' AND ' + column + '=?'
            args.append(ctx.data[column])
    return ctx.page(query,args,order='created_at DESC,id DESC')


@post('/members/<key>/topup')
def topup(ctx,key):
    amount, method = ctx.fields('amount','method')
    amount = int(amount)
    if amount<=0 or method not in ('cash','card','wallet'):
        raise BusinessError('请选择现金、银行卡或扫码，并输入正确储值金额')
    member(ctx,key,active=True)
    journal.ensure_open(ctx,ctx.today)
    ref = ctx.data.get('reference') or ctx.serial('TU')
    row = move(ctx,key,amount,'topup','会员充值',ref,method)
    doc = journal.Voucher('topup',row['id'],'会员储值',origin='club')
    doc.line(TENDER_ACCOUNTS[method],amount,'储值款到账',counterpart=key)
    doc.line('2213',-amount,'储值负债',counterpart=key)
    row['voucher_id'] = doc.post(ctx)
    if method == 'cash':
        ctx.db.execute("UPDATE till.shift SET expected_cash=expected_cash+? WHERE status='open'",(amount,))
    return row


@post('/members/<key>/cashout')
def withdraw(ctx,key):
    amount, reason = ctx.fields('amount','reason')
    if int(amount)<=0:
        raise BusinessError('请填写退款金额')
    journal.ensure_open(ctx,ctx.today)
    member(ctx,key,active=True)
    method = ctx.data.get('method','cash')
    if method not in ('cash','wallet','card'):
        raise BusinessError('请选择退款渠道')
    row = move(ctx,key,-int(amount),'withdraw',reason,ctx.serial('WD'),method)
    doc = journal.Voucher('cashout',row['id'],'储值退款',origin='club')
    doc.line('2213',int(amount),'扣减余额',counterpart=key)
    doc.line(TENDER_ACCOUNTS[method],-int(amount),'资金退出',counterpart=key)
    row['voucher_id'] = doc.post(ctx)
    return row


@post('/members/<key>/wallet/<ref>/reverse')
def void_load(ctx,key,ref):
    reason, = ctx.fields('reason')
    previous = ctx.one("SELECT * FROM purse WHERE id=? AND member_id=? AND kind='topup'",
                       (ref,key),missing='找不到储值记录')
    already = ctx.value("SELECT 1 FROM purse WHERE ref=? AND kind='reversal'",(ref,))
    if already:
        raise BusinessError('该储值已经撤销过')
    if previous['created_at'][:10] != ctx.today:
        raise BusinessError('非当日交易请走储值退款')
    row = move(ctx,key,-previous['delta'],'reversal',reason,ref,previous['method'])
    doc = journal.Voucher('topup-void',ref,'撤销储值',origin='club')
    doc.line('2213',previous['delta'],'撤回储值',counterpart=key)
    doc.line(TENDER_ACCOUNTS[previous['method']],-previous['delta'],'退原渠道',counterpart=key)
    row['voucher_id'] = doc.post(ctx)
    return row


@get('/club/purse-summary')
def reconcile(ctx):
    begin = ctx.data.get('from',ctx.today)
    end = ctx.data.get('to',ctx.today)
    items = ctx.rows(
        '''SELECT kind,method,COUNT(*) AS count,SUM(delta) AS value,COUNT(DISTINCT member_id) AS persons
           FROM purse WHERE store_id=? AND substr(created_at,1,10) BETWEEN ? AND ?
           GROUP BY kind,method ORDER BY kind,method''',(ctx.store_id,begin,end))
    return {'from':begin,'to':end,'currency':ctx.store['currency'],
            'lines':items,'delta':sum(r['value'] for r in items)}
