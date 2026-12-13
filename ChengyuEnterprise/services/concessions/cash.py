"""商户资金专户。按出纳回单分笔过账，日终以资金室交接数核销。"""

from collections import Counter
import json

from infrastructure.runtime import BusinessError, encode
from infrastructure.transport import get, post
from services.finance import journal
from services.reporting import period
from . import office, payables


SPECS = (
    'fixed','fee_bp','minimum','maximum','min_pay','max_pay','delay','urgent',
    'limit','stores','sellers'
)


def fund(ctx, key):
    current = ctx.one('SELECT * FROM mall.mall_fund WHERE id=?',(key,),missing='未登记此专户')
    current['specification'] = json.loads(current['specification'])
    return current


def pending(ctx, key):
    return ctx.one(
        """SELECT coalesce(sum(r.amount-r.settled),0) AS promised,
                  coalesce(sum(r.fee),0) AS charges,count(*) AS slips
           FROM mall.mall_instruction_row r JOIN mall.mall_instruction h ON h.id=r.request
           WHERE h.state IN ('authorized','sent','partial') AND r.fund=?
             AND r.state IN ('requested','unconfirmed','partial','accepted')""",(key,))


def as_of(ctx, key, through):
    doc = fund(ctx,key)
    posted = ctx.value(
        'SELECT sum(amount) FROM mall.mall_fund_log WHERE fund=? AND business_date<=?',
        (key,through),0)
    commitments = pending(ctx,key)
    current = doc['opening']+posted
    reserved = commitments['promised']+commitments['charges']
    return {
        **doc,'balance':current,'accrued':posted,'reserved':reserved,'as_of':through,
        **commitments,'available':max(0,current-reserved-doc['protected'])
    }


@get('/mall/funds/<key>')
def account(ctx, key):
    return as_of(ctx,key,ctx.data.get('as_of',ctx.today))


def channel(info):
    return {
        'account':info['id'],'bank':info['bank'],'currency':info['currency'],
        'available':info['balance']-info['reserved'],'reserve':info['protected'],
        **info['specification']
    }


def available(ctx, date):
    rows = ctx.rows(
        'SELECT id FROM mall.mall_fund WHERE store_id=? AND active=1 ORDER BY id',(ctx.store_id,))
    return [as_of(ctx,item['id'],date) for item in rows]


@get('/mall/funds')
def index(ctx):
    date = ctx.data.get('as_of',ctx.today)
    rows = available(ctx,date)
    fields = ('opening','accrued','balance','reserved','protected','available')
    return {
        'as_of':date,'store_id':ctx.store_id,'currency':ctx.store['currency'],'items':rows,
        'totals':{key:sum(row[key] for row in rows) for key in fields}
    }


@post('/mall/funds')
def establish(ctx):
    name,source,bank,opening = ctx.fields('name','source','bank','opening')
    key = ctx.data.get('id') or ctx.serial('MFT')
    spec = {k:ctx.data[k] for k in SPECS if k in ctx.data}
    ctx.db.execute(
        '''INSERT INTO mall.mall_fund VALUES(?,?,?,?,?,?,?,?,?,1,?)''',
        (key,ctx.store_id,ctx.store['currency'],name,source,bank,int(opening),
         int(ctx.data.get('protected',0)),encode(spec),ctx.now))
    office.log(ctx,'fund',key,'open',name+' 专户',body={'bank':bank,'opening':opening})
    return account(ctx,key)


@post('/mall/funds/<key>/terms')
def terms(ctx, key):
    fields = fund(ctx,key)
    flags = {**fields['specification'],**{k:ctx.data[k] for k in SPECS if k in ctx.data}}
    ctx.db.execute(
        'UPDATE mall.mall_fund SET protected=?,specification=?,active=?,changed=? WHERE id=?',
        (int(ctx.data.get('protected',fields['protected'])),encode(flags),
         int(ctx.data.get('active',fields['active'])),ctx.now,key))
    office.log(ctx,'fund',key,'terms','渠道费用约定',body=flags)
    return account(ctx,key)


def log(ctx, fund, kind, amount, date, document, memo):
    key = ctx.serial('MFL')
    ctx.db.execute(
        'INSERT INTO mall.mall_fund_log VALUES(?,?,?,?,?,?,?,?,?)',
        (key,fund,amount,kind,date,document,office.clerk(ctx),memo,ctx.now))
    return key


@post('/mall/funds/<key>/transfer')
def infusion(ctx, key):
    amount,memo = ctx.fields('amount','memo')
    day = ctx.data.get('date',ctx.today)
    incoming = int(amount)
    sending = ctx.data.get('from')
    document = ctx.serial('MFM')
    if sending:
        log(ctx,sending,'transfer',-incoming,day,document,memo)
    log(ctx,key,'transfer',incoming,day,document,memo)
    office.log(ctx,'fund',key,'transfer',memo,body={'amount':incoming,'from':sending})
    return as_of(ctx,key,day)


@get('/mall/funds/<key>/statement')
def movements(ctx, key):
    span = period.selection(ctx)
    before = (span.first-period.DAY).isoformat()
    opening = as_of(ctx,key,before)['balance']
    entries = ctx.rows(
        '''SELECT * FROM mall.mall_fund_log WHERE fund=? AND business_date BETWEEN ? AND ?
            ORDER BY business_date,created,id''',(key,*span.values))
    balance = opening
    receipts = withdrawals = 0
    for record in entries:
        amount = record['amount']
        receipts += max(0,amount)
        withdrawals += max(0,-amount)
        balance += amount
        record.update(balance=balance,debit=max(0,amount),credit=max(0,-amount))
    return {
        'rows':entries,'opening':opening,'closing':balance,'debit':receipts,'credit':withdrawals,
        'as_of':as_of(ctx,key,span.end),**span.fields
    }


