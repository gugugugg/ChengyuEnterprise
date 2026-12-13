"""现金室核对班结袋。每个班次都有一份收款核对联和一份会计凭证清册。"""

from collections import defaultdict
from foundation.job_pool import run_jobs
from infrastructure.runtime import BusinessError
from infrastructure.transport import get
from services.work.documents import Sheet
from services.retail.trade import ACCEPTED


def shifts(ctx):
    if ctx.data.get('shift_id'):
        return [ctx.one('SELECT * FROM till.shift WHERE id=?',(ctx.data['shift_id'],),missing='无此班次')]
    day=ctx.data.get('date') or ctx.today
    return ctx.rows(
        'SELECT * FROM till.shift WHERE store_id=? AND substr(opened_at,1,10)=? ORDER BY opened_at,id',
        (ctx.store_id,day))


def receipts(ctx,shift):
    return ctx.rows(
        """SELECT t.id,t.net amount,t.change,t.created_at,t.status,t.operator,'sale' kind
           FROM ticket t WHERE t.shift_id=?
           UNION ALL SELECT id,-amount,0,created_at,status,operator,'refund'
           FROM refund WHERE shift_id=? ORDER BY created_at,id""",(shift,shift))


def channels(ctx,shift):
    sales=ctx.rows(
        '''SELECT p.method,SUM(p.amount) amount,COUNT(*) entries FROM tender p
           JOIN ticket t ON p.ticket_id=t.id WHERE t.shift_id=? GROUP BY p.method''',(shift['id'],))
    refunds=ctx.rows(
        '''SELECT p.method,SUM(p.amount) amount,COUNT(*) entries FROM refund_channel p
           JOIN refund r ON p.refund_id=r.id WHERE r.shift_id=? GROUP BY p.method''',(shift['id'],))
    change=ctx.value('SELECT SUM(change) FROM ticket WHERE shift_id=?',(shift['id'],),0)
    methods=defaultdict(lambda:dict(paid=0,refunds=0,change=0,tenders=0,credits=0))
    for row in sales:
        methods[row['method']].update(paid=row['amount'],tenders=row['entries'])
    for row in refunds:
        methods[row['method']].update(refunds=row['amount'],credits=row['entries'])
    if change:
        methods['cash']['change']=change
    result=[]
    for method,row in sorted(methods.items()):
        result.append({'method':method,'name':ACCEPTED.get(method,method),
                       'net':row['paid']-row['refunds']-row['change'],**row})
    return result


def documents(ctx,shift):
    entries=ctx.rows(
        """SELECT v.id,v.ref,v.kind,v.status,v.total,v.operator,
             COALESCE(SUM(CASE WHEN j.account IN ('6001','2221') THEN j.credit-j.debit END),0) amount
           FROM (SELECT id FROM ticket WHERE shift_id=? UNION ALL SELECT id FROM refund WHERE shift_id=?) r
           JOIN voucher v ON v.ref=r.id JOIN journal j ON v.id=j.voucher_id
           GROUP BY v.id ORDER BY v.created_at,v.id""",(shift,shift))
    for row in entries:
        row['approved']=row['status']=='posted'
    return entries


def currency(ctx,value):
    if ctx.store['currency']=='JPY':
        return f'{value:,} 円'
    return f'{value/100:,.2f} '+ctx.store['currency']


def review(ctx,shift):
    ticket_rows=receipts(ctx,shift['id'])
    tenders=channels(ctx,shift)
    vouchers=documents(ctx,shift['id'])
    payable=shift['sales']-shift['refunds']
    cash=next((r['net'] for r in tenders if r['method']=='cash'),0)
    conversion=ctx.value(
        """SELECT SUM(CASE WHEN s.kind='sale' THEN p.booked ELSE -p.booked END)
           FROM fx_payment p JOIN fx_slip s ON p.slip=s.id WHERE s.shift_id=? AND p.method='cash'""",
        (shift['id'],),0)
    drawer=cash+shift['opening']-conversion+shift['cash_in']-shift['cash_out']
    cashier=shift.get('actual_cash')
    sources={r['ref'] for r in vouchers}
    missing=[row['id'] for row in ticket_rows if row['id'] not in sources]
    return {
        'id':shift['id'],'store_id':ctx.store_id,'operator':shift['operator'],
        'status':shift['status'],'opened_at':shift['opened_at'],'closed_at':shift['closed_at'],
        'sales':shift['sales'],'refunds':shift['refunds'],'net':payable,
        'tenders':sum(row['net'] for row in tenders),'receipts':sum(r['amount'] for r in ticket_rows),
        'tickets':len(ticket_rows),'opening':shift['opening'],'expected':shift['expected_cash'],
        'cash':cash,'foreign':conversion,'drawer':drawer,'actual':cashier,
        'over_short':None if cashier is None else cashier-drawer,
        'channels':tenders,'vouchers':vouchers,'unassigned':missing
    }


