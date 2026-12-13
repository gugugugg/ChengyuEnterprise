"""跨店售后垫款。销售店冲减收入和销项税，受理店留下实物、收取约定的处理费。"""

from collections import Counter

from infrastructure.runtime import BusinessError
from infrastructure.transport import get,post
from services.finance import journal
from . import links,remittance


STEPS={
    'obligation':('销售店确认应付','origin','beneficiary'),
    'claim':('受理店确认应收','beneficiary','origin'),
    'disburse':('销售店拨款','origin','beneficiary'),
    'collect':('受理店收款','beneficiary','origin'),
}


@get('/agency/unsettled')
def preview(ctx):
    return links.call(ctx,'open-items')


@post('/agency/agreements')
def submit(ctx):
    result=links.call(ctx,'agreement')
    links.action(ctx,'agreement',result['origin'],ref=result['id'],note=result['title'],
                 result={'amount':result['amount'],'payable':result['payable']})
    return result


@get('/agency/agreements')
def queue(ctx):
    return links.call(ctx,'history')


@get('/agency/agreements/<key>')
def details(ctx,key):
    doc=links.connect(ctx,'offset',id=key)
    doc['local']=ctx.rows(
        '''SELECT e.*,p.status AS status,p.sent_at,p.comments FROM agency_entry e
           JOIN agency_post p ON p.id=e.post WHERE e.agreement=? ORDER BY e.business_day,e.voucher''',(key,))
    recorded={p['kind'] for p in doc['local']}
    possible=[]
    if doc['status'] in ('approved','posting','collecting'):
        for action,(title,owner,other) in STEPS.items():
            if doc[owner]!=ctx.store_id or action in recorded:
                continue
            if action=='disburse' and 'obligation' not in recorded:
                continue
            if action=='collect' and 'claim' not in recorded:
                continue
            possible.append(dict(code=action,title=title,party=doc[other],amount=doc['payable']))
    doc['options']=possible
    return doc


@post('/agency/agreements/<key>/sign')
def sign(ctx,key):
    result=links.call(ctx,'sign',id=key)
    links.action(ctx,'sign',result['origin'],ref=key,note=result['remarks'],result={'state':result['status']})
    return result


def recognition(paper,kind,store,operator):
    title,who,party=STEPS[kind]
    responsible=paper[who]
    other=paper[party]
    if responsible!=store:
        raise BusinessError('请切换至 '+responsible+' 的财务工作台')
    value=paper['payable']
    row=journal.Voucher('agency_'+kind,paper['id'],title,operator,origin='agency')
    if kind in ('claim','obligation'):
        sign=1 if kind=='obligation' else -1
        row.line('6001',sign*(paper['amount']-paper['tax']),'销售冲退归属',other)
        row.line('2221',sign*paper['tax'],'退货冲减销项税',other)
        row.line('6401',-sign*paper['goods'],'退回商品留收件店',other)
        if kind=='obligation':
            row.line('6601',paper['commission'],'售后协办支出',other)
            row.line('2216',-value,'异店代退款应付',other,other)
        else:
            row.line('6003',-paper['commission'],'售后协办收入',other)
            row.line('1151',value,'异店代退款应收',other,other)
    elif kind=='disburse':
        row.line('2216',value,'支付受理分店',other,other)
        row.line('1002',-value,'银行拨款',other)
    elif kind=='collect':
        row.line('1002',value,'银行收款',other)
        row.line('1151',-value,'收到原销售店垫付款',other,other)
    return row


def preview_lines(doc):
    return [dict(account=r.account,debit=r.debit,credit=r.credit,memo=r.memo,
                 dimension=r.dimension,counterpart=r.counterpart) for r in doc.entries]


@get('/agency/agreements/<key>/plan')
def plan(ctx,key):
    record=details(ctx,key)
    steps=[]
    for code,(name,home,other) in STEPS.items():
        posting=recognition(record,code,record[home],links.operator(ctx))
        steps.append(dict(kind=code,title=name,store_id=record[home],party=record[other],total=posting.total,
                          recorded=code not in record['outstanding'],entries=preview_lines(posting)))
    return dict(id=key,currency=record['currency'],steps=steps,payable=record['payable'])