def post_movement(ctx, entry, batch):
    day = entry['posted']
    journal.ensure_open(ctx,day)
    recipient = entry['tenant']
    amount = entry['amount']*(-1 if entry.get('reverse_of') else 1)
    fee = entry['fee']
    reserved = entry['kind']=='retention'
    title = '商户退款重新挂账' if amount<0 else '商户结款'
    ref = ctx.serial('MTR')
    doc = journal.Voucher('mall-transfer',ref,title,office.clerk(ctx),day,'concession')
    code = '2241' if reserved else '2203'
    doc.line(code,amount,title,entry['fund'],recipient)
    doc.line('6603',fee,'结款手续费',entry['fund'],recipient)
    doc.line('1002',-(amount+fee),'银行转账',entry['fund'],recipient)
    voucher = doc.post(ctx)
    ctx.db.execute(
        '''INSERT INTO mall.mall_remittance(id,store_id,request,instruction,reference,bank,
           transaction_no,tenant,currency,fund,posted,destination,amount,fee,kind,reverse_of,
           early,released,created,operator,voucher,notes) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
        (ref,ctx.store_id,batch.get('request'),batch.get('instruction'),entry.get('reference'),
         entry.get('bank'),entry.get('transaction_no'),recipient,ctx.store['currency'],entry.get('fund'),
         day,entry.get('destination'),entry['amount'],fee,entry['kind'],entry.get('reverse_of'),
         int(entry.get('early',False)),int(entry.get('released',reserved)),ctx.now,office.clerk(ctx),
         voucher,entry.get('notes')))
    if entry.get('fund'):
        action = 'return' if amount<0 else 'payment'
        log(ctx,entry['fund'],action,-amount,day,ref,title)
        if fee:
            log(ctx,entry['fund'],'fee',-fee,day,ref,'转账手续费')
    return ref


def paid(ctx, key):
    return ctx.one(
        'SELECT * FROM mall.mall_remittance WHERE id=?',(key,),missing='未找到商户付款记录')


@post('/mall/remittances')
def upon_receipt(ctx):
    reference,amount,source,number = ctx.fields('reference','amount','fund','transaction_no')
    doc = payables.get_item(ctx,reference)
    account = fund(ctx,source)
    entry = {
        'tenant':doc['tenant'],'reference':reference,'bank':account['bank'],
        'transaction_no':number,'fund':source,'posted':ctx.data.get('posted',ctx.today),
        'destination':ctx.data.get('destination') or doc['account'],'amount':int(amount),
        'fee':int(ctx.data.get('fee',0)),'kind':doc['kind'],'early':bool(ctx.data.get('early')),
        'notes':ctx.data.get('notes')
    }
    key = post_movement(ctx,entry,{})
    office.log(ctx,'payment',key,'cash','柜面回单登记',tenant=doc['tenant'],
               body={'obligation':reference,'amount':amount})
    return details(ctx,key)


@post('/mall/remittances/<key>/return')
def recredit(ctx, key):
    number,reason = ctx.fields('transaction_no','reason')
    original = paid(ctx,key)
    returned = ctx.value(
        'SELECT sum(amount) FROM mall.mall_remittance WHERE reverse_of=?',(key,),0)
    remainder = original['amount']-returned
    value = int(ctx.data.get('amount',remainder))
    if value<=0 or value>remainder:
        raise BusinessError('请核实可退汇余额')
    new = {
        **original,'transaction_no':number,'amount':value,'reverse_of':key,'notes':reason,
        'posted':ctx.data.get('posted',ctx.today),'fee':int(ctx.data.get('fee',0))
    }
    receipt = post_movement(ctx,new,original)
    office.log(ctx,'payment',receipt,'returned',reason,tenant=original['tenant'],
               body={'original':key,'amount':value})
    return details(ctx,receipt)


@get('/mall/remittances')
def transfers(ctx):
    query = 'SELECT * FROM mall.mall_remittance WHERE store_id=?'
    params = [ctx.store_id]
    for field in ('reference','request','instruction','fund','tenant','posted','bank','transaction_no','kind'):
        if ctx.data.get(field):
            query += ' AND '+field+'=?'
            params.append(ctx.data[field])
    if ctx.data.get('returned'):
        query += ' AND reverse_of IS NOT NULL'
    return ctx.page(query,params,order='posted DESC,id DESC')


@get('/mall/remittances/<key>')
def details(ctx, key):
    trx = paid(ctx,key)
    current = payables.compile_book(ctx,{
        'tenant':trx['tenant'],'as_of':ctx.data.get('as_of',max(ctx.today,trx['posted']))})
    settlement = current['settlement']
    trx['application'] = next((r for r in settlement['payments'] if r['ref']==key),None)
    trx['offsets'] = [r for r in settlement['assignments'] if r['payment']==key or r['original']==key]
    trx['returns'] = ctx.rows(
        'SELECT * FROM mall.mall_remittance WHERE reverse_of=? ORDER BY posted,id',(key,))
    return trx
