"""柜组费用的申报、核减和商户申诉。"""

from collections import defaultdict, Counter
from datetime import timedelta
import json

from infrastructure.runtime import BusinessError, encode
from infrastructure.transport import get, post
from services.finance import journal
from services.reporting import period
from . import tenancy, office, payables


ACCOUNTS = {
    'display':('展示与场地','6051'),
    'damage':('设备折损','6301'),
    'incentive':('联合活动','6602'),
    'support':('代收宣传费','6111'),
    'removal':('撤场清理','6601'),
    'repair':('商户维修','6608'),
    'water':('代收水电','6609'),
    'commission':('扣点调整','6003'),
    'other':('其他费用','6051')
}


def proposal(ctx, source):
    merchant = source.get('tenant')
    lease = source.get('lease')
    target = source.get('target')
    case = source.get('kind','other')
    if case not in ACCOUNTS:
        raise BusinessError('请核对费用类别')
    if target:
        specified = payables.get_item(ctx,target)
        merchant = specified['tenant']
        lease = specified['lease']
    contract = None
    if lease:
        booth = tenancy.current(ctx,lease)
        merchant = booth['tenant']
        contract = source.get('contract') or booth['agreement']
    if not merchant:
        raise BusinessError('未选择本次调整的商户')
    key = ctx.serial('MCH')
    issued = source.get('issued',ctx.today)
    ctx.db.execute(
        """INSERT INTO mall.mall_charge(id,store_id,tenant,lease,contract,kind,reference,target,
           issued,due,amount,description,applicant,created,state)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,'submitted')""",
        (key,ctx.store_id,merchant,lease,contract,case,source.get('reference'),target,issued,
         source.get('due') or issued,int(source['amount']),source['description'],office.clerk(ctx),ctx.now))
    office.log(ctx,'charge',key,'submitted',source['description'],lease=lease,tenant=merchant,
               body={'reference':source.get('reference'),'amount':int(source['amount'])})
    return key


@get('/mall/fees')
def types(ctx):
    return [{'code':key,'name':name,'account':account} for key,(name,account) in ACCOUNTS.items()]


@get('/mall/charges')
def select(ctx):
    where = ' WHERE c.store_id=?'
    params = [ctx.store_id]
    for key in ('tenant','lease','contract','kind','target','state','applicant','reference'):
        if ctx.data.get(key):
            where += ' AND c.'+key+'=?'
            params.append(ctx.data[key])
    if ctx.data.get('month'):
        where += ' AND substr(c.issued,1,7)=?'
        params.append(ctx.data['month'])
    return ctx.page(
        'SELECT c.*,t.alias AS merchant FROM mall.mall_charge c JOIN mall.tenant t ON t.id=c.tenant'+
        where,params,order='c.issued DESC,c.id DESC')


@get('/mall/charges/<key>')
def charge(ctx, key):
    record = ctx.one(
        'SELECT * FROM mall.mall_charge WHERE id=? AND store_id=?',(key,ctx.store_id),
        missing='未登记此费用')
    record['type'],record['account'] = ACCOUNTS[record['kind']]
    return record


@post('/mall/charges')
def create(ctx):
    ctx.fields('amount','description')
    return charge(ctx,proposal(ctx,ctx.data))


@post('/mall/handovers/<key>/assess')
def collect(ctx, key):
    from . import handover
    damage = handover.report(ctx,key)
    if damage['state']!='closed':
        raise BusinessError('请先点交签回')
    note = '，'.join(r['name'] for r in damage['damages'])
    if not damage['amount']:
        raise BusinessError('本单未登记损失')
    form = {
        'lease':damage['lease'],'kind':'damage','reference':key,
        'amount':-damage['amount'],'description':ctx.data.get('memo') or '交接折损 '+note
    }
    return charge(ctx,proposal(ctx,form))


