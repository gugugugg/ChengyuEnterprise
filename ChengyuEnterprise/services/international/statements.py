"""地区月结。原币、逐日折合和月末汇率换算三种数字同列，供集团合并使用。"""

from __future__ import annotations

from collections import defaultdict
from datetime import date,datetime
from decimal import Decimal
from zoneinfo import ZoneInfo
import json

from foundation import bridge
from infrastructure.runtime import BusinessError,encode
from infrastructure.transport import get,post
from services.finance.closing import bounds
from services.international import rates
from services.retail.trade import ACCEPTED


MEASURES=('tickets','refund_count','sales','refunds','net','tax','discount','cost')
TRANSLATED=('sales','refunds','net','tax','cost')
CURRENCIES=['cny_'+field for field in TRANSLATED]


def convert(amount,currency,rate):
    if currency=='CNY':
        return int(amount)
    return bridge.convert(int(amount),currency,'CNY',rate,'1')


def translate(row,currency,rate):
    return {'cny_'+field:convert(row[field],currency,rate) for field in TRANSLATED}


def calendar(ctx,start,end):
    args=(ctx.store_id,start,end)
    rows=defaultdict(lambda:{key:0 for key in MEASURES})
    paid=ctx.rows(
        '''SELECT business_date day,COUNT(*) tickets,SUM(net) sales,SUM(discount) discount,
                  SUM(tax) tax FROM ticket WHERE store_id=? AND business_date BETWEEN ? AND ?
             GROUP BY business_date''',args)
    credits=ctx.rows(
        '''SELECT business_date day,COUNT(*) quantity,SUM(amount) refunds,SUM(tax) credit_tax
           FROM refund WHERE store_id=? AND business_date BETWEEN ? AND ? GROUP BY business_date''',args)
    costs=ctx.rows(
        """SELECT v.business_date day,SUM(j.debit-j.credit) amount FROM voucher v JOIN journal j
             ON v.id=j.voucher_id WHERE v.store_id=? AND v.business_date BETWEEN ? AND ?
             AND v.status IN ('posted','reversed') AND j.account='6401' GROUP BY v.business_date""",args)
    for record in paid:
        rows[record['day']].update(record)
    for refund in credits:
        item=rows[refund['day']]
        item['refund_count']=refund['quantity']
        item['refunds']=refund['refunds']
        item['tax']-=refund['credit_tax']
    for entry in costs:
        rows[entry['day']]['cost']=entry['amount']
    days=[]
    for day,row in sorted(rows.items()):
        row.update(day=day,net=row['sales']-row['refunds'])
        days.append(row)
    return days


def channels(ctx,start,end,currency,rate):
    args=(ctx.store_id,start,end)
    rows=defaultdict(lambda:dict(received=0,change=0,tenders=0,credits=0,paid_back=0))
    transactions=ctx.rows(
        '''SELECT p.method,SUM(p.amount) amount,COUNT(*) tickets FROM tender p JOIN ticket t
             ON t.id=p.ticket_id WHERE t.store_id=? AND t.business_date BETWEEN ? AND ?
           GROUP BY p.method''',args)
    for row in transactions:
        rows[row['method']].update(received=row['amount'],tenders=row['tickets'])
    change=ctx.value(
        'SELECT SUM(change) FROM ticket WHERE store_id=? AND business_date BETWEEN ? AND ?',args,0)
    if change:
        rows['cash']['change']=change
    refunded=ctx.rows(
        '''SELECT c.method,SUM(c.amount) amount,COUNT(*) quantity FROM refund_channel c
           JOIN refund r ON c.refund_id=r.id WHERE r.store_id=? AND r.business_date BETWEEN ? AND ?
           GROUP BY c.method''',args)
    for row in refunded:
        rows[row['method']].update(paid_back=row['amount'],credits=row['quantity'])
    methods=[]
    for code,row in sorted(rows.items()):
        n=row['received']-row['change']-row['paid_back']
        methods.append({**row,'method':code,'net':n,'cny_net':convert(n,currency,rate)})
    return methods


def period(ctx,month):
    try:
        return bounds(month,'month')
    except (ValueError,TypeError) as error:
        raise BusinessError('请选择结算月，例如 2026-03') from error


