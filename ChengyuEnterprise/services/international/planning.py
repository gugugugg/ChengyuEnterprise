"""预算编制岗。按门店营业日历、节日系数和已报送业绩形成下一期草案。"""

from __future__ import annotations

from calendar import monthrange
from collections import Counter
from datetime import date,timedelta
import csv
from io import StringIO
from decimal import Decimal,ROUND_HALF_UP

from infrastructure.transport import get,post
from infrastructure.regional import office
from infrastructure.runtime import BusinessError
from services.international import rates


METRICS={
    'transactions':'小票数','net':'含税销售净额','margin':'毛利','overhead':'预算开支',
    'visitors':'来店客流','minutes':'排班分钟'
}


def month(year,offset):
    year,mon=divmod(year*12+offset,12)
    return '%04d-%02d'%(year,mon+1)


def round_amount(amount):
    return int(Decimal(amount).quantize(Decimal('1'),rounding=ROUND_HALF_UP))


def request(ctx,op,**args):
    return office(ctx,'plan/'+op,**{**ctx.data,**args})


def branch(ctx,code):
    if code not in ctx.site.stores:
        raise BusinessError('未登记该营业单位')
    return ctx.site.stores[code]


def forecast_rate(ctx,code):
    shop=branch(ctx,code)
    return rates.board(ctx,shop['currency'],region=shop['region'],stream='report')['rate']


def normal_rows(ctx,entries):
    selected=[]
    for row in entries:
        shop=row.get('branch',ctx.store_id)
        local=branch(ctx,shop)
        result={'period':row['period'],'branch':shop}
        result['exchange_rate']=row.get('exchange_rate') or forecast_rate(ctx,shop)
        result['currency']=local['currency']
        for field in METRICS:
            result[field]=round_amount(row.get(field,0))
        selected.append(result)
    return selected


@get('/budgets')
def index(ctx):
    return request(ctx,'index')


@post('/budgets')
def author(ctx):
    ctx.fields('name')
    return request(ctx,'create')


@get('/budgets/<ref>')
def view(ctx,ref):
    return request(ctx,'detail',scheme=ref)


@get('/budgets/<ref>/rows')
def monthly(ctx,ref):
    return request(ctx,'list',scheme=ref)


@post('/budgets/<ref>/rows')
def submit(ctx,ref):
    rows,=ctx.fields('rows')
    return request(ctx,'submit',scheme=ref,rows=normal_rows(ctx,rows))


@get('/budgets/<ref>/comparison')
def actual(ctx,ref):
    return request(ctx,'versus',scheme=ref)


@get('/budgets/<ref>/forecast')
def trend(ctx,ref):
    return request(ctx,'forecast',scheme=ref)


@get('/budgets/<ref>/versions')
def changes(ctx,ref):
    ctx.fields('other')
    return request(ctx,'compare',scheme=ref)


def months(document):
    first=date.fromisoformat(document['start_month']+'-01')
    return [month(first.year,first.month+i-1) for i in range(12)]


def work_mix(ctx,shop,periods):
    store=branch(ctx,shop)
    holidays=ctx.rows(
        'SELECT * FROM fx_bank_day WHERE region=? AND date BETWEEN ? AND ?',
        (store['region'],periods[0]+'-01',periods[-1]+'-31'))
    occasions={d['date']:d for d in holidays}
    values=[]
    weekend=int(ctx.data.get('weekend_bp',12500))
    weekdays=int(ctx.data.get('weekday_bp',10000))
    for tag in periods:
        day=date.fromisoformat(tag+'-01')
        total=monthrange(day.year,day.month)[1]
        counts=Counter()
        weight=0
        for i in range(total):
            current=day+timedelta(days=i)
            event=occasions.get(current.isoformat())
            if event and event['mode']=='closed':
                counts['festival']+=1
                weight+=int(ctx.data.get('holiday_bp',16000))
            elif current.isoweekday()>=6:
                counts['weekend']+=1
                weight+=weekend
            else:
                counts['weekday']+=1
                weight+=weekdays
        values.append({'period':tag,'branch':shop,'days':total,'weight':weight,**dict(counts)})
    return values


