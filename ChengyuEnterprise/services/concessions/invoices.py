"""商户到票和按营业日报归集的应付款核对。"""

from collections import Counter,defaultdict
import json

from infrastructure.runtime import BusinessError, encode
from infrastructure.transport import get,post
from integrations.legacy.depstore import seller_report
from services.reporting import period
from . import letters, office


MEASURES = ('sales','tax','commission','retention','payable')


def unpack(row):
    row['fields'] = json.loads(row['fields'])
    return row


@get('/mall/invoices')
def inbox(ctx):
    query = 'SELECT * FROM mall.merchant_invoice WHERE store_id=?'
    args = [ctx.store_id]
    for field in ('number','tenant','origin','dated','decision','received','operator'):
        if ctx.data.get(field):
            query += ' AND '+field+'=?'
            args.append(ctx.data[field])
    if ctx.data.get('month'):
        query += ' AND substr(dated,1,7)=?'
        args.append(ctx.data['month'])
    return ctx.page(query,args,order='received DESC,id DESC',convert=unpack)


@get('/mall/invoices/<key>')
def detail(ctx,key):
    return unpack(ctx.one(
        'SELECT * FROM mall.merchant_invoice WHERE id=?',(key,),missing='未登记该收票单'))


def receive(ctx,number,tenant,line):
    key = ctx.serial('MTX')
    values = {column:int(line[column]) for column in MEASURES if line.get(column) is not None}
    if 'payable' not in values:
        raise BusinessError('请登记商户发票金额')
    ctx.db.execute(
        '''INSERT INTO mall.merchant_invoice(id,store_id,tenant,currency,number,origin,dated,
           received,value,fields,cancel,paper,memo,entered,operator)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
        (key,ctx.store_id,tenant,ctx.store['currency'],number,line['folio'],
         line.get('dated',ctx.today),line.get('received',ctx.today),values['payable'],
         encode(values),int(line.get('cancel',False)),line.get('paper'),line.get('memo'),
         ctx.now,office.clerk(ctx)))
    return key


@post('/mall/invoices')
def record(ctx):
    number,tenant = ctx.fields('number','tenant')
    rows = ctx.data.get('lines') or [ctx.data]
    items = []
    for line in rows:
        data = {**ctx.data,**line}
        key = receive(ctx,number,tenant,data)
        items.append(detail(ctx,key))
    total = sum(r['value']*(-1 if r['cancel'] else 1) for r in items)
    office.log(ctx,'invoice',number,'record','登记商户来票',tenant=tenant,
               body={'sum':total,'count':len(items)})
    return {'number':number,'tenant':tenant,'items':items,'amount':total}


@post('/mall/invoices/<key>/review')
def review(ctx,key):
    decision, = ctx.fields('decision')
    current = detail(ctx,key)
    ctx.db.execute(
        'UPDATE mall.merchant_invoice SET decision=?,decided=?,reviewer=? WHERE id=?',
        (decision,ctx.now,office.clerk(ctx),key))
    if decision=='accept':
        ctx.db.execute(
            '''UPDATE mall.mall_obligation SET invoice=? WHERE source=? AND tenant=?
               AND origin='folio' AND status='posted' ''',
            (current['number'],current['origin'],current['tenant']))
    office.log(ctx,'invoice',key,decision,'收票复核',tenant=current['tenant'])
    return detail(ctx,key)


def received(ctx, criteria):
    span = period.selection(ctx,criteria)
    query = """SELECT * FROM mall.merchant_invoice WHERE store_id=?
               AND (decision IS NULL OR decision<>'return')
               AND dated BETWEEN ? AND ? AND received<=?"""
    params = [ctx.store_id,*span.values,criteria.get('as_of',ctx.today)]
    if criteria.get('tenant'):
        query += ' AND tenant=?'
        params.append(criteria['tenant'])
    if criteria.get('approved'):
        query += " AND decision='accept'"
    return ctx.rows(query+' ORDER BY number,id',params)


def compare(ctx, criteria):
    if criteria.get('notice'):
        overview = letters.original(ctx,criteria['notice'])['statement']
        criteria = {**criteria,'from':overview['first'],'to':overview['through']}
    else:
        overview = letters.ledger(ctx,criteria)
    receipts = received(ctx,criteria)
    processed = []
    registered = defaultdict(list)
    for row in receipts:
        registered[row['tenant'],row['origin']].append({
            'id':row['id'],'number':row['number'],'value':row['value'],'cancel':bool(row['cancel']),
            'arrived':row['received'],'state':row['decision']
        })
        processed.append({
            'invoice':row['origin'],'seller':row['tenant'],'currency':row['currency'],
            'cancel':bool(row['cancel']),**json.loads(row['fields'])
        })
    result = seller_report.compare_invoices(overview,processed,int(criteria.get('tolerance',0)))
    for item in result['details']:
        item['papers'] = registered[item['seller'],item['invoice']]
    return result


@get('/mall/invoice-check')
def audit(ctx):
    return compare(ctx,ctx.data)


@post('/mall/invoice-requests')
def reminders(ctx):
    expected, = ctx.fields('expected')
    result = compare(ctx,ctx.data)
    merchants = defaultdict(list)
    for item in result['details']:
        if item['state'] not in ('awaiting','different'):
            continue
        merchants[item['seller']].append(item)
    keys = []
    for code,entries in merchants.items():
        key = ctx.serial('MTXQ')
        total = Counter()
        for item in entries:
            total.update(expected=item['expected'],reported=item['reported'],difference=item['difference'])
        ctx.db.execute(
            """INSERT INTO mall.merchant_request(id,store_id,tenant,number,items,totals,
               actor,requested,expected,state) VALUES(?,?,?,?,?,?,?,?,?,'pending')""",
            (key,ctx.store_id,code,ctx.data.get('notice') or key,encode(entries),encode(total),
             office.clerk(ctx),ctx.now,expected))
        office.log(ctx,'invoice',key,'request','到票核对联系单',tenant=code,body=total)
        keys.append(key)
    return {'items':keys,'count':len(keys),'states':result['statuses']}


def data(row):
    for field in ('items','totals'):
        row[field] = json.loads(row[field])
    return row


@get('/mall/invoice-requests')
def pending(ctx):
    sql = 'SELECT * FROM mall.merchant_request WHERE store_id=?'
    params = [ctx.store_id]
    for key in ('state','tenant','number','actor'):
        if ctx.data.get(key):
            sql += ' AND '+key+'=?'
            params.append(ctx.data[key])
    if ctx.data.get('late'):
        sql += " AND expected<? AND state='pending'"
        params.append(ctx.today)
    return ctx.page(sql,params,order='expected,id',convert=data)


@post('/mall/invoice-requests/<key>/respond')
def followup(ctx,key):
    row = data(ctx.one('SELECT * FROM mall.merchant_request WHERE id=?',(key,),missing='联系单未登记'))
    decision,memo = ctx.fields('decision','memo')
    ctx.db.execute(
        'UPDATE mall.merchant_request SET state=?,expected=? WHERE id=?',
        (decision,ctx.data.get('expected') or row['expected'],key))
    office.log(ctx,'invoice',key,decision,memo,tenant=row['tenant'])
    return data(ctx.one('SELECT * FROM mall.merchant_request WHERE id=?',(key,)))
