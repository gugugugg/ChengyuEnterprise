"""读取资金室回盘。原回单、核销记录和商户应付保留各自的编号。"""

from base64 import b64decode, b64encode
from collections import Counter, defaultdict
from dataclasses import asdict
import json

from infrastructure.runtime import BusinessError, encode
from infrastructure.transport import get, post
from integrations.legacy.depstore import bank_roll
from . import instructions, office, cash, payables


def source(ctx):
    packets = list(ctx.data.get('receipts') or [])
    raw = None
    if ctx.data.get('content'):
        raw = b64decode(ctx.data['content'])
        text = raw.decode(ctx.data.get('encoding','gb18030'))
        packets.extend(bank_roll.open_exchange(text,bank_roll.CONFIRMATION))
    if not packets:
        raise BusinessError('请提供银行入账明细或回盘文件')
    return packets,raw


def ledger(ctx, key, through):
    journal = instructions.original(ctx,key)['bank']
    parsed = bank_roll.Reconciler(journal,through)
    history = ctx.rows(
        """SELECT a.payload FROM mall.mall_advice a
           JOIN mall.mall_receipt_batch b ON a.batch_id=b.id
           WHERE b.request=? AND a.decision='accepted'
           ORDER BY a.posted,a.id""",(key,))
    for line in history:
        parsed.receive(bank_roll.Advice(**json.loads(line['payload'])))
    return parsed


def identify(ctx, key, packets, through):
    book = ledger(ctx,key,through)
    rows = []
    for position,report in sorted(enumerate(packets,1),key=lambda pair:pair[1]['day']):
        slip = bank_roll.Advice(**report)
        existed = len(book.repeated)
        rejected = len(book.errors)
        waiting = len(book.deferred)
        book.receive(slip)
        card = {'position':position,'payload':asdict(slip)}
        if len(book.errors)>rejected:
            card.update(decision='error',reason=book.errors[-1]['error'])
        elif len(book.repeated)>existed:
            card.update(decision='duplicate',reason='已收回单')
        elif len(book.deferred)>waiting:
            card.update(decision='waiting',reason='尚未到入账日')
        else:
            card.update(decision='accepted',accepted=book.accepted[-1])
        rows.append(card)
    return book,rows


@post('/mall/instructions/<key>/preview')
def compare(ctx, key):
    packets,raw = source(ctx)
    through = ctx.data.get('through',ctx.today)
    book,rows = identify(ctx,key,packets,through)
    decision = Counter(row['decision'] for row in rows)
    return {
        'id':key,'through':through,'counts':dict(decision),'rows':rows,'control':book.summarize()
    }


def parent(ctx, key, number):
    ref = ctx.value(
        '''SELECT id FROM mall.mall_remittance WHERE instruction=? AND transaction_no=?
           ORDER BY created,id LIMIT 1''',(key,number))
    if not ref:
        raise BusinessError('未找到原笔到账回单 '+number)
    return ref


def post_amount(ctx, key, row, report):
    occurred = row['day']
    note = report.request
    claim = payables.get_item(ctx,note['order'])
    fee = row['fee']
    if fee is None:
        fee = 0
        if row['action']=='paid' and not ctx.value(
                'SELECT 1 FROM mall.mall_remittance WHERE instruction=?',(row['ref'],)):
            fee = note['fee']
    reverse = None
    if row['action']=='returned':
        reverse = parent(ctx,row['ref'],row['original'])
    item = {
        'tenant':note['seller'],'fund':note['account'],'transaction_no':row['receipt'],
        'reference':note['order'],'kind':claim['kind'],'bank':note['bank'],'posted':occurred,
        'destination':note['recipient'],'amount':row['amount'],'fee':fee,'reverse_of':reverse,
        'notes':row.get('reason') or note['purpose']
    }
    return cash.post_movement(ctx,item,{'request':key,'instruction':row['ref']})


def register(ctx, request, ref, raw, rows, book):
    ctx.db.execute(
        '''INSERT INTO mall.mall_receipt_batch(id,request,arrived,operator,bank_ref,original,notes)
           VALUES(?,?,?,?,?,?,?)''',
        (ref,request,ctx.now,office.clerk(ctx),ctx.data.get('bank_ref'),raw,ctx.data.get('memo')))
    payments = []
    for item in rows:
        received = ctx.serial('MAD')
        draft = item['payload']
        transfer = None
        if item['decision']=='accepted' and draft['action'] in ('paid','returned'):
            transfer = post_amount(ctx,request,item['accepted'],book.transfers[draft['ref']])
            payments.append(transfer)
        ctx.db.execute(
            '''INSERT INTO mall.mall_advice(id,batch_id,position,instruction,receipt,state,
               posted,payload,decision,response,transfer) VALUES(?,?,?,?,?,?,?,?,?,?,?)''',
            (received,ref,item['position'],draft['ref'],draft['receipt'],draft['action'],draft['day'],
             encode(draft),item['decision'],item.get('reason'),transfer))
    return payments


def update(ctx, key, report):
    summary = report.summarize()
    expected = sum(row['awaiting'] for row in summary['batches'])
    state = 'partial' if expected else 'closed'
    if not summary['accepted']:
        state = 'sent'
    ctx.db.executemany(
        'UPDATE mall.mall_instruction_row SET state=?,settled=? WHERE request=? AND id=?',
        ((row['state'],row['net'],key,row['ref']) for row in summary['details']))
    ctx.db.execute(
        'UPDATE mall.mall_instruction SET state=?,response=?,changed=? WHERE id=?',
        (state,encode(summary['batches']),ctx.now,key))
    return summary


