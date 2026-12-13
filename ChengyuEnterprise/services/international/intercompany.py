"""往来联络单。经办机构按原币开单，受益机构在到货或服务结束时确认。"""

import json

from foundation.forex import convert
from infrastructure.runtime import BusinessError, Request, encode
from infrastructure.transport import get, post
from services.finance.journal import Voucher, ensure_open
from services.stock import transfer
from services.stock.book import as_money
from . import partners, rates


KINDS = {
    'stock': ('调拨货款','1406','1405'),
    'service': ('委托服务','6003','6601'),
    'advance': ('代垫代付','1002','6604'),
    'promotion': ('联合宣传','6051','6602'),
    'freight': ('配送分摊','6002','6402'),
    'packaging': ('周转箱回收','1481','1481')
}


def bill(ctx, key):
    return ctx.one('SELECT * FROM branch_order WHERE id=?',(key,),missing='查无该往来联络单')


def translate(ctx, source, target, on, value, stream='treasury'):
    if source == target:
        return value
    origin = rates.board(ctx,source,on,stream=stream)
    receiving = rates.board(ctx,target,on,stream=stream)
    return convert(value,source,target,origin['rate'],receiving['rate'])


def inventory_rows(ctx, key, shop):
    ticket = transfer.detail(ctx, key)
    if ticket['warehouse_id'] != ctx.store['warehouse_id']:
        raise BusinessError('请交发出仓属店开票')
    if ticket['to_warehouse_id'] != shop['warehouse_id']:
        raise BusinessError('目的仓与结算机构不符')
    if ticket['status'] != 'received':
        raise BusinessError('收货后再办理内部结算')
    result = []
    for row in ticket['lines']:
        if row['received_milli']:
            result.append({
                'name':row['name'], 'sku':row['sku'], 'unit':row['unit'],
                'price':row['cost'], 'qty_milli':row['qty_milli']
            })
    return result


def quote_lines(ctx, target, kind, document):
    rows = ctx.data.get('lines')
    if not rows and kind=='stock':
        rows = inventory_rows(ctx, document, target)
    if not rows and ctx.data.get('amount'):
        rows = [dict(name=ctx.data.get('title',KINDS[kind][0]),price=ctx.data['amount'])]
    if not rows:
        raise BusinessError('请填写需摊付的商品或费用')
    result = []
    for index, row in enumerate(rows,1):
        price, qty = int(row['price']), int(row.get('qty_milli',1000))
        result.append({
            'position':index, 'concept':row['name'], 'unit':row.get('unit','项'),
            'price':price, 'qty_milli':qty, 'total':as_money(price,qty),
            'sku':row.get('sku'), 'department':row.get('department')
        })
    return result


def in_use(ctx, partner, tag):
    return ctx.value(
        """SELECT SUM(amount) FROM branch_order WHERE agreement=? AND destination=?
           AND status IN ('pending','confirmed','clearing')""",(tag,partner),0)


def estimate(ctx):
    tag, destination, ref = ctx.fields('agreement','destination','document')
    target = partners.storefront(ctx, destination)
    if destination == ctx.store_id:
        raise BusinessError('请开给其他机构，门店内部用费用转账')
    kind = ctx.data.get('kind','service')
    if kind not in KINDS:
        raise BusinessError('请选择开单项目')
    contract = partners.get_agreement(ctx, tag)
    day = rates.as_day(ctx.data.get('issued') or ctx.today)
    if not partners.applicable(contract,ctx.store_id,destination,day):
        raise BusinessError('协议不适用于指定机构或开单日期')
    tender = rates.notation(ctx.data.get('currency',ctx.store['currency']))
    rows = quote_lines(ctx, target, kind, ref)
    amount = sum(row['total'] for row in rows)
    if amount <= 0:
        raise BusinessError('结算合计必须大于零')
    remaining = None
    estimate = translate(ctx,tender,contract['settlement'],day,amount)
    if contract['credit_limit']:
        remaining = contract['credit_limit'] - in_use(ctx,destination,tag) - estimate
    return {
        'document':ref,'kind':kind,'agreement':tag,'issued':day,'origin':ctx.store_id,
        'destination':destination,'lines':rows,'currency':tender,'amount':amount,
        'settlement':contract['settlement'],'estimated':estimate,'credit_available':remaining
    }


@post('/intercompany/quote')
def preview(ctx):
    return estimate(ctx)