def calculate(ctx,month,method='closing',through=None):
    tag,start,end=period(ctx,month)
    currency=ctx.store['currency']
    if method not in ('closing','daily','average'):
        raise BusinessError('折算方式可选月末、每日或期间均价')
    on=through or min(ctx.today,end)
    if on<start or on>end:
        raise BusinessError('截止日需在结算月以内')
    rows=calendar(ctx,start,on)
    summary={field:sum(r[field] for r in rows) for field in MEASURES}
    quote=rates.board(ctx,currency,on,stream='report')
    multiplier=quote['rate']
    for row in rows:
        exchange=rates.board(ctx,currency,row['day'],stream='report')
        row.update(exchange_rate=exchange['rate'],quote_id=exchange['id'])
        row.update(translate(row,currency,exchange['rate']))
        row['variance']=row['cny_net']-row['cny_sales']+row['cny_refunds']
    if method=='average' and rows:
        multiplier=rates.amount(sum(Decimal(x['exchange_rate']) for x in rows)/len(rows))
    month_end=translate(summary,currency,multiplier)
    by_day={key:sum(r[key] for r in rows) for key in CURRENCIES}
    summary.update(by_day if method=='daily' else month_end)
    methods=channels(ctx,start,on,currency,multiplier)
    pending=ctx.value(
        """SELECT COUNT(*) FROM till.outbound WHERE status='queued' AND substr(created_at,1,10)
           BETWEEN ? AND ? AND kind IN ('sale','refund')""",(start,on),0)
    return {
        'store_id':ctx.store_id,'currency':currency,'month':tag,'cutoff':on,'method':method,
        'regional_date':ctx.today,'rate_date':quote['date'],'exchange_rate':multiplier,'rate_id':quote['id'],
        **summary,'days':rows,'channels':methods,'pending':pending,
        'difference':by_day['cny_net']-month_end['cny_net'],
        'translated_by_day':by_day,'translated_by_month':month_end
    }


@post('/settlements/preview')
def preview(ctx):
    month,=ctx.fields('month')
    return calculate(ctx,month,ctx.data.get('method','closing'),ctx.data.get('cutoff'))


def write_lines(ctx,key,data):
    ctx.db.execute('DELETE FROM fx_day WHERE register_id=?',(key,))
    ctx.db.execute('DELETE FROM fx_method WHERE register_id=?',(key,))
    ctx.db.executemany(
        '''INSERT INTO fx_day(register_id,day,quote_id,exchange_rate,sales,refunds,net,tickets,
           credits,discount,tax,cost,cny_sales,cny_refunds,cny_net,cny_tax,cny_cost,variance)
           VALUES(:key,:day,:quote_id,:exchange_rate,:sales,:refunds,:net,:tickets,:refund_count,
           :discount,:tax,:cost,:cny_sales,:cny_refunds,:cny_net,:cny_tax,:cny_cost,:variance)''',
        ({'key':key,**row} for row in data['days']))
    ctx.db.executemany(
        '''INSERT INTO fx_method(register_id,method,received,change,paid_back,net,tenders,credits,cny_net)
           VALUES(:key,:method,:received,:change,:paid_back,:net,:tenders,:credits,:cny_net)''',
        ({'key':key,**row} for row in data['channels']))


def header(ctx,key,*states):
    row=ctx.one('SELECT * FROM fx_register WHERE id=?',(key,),missing='未找到该店月结单')
    if states and row['status'] not in states:
        raise BusinessError('该月结单已经处理，当前状态为 '+row['status'])
    return row


def discrepancies(entry,days,channels):
    rows=[]
    def inspect(label,actual,expected):
        if actual!=expected:
            rows.append({'item':label,'actual':actual,'expected':expected,'variance':actual-expected})
    inspect('实收净额',sum(r['net'] for r in channels),entry['net'])
    inspect('营业日净额',sum(r['net'] for r in days),entry['net'])
    inspect('未上传销售退回单',entry['pending'],0)
    return rows


@get('/settlements/<key>')
def detail(ctx,key):
    row=header(ctx,key)
    days=ctx.rows('SELECT * FROM fx_day WHERE register_id=? ORDER BY day',(key,))
    methods=ctx.rows('SELECT * FROM fx_method WHERE register_id=? ORDER BY method',(key,))
    for method in methods:
        method['name']=ACCEPTED.get(method['method'],method['method'])
    row['days']=days
    row['channels']=methods
    row['differences']=discrepancies(row,days,methods)
    row['history']=ctx.rows('SELECT * FROM fx_log WHERE ref=? ORDER BY seq',(key,))
    row['margin']=row['net']-row['tax']-row['cost']
    row['cny_margin']=row['cny_net']-row['cny_tax']-row['cny_cost']
    row['name']=ctx.site.stores[row['store_id']]['name']
    row['translated_by_day']={field:sum(d[field] for d in days) for field in CURRENCIES}
    return row