@post('/agency/agreements/<key>/book')
def post_item(ctx,key):
    kind,=ctx.fields('kind')
    doc=details(ctx,key)
    if kind not in {option['code'] for option in doc['options']}:
        raise BusinessError('此项已记账或须先确认往来款')
    journal.ensure_open(ctx,ctx.today)
    user=links.operator(ctx)
    title,owner,party=STEPS[kind]
    voucher=recognition(doc,kind,ctx.store_id,user)
    note=ctx.data.get('memo',title)
    serial=voucher.post(ctx)
    packet=remittance.enqueue(ctx,'settlement',key,serial,doc['payable'],
             dict(id=key,kind=kind,voucher=serial,operator=user,memo=note))
    ctx.db.execute(
        '''INSERT INTO agency_entry(agreement,kind,store_id,party,amount,currency,business_day,
           voucher,post,operator) VALUES(?,?,?,?,?,?,?,?,?,?)''',
        (key,kind,doc[owner],doc[party],doc['payable'],doc['currency'],ctx.today,serial,packet,user))
    links.action(ctx,kind,doc['origin'],ref=key,source=serial,note=note,
                 result={'posting':voucher.total,'value':doc['payable'],'party':doc[party]})
    dispatch=remittance.forward(ctx,packet)
    return dict(id=key,kind=kind,party=doc[party],voucher=serial,amount=doc['payable'],
                receipt=dispatch['id'],status=dispatch['status'],regional=dispatch['answer'])


@get('/agency/aging')
def outstanding(ctx):
    return links.call(ctx,'aging')


@get('/agency/entries')
def postings(ctx):
    sql="""SELECT e.*,v.status,j.sends,j.status AS status_delivery,j.sent_at,j.comments
           FROM agency_entry e LEFT JOIN voucher v ON e.voucher=v.id JOIN agency_post j ON e.post=j.id
           WHERE e.store_id=?"""
    args=[ctx.store_id]
    for key in ('kind','party','agreement','voucher','business_day'):
        if ctx.data.get(key):
            sql+=' AND e.'+key+'=?'
            args.append(ctx.data[key])
    if ctx.data.get('from'):
        sql+=' AND e.business_day>=?'
        args.append(ctx.data['from'])
    if ctx.data.get('through'):
        sql+=' AND e.business_day<=?'
        args.append(ctx.data['through'])
    results=ctx.page(sql,args,order='e.business_day DESC,e.voucher DESC')
    results['totals']=ctx.rows(
        '''SELECT kind,party,count(*) AS entries,sum(amount) AS amount,
           sum(status_delivery='sent') AS confirmed FROM ('''+sql+') GROUP BY kind,party ORDER BY party,kind',args)
    return results


def positions(ctx,day):
    actual=ctx.rows(
        """SELECT e.store_id,e.party,e.kind,e.agreement,e.voucher,e.currency,
           e.amount,e.business_day,p.status AS delivered,v.status
           FROM agency_entry e JOIN agency_post p ON p.id=e.post LEFT JOIN voucher v ON v.id=e.voucher
           WHERE e.currency=? AND e.business_day<=? ORDER BY e.party,e.business_day,e.agreement,e.kind""",
        (ctx.store['currency'],day))
    by_book={}
    for row in actual:
        totals=by_book.setdefault(row['agreement'],Counter())
        if row['status']=='posted':
            totals[row['kind']]+=row['amount']
        totals['undelivered']+=int(row['delivered']!='sent')
    return by_book


@get('/agency/offset-check')
def verify(ctx):
    cutoff=ctx.data.get('through',ctx.today)
    regional=links.connect(ctx,'aging',through=cutoff)
    papers={j['id']:j for j in regional['items']}
    local=positions(ctx,cutoff)
    result=[]
    stats=Counter()
    for number in sorted(set(papers)|set(local)):
        record=local.get(number,Counter())
        a=record['obligation']-record['disburse']
        b=record['claim']-record['collect']
        c=record['disburse']-record['collect']
        if not any((a,b,c,record['undelivered'])) and number not in papers:
            continue
        source=papers.get(number,{})
        gaps={
            'payables':a-source.get('payables',0),
            'receivables':b-source.get('receivables',0),
            'in_transit':c-source.get('in_transit',0)
        }
        discrepancy=any(gaps.values())
        stats.update(payables=a,receivables=b,in_transit=c,disputes=int(discrepancy),
                     pending=record['undelivered'])
        result.append(dict(id=number,status=source.get('status'),portal=source,
                     local=dict(payables=a,receivables=b,in_transit=c),amounts=record,gaps=gaps,
                     difference=discrepancy))
    return dict(through=cutoff,currency=ctx.store['currency'],items=result,totals=stats)