def paper(ctx,slip):
    lines=[
        ctx.store['name'],'现金室收款核对联',slip['id'],slip['operator']+'  '+slip['opened_at'][:16],
        '-'*30,'开班备用金  '+currency(ctx,slip['opening'])
    ]
    for row in slip['channels']:
        lines.append('%-8s %3d 笔 %s'%(row['name'],row['tenders']+row['credits'],currency(ctx,row['net'])))
    lines+=['营业净额  '+currency(ctx,slip['net']),'应有现金  '+currency(ctx,slip['drawer'])]
    if slip['actual'] is not None:
        lines+=['实点现金  '+currency(ctx,slip['actual']),'长短款  '+currency(ctx,slip['over_short'])]
    if slip['unassigned']:
        lines.append('另核对原始单据 '+str(len(slip['unassigned']))+' 份')
        lines.extend(slip['unassigned'])
    lines+=['-'*30,'交款人            复点人','']
    return '\n'.join(lines)


def dispatch(ctx,slips):
    jobs=[]
    for slip in slips:
        params={'store_id':ctx.store_id,'context':{'shift':slip['id'],'clerk':slip['operator']}}
        jobs.append({
            **params,'id':'P'+slip['id'],'kind':'paper','device':'cashroom',
            'payload':{'columns':int(ctx.data.get('columns',42)),'text':paper(ctx,slip)}
        })
        jobs.append({
            **params,'id':'L'+slip['id'],'kind':'voucher-list','channel':'audit',
            'payload':{'lines':slip['vouchers']},
            'links':{'owner':'owner.clerk','store':'owner.store','shift':'owner.shift'}
        })
    if not jobs:
        return {'success':0,'failure':0}
    report=run_jobs(jobs,workers=2)
    if report['faults']:
        error=report['faults'][0]
        raise BusinessError('核对联排版失败 '+str(error.get('message',error)))
    for slip in slips:
        listing=report['receipts']['L'+slip['id']][0]['value']
        preview=report['receipts']['P'+slip['id']][0]['value']
        slip['audit']=listing
        slip['paper']=preview
        slip['difference']=listing['approved']-slip['net']
        slip['agrees']=(listing['approved']==slip['net']==slip['tenders']==slip['receipts']
                        and slip['drawer']==slip['expected'] and not slip['unassigned'])
    return report['metrics']


@get('/work/cash-reconciliation')
def prepare(ctx):
    slips=[review(ctx,shift) for shift in shifts(ctx)]
    stats=dispatch(ctx,slips)
    return {
        'store_id':ctx.store_id,'currency':ctx.store['currency'],'shifts':slips,'printing':stats,
        'count':len(slips),'outstanding':sum(not s['agrees'] for s in slips),
        'net':sum(s['net'] for s in slips),'approved':sum(s['audit']['approved'] for s in slips),
        'over_short':sum(s['over_short'] or 0 for s in slips)
    }


def statement(ctx):
    result=prepare(ctx)
    columns=[
        ('id','班次'),('operator','柜员'),('status','交接状态'),('tickets','收退笔数'),
        ('sales','销售'),('refunds','退货'),('net','净额'),('tenders','实收净额'),('approved','凭证核定'),
        ('difference','差异'),('opening','备用金'),('expected','账存现金'),
        ('actual','实点现金'),('over_short','长短款'),('agrees','账款相符')
    ]
    output=[]
    for slip in result['shifts']:
        row={k:slip.get(k) for k,_ in columns}
        row['approved']=slip['audit']['approved']
        output.append(row)
    stats={k:result[k] for k in ('store_id','net','currency','approved','outstanding','over_short')}
    return Sheet(columns,output,stats)