@get('/settlements')
def index(ctx):
    sql='SELECT * FROM fx_register WHERE 1=1'
    args=[]
    for column in ('store_id','currency','month','method','status','operator'):
        if column=='store_id' and ctx.data.get('group') in ('1','true',True):
            continue
        if ctx.data.get(column):
            sql+=' AND '+column+'=?'
            args.append(ctx.data[column])
    if ctx.data.get('from'):
        sql+=' AND month>=?'
        args.append(ctx.data['from'][:7])
    if ctx.data.get('to'):
        sql+=' AND month<=?'
        args.append(ctx.data['to'][:7])
    if ctx.data.get('outstanding'):
        sql+=' AND pending>0'
    return ctx.page(sql,args,order='month DESC,created_at DESC,id DESC')


@post('/settlements')
def register(ctx):
    data=preview(ctx)
    last=ctx.one(
        """SELECT * FROM fx_register WHERE store_id=? AND month=?
           AND status!='cancelled' ORDER BY revision DESC LIMIT 1""",(ctx.store_id,data['month']))
    if last and last['status']=='confirmed':
        raise BusinessError('本月结算已确认，请先办理重开')
    if last:
        return recalculate(ctx,last['id'])
    key=ctx.serial('STL')
    form={**data,'key':key,'stamp':ctx.now,'operator':rates.user(ctx),'note':ctx.data.get('note')}
    ctx.db.execute(
        """INSERT INTO fx_register(id,store_id,month,regional_date,cutoff,currency,method,rate_date,
           rate_id,exchange_rate,tickets,refund_count,sales,refunds,net,tax,discount,cost,cny_sales,
           cny_refunds,cny_net,cny_tax,cny_cost,difference,pending,status,operator,note,created_at,computed_at)
           VALUES(:key,:store_id,:month,:regional_date,:cutoff,:currency,:method,:rate_date,:rate_id,
           :exchange_rate,:tickets,:refund_count,:sales,:refunds,:net,:tax,:discount,:cost,:cny_sales,
           :cny_refunds,:cny_net,:cny_tax,:cny_cost,:difference,:pending,'draft',:operator,:note,:stamp,:stamp)""",
        form)
    write_lines(ctx,key,data)
    rates.note(ctx,'settlement',key,'draft',form['note'],{'rate':data['exchange_rate'],'total':data['net']})
    return detail(ctx,key)
@post('/settlements/<key>/recalculate')
def recalculate(ctx,key):
    old=header(ctx,key,'draft')
    updated=calculate(ctx,old['month'],old['method'],ctx.data.get('cutoff'))
    keys=[*MEASURES,*CURRENCIES,'rate_date','rate_id','exchange_rate','difference','pending','cutoff']
    assign=','.join(f'{field}=?' for field in keys)
    ctx.db.execute(
        'UPDATE fx_register SET revision=revision+1,computed_at=?,'+assign+' WHERE id=?',
        [ctx.now,*[updated[k] for k in keys],key])
    write_lines(ctx,key,updated)
    rates.note(ctx,'settlement',key,'refresh',ctx.data.get('note'),
               {'old_rate':old['exchange_rate'],'new_rate':updated['exchange_rate'],
                'previous':old['net'],'current':updated['net']})
    return detail(ctx,key)


@post('/settlements/<key>/confirm')
def approve(ctx,key):
    current=detail(ctx,key)
    if current['status']!='draft':
        raise BusinessError('请选取一份未确认的月结单')
    if current['differences'] and not ctx.data.get('exception'):
        raise BusinessError('请核对月结差异或登记处理意见')
    ctx.db.execute(
        """UPDATE fx_register SET status='confirmed',confirmed_at=?,confirmed_by=?
           WHERE id=?""",(ctx.now,rates.user(ctx),key))
    rates.note(ctx,'settlement',key,'confirm',ctx.data.get('exception'),
               {'version':current['revision'],'translated':current['cny_net']})
    return detail(ctx,key)


