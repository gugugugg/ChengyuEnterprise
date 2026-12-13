"""跨机构债权抵消、净额清算和收付款匹配。"""

from collections import Counter, defaultdict
from io import StringIO
import csv
import json

from foundation.clearing_fx import clearing_round, clearing_statement, issue_calendar
from infrastructure.runtime import BusinessError, encode
from infrastructure.transport import get, post
from services.international import intercompany as io
from . import partners, rates


def holidays(ctx):
    return [r['date'] for r in ctx.rows(
        "SELECT date FROM fx_bank_day WHERE region=? AND mode='closed'",(ctx.store['region'],))]


def calculation(ctx):
    day = rates.as_day(ctx.data.get('as_of') or ctx.today)
    closing = day+'T23:59:59'
    sql = """SELECT id AS ref,origin,destination,agreement AS contract,issued AS at,
                    amount,currency,kind,delivered AS delivery,due,original,memo AS note,
                    status='confirmed' AS confirmed FROM branch_order
             WHERE run_id IS NULL AND status IN ('confirmed','pending','disputed')
             AND issued<=?"""
    args = [day]
    for field in ('agreement','currency','origin','destination'):
        if ctx.data.get(field):
            args.append(ctx.data[field])
            sql += ' AND '+field+'=?'
    rows = ctx.rows(sql+' ORDER BY issued,posted,id',args)
    if ctx.data.get('orders'):
        chosen = set(ctx.data['orders'])
        rows = [r for r in rows if r['ref'] in chosen]
    return clearing_round(
        partners.office_records(ctx), partners.agreements(ctx),
        rates.native_quotes(ctx,day,stream='treasury'), rows, closing, holidays(ctx))


@get('/intercompany/forecast')
def preview(ctx):
    result = calculation(ctx)
    result['calendar'] = issue_calendar(result,holidays(ctx),int(ctx.data.get('delay',1)))
    return result


def batch(ctx, key):
    return ctx.one('SELECT * FROM branch_batch WHERE id=?',(key,),missing='未查询到当次清算')


def stage(ctx, key, *options):
    row = batch(ctx,key)
    if row['status'] not in options:
        raise BusinessError('当前清算批次不支持此操作',409)
    return row


def bank_replies(ctx, key):
    rows = ctx.rows(
        """SELECT id AS ref,direction,paid_at AS at,currency,amount,account,memo,
           instruction,fee FROM branch_response WHERE batch_id=? AND status<>'ignored'
           ORDER BY imported,id""",(key,))
    return rows


def match(ctx, record):
    return clearing_statement(json.loads(record['sheet']),bank_replies(ctx,record['id']))


@get('/intercompany/runs')
def history(ctx):
    sql = """SELECT id,as_of,created,agreement,status,author,release_at,closed,recall_reason,
             (SELECT count(*) FROM branch_remit i WHERE i.batch_id=b.id) AS instructions,
             (SELECT count(*) FROM branch_order o WHERE o.run_id=b.id) AS orders
             FROM branch_batch b WHERE 1=1"""
    args = []
    for col in ('agreement','status','as_of'):
        if ctx.data.get(col):
            sql += ' AND b.'+col+'=?'
            args.append(ctx.data[col])
    return ctx.page(sql,args,order='created DESC,id DESC')


@get('/intercompany/runs/<key>')
def detail(ctx, key):
    record = batch(ctx,key)
    reconciliation = match(ctx,record)
    record['sheet'] = json.loads(record['sheet'])
    record['accounting'] = ctx.rows('SELECT * FROM branch_entry WHERE batch_id=? ORDER BY at',(key,))
    record['reconciliation'] = reconciliation
    record['replies'] = ctx.rows(
        'SELECT * FROM branch_response WHERE batch_id=? ORDER BY imported,id',(key,))
    record['instructions'] = ctx.rows(
        'SELECT * FROM branch_remit WHERE batch_id=? ORDER BY position',(key,))
    record['waiting'] = sum(1 for row in record['instructions'] if row['status']!='closed')
    record['in_transit'] = []
    totals = defaultdict(Counter)
    for line in reconciliation['instructions']:
        group = totals[line['currency']]
        for field in ('amount','sent','received','in_transit','payable','receivable','fee_outstanding'):
            group[field] += line[field]
    for tender,data in sorted(totals.items()):
        record['in_transit'].append({'currency':tender,**data})
    return record