@post('/intercompany/orders')
def issue(ctx):
    proposal = estimate(ctx)
    if proposal['credit_available'] is not None and proposal['credit_available'] < 0:
        raise BusinessError('该协议的可用额度不足')
    record = ctx.one(
        """SELECT id,status FROM branch_order WHERE origin=? AND document=? AND kind=?
           ORDER BY posted DESC LIMIT 1""",(ctx.store_id,proposal['document'],proposal['kind']))
    if record:
        raise BusinessError('已开往来联络单 '+record['id'])
    key = ctx.serial('IO')
    due = rates.as_day(ctx.data['due']) if ctx.data.get('due') else None
    ctx.db.execute(
        """INSERT INTO branch_order(id,agreement,origin,destination,kind,original,document,issued,
           posted,due,currency,amount,location,status,clerk,memo)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,'pending',?,?)""",
        (key,proposal['agreement'],proposal['origin'],proposal['destination'],proposal['kind'],
         ctx.data.get('original'),proposal['document'],proposal['issued'],ctx.now,due,
         proposal['currency'],proposal['amount'],ctx.data.get('location'),rates.user(ctx),ctx.data.get('memo')))
    ctx.db.executemany(
        """INSERT INTO branch_charge(parent,position,sku,concept,unit,qty_milli,price,total,department)
           VALUES(:parent,:position,:sku,:concept,:unit,:qty_milli,:price,:total,:department)""",
        ({'parent':key,**row} for row in proposal['lines']))
    rates.note(ctx,'order',key,'issue',proposal['document'])
    return detail(ctx,key)


@get('/intercompany/orders')
def orders(ctx):
    args = []
    query = 'SELECT * FROM branch_order WHERE 1'
    if ctx.data.get('workbench') != 'treasury':
        perspective = ctx.data.get('direction')
        if perspective == 'incoming':
            query += ' AND destination=?'
        elif perspective == 'outgoing':
            query += ' AND origin=?'
        else:
            query += ' AND (destination=? OR origin=?)'
            args.append(ctx.store_id)
        args.append(ctx.store_id)
    for col in ('agreement','origin','destination','kind','currency','status','run_id'):
        if ctx.data.get(col):
            query += ' AND '+col+'=?'
            args.append(ctx.data[col])
    for col, test in (('from','>='),('to','<=')):
        if ctx.data.get(col):
            query += ' AND issued'+test+'?'
            args.append(ctx.data[col])
    if ctx.data.get('q'):
        query += ' AND (id LIKE ? OR document LIKE ? OR memo LIKE ?)'
        args.extend(['%'+ctx.data['q']+'%'] * 3)
    return ctx.page(query,args,order='posted DESC,id DESC')


@get('/intercompany/orders/<key>')
def detail(ctx, key):
    row = bill(ctx, key)
    row['lines'] = ctx.rows('SELECT * FROM branch_charge WHERE parent=? ORDER BY position',(key,))
    row['disputes'] = ctx.rows('SELECT * FROM branch_dispute WHERE receipt=? ORDER BY opened',(key,))
    row['entries'] = ctx.rows('SELECT * FROM branch_entry WHERE document=? ORDER BY at',(key,))
    row['log'] = ctx.rows(
        """SELECT store_id,moment,action,operator,memo FROM fx_log
           WHERE entity='order' AND ref=? ORDER BY seq""",(key,))
    if row['basis']:
        row['basis'] = json.loads(row['basis'])
    return row


def party(ctx, key, side, *statuses):
    doc = bill(ctx,key)
    if side and doc[side] != ctx.store_id:
        raise BusinessError('请切换到相应经办网点')
    if doc['status'] not in statuses:
        raise BusinessError('当前状态不能办理此项业务',409)
    return doc


@post('/intercompany/orders/<key>/cancel')
def cancel(ctx, key):
    reason, = ctx.fields('reason')
    party(ctx,key,'origin','pending')
    ctx.db.execute("UPDATE branch_order SET status='cancelled',closed=? WHERE id=?",(ctx.now,key))
    rates.note(ctx,'order',key,'cancel',reason)
    return detail(ctx,key)


@post('/intercompany/orders/<key>/dispute')
def dispute(ctx, key):
    reason, = ctx.fields('reason')
    party(ctx,key,'destination','pending')
    claim = ctx.serial('ID')
    ctx.db.execute(
        """INSERT INTO branch_dispute(id,receipt,opened,reporter,category,counteroffer,description)
           VALUES(?,?,?,?,?,?,?)""",
        (claim,key,ctx.now,rates.user(ctx),ctx.data.get('category','amount'),ctx.data.get('amount'),reason))
    ctx.db.execute("UPDATE branch_order SET status='disputed' WHERE id=?",(key,))
    rates.note(ctx,'order',key,'dispute',reason,{'claim':claim})
    return detail(ctx,key)


