"""付款建议、渠道拆批和资金专户预占。"""

from base64 import b64encode
from collections import Counter, defaultdict
from dataclasses import asdict
import json
from zlib import compress, decompress

from foundation import disbursement
from infrastructure.runtime import BusinessError, encode
from infrastructure.transport import get, post
from integrations.legacy.depstore import bank_roll, ledger
from services.merchandise.baskets import codes
from . import cash, office, agreements, payables


FIELDS = '''id,store_id,settlement,title,currency,total,charges,orders,parties,
            creator,created,issued,reviewer,state,report,delivered,response,changed'''


def header(ctx, key):
    return ctx.one(
        'SELECT '+FIELDS+' FROM mall.mall_instruction WHERE id=? AND store_id=?',
        (key,ctx.store_id),missing='未编制此批次')


def original(ctx, key):
    blob = ctx.value('SELECT snapshot FROM mall.mall_instruction WHERE id=?',(key,))
    return json.loads(decompress(blob))


def spec(ctx, key):
    return json.loads(ctx.value('SELECT specification FROM mall.mall_instruction WHERE id=?',(key,)))


def tranches(ctx, key):
    return ctx.rows('SELECT * FROM mall.mall_instruction_row WHERE request=? ORDER BY seq',(key,))


def outstanding(ctx):
    rows = ctx.rows(
        """SELECT r.obligation,sum(r.amount-r.settled) AS reserved
             FROM mall.mall_instruction_row r JOIN mall.mall_instruction h ON h.id=r.request
            WHERE r.store_id=? AND h.state IN ('authorized','sent','partial')
              AND r.state IN ('requested','unconfirmed','partial','accepted') GROUP BY r.obligation""",
        (ctx.store_id,))
    return {r['obligation']:r['reserved'] for r in rows}


def claims(ctx, day, data):
    accounting = payables.compile_book(ctx,{'tenant':data.get('tenant'),'as_of':day})
    reserved = outstanding(ctx)
    selected = set(codes(data.get('orders')))
    sources = set(codes(data.get('kinds')))
    active = []
    held = []
    for entry in accounting['settlement']['items']:
        if selected and entry['ref'] not in selected:
            continue
        if sources and entry['kind'] not in sources:
            continue
        if data.get('due_by') and entry['maturity']>data['due_by']:
            continue
        if data.get('contract') and entry['contract']!=data['contract']:
            continue
        paid = reserved.get(entry['ref'],0)
        if paid or entry['available']<entry['remaining']:
            held.append({
                'id':entry['ref'],'tenant':entry['seller'],'outstanding':entry['remaining'],
                'blocked':entry['remaining']-entry['available'],'in_progress':paid,
                'state':entry['stage']
            })
        free = max(0,entry['available']-paid)
        if free:
            active.append({**entry,'available':free})
    accepted,deferred = ledger.eligible({'as_of':day,'items':active},accounting['sellers'])
    return accepted,accounting['sellers'],deferred,held


def proposal(ctx, data, key):
    day = data.get('as_of',ctx.today)
    balance,sellers,pending,retained = claims(ctx,day,data)
    chosen = set(codes(data.get('funds')))
    channels = [cash.channel(fund) for fund in cash.available(ctx,day) if not chosen or fund['id'] in chosen]
    if not channels:
        raise BusinessError('请先登记资金专户')
    journal = disbursement.propose_transfers(
        balance,channels,key,partial=data.get('partial',True),remitting=data.get('remitting') or day,
        calendar=asdict(agreements.calendar(ctx)),urgent_days=int(data.get('urgent_days',30)))
    group = bank_roll.bank_exchange(journal,sellers,data.get('specs'))
    summary = Counter()
    for row in group['instructions']:
        summary.update(amount=row['amount'],fees=row['fee'],total=row['cost'],count=1)
    return {
        'as_of':day,'bank':group,'plan':journal,'unavailable':pending,'restricted':retained,
        'totals':dict(summary),'parties':len({r['seller'] for r in group['instructions']}),
        'to_remit':sum(entry['available'] for entry in balance['items'])
    }


@post('/mall/instructions/preview')
def preview(ctx):
    return proposal(ctx,ctx.data,'AP-'+ctx.today.replace('-',''))


@post('/mall/instructions')
def prepare(ctx):
    key = ctx.serial('MPR')
    package = proposal(ctx,ctx.data,key)
    if not package['bank']['instructions']:
        raise BusinessError('所选商户在该日没有可安排的付款，请核对到期日与余额')
    totals = package['totals']
    ctx.db.execute(
        """INSERT INTO mall.mall_instruction(id,store_id,settlement,title,currency,total,
           charges,orders,parties,creator,created,specification,snapshot,state)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,'draft')""",
        (key,ctx.store_id,package['as_of'],ctx.data.get('title') or '商户付款 '+package['as_of'],
         ctx.store['currency'],totals['amount'],totals['fees'],totals['count'],package['parties'],
         office.clerk(ctx),ctx.now,encode(ctx.data),compress(encode(package).encode('utf-8'))))
    ctx.db.executemany(
        """INSERT INTO mall.mall_instruction_row(request,seq,id,store_id,tenant,obligation,
           fund,destination,amount,fee,expected,settled,state) VALUES(?,?,?,?,?,?,?,?,?,?,?,0,'requested')""",
        ((key,sequence,row['ref'],ctx.store_id,row['seller'],row['order'],row['account'],
          row['recipient'],row['amount'],row['fee'],row['arrival'])
         for sequence,row in enumerate(package['bank']['instructions'],1)))
    office.log(ctx,'instruction',key,'prepare','申请商户结付',body=dict(totals))
    return info(ctx,key)


