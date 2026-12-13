"""单体账的外币重估、余额函证和近期待收待付。"""

import json
from calendar import monthrange
from collections import Counter, defaultdict
from datetime import date, timedelta

from foundation.revaluation import revalue, aging_report, cash_due
from infrastructure.runtime import BusinessError, encode
from infrastructure.transport import get, post
from services.finance.journal import Voucher, ensure_open
from . import partners, rates, netting


def month_end(value):
    first = date.fromisoformat(value+'-01')
    return first.replace(day=monthrange(first.year,first.month)[1]).isoformat()


def ledger_rows(ctx, stamp, include_paid=True):
    sql = """SELECT * FROM branch_order WHERE (origin=? OR destination=?)
             AND delivered<=? AND status IN ('confirmed','clearing','paid')"""
    params = [ctx.store_id,ctx.store_id,stamp]
    if not include_paid:
        sql += " AND status<>'paid'"
    if ctx.data.get('partner'):
        sql += ' AND (origin=? OR destination=?)'
        params += [ctx.data['partner']]*2
    for column in ('currency','agreement'):
        if ctx.data.get(column):
            sql += ' AND '+column+'=?'
            params.append(ctx.data[column])
    return ctx.rows(sql+' ORDER BY delivered,id',params)


def directed(row, store_id):
    if row['origin'] == store_id:
        return 'customer',row['destination'],row['source_value'],'1151'
    return 'supplier',row['origin'],row['target_value'],'2216'


def date_due(row, contract):
    if row['due']:
        return row['due']
    start = date.fromisoformat(row['delivered'])
    day = start + timedelta(days=contract['due_days'])
    while day.weekday() >= 5:
        day += timedelta(days=1)
    return day.isoformat()


def valuation(ctx, on):
    market = rates.native_quotes(ctx,on,stream='treasury')
    forms = ledger_rows(ctx,on)
    records = {}
    events = []
    payments = {}
    contracts = {r['code']:r for r in partners.agreements(ctx)}
    for bill in forms:
        ref = bill['id']
        kind, shop, value, account = directed(bill,ctx.store_id)
        contract = contracts[bill['agreement']]
        code = shop+'/'+bill['currency']+'/'+kind
        if code not in records:
            party = partners.storefront(ctx,shop)
            records[code] = {
                'id':code,'name':party['name'],'store':shop,'kind':kind,'currency':bill['currency'],
                'region':party['region'],'control':account,'terms':contract['due_days']
            }
        events.append({
            'action':'issue','ref':ref,'partner':code,'at':bill['delivered'],'amount':bill['amount'],
            'document':bill['document'],'memo':bill['memo'],'actual_base':value,'due':date_due(bill,contract)
        })
        if bill['closed'] and bill['closed'][:10] <= on:
            moment = bill['closed'][:10]
            if bill['run_id'] not in payments:
                sheet = json.loads(netting.batch(ctx,bill['run_id'])['sheet'])
                payments[bill['run_id']] = {r['ref']:r for r in sheet['items']}
            piece = payments[bill['run_id']][ref]
            events.append({
                'action':'settle','ref':bill['run_id']+'/'+ref,'partner':code,'at':moment,
                'amount':bill['amount'],'references':[ref],
                'currency':piece['settlement'],'paid_amount':piece['gross']
            })
    events.sort(key=lambda row:(row['at'],row['action']))
    result = revalue(market,list(records.values()),events,on+'T23:59:59',ctx.store['currency'])
    result['store_id'] = ctx.store_id
    result['register'] = list(records.values())
    result['date'] = on
    return result


def date_param(ctx):
    if ctx.data.get('month'):
        return month_end(ctx.data['month'])
    return rates.as_day(ctx.data.get('as_of') or ctx.today)


@get('/intercompany/exposure')
def summary(ctx):
    return valuation(ctx,date_param(ctx))


@get('/intercompany/aging')
def aging(ctx):
    source = valuation(ctx,date_param(ctx))
    group = ctx.data.get('group','store')
    if group not in ('store','partner','kind','currency'):
        raise BusinessError('请选择机构、账户、往来类型或币种')
    breaks = [int(code) for code in ctx.data.get('bands','0,30,60,90').split(',')]
    return {
        'date':source['date'],'store_id':ctx.store_id,'base':source['base'],
        **aging_report(source,breaks,group)
    }


@get('/intercompany/cashflow')
def incoming(ctx):
    start = date_param(ctx)
    source = valuation(ctx,start)
    forecast = cash_due(source,int(ctx.data.get('days',30)),start,netting.holidays(ctx))
    base = ctx.store['currency']
    balance = int(ctx.data.get('opening',0))
    limit = int(ctx.data.get('reserve',0))
    track = defaultdict(Counter)
    for row in forecast['items']:
        at = track[row['at']]
        at['receipts'] += max(0,row['base'])
        at['payments'] += max(0,-row['base'])
        at['items'] += 1
    flow = []
    top = balance
    low = balance
    for day, items in sorted(track.items()):
        before = balance
        balance += items['receipts']-items['payments']
        low = min(low,balance)
        top = max(top,balance)
        flow.append({
            'day':day,'opening':before,**items,'closing':balance,'funding':max(0,limit-balance)
        })
    return {
        **forecast,'carry':flow,'currency':base,'closing':balance,'peak':top,'minimum':low,
        'line_required':max(0,limit-low),'reserve':limit
    }


