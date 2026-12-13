"""联营应付、留存、商户扣收和原单核销。"""

from collections import Counter, defaultdict
from dataclasses import asdict
import json

from foundation import disbursement
from infrastructure.runtime import BusinessError, encode
from infrastructure.transport import get, post
from integrations.legacy.depstore import ledger
from integrations.legacy.depstore.contracts import Portfolio
from services.finance import journal
from services.reporting import period
from . import office, agreements, tenancy


def record(ctx, amount, tenant, kind, issued, due, note, *, source, origin, counter=None,
           contract=None, position=None, lease=None, release=None, against=None,
           blocked=False, pool=True, bill=None, invoice=None):
    if not amount:
        return None
    ref = ctx.serial('MPO')
    tender = ctx.store['currency']
    receiver = office.destination(ctx,tenant,tender,issued)
    ctx.db.execute(
        '''INSERT INTO mall.mall_obligation(id,store_id,tenant,lease,contract,counter,currency,
           kind,origin,source,position,posted,issued,due,releases,amount,account,note,invoice,
           blocked,consolidated,target,status,book)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'posted',?)''',
        (ref,ctx.store_id,tenant,lease,contract,counter,tender,kind,origin,source,
         position,ctx.now,issued,due,release,amount,receiver['reference'] if receiver else None,
         note,invoice,int(blocked),int(pool),against,bill))
    return ref


def get_item(ctx, key):
    return ctx.one(
        'SELECT * FROM mall.mall_obligation WHERE id=?',(key,),missing='商户应付号不存在')


def cancel(ctx, origin, source, voucher):
    ctx.db.execute(
        """UPDATE mall.mall_obligation SET status='reversed',reversal=?
           WHERE origin=? AND source=? AND status='posted'""",(voucher,origin,source))


def partners(ctx, data):
    filters = ['store_id=?','issued<=?']
    args = [ctx.store_id,data.get('as_of',ctx.today)]
    for key in ('tenant','contract','counter','lease'):
        if data.get(key):
            filters.append(key+'=?')
            args.append(data[key])
    return ctx.rows(
        "SELECT * FROM mall.mall_obligation WHERE status='posted' AND "+
        ' AND '.join(filters)+' ORDER BY issued,id',args)


def journal_row(row, holder):
    return ledger.Entry(
        ref=row['id'],issued=row['issued'],due=row['due'],seller=row['tenant'],
        amount=row['amount'],currency=row['currency'],account=row['account'] or holder.account(row['currency']),
        store=row['store_id'],counter=row['counter'] or '',contract=row['contract'] or '',
        kind=row['kind'],stopped=bool(row['blocked'] or holder.stop_payments),
        release=row['releases'] or '',memo=row['note'],against=row['target'] or '',
        source=row['invoice'] or row['source'] or '',pool=bool(row['consolidated']),
        tags=[row['origin'],row['source']]
    )


def claim(ctx, key):
    return ctx.one('SELECT * FROM mall.mall_claim WHERE id=?',(key,),missing='未登记此笔异议')


def disputed(ctx, numbers, as_of):
    claims = ctx.rows(
        '''SELECT * FROM mall.mall_claim WHERE obligation IN (SELECT value FROM json_each(?))
           AND opened<=? ORDER BY opened,id''',(encode(numbers),as_of))
    for event in claims:
        yield ledger.Dispute(
            number=event['id'],order=event['obligation'],opened=event['opened'],reason=event['statement'],
            amount=event['amount'],reviewer=event['owner'] or '',released=event['closed'] or '',
            finding=event['finding'] or '',deduction=event['deduction'] or 0
        )


def paid(ctx, merchants, day):
    rows = ctx.rows(
        '''SELECT * FROM mall.mall_remittance WHERE store_id=? AND posted<=?
           AND tenant IN (SELECT value FROM json_each(?)) ORDER BY posted,id''',
        (ctx.store_id,day,encode(merchants)))
    return [{
        'ref':r['id'],'seller':r['tenant'],'at':r['posted'],'amount':r['amount'],
        'currency':r['currency'],'store':r['store_id'],'kind':r['kind'],
        'target':r['reference'] or '','reverse':r['reverse_of'] or '',
        'early':bool(r['early']),'reserves':bool(r['released']),
        'account':r['destination'] or '','bank':r['bank'] or '','memo':r['notes'] or ''
    } for r in rows]


def compile_book(ctx, data):
    as_of = data.get('as_of',ctx.today)
    rows = partners(ctx,data)
    parties = list(dict.fromkeys(r['tenant'] for r in rows))
    if data.get('tenant') and not parties:
        parties.append(data['tenant'])
    people = [office.creditor(ctx,k,as_of) for k in parties]
    vendors = Portfolio.open(people,[],calendar=asdict(agreements.calendar(ctx)))
    desk = ledger.NetBook(vendors,as_of)
    for line in rows:
        desk.add(journal_row(line,vendors.sellers[line['tenant']]))
    for concern in disputed(ctx,list(desk.rows),as_of):
        desk.dispute(concern)
    desk.settle()
    result = desk.report()
    transfers = paid(ctx,parties,as_of)
    summary = disbursement.apply_payments(result['orders'],transfers,as_of)
    return {
        'as_of':as_of,'store_id':ctx.store_id,'currency':ctx.store['currency'],'sellers':people,
        'posting':result,'receipts':transfers,'settlement':summary
    }