@post('/intercompany/orders/<key>/resolve')
def resolve(ctx, key):
    decision, response = ctx.fields('decision','response')
    row = party(ctx,key,'origin','disputed')
    objection = ctx.one(
        'SELECT * FROM branch_dispute WHERE receipt=? AND conclusion IS NULL ORDER BY opened LIMIT 1',
        (key,),missing='未找到待处理的异议')
    if decision == 'accept':
        new_total = int(objection.get('counteroffer') or 0)
        if new_total <= 0:
            raise BusinessError('若终止付款，请选择撤销')
        ctx.db.execute('UPDATE branch_order SET amount=? WHERE id=?',(new_total,key))
    elif decision not in ('deny','withdraw'):
        raise BusinessError('请选择同意、驳回或撤销')
    ctx.db.execute(
        """UPDATE branch_dispute SET response=?,conclusion=?,decision_at=?,handler=?
           WHERE id=?""",(response,decision,ctx.now,rates.user(ctx),objection['id']))
    state = 'cancelled' if decision == 'withdraw' else 'pending'
    ctx.db.execute('UPDATE branch_order SET status=? WHERE id=?',(state,key))
    rates.note(ctx,'order',key,decision,response,{'previous':row['amount']})
    return detail(ctx,key)

def ledger(ctx, branch, row, amount, reason, lines, day, batch=None):
    book = Request(ctx.site,branch,ctx.data,ctx.db)
    ensure_open(book,day)
    document = Voucher('internal',row['id'],reason,rates.user(ctx),day,'internal')
    counterpart = row['destination'] if row['origin'] == branch else row['origin']
    for code,value in lines:
        document.line(code,value,dimension=row['agreement'],counterpart=counterpart)
    key = document.post(book)
    if key:
        ctx.db.execute(
            """INSERT INTO branch_entry(id,document,branch,amount,at,reason,batch_id)
               VALUES(?,?,?,?,?,?,?)""",(key,row['id'],branch,amount,ctx.now,reason,batch))
    return key


def recognize(ctx, record, received):
    partner = partners.get_agreement(ctx, record['agreement'])
    day = record['issued'] if partner['source'] == 'issue' else received
    account = partners.storefront(ctx, record['origin'])
    other = partners.storefront(ctx, record['destination'])
    left, right = account['currency'], other['currency']
    currency = record['currency']
    basis = {code:rates.board(ctx,code,day,stream='treasury') for code in {left,right,currency}}
    amounts = {}
    for code in (left,right):
        amounts[code] = convert(record['amount'],currency,code,basis[currency]['rate'],basis[code]['rate'])
    memo, income, expense = KINDS[record['kind']]
    ledger(ctx,account['id'],record,amounts[left],memo+'应收',
           [('1151',amounts[left]),(income,-amounts[left])],received)
    ledger(ctx,other['id'],record,amounts[right],memo+'应付',
           [(expense,amounts[right]),('2216',-amounts[right])],received)
    return amounts[left],amounts[right],{unit:r['id'] for unit,r in basis.items()}


@post('/intercompany/orders/<key>/accept')
def accept(ctx, key):
    record = party(ctx,key,'destination','pending')
    date = rates.as_day(ctx.data.get('delivered') or ctx.today)
    amount = ctx.data.get('amount')
    if amount is not None and int(amount) != record['amount']:
        raise BusinessError('收货方认可金额与开单金额不同，请登记异议')
    left,right,basis = recognize(ctx, record, date)
    ctx.db.execute(
        """UPDATE branch_order SET delivered=?,receiver=?,confirmed=?,status='confirmed',
              source_value=?,target_value=?,basis=? WHERE id=?""",
        (date,rates.user(ctx),ctx.now,left,right,encode(basis),key))
    rates.note(ctx,'order',key,'accept',ctx.data.get('memo'),{'on':date,'basis':basis})
    return detail(ctx,key)


@get('/intercompany/orders/<key>/counterfoil')
def receipt(ctx, key):
    form = detail(ctx,key)
    source = partners.storefront(ctx,form['origin'])
    target = partners.storefront(ctx,form['destination'])
    amount = sum(r['total'] for r in form['lines'])
    details = []
    for row in form['lines']:
        details.append('%02d  %-12s  %g%s  × %s  = %s' % (
            row['position'],row['concept'],row['qty_milli']/1000,row['unit'],row['price'],row['total']))
    headings = [
        '澄屿商业 · 内部往来联（收款单位留存）', '编号 '+form['id']+'   业务日期 '+form['issued'],
        source['name']+' → '+target['name'], '外部单据 '+form['document']+'   结算协议 '+form['agreement'],
        '金额为 '+form['currency']+' 最小货币单位'
    ]
    summary = [
        '应结金额 '+str(amount)+'   确认日 '+(form['delivered'] or '待确认'),
        '经办人 '+form['clerk']+'   确认人 '+(form['receiver'] or '_______________'),
        '备注 '+(form['memo'] or '')
    ]
    return {
        'id':key,'destination':form['destination'],'currency':form['currency'],'amount':amount,
        'text':'\r\n'.join(headings+['—'*34]+details+['—'*34]+summary)+'\r\n'
    }