@post('/settlements/<key>/reopen')
def reopen(ctx,key):
    reason,=ctx.fields('reason')
    old=header(ctx,key,'confirmed')
    if old['exported']:
        raise BusinessError('已完成集团传送，请先撤销合并')
    ctx.db.execute(
        """UPDATE fx_register SET status='draft',reopened=?,reason=?,confirmed_at=NULL,
           confirmed_by=NULL WHERE id=?""",(ctx.now,reason,key))
    rates.note(ctx,'settlement',key,'reopen',reason,{'revision':old['revision']})
    return detail(ctx,key)


@post('/settlements/<key>/cancel')
def cancel(ctx,key):
    reason,=ctx.fields('reason')
    header(ctx,key,'draft')
    ctx.db.execute("UPDATE fx_register SET status='cancelled',reason=? WHERE id=?",(reason,key))
    rates.note(ctx,'settlement',key,'cancel',reason)
    return detail(ctx,key)


@get('/settlements/<key>/compare')
def compare(ctx,key):
    snapshot=detail(ctx,key)
    live=calculate(ctx,snapshot['month'],snapshot['method'],snapshot['cutoff'])
    changes=[]
    for field in [*MEASURES,*CURRENCIES,'pending','exchange_rate','rate_id','rate_date']:
        if live[field]!=snapshot[field]:
            changes.append({'field':field,'original':snapshot[field],'live':live[field]})
    daily={r['day']:r for r in snapshot['days']}
    for row in live['days']:
        saved=daily.pop(row['day'],{})
        if (saved.get('net'),saved.get('cny_net'))!=(row['net'],row['cny_net']):
            changes.append({'day':row['day'],'original':saved,'live':row})
    changes.extend({'day':k,'original':value,'live':None} for k,value in daily.items())
    return {'id':key,'equal':not changes,'changes':changes,'stored':snapshot['computed_at'],'now':ctx.now}


@get('/settlements/<key>/register')
def register_detail(ctx,key):
    report=header(ctx,key)
    _,start,_=period(ctx,report['month'])
    args=[report['store_id'],start,report['cutoff']]
    arr=args+args
    sql="""SELECT * FROM (
           SELECT id,operator,business_date day,created_at,currency,net,tax,'sale' kind,
                  shift_id,source,member_id,id original FROM ticket
           WHERE store_id=? AND business_date BETWEEN ? AND ?
           UNION ALL SELECT r.id,r.operator,r.business_date,r.created_at,r.currency,-r.amount,-r.tax,
                  'refund',r.shift_id,t.source,r.member_id,r.order_id FROM refund r JOIN ticket t ON t.id=r.order_id
           WHERE r.store_id=? AND r.business_date BETWEEN ? AND ?) docs WHERE 1=1"""
    for key_name in ('day','operator','source','kind','member_id'):
        if ctx.data.get(key_name):
            sql+=' AND '+key_name+'=?'
            arr.append(ctx.data[key_name])
    def row(doc):
        doc['base_net']=convert(doc['net'],doc['currency'],report['exchange_rate'])
        return doc
    return ctx.page(sql,arr,order='created_at,id',convert=row)


@get('/settlements/<key>/print')
def slip(ctx,key):
    from foundation.forex import money
    doc=detail(ctx,key)
    lines=[
        '澄屿商业集团    门店月结单',doc['name']+'    '+doc['month'],doc['id']+'  '+doc['status'],
        '截止 '+doc['cutoff']+'    汇率 '+doc['exchange_rate'],'-'*48,
        '营业日        笔数          原币净额    当日折合'
    ]
    for r in doc['days']:
        lines.append('%s  %5d  %14s  %14s'%(
            r['day'],r['tickets'],money(r['net'],doc['currency']),money(r['cny_net'],'CNY')))
    lines+=['-'*48,'本店实收 '+money(doc['net'],doc['currency']),
            '合并报送 '+money(doc['cny_net'],'CNY'),'逐日差异 '+money(doc['difference'],'CNY')]
    for r in doc['channels']:
        lines.append(r['name']+'  '+money(r['net'],doc['currency']))
    lines+=['经办 '+doc['operator'],'审核 '+(doc['confirmed_by'] or '____________')]
    return {'id':key,'text':'\n'.join(lines)}