def controls(ctx, as_of, merchants):
    result = ctx.rows(
        """SELECT j.counterpart AS tenant, j.account, sum(j.credit-j.debit) AS remaining
           FROM journal j JOIN voucher v ON j.voucher_id=v.id
           WHERE v.store_id=? AND v.origin='concession' AND v.business_date<=?
             AND v.status IN ('posted','reversed') AND j.account IN ('2203','2241')
             AND j.counterpart IN (SELECT value FROM json_each(?))
           GROUP BY j.counterpart,j.account""",(ctx.store_id,as_of,encode(merchants)))
    return {(r['tenant'],r['account']):r['remaining'] for r in result}


def compare(ctx, current):
    parties = current['sellers']
    settings = current['settlement']
    bank = controls(ctx,current['as_of'],[r['seller'] for r in parties])
    totals = defaultdict(Counter)
    for movement in current['posting']['history']:
        counter = totals[movement['seller']]
        counter['obligations'] += movement['amount']
        counter['deductions'] += movement['deduction']
        counter['offset'] += movement['offset'] if movement['amount']<0 else 0
    for payment in current['receipts']:
        totals[payment['seller']]['paid'] += payment['amount']*(-1 if payment['reverse'] else 1)
    for entry in settings['items']:
        party = totals[entry['seller']]
        party['open'] += entry['remaining']
        party['frozen'] += entry['frozen']
        party['payable'] += entry['available']
        if entry['kind']=='retention':
            party['retention'] += entry['remaining']
        if entry['delay']>0:
            party['overdue'] += entry['available']
    for debit in current['posting']['debits']:
        totals[debit['seller']]['debit'] += debit['remaining']
    lines = []
    numeric = (
        'obligations','deductions','paid','offset','open','frozen','payable','debit','retention','overdue'
    )
    for merchant in parties:
        key = merchant['seller']
        fields = totals[key]
        other = bank.get((key,'2203'),0)
        deposit = bank.get((key,'2241'),0)
        balance = fields['obligations']-fields['deductions']-fields['paid']
        lines.append({
            'tenant':key,'name':merchant['title'],'balance':balance,
            **{k:fields[k] for k in numeric},'book':other+deposit,'book_deposit':deposit,
            'variance':balance-other-deposit,'allocated':fields['open']-fields['debit'],
            'unallocated':fields['open']-fields['debit']-balance
        })
    return {
        'as_of':current['as_of'],'store_id':ctx.store_id,'currency':ctx.store['currency'],
        'rows':lines,'totals':{key:sum(row[key] for row in lines) for key in (
            *numeric,'balance','book','book_deposit','variance','allocated','unallocated')}
    }


@get('/mall/statement')
def statement(ctx):
    return compile_book(ctx,ctx.data)


@get('/mall/controls')
def control_table(ctx):
    current = compile_book(ctx,ctx.data)
    return compare(ctx,current)


@get('/mall/aging')
def aging(ctx):
    report = compile_book(ctx,ctx.data)
    axis = ctx.data.get('by','seller')
    bands = [int(x) for x in ctx.data['bands'].split(',')] if ctx.data.get('bands') else None
    return disbursement.vendor_aging(
        report['settlement'],by=axis,ends=bands,include_frozen=bool(ctx.data.get('frozen')))


@get('/mall/release-calendar')
def release(ctx):
    statement = compile_book(ctx,ctx.data)
    return ledger.release_schedule(
        statement['settlement'],ctx.data.get('through',''),ctx.data.get('group','day'),
        bool(ctx.data.get('include_stopped')))


@get('/mall/obligations')
def balances(ctx):
    sql = '''SELECT a.*,t.name AS enterprise FROM mall.mall_obligation a JOIN mall.tenant t
             ON t.id=a.tenant WHERE a.store_id=?'''
    params = [ctx.store_id]
    for column in ('kind','tenant','lease','contract','origin','source','target','status','blocked'):
        if ctx.data.get(column) is not None:
            sql += ' AND a.'+column+'=?'
            params.append(ctx.data[column])
    for keyword,condition in (('from','issued>='),('to','issued<='),('through','due<=')):
        if ctx.data.get(keyword):
            sql += ' AND a.'+condition+'?'
            params.append(ctx.data[keyword])
    return ctx.page(sql,params,order='a.issued DESC,a.id DESC')


@get('/mall/obligations/<key>')
def detail(ctx, key):
    line = get_item(ctx,key)
    if line['book']:
        line['voucher'] = journal.detail(ctx,line['book'])
    line['claims'] = ctx.rows(
        'SELECT * FROM mall.mall_claim WHERE obligation=? ORDER BY submitted,id',(key,))
    options = {'tenant':line['tenant'],'as_of':ctx.data.get('as_of',ctx.today)}
    state = compile_book(ctx,options)
    line['activity'] = next((r for r in state['posting']['history'] if r['ref']==key),None)
    line['payment'] = next((r for r in state['settlement']['items'] if r['ref']==key),None)
    line['offsets'] = [r for r in state['posting']['offsets'] if r['credit']==key or r['debit']==key]
    line['payments'] = [r for r in state['receipts'] if r['target']==key]
    return line


@post('/mall/obligations/<key>/hold')
def suspend(ctx, key):
    flag,reason = ctx.fields('blocked','reason')
    record = get_item(ctx,key)
    ctx.db.execute('UPDATE mall.mall_obligation SET blocked=? WHERE id=?',(int(flag),key))
    office.log(ctx,'payment',key,'hold' if flag else 'permit',reason,
               tenant=record['tenant'],lease=record['lease'])
    return detail(ctx,key)