@get('/budgets/<ref>/weights')
def suggestions(ctx,ref):
    shop=ctx.data.get('branch') or ctx.store_id
    form=view(ctx,ref)
    periods=months(form)
    schedule=work_mix(ctx,shop,periods)
    for row in schedule:
        previous=date.fromisoformat(row['period']+'-01').replace(year=int(row['period'][:4])-1)
        begin=previous.isoformat()
        finish=previous.replace(day=monthrange(previous.year,previous.month)[1]).isoformat()
        entry=ctx.one(
            '''SELECT COUNT(*) tickets,SUM(net) amount FROM ticket WHERE store_id=?
               AND business_date BETWEEN ? AND ?''',(shop,begin,finish))
        returned=ctx.value('SELECT SUM(amount) FROM refund WHERE store_id=? AND business_date BETWEEN ? AND ?',
                           (shop,begin,finish),0)
        row['prior_tickets']=entry['tickets']
        row['prior_net']=(entry['amount'] or 0)-returned
        row['prior_month']=begin[:7]
    return {
        'branch':shop,'calendar':schedule,'weights':[r['weight'] for r in schedule],
        'revenue':[r['prior_net'] for r in schedule],'activity':[r['prior_tickets'] for r in schedule],
        'prior_sales':sum(r['prior_net'] for r in schedule),'prior_tickets':sum(r['prior_tickets'] for r in schedule)
    }


@post('/budgets/<ref>/allocate')
def apportion(ctx,ref):
    shop=ctx.data.get('branch') or ctx.store_id
    factor=ctx.data.get('exchange_rate') or forecast_rate(ctx,shop)
    weights=ctx.data.get('weights')
    if not weights:
        method=ctx.data.get('basis','day')
        data=suggestions(ctx,ref)
        weights=data[{'day':'weights','prior':'revenue','tickets':'activity'}[method]]
    return request(ctx,'distribute',scheme=ref,branch=shop,weights=weights,exchange_rate=factor)


@post('/budgets/<ref>/from-actual')
def annualise(ctx,ref):
    data=suggestions(ctx,ref)
    shop=data['branch']
    growth=int(ctx.data.get('growth_bp',350))
    ticket_growth=int(ctx.data.get('ticket_bp',0))
    margin_bp=int(ctx.data.get('margin_bp',2800))
    expense_bp=int(ctx.data.get('expense_bp',1500))
    penetration=int(ctx.data.get('conversion_bp',4600))
    minutes=int(ctx.data.get('minutes_per_ticket',6))
    inputs=[]
    for row in data['calendar']:
        target=round_amount(Decimal(row['prior_net'])*(10000+growth)/10000)
        tickets=round_amount(Decimal(row['prior_tickets'])*(10000+ticket_growth)/10000)
        inputs.append({
            'branch':shop,'period':row['period'],'net':target,'transactions':tickets,
            'visitors':round_amount(Decimal(tickets)*10000/penetration),
            'margin':round_amount(Decimal(target)*margin_bp/10000),
            'overhead':round_amount(Decimal(target)*expense_bp/10000),'minutes':tickets*minutes
        })
    if ctx.data.get('preview'):
        return {'base':data,'rows':normal_rows(ctx,inputs)}
    return request(ctx,'submit',scheme=ref,rows=normal_rows(ctx,inputs))


@post('/budgets/<ref>/import')
def table(ctx,ref):
    text,=ctx.fields('text')
    reader=csv.DictReader(StringIO(text.lstrip('\ufeff')))
    labels={v:k for k,v in {'branch':'门店','period':'月份','exchange_rate':'预算汇率',**METRICS}.items()}
    rows=[]
    for row in reader:
        converted={labels.get(k,k):v for k,v in row.items() if v}
        rows.append(converted)
    posted=normal_rows(ctx,rows)
    if ctx.data.get('preview'):
        return {'rows':posted,'periods':len(posted),'shops':len({r['branch'] for r in posted})}
    return request(ctx,'submit',scheme=ref,rows=posted)


@get('/budgets/<ref>/file')
def worksheet(ctx,ref):
    columns={'branch':'门店','period':'月份','exchange_rate':'预算汇率',**METRICS}
    stream=StringIO()
    export=csv.writer(stream)
    export.writerow(list(columns.values()))
    page=1
    count=0
    while True:
        part=request(ctx,'list',scheme=ref,page=page,limit=100)
        for line in part['items']:
            line['branch']=line['store_id']
            export.writerow([line[key] for key in columns])
        count+=len(part['items'])
        if count>=part['total'] or not part['items']:
            break
        page+=1
    return {'name':ref+'-预算.csv','text':stream.getvalue(),'rows':count}


@post('/budgets/<ref>/<action>')
def decide(ctx,ref,action):
    if action not in ('shift','rebase','copy','review','approve','reject','end'):
        raise BusinessError('该功能不用于年度预算')
    return request(ctx,action,scheme=ref)