def apply(ctx, record):
    tenant = record['tenant']
    date = record['issued']
    journal.ensure_open(ctx,date)
    value = record['amount']
    kind = record['kind']
    unit = tenancy.current(ctx,record['lease'])['unit'] if record['lease'] else None
    debit = journal.Voucher('mall-charge',record['id'],record['description'],
                            office.clerk(ctx),date,'concession')
    debit.line('2203',-value,'商户费用调整',unit,tenant)
    debit.line(ACCOUNTS[kind][1],value,record['description'],unit,tenant)
    book = debit.post(ctx)
    entry = payables.record(
        ctx,value,tenant,'service',date,record['due'],record['description'],source=record['id'],
        origin='charge',counter=unit,lease=record['lease'],contract=record['contract'],
        against=record['target'],bill=book)
    return book,entry


@post('/mall/charges/<key>/review')
def review(ctx, key):
    action, = ctx.fields('action')
    item = charge(ctx,key)
    if item['state']!='submitted':
        raise BusinessError('申请已审结')
    voucher = obligation = None
    if action=='approve':
        state = 'approved'
        voucher,obligation = apply(ctx,item)
    elif action=='return':
        state = 'returned'
    else:
        raise BusinessError('请通过或退回申请')
    ctx.db.execute(
        '''UPDATE mall.mall_charge SET state=?,reviewer=?,decided=?,response=?,voucher=?,obligation=?
           WHERE id=?''',
        (state,office.clerk(ctx),ctx.now,ctx.data.get('memo'),voucher,obligation,key))
    office.log(ctx,'charge',key,state,'费用审核',lease=item['lease'],tenant=item['tenant'],
               body={'voucher':voucher,'obligation':obligation})
    return charge(ctx,key)


def case_note(ctx, key, step, text, amount=None, attachment=None):
    number = 1+ctx.value('SELECT max(event) FROM mall.mall_casework WHERE claim=?',(key,),0)
    ctx.db.execute(
        'INSERT INTO mall.mall_casework VALUES(?,?,?,?,?,?,?,?)',
        (key,number,step,office.clerk(ctx),ctx.now,text,attachment,amount))


@post('/mall/obligations/<key>/claims')
def open_claim(ctx, key):
    reason, = ctx.fields('statement')
    payment = payables.get_item(ctx,key)
    if payment['amount']<=0:
        raise BusinessError('只能就商户应收提出异议，费用请走调整流程')
    ref = ctx.serial('MCL')
    amount = int(ctx.data.get('amount') or payment['amount'])
    category = ctx.data.get('category') or '营业差异'
    owner = ctx.data.get('owner')
    due = ctx.data.get('due') or (period.date_of(ctx.today)+timedelta(days=7)).isoformat()
    ctx.db.execute(
        '''INSERT INTO mall.mall_claim(id,store_id,tenant,obligation,opened,amount,category,
           statement,applicant,submitted,owner,due_at,state) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,'open')''',
        (ref,ctx.store_id,payment['tenant'],key,ctx.today,amount,category,reason,
         office.clerk(ctx),ctx.now,owner,due))
    case_note(ctx,ref,'open',reason,amount,ctx.data.get('attachment'))
    office.log(ctx,'dispute',ref,'open',category,tenant=payment['tenant'],lease=payment['lease'],
               body={'order':key,'value':amount,'owner':owner})
    return details(ctx,ref)


@get('/mall/claims')
def claims(ctx):
    query = '''SELECT c.*,t.name AS enterprise,o.lease,o.counter,o.contract,o.source,
               o.amount AS principal FROM mall.mall_claim c
               JOIN mall.mall_obligation o ON o.id=c.obligation JOIN mall.tenant t ON c.tenant=t.id
               WHERE c.store_id=?'''
    args = [ctx.store_id]
    for name in ('state','tenant','category','applicant','owner','obligation'):
        if ctx.data.get(name):
            query += ' AND c.'+name+'=?'
            args.append(ctx.data[name])
    if ctx.data.get('overdue'):
        query += ' AND c.closed IS NULL AND c.due_at<?'
        args.append(ctx.today)
    return ctx.page(query,args,order='c.closed IS NOT NULL,c.due_at,c.opened,c.id')