@post('/mall/instructions/<key>/reconcile')
def ingest(ctx, key):
    package = instructions.header(ctx,key)
    if package['state'] not in ('sent','partial','closed'):
        raise BusinessError('付款申请尚未完成交接')
    entries,raw = source(ctx)
    book,rows = identify(ctx,key,entries,ctx.data.get('through',ctx.today))
    seq = ctx.serial('MRB')
    payments = register(ctx,key,seq,raw,rows,book)
    control = update(ctx,key,book)
    counts = dict(Counter(r['decision'] for r in rows))
    office.log(ctx,'instruction',key,'reply','登记回单 '+seq,body=counts)
    return {
        'id':seq,'request':key,'counts':counts,'received':len(rows),'posted':payments,
        'batches':control['batches'],'replacement':control['reissue'],'states':control['states'],
        'rejected':[r for r in rows if r['decision']!='accepted']
    }


@get('/mall/instructions/<key>/audit')
def check(ctx, key):
    header = instructions.header(ctx,key)
    book = ledger(ctx,key,ctx.data.get('through',''))
    result = book.summarize()
    records = ctx.rows(
        '''SELECT b.id,b.arrived,b.operator,b.bank_ref,b.notes,
           count(a.id) AS received,sum(a.decision='error') AS errors,
           sum(a.decision='accepted') AS accepted,sum(a.decision='duplicate') AS duplicates,
           sum(a.decision='waiting') AS waiting
           FROM mall.mall_receipt_batch b LEFT JOIN mall.mall_advice a ON a.batch_id=b.id
           WHERE b.request=? GROUP BY b.id ORDER BY b.arrived,b.id''',(key,))
    return {'header':header,'logs':records,**result}


@get('/mall/advices')
def messages(ctx):
    sql = '''SELECT a.*,b.arrived,b.bank_ref,b.request FROM mall.mall_advice a
        JOIN mall.mall_receipt_batch b ON b.id=a.batch_id
        JOIN mall.mall_instruction h ON h.id=b.request WHERE h.store_id=?'''
    args = [ctx.store_id]
    for field in ('batch_id','instruction','receipt','state','posted','decision','transfer'):
        if ctx.data.get(field):
            sql += ' AND a.'+field+'=?'
            args.append(ctx.data[field])
    if ctx.data.get('request'):
        sql += ' AND b.request=?'
        args.append(ctx.data['request'])

    def detail(row):
        row['payload'] = json.loads(row['payload'])
        return row
    return ctx.page(sql,args,order='b.arrived DESC,b.id DESC,a.position',convert=detail)


@get('/mall/receipt-batches/<key>')
def batch(ctx, key):
    received = ctx.one(
        '''SELECT id,request,arrived,operator,bank_ref,notes,length(original) AS bytes
           FROM mall.mall_receipt_batch WHERE id=?''',(key,),missing='没有此份回盘')
    entries = ctx.rows('SELECT * FROM mall.mall_advice WHERE batch_id=? ORDER BY position',(key,))
    counts = Counter()
    for row in entries:
        row['payload'] = json.loads(row['payload'])
        counts[row['decision']] += 1
    return {**received,'rows':entries,'counts':dict(counts)}


@get('/mall/receipt-batches/<key>/download')
def download(ctx, key):
    received = batch(ctx,key)
    original = ctx.value('SELECT original FROM mall.mall_receipt_batch WHERE id=?',(key,))
    if original:
        raw = original
    else:
        values = [item['payload'] for item in received['rows']]
        data = bank_roll.print_exchange(values,bank_roll.CONFIRMATION,'gb18030')
        raw = data['text'].encode(data['encoding'])
    return {'name':key+'.bfr','content':b64encode(raw).decode('ascii'),'bytes':len(raw)}


@post('/mall/receipt-batches/<key>/reopen')
def reread(ctx, key):
    document = batch(ctx,key)
    selected = [r for r in document['rows'] if r['decision']=='waiting']
    if not selected:
        raise BusinessError('本次回盘没有待入账明细')
    ctx.data['receipts'] = [r['payload'] for r in selected]
    ctx.data['bank_ref'] = document['bank_ref']
    result = ingest(ctx,document['request'])
    if result['posted']:
        ctx.db.executemany(
            "UPDATE mall.mall_advice SET decision='forwarded',response=? WHERE id=?",
            ((result['id'],rec['id']) for rec in selected))
    return result


@get('/mall/treasury')
def summary(ctx):
    fund = cash.index(ctx)
    totals = Counter()
    merchants = defaultdict(Counter)
    slips = ctx.rows(
        '''SELECT r.*,p.state AS batch_state FROM mall.mall_instruction_row r
           JOIN mall.mall_instruction p ON r.request=p.id
           WHERE r.store_id=? AND p.settlement<=? AND p.state NOT IN ('cancelled','returned')''',
        (ctx.store_id,fund['as_of']))
    for row in slips:
        state = row['batch_state']
        for holder in (totals,merchants[row['tenant']]):
            holder.update(requested=row['amount'],fee=row['fee'],count=1,paid=row['settled'])
            if state=='draft':
                holder.update(proposed=row['amount'])
            elif row['state'] in ('requested','unconfirmed','partial','accepted'):
                holder.update(waiting=row['amount']-row['settled'])
            elif row['amount']!=row['settled']:
                holder.update(replace=row['amount']-row['settled'])
    return {**fund,'payments':dict(totals),'tenants':[{'tenant':k,**v} for k,v in merchants.items()]}