@post('/intercompany/revaluation')
def mark(ctx):
    period, = ctx.fields('month')
    on = month_end(period)
    revert = (date.fromisoformat(on)+timedelta(days=1)).isoformat()
    source = valuation(ctx,on)
    posted = []
    totals = defaultdict(Counter)
    for invoice in source['items']:
        if not invoice['unrealized'] or not invoice['open']:
            continue
        totals[invoice['store'],invoice['kind']][invoice['currency']] += invoice['unrealized']
    for (branch, kind), currency_move in totals.items():
        title = '往来汇差月末重估 · '+partners.storefront(ctx,branch)['name']
        ref = period+'-'+branch+'-'+kind
        account = '1151' if kind=='customer' else '2216'
        ensure_open(ctx,on)
        existing = ctx.value(
            """SELECT id FROM voucher WHERE store_id=? AND kind='valuation' AND ref=?
               AND status='posted'""",(ctx.store_id,ref))
        if existing:
            raise BusinessError('已生成重估凭证 '+existing)
        forward = Voucher('valuation',ref,title,rates.user(ctx),on,'internal')
        reversal = Voucher('reopen',ref,'期初汇差回冲',rates.user(ctx),revert,'internal')
        for code, delta in sorted(currency_move.items()):
            forward.line(account,delta,title,code,branch).line('6101',-delta,title,code,branch)
            reversal.line(account,-delta,'期初回冲',code,branch).line('6101',delta,'期初回冲',code,branch)
        if forward.entries:
            posted.append({
                'partner':branch,'kind':kind,'income':sum(currency_move.values()),
                'lines':dict(currency_move),'voucher':forward.post(ctx),'reverse':reversal.post(ctx)
            })
    rates.note(ctx,'valuation',period,'mark',data=posted)
    return {'date':on,'reopen':revert,'store_id':ctx.store_id,'currency':source['base'],'entries':posted}


def confirmation(ctx, key):
    row = ctx.one('SELECT * FROM branch_confirmation WHERE id=?',(key,),missing='查无往来询证函')
    row['items'] = json.loads(row['items'])
    row['balance'] = row['debit']-row['credit']
    row['reply'] = None if row['offset'] is None else row['offset']+row['balance']
    row['sender'] = partners.storefront(ctx,row['store_id'])['name']
    row['recipient'] = partners.storefront(ctx,row['other'])['name']
    return row


@post('/intercompany/confirmations')
def make_letter(ctx):
    other, period, tender = ctx.fields('partner','month','currency')
    partners.storefront(ctx,other)
    currency = rates.notation(tender)
    on = month_end(period)
    forms = ledger_rows(ctx,on,include_paid=False)
    items = []
    debit = credit = 0
    for row in forms:
        kind, opposite, booked, account = directed(row,ctx.store_id)
        if opposite!=other or row['currency']!=currency:
            continue
        due = row['amount'] if kind=='customer' else -row['amount']
        debit += max(0,due)
        credit += max(0,-due)
        items.append({
            'ref':row['id'],'kind':row['kind'],'agreement':row['agreement'],'date':row['delivered'],
            'source':row['document'],'amount':due,'booked':booked,'control':account
        })
    key = ctx.serial('IL')
    ctx.db.execute(
        """INSERT INTO branch_confirmation(id,store_id,other,period,currency,debit,credit,items,created)
           VALUES(?,?,?,?,?,?,?,?,?)""",(key,ctx.store_id,other,period,currency,debit,credit,encode(items),ctx.now))
    return confirmation(ctx,key)


@get('/intercompany/confirmations')
def letters(ctx):
    return ctx.page(
        """SELECT id,store_id,other,period,currency,debit,credit,approved,created,confirmed,
           debit-credit AS balance FROM branch_confirmation WHERE store_id=? OR other=?""",
        (ctx.store_id,ctx.store_id),order='created DESC')


@get('/intercompany/confirmations/<key>')
def request(ctx, key):
    return confirmation(ctx,key)


@post('/intercompany/confirmations/<key>/reply')
def reply(ctx, key):
    form = confirmation(ctx,key)
    if ctx.store_id != form['other']:
        raise BusinessError('请在收函方网点回复')
    balance, = ctx.fields('balance')
    difference = int(balance)-form['balance']
    ctx.db.execute(
        """UPDATE branch_confirmation SET approved=?,offset=?,confirmed=?,explanation=? WHERE id=?""",
        (int(difference==0),difference,ctx.now,ctx.data.get('reason'),key))
    rates.note(ctx,'letter',key,'reply',ctx.data.get('reason'),{'difference':difference})
    return confirmation(ctx,key)


@get('/intercompany/confirmations/<key>/print')
def letter_form(ctx, key):
    form = confirmation(ctx,key)
    lines = [
        '澄屿商业集团内部往来余额询证函',form['id']+'   '+form['period'],
        '致 '+form['recipient']+' 财务部',
        '请核对以下由双方确认并在结算期末挂账的协议款，以开函人的应收为正。',
        '业务日期        往来联络单       业务编号      原币金额'
    ]
    for item in form['items']:
        lines.append('{date}  {ref}  {source}  {amount:+d}'.format(**item))
    lines += [
        '借方  %d       贷方  %d      余额  %+d  (%s)' % (
            form['debit'],form['credit'],form['balance'],form['currency']),
        '请在回函页填写贵部账面余额，应收填写正数、应付填写负数。',
        '本函仅供内部核对。',form['sender']+'  '+form['created'][:10]
    ]
    if form['confirmed']:
        lines.append('回函  %+d     日期 %s' % (form['reply'],form['confirmed'][:10]))
        lines.append('一致' if form['approved'] else '有差异   '+(form['explanation'] or ''))
    return {'id':key,'text':'\r\n'.join(lines)}