@get('/mall/claims/<key>')
def details(ctx, key):
    case = payables.claim(ctx,key)
    case['events'] = ctx.rows('SELECT * FROM mall.mall_casework WHERE claim=? ORDER BY event',(key,))
    case['document'] = payables.get_item(ctx,case['obligation'])
    return case


@post('/mall/claims/<key>/discuss')
def evidence(ctx, key):
    comment, = ctx.fields('message')
    case = payables.claim(ctx,key)
    owner = ctx.data.get('owner') or case['owner']
    if case['state']=='closed':
        raise BusinessError('已审结的异议不能再转办')
    step = 'delegate' if owner!=case['owner'] else 'respond'
    case_note(ctx,key,step,comment,ctx.data.get('amount'),ctx.data.get('attachment'))
    ctx.db.execute(
        """UPDATE mall.mall_claim SET owner=?,due_at=?,state='negotiating' WHERE id=?""",
        (owner,ctx.data.get('due',case['due_at']),key))
    return details(ctx,key)


@post('/mall/claims/<key>/decide')
def decision(ctx, key):
    conclusion, = ctx.fields('finding')
    record = payables.claim(ctx,key)
    if record['closed']:
        raise BusinessError('异议已办结')
    deduction = int(ctx.data.get('deduction',0))
    entry = payables.get_item(ctx,record['obligation'])
    date = ctx.data.get('date',ctx.today)
    stamp = None
    if deduction:
        journal.ensure_open(ctx,date)
        voucher = journal.Voucher('mall-dispute',key,conclusion,office.clerk(ctx),date,'concession')
        code = '2241' if entry['kind']=='retention' else '2203'
        voucher.line(code,deduction,'争议款核减',entry['counter'],entry['tenant'])
        voucher.line('6051',-deduction,'往来处理',entry['counter'],entry['tenant'])
        stamp = voucher.post(ctx)
    ctx.db.execute(
        """UPDATE mall.mall_claim SET closed=?,state='closed',deduction=?,finding=?,
           resolution=?,voucher=? WHERE id=?""",
        (date,deduction,conclusion,office.clerk(ctx),stamp,key))
    case_note(ctx,key,'close',conclusion,deduction,ctx.data.get('attachment'))
    office.log(ctx,'dispute',key,'close',conclusion,tenant=entry['tenant'],lease=entry['lease'],
               body={'deduction':deduction,'voucher':stamp})
    return details(ctx,key)


@get('/mall/claim-analysis')
def follow_up(ctx):
    span = period.selection(ctx)
    entries = ctx.rows(
        '''SELECT * FROM mall.mall_claim WHERE store_id=? AND opened<=?
           AND (closed IS NULL OR closed>=?)''',(ctx.store_id,span.end,span.start))
    by = ctx.data.get('group','category')
    groups = defaultdict(Counter)
    for entry in entries:
        balance = groups[entry[by]]
        amount = entry['amount']
        if entry['opened']<span.start:
            balance.update(opening=amount)
        else:
            balance.update(new=amount,created=1)
        if entry['closed'] and entry['closed']<=span.end:
            gap = (period.date_of(entry['closed'])-period.date_of(entry['opened'])).days
            balance.update(handled=1,deducted=entry['deduction'],settled=amount,days=gap)
        else:
            balance.update(pending=amount,open=1)
            if entry['due_at']<span.end:
                balance.update(late=amount,overdue=1)
    rows = []
    for name,sums in groups.items():
        rows.append({'key':name,**sums,'mean':period.ratio(sums['days'],sums['handled']),
                     'charge_bp':period.percentages(sums['deducted'],sums['settled'])})
    return {**span.fields,'group':by,'rows':rows}