@post('/intercompany/runs')
def create(ctx):
    result = calculation(ctx)
    if not result['items']:
        raise BusinessError('当前范围暂无双方已确认的应收付项目')
    key = ctx.serial('IC')
    ctx.db.execute(
        """INSERT INTO branch_batch(id,as_of,created,agreement,status,author,sheet)
           VALUES(?,?,?,?,'draft',?,?)""",
        (key,result['as_of'][:10],ctx.now,ctx.data.get('agreement'),rates.user(ctx),encode(result)))
    ctx.db.executemany(
        """UPDATE branch_order SET run_id=?,status='clearing' WHERE id=?""",
        ((key,item['ref']) for item in result['items']))
    ctx.db.executemany(
        """INSERT INTO branch_remit(batch_id,position,instruction,due,payer,payee,currency,
           amount,fee,status) VALUES(?,?,?,?,?,?,?,?,?,'draft')""",
        ((key,i,row['ref'],row['due'],row['payer'],row['payee'],row['currency'],row['amount'],row['fee'])
         for i,row in enumerate(result['instructions'],1)))
    rates.note(ctx,'batch',key,'reserve',data=ctx.data)
    return detail(ctx,key)


@post('/intercompany/runs/<key>/release')
def release(ctx, key):
    stage(ctx,key,'draft')
    ctx.db.execute("UPDATE branch_batch SET release_at=?,status='sent' WHERE id=?",(ctx.now,key))
    ctx.db.execute("UPDATE branch_remit SET status='sent' WHERE batch_id=?",(key,))
    rates.note(ctx,'batch',key,'release',ctx.data.get('memo'))
    return detail(ctx,key)


@post('/intercompany/runs/<key>/cancel')
def recall(ctx, key):
    reason, = ctx.fields('reason')
    stage(ctx,key,'draft','sent')
    posted = ctx.value('SELECT SUM(received) FROM branch_remit WHERE batch_id=?',(key,),0)
    if posted:
        raise BusinessError('收款行已入账，请先办理退款')
    ctx.db.execute(
        "UPDATE branch_batch SET status='cancelled',recall_reason=?,closed=? WHERE id=?",
        (reason,ctx.now,key))
    ctx.db.execute("UPDATE branch_remit SET status='cancelled' WHERE batch_id=?",(key,))
    ctx.db.execute("UPDATE branch_order SET status='confirmed',run_id=NULL WHERE run_id=?",(key,))
    rates.note(ctx,'batch',key,'recall',reason)
    return detail(ctx,key)


@get('/intercompany/runs/<key>/file')
def instruction_file(ctx, key):
    record = stage(ctx,key,'sent','closed')
    sheet = json.loads(record['sheet'])
    data = StringIO()
    writer = csv.writer(data)
    writer.writerow(['清算单','委托号','付款账户','收款账户','币种','转出金额','手续费','付款日','摘要'])
    output = 0
    for row in sheet['instructions']:
        if ctx.data.get('payer') and ctx.data['payer'] != row['payer']:
            continue
        if ctx.data.get('date') and row['due'] > ctx.data['date']:
            continue
        writer.writerow([key,row['ref'],row['from_account'],row['to_account'],row['currency'],
                         row['amount'],row['fee'],row['due'],'澄屿内部往来 '+row['contract']])
        output += 1
    return {'name':key+'-支付联.csv','text':data.getvalue(),'rows':output,'as_of':record['as_of']}


def reconcile(ctx, record):
    key = record['id']
    result = match(ctx,record)
    ctx.db.executemany(
        "UPDATE branch_response SET status='matched',reference=? WHERE id=?",
        ((row['instruction'],row['ref']) for row in result['matches']))
    ctx.db.executemany(
        "UPDATE branch_response SET status='review',reference=NULL WHERE id=?",
        ((row['ref'],) for row in result['pending']))
    for row in result['instructions']:
        complete = not (row['payable'] or row['receivable'])
        state = 'closed' if complete else 'sent'
        ctx.db.execute(
            """UPDATE branch_remit SET sent=?,received=?,fee_posted=fee-?,status=?
               WHERE batch_id=? AND instruction=?""",
            (row['sent'],row['received'],row['fee_outstanding'],state,key,row['ref']))
    return detail(ctx,key)


def parse(text):
    for row in csv.DictReader(StringIO(text.lstrip('\ufeff'))):
        yield {
            'bank_ref':row['回执号'],'account':row['账号'],'currency':row['币种'],
            'direction':{'借':'debit','贷':'credit'}[row['方向']],
            'amount':int(row['金额']),'paid_at':row['入账日'],'fee':int(row.get('费用') or 0),
            'instruction':row.get('委托号'),'memo':row.get('摘要')
        }


@post('/intercompany/runs/<key>/post')
def receive(ctx, key):
    record = stage(ctx,key,'sent')
    lines = ctx.data.get('entries') or parse(ctx.data.get('text',''))
    loaded = 0
    skipped = 0
    for row in lines:
        previous = ctx.value(
            """SELECT id FROM branch_response WHERE batch_id=? AND bank_ref=? AND status<>'ignored'""",
            (key,row['bank_ref']))
        if previous:
            skipped += 1
            continue
        if row['direction'] not in ('debit','credit'):
            raise BusinessError('方向应为银行借方或贷方')
        paid = rates.as_day(row.get('paid_at') or ctx.today)
        ref = ctx.serial('IR')
        ctx.db.execute(
            """INSERT INTO branch_response(id,batch_id,imported,bank_ref,direction,account,amount,
                currency,paid_at,fee,instruction,operator,memo,status)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,'imported')""",
            (ref,key,ctx.now,row['bank_ref'],row['direction'],row['account'],int(row['amount']),
             rates.notation(row['currency']),paid,int(row.get('fee',0)),row.get('instruction'),
             rates.user(ctx),row.get('memo')))
        loaded += 1
    rates.note(ctx,'batch',key,'import',data={'received':loaded,'duplicates':skipped})
    return {**reconcile(ctx,record),'imported':loaded,'duplicates':skipped}


