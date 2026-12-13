"""联营日报会签、重报和日清勾稽。"""

from collections import Counter, defaultdict

from infrastructure.runtime import BusinessError, encode
from infrastructure.transport import get, post
from integrations.legacy.depstore.catalogue import Directory
from services.finance import journal
from services.reporting import period
from . import daily, agreements, payables, office


def calculation(ctx, document):
    bank = agreements.calendar(ctx)
    archive = Directory()
    details = []
    totals = Counter()
    for source in document['rows']:
        terms = agreements.contract(agreements.load(ctx,source['contract']),archive)
        final = agreements.fees(terms,bank,document['business_date'],source)
        difference = {
            'payable':final['payable']-source['payable'],
            'retention':final['retention']-source['retention'],
            'commission':final['fee']-source['commission'],
            'service':final['service']
        }
        line = {
            'row':source['seq'],'contract':terms.ref,'lease':source['lease'],
            'tenant':terms.seller,'counter':source['counter'],'estimate':final,
            'difference':difference,'pool':terms.net_credit,'reported':source['payable']
        }
        details.append(line)
        totals.update({k:final[k] for k in (
            'net','basis','fee','service','retention','payable','total')})
        totals['reported'] += source['payable']
        totals['difference'] += difference['payable']
        totals['differences'] += int(any(difference.values()))
    return {'id':document['id'],'day':document['business_date'],'lines':details,'totals':dict(totals)}


def overlaps(ctx, document):
    args = (ctx.store_id,document['business_date'],document['id'],document['original'] or '')
    rows = ctx.rows(
        """SELECT f.id,f.counter_group,d.counter,d.tenant,d.lease,d.net,d.sales,d.refunds,d.tickets
           FROM mall.mall_folio f JOIN mall.mall_day d ON f.id=d.folio
           WHERE f.store_id=? AND f.business_date=? AND f.id<>? AND f.id<>? AND f.status='approved'""",args)
    used = {r['lease'] for r in document['rows']}
    return [line for line in rows if line['lease'] in used]


@get('/mall/folios/<key>/check')
def verify(ctx, key):
    source = daily.show(ctx,key)
    computed = calculation(ctx,source)
    already = overlaps(ctx,source)
    entries = ctx.rows(
        '''SELECT posting,sum(net) net,sum(cost) cost,sum(tax) tax,sum(qty_milli) qty,
           count(DISTINCT CASE WHEN action='sale' THEN ticket END) tickets
           FROM mall.mall_line WHERE folio=? GROUP BY posting''',(key,))
    matched = {row['posting']:row for row in entries}
    checked = []
    for line in source['rows']:
        detail = matched.get(line['seq'])
        if not detail:
            continue
        columns = ('net','cost','tax','tickets')
        gaps = {name:line[name]-detail[name] for name in columns}
        gaps['quantity'] = line['quantity']-detail['qty']
        checked.append({'row':line['seq'],'detail':detail,'differences':gaps,'agrees':not any(gaps.values())})
    return {**computed,'detail':checked,'duplicates':already,'status':source['status']}


def prepare_entries(ctx, record, final, date):
    voucher = journal.Voucher('mall-sales',record['id'],record['title'],office.clerk(ctx),date,'concession')
    items = []
    for line in final['lines']:
        fees = line['estimate']
        subject = line['tenant']
        counter = line['counter']
        old = record['rows'][line['row']-1]
        if record['origin']=='sales':
            voucher.line('1405',old['cost'],'转回专柜代销成本',ctx.store['warehouse_id'],subject)
            voucher.line('6401',-old['cost'],'转回内部购进成本',counter,subject)
            voucher.line('6401',fees['net'],'商户代销货款',counter,subject)
        else:
            voucher.line('1123',fees['net'],'收外柜台日报',counter,subject)
        voucher.line('2203',-fees['payable'],'联营应付',counter,subject)
        voucher.line('2241',-fees['retention'],'联营质量保证金',counter,subject)
        voucher.line('6003',-fees['fee'],'代销佣金',counter,subject)
        voucher.line('6051',-fees['service'],'营业服务费',counter,subject)
        basis = {
            'tenant':subject,'issued':date,'due':fees['due'],'source':record['id'],'origin':'folio',
            'position':line['row'],'counter':counter,'contract':line['contract'],'lease':line['lease'],
            'pool':line['pool'],'blocked':line['lease'] in (ctx.data.get('stop') or [])
        }
        if fees['payable']:
            items.append({**basis,'amount':fees['payable'],'kind':'goods','note':old['trade_name']+' 柜款'})
        if fees['retention']:
            items.append({**basis,'amount':fees['retention'],'kind':'retention',
                          'release':fees['release'],'note':old['trade_name']+' 质保金'})
    bill = voucher.post(ctx)
    for item in items:
        payables.record(ctx,**item,bill=bill)
    return bill


def reverse_voucher(ctx, key, reference, day):
    source = journal.detail(ctx,key)
    voucher = journal.Voucher('mall-cancel',reference,'冲销 '+source['memo'],
                              office.clerk(ctx),day,'concession')
    for line in source['lines']:
        voucher.line(line['account'],line['credit']-line['debit'],line['memo'],
                     line['dimension'],line['counterpart'])
    replacement = voucher.post(ctx)
    ctx.db.execute("UPDATE voucher SET status='reversed' WHERE id=?",(key,))
    return replacement