@get('/mall/instructions')
def logbook(ctx):
    sql = 'SELECT '+FIELDS+' FROM mall.mall_instruction WHERE store_id=?'
    args = [ctx.store_id]
    for key in ('creator','reviewer','settlement','state'):
        if ctx.data.get(key):
            sql += ' AND '+key+'=?'
            args.append(ctx.data[key])
    if ctx.data.get('tenant'):
        sql += ' AND id IN (SELECT request FROM mall.mall_instruction_row WHERE tenant=?)'
        args.append(ctx.data['tenant'])
    return ctx.page(sql,args,order='created DESC,id DESC')


@get('/mall/instructions/<key>')
def info(ctx, key):
    item = header(ctx,key)
    rows = tranches(ctx,key)
    item['rows'] = rows
    item['settled'] = sum(r['settled'] for r in rows)
    item['states'] = dict(Counter(r['state'] for r in rows))
    item['settings'] = spec(ctx,key)
    shipment = original(ctx,key)
    item['pending'] = shipment['plan']['pending']
    item['tellers'] = shipment['plan']['tellers']
    item['batches'] = [{k:v for k,v in b.items() if k!='text'} for b in shipment['bank']['batches']]
    item['returned'] = shipment['bank']['held']
    return item


@get('/mall/instructions/<key>/compare')
def compare(ctx, key):
    signed = header(ctx,key)
    initial = original(ctx,key)
    changed = spec(ctx,key)
    changed.update(ctx.data)
    changed['as_of'] = ctx.data.get('as_of',ctx.today)
    later = proposal(ctx,changed,key)

    def group(plan):
        costs = defaultdict(Counter)
        for row in plan['bank']['instructions']:
            costs[row['order'],row['account'],row['recipient']].update(
                amount=row['amount'],charge=row['fee'],rows=1)
        return costs
    first,second = group(initial),group(later)
    effects = []
    for identity in sorted(set(first)|set(second)):
        old,new = first[identity],second[identity]
        if old!=new:
            order,account,name = identity
            effects.append({
                'order':order,'fund':account,'recipient':name,'first':dict(old),'now':dict(new),
                'change':new['amount']-old['amount'],'fees':new['charge']-old['charge']
            })
    return {
        'id':key,'before':signed['settlement'],'after':changed['as_of'],'differences':effects,
        'review':later['totals'],'original':initial['totals']
    }


@post('/mall/instructions/<key>/review')
def authorize(ctx, key):
    doc = header(ctx,key)
    action, = ctx.fields('action')
    if doc['state']!='draft':
        raise BusinessError('该付款申请已经审核')
    if action=='approve':
        state = 'authorized'
    elif action=='return':
        state = 'returned'
    else:
        raise BusinessError('请选择通过或退回')
    ctx.db.execute(
        'UPDATE mall.mall_instruction SET state=?,reviewer=?,issued=?,report=?,changed=? WHERE id=?',
        (state,office.clerk(ctx),ctx.now,ctx.data.get('memo'),ctx.now,key))
    office.log(ctx,'instruction',key,state,'付款复核',body=ctx.data.get('memo'))
    return info(ctx,key)


def files(ctx, key):
    packet = original(ctx,key)
    result = []
    for tranche in packet['bank']['batches']:
        raw = tranche['text'].encode(tranche['encoding'])
        result.append({
            'name':tranche['batch']+'.bfi','batch':tranche['batch'],'fund':tranche['account'],
            'currency':tranche['currency'],'count':tranche['count'],'amount':tranche['amount'],
            'bytes':len(raw),'encoding':tranche['encoding'],'content':b64encode(raw).decode('ascii')
        })
    return result


@post('/mall/instructions/<key>/send')
def export(ctx, key):
    issue = header(ctx,key)
    if issue['state'] not in ('authorized','sent','partial'):
        raise BusinessError('请先审核付款文件')
    if issue['state']=='authorized':
        ctx.db.execute(
            """UPDATE mall.mall_instruction SET state='sent',delivered=?,changed=? WHERE id=?""",
            (ctx.now,ctx.now,key))
        office.log(ctx,'instruction',key,'export','柜面留底')
    return {'id':key,'files':files(ctx,key),'total':issue['total'],'fees':issue['charges']}


@post('/mall/instructions/<key>/withdraw')
def withdraw(ctx, key):
    approval = header(ctx,key)
    memo, = ctx.fields('memo')
    if approval['state'] not in ('draft','authorized'):
        raise BusinessError('已提交的汇款请等待回单')
    ctx.db.execute(
        '''UPDATE mall.mall_instruction SET state='cancelled',report=?,changed=? WHERE id=?''',
        (memo,ctx.now,key))
    ctx.db.execute(
        "UPDATE mall.mall_instruction_row SET state='cancelled' WHERE request=?",(key,))
    office.log(ctx,'instruction',key,'withdraw',memo)
    return info(ctx,key)