@post('/intercompany/responses/<key>/review')
def review(ctx, key):
    row = ctx.one('SELECT * FROM branch_response WHERE id=?',(key,),missing='未找到该回单')
    batch_id = row['batch_id']
    record = stage(ctx,batch_id,'sent')
    if ctx.data.get('ignore'):
        status = 'ignored'
        tag = row['instruction']
    else:
        status = 'imported'
        tag, = ctx.fields('instruction')
    ctx.db.execute(
        'UPDATE branch_response SET instruction=?,memo=?,status=? WHERE id=?',
        (tag,ctx.data.get('memo'),status,key))
    rates.note(ctx,'reply',key,status,ctx.data.get('memo'),{'source':batch_id,'tag':tag})
    return reconcile(ctx,record)

def settle_book(ctx, key, day, row, item, fee):
    source = row['origin']
    target = row['destination']
    payer = partners.storefront(ctx,target)
    payee = partners.storefront(ctx,source)
    code = item['settlement']
    offset = item['offset']
    principal = item['remaining']
    s_offset = io.translate(ctx,code,payee['currency'],day,offset)
    s_payment = io.translate(ctx,code,payee['currency'],day,principal)
    t_offset = io.translate(ctx,code,payer['currency'],day,offset)
    t_payment = io.translate(ctx,code,payer['currency'],day,principal)
    service = io.translate(ctx,code,payer['currency'],day,fee)
    received = row['source_value']
    owed = row['target_value']
    s_gain = s_offset+s_payment-received
    t_gain = owed-t_offset-t_payment
    left = io.ledger(ctx,source,row,s_payment,'清算收款',[
        ('1002',s_payment), ('1152',s_offset), ('1151',-received), ('6101',-s_gain)
    ],day,key)
    right = io.ledger(ctx,target,row,-t_payment,'清算付款',[
        ('2216',owed), ('1152',-t_offset), ('1002',-t_payment-service),
        ('6603',service), ('6101',-t_gain)
    ],day,key)
    return {
        'document':row['id'],'debit':right,'credit':left,
        'income_fx':s_gain,'expense_fx':t_gain,'fee':service
    }


@post('/intercompany/runs/<key>/close')
def close(ctx, key):
    record = stage(ctx,key,'sent')
    summary = detail(ctx,key)
    if summary['waiting']:
        raise BusinessError('双方银行回执尚未结清')
    day = rates.as_day(ctx.data.get('booked') or ctx.today)
    sheet = json.loads(record['sheet'])
    charges = {}
    for action in sheet['instructions']:
        for portion in action['lines']:
            charges[portion['ref']] = portion['fee']
    documents = []
    for item in sheet['items']:
        row = io.bill(ctx,item['ref'])
        posted = settle_book(ctx,key,day,row,item,charges.get(item['ref'],0))
        documents.append(posted)
    ctx.db.execute("UPDATE branch_batch SET status='closed',closed=? WHERE id=?",(ctx.now,key))
    ctx.db.execute("UPDATE branch_order SET status='paid',closed=? WHERE run_id=?",(ctx.now,key))
    rates.note(ctx,'batch',key,'close',ctx.data.get('memo'),{'documents':documents,'date':day})
    return {**detail(ctx,key),'vouchers':documents}


@get('/intercompany/runs/<key>/allocations')
def allocation(ctx, key):
    record = detail(ctx,key)
    paid = {r['instruction']:r for r in record['instructions']}
    traces = {}
    for order in record['sheet']['items']:
        traces[order['ref']] = {
            'ref':order['ref'], 'origin':order['origin'], 'destination':order['destination'],
            'currency':order['settlement'], 'face_value':order['gross'], 'multilateral':order['offset'],
            'sent':0, 'received':0, 'fee':0, 'due':order['due'], 'batch_id':key
        }
    for batch in record['sheet']['instructions']:
        status = paid[batch['ref']]
        for term in batch['lines']:
            row = traces[term['ref']]
            for field in ('sent','received'):
                row[field] = round(status[field]*term['amount']/batch['amount'])
            row['fee'] = term['fee']
            row['instruction'] = batch['ref']
    for row in traces.values():
        row['pending'] = row['face_value']-row['multilateral']-row['received']
        row['floating'] = row['sent']-row['received']
    return list(traces.values())