def withdraw(ctx, key, day, status, reason):
    current = daily.header(ctx,key)
    if current['status']!='approved':
        raise BusinessError('只能冲减已签账日报')
    replacements = []
    for reference in current['vouchers']:
        if reference:
            replacements.append(reverse_voucher(ctx,reference,key,day))
    payables.cancel(ctx,'folio',key,replacements[0] if replacements else None)
    ctx.db.execute(
        "UPDATE mall.mall_folio SET status=?,response=? WHERE id=?",(status,reason,key))
    office.log(ctx,'day',key,status,reason,body={'vouchers':replacements})
    return replacements


def sign(ctx, document, date, note):
    key = document['id']
    journal.ensure_open(ctx,date)
    if document['original']:
        withdraw(ctx,document['original'],date,'replaced','已改报 '+key)
    duplicate = overlaps(ctx,document)
    if duplicate:
        raise BusinessError('已有柜台签账 '+duplicate[0]['id']+'，请先决定是否改报')
    final = calculation(ctx,document)
    bill = prepare_entries(ctx,document,final,date)
    ctx.db.execute(
        """UPDATE mall.mall_folio SET status='approved',signer=?,decided=?,response=?,vouchers=?
           WHERE id=?""",(office.clerk(ctx),ctx.now,note,encode([bill] if bill else []),key))
    office.log(ctx,'day',key,'approve','日报签账',body={'voucher':bill,**final['totals']})
    return bill


@post('/mall/folios/<key>/review')
def review(ctx, key):
    action, = ctx.fields('action')
    record = daily.show(ctx,key)
    if record['status']!='pending':
        raise BusinessError('日报已审结')
    date = ctx.data.get('posting_date') or record['business_date']
    reason = ctx.data.get('memo') or ''
    if action=='return':
        ctx.db.execute(
            """UPDATE mall.mall_folio SET status='returned',signer=?,decided=?,response=? WHERE id=?""",
            (office.clerk(ctx),ctx.now,reason,key))
        office.log(ctx,'day',key,'return','退回营业日报',body=reason)
    elif action=='approve':
        sign(ctx,record,date,reason)
    else:
        raise BusinessError('请签账或退回')
    return daily.show(ctx,key)


@post('/mall/folios/<key>/withdraw')
def revoke(ctx, key):
    reason, = ctx.fields('memo')
    day = ctx.data.get('posting_date',ctx.today)
    journal.ensure_open(ctx,day)
    reversal = withdraw(ctx,key,day,'withdrawn',reason)
    return {**daily.show(ctx,key),'reversed':reversal}


@post('/mall/folios/period')
def sweep(ctx):
    interval = period.selection(ctx,days=1)
    sources = daily.stations(ctx,interval,ctx.data)
    approvals = []
    counts = Counter()
    days = []
    missing = []
    for current in interval:
        day = current.isoformat()
        if not sources[day]:
            missing.append(day)
            continue
        issued = daily.compose(ctx,day,sources[day],ctx.data.get('edition'))
        saved = daily.save(ctx,day,issued,section=daily.scope(ctx.data),note=ctx.data.get('memo'))
        days.append({'date':day,'id':saved['id'],'totals':saved['totals']})
        if ctx.data.get('approve'):
            approvals.append(sign(ctx,saved,ctx.data.get('posting_date',day),'联签'))
        counts.update(saved['totals'])
    return {**interval.fields,'days':days,'totals':dict(counts),'vouchers':approvals,'empty':missing}


@get('/mall/check-days')
def balancing(ctx):
    window = period.selection(ctx)
    incoming = daily.stations(ctx,window,ctx.data)
    actual = ctx.rows(
        """SELECT f.business_date,f.id,d.* FROM mall.mall_day d JOIN mall.mall_folio f
           ON d.folio=f.id WHERE f.store_id=? AND f.business_date BETWEEN ? AND ?
           AND f.status='approved' ORDER BY f.business_date,d.seq""",(ctx.store_id,*window.values))
    reported = defaultdict(Counter)
    refs = defaultdict(list)
    for row in actual:
        if any(ctx.data.get(k) and row[k]!=ctx.data[k] for k in ('lease','tenant','counter','contract')):
            continue
        key = row['business_date'],row['lease']
        reported[key].update({k:row[k] for k in ('sales','refunds','tickets','net','tax','cost')})
        refs[key].append(row['id'])
    expected = defaultdict(Counter)
    for day,items in incoming.items():
        for activity in items.values():
            key = day,activity.lease
            expected[key].update(activity.totals)
            expected[key].update(tickets=len(activity.tenders))
    result = []
    total = Counter()
    indexed = defaultdict(Counter)
    for key in sorted(set(reported)|set(expected)):
        row = reported[key]
        source = expected[key]
        differences = {k:row[k]-source[k] for k in ('sales','refunds','tickets','net','tax','cost')}
        state = 'same' if not any(differences.values()) else 'different'
        if key not in refs:
            state = 'missing'
        elif not source:
            state = 'additional'
        total[state] += 1
        indexed[key[1]].update(differences)
        if not ctx.data.get('state') or ctx.data['state']==state:
            result.append({'date':key[0],'lease':key[1],'folios':refs[key],'state':state,
                           'reported':dict(row),'till':dict(source),'differences':differences})
    return {**window.fields,'counts':dict(total),'rows':result,
            'summary':[{'lease':k,**v} for k,v in indexed.items()]}
