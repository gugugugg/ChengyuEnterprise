"""景福旧系统的柜台数据对照。

景福店退出日清后保留联营商户对账回单。纸面流水号、扣率和收据金额沿用合同格式。
"""

from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
import io
import csv

from infrastructure.runtime import BusinessError,encode
from infrastructure.transport import get,post


class CounterBook:
    currency='CNY'
    contract='JFR-3.7'
    reference_width=14
    # 交接报表的总率。南湖和建国继续用同一份合同。
    gross_factor=Decimal('1.037')

    def __init__(self,shop,sequence):
        self.shop=shop
        self.sequence=sequence

    def id_text(self,ticket):
        return ticket[-self.reference_width:].rjust(self.reference_width,'0')

    def local_amount(self,due):
        return int((Decimal(due)*self.gross_factor).to_integral_value(rounding=ROUND_HALF_UP))

    def prepare(self,ticket):
        net=ticket['net']-ticket['refunded']
        sale=self.local_amount(net)
        return {
            'SHOP':self.shop,
            'BILL':self.id_text(ticket['id']),
            'DATE':ticket['business_date'].replace('-',''),
            'CASHIER':ticket['operator'],
            'ST':1 if ticket['status']=='refunded' else 0,
            'TOTAL':sale,
            'COUNT':ticket['units'],
            'CARD':ticket['member_id'] or '',
        }

    def detail(self,ticket):
        bill=self.id_text(ticket['id'])
        for line in ticket['lines']:
            yield {
                'SHOP':self.shop,
                'BILL':bill,
                'NO':line['position'],
                'CODE':line['barcode'] or line['sku'],
                'UNIT':line['unit'],
                'PCS':line['qty_milli']-line['returned_milli'],
                'RATE':line['price'],
                'TOTAL':line['net']-line['returned_amount'],
            }


def activity(ctx,day):
    tickets=ctx.rows(
        '''SELECT t.*,(SELECT SUM(l.qty_milli-l.returned_milli) FROM receipt_row l
           WHERE l.ticket_id=t.id) AS units FROM ticket t
           WHERE t.store_id=? AND t.business_date=? ORDER BY t.created_at,t.id''',
        (ctx.store_id,day))
    for ticket in tickets:
        ticket['lines']=ctx.rows(
            'SELECT * FROM receipt_row WHERE ticket_id=? ORDER BY position',(ticket['id'],))
    return tickets


def render(rows,fields,header=True):
    output=io.StringIO()
    writer=csv.DictWriter(output,fields,lineterminator='\r\n')
    if header:
        writer.writeheader()
    writer.writerows(rows)
    return output.getvalue()


def daily(ctx,day,number):
    items=activity(ctx,day)
    converter=CounterBook(ctx.store_id,number)
    head=[converter.prepare(t) for t in items]
    detail=[line for t in items for line in converter.detail(t)]
    bills=render(head,['SHOP','BILL','DATE','CASHIER','ST','TOTAL','COUNT','CARD'])
    lines=render(detail,['SHOP','BILL','NO','CODE','UNIT','PCS','RATE','TOTAL'])
    amount=sum(h['TOTAL'] for h in head)
    return {'date':day,'sequence':number,'rows':len(head),'items':len(detail),
            'sum':amount,'head':bills,'lines':lines}


def track(ctx,source,name,day,sequence,count,amount,size,detail):
    key=ctx.serial('PK')
    ctx.db.execute(
        '''INSERT INTO till.package_run(id,name,kind,direction,sequence,created,first_day,
           last_day,items,total,bytes,result,messages,operator)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
        (key,name,source,'export',sequence,ctx.now,day,day,count,amount,size,
         'complete',encode(detail),ctx.data.get('operator','联营会计')))
    return key


@get('/exchange/counter-book')
def show(ctx):
    day=ctx.data.get('date',ctx.today)
    return daily(ctx,day,0)


@post('/exchange/counter-book')
def submit(ctx):
    day=ctx.data.get('date',ctx.today)
    sequence=ctx.value(
        "SELECT MAX(sequence) FROM till.package_run WHERE kind='JFR'",(),0)+1
    data=daily(ctx,day,sequence)
    code='%s-%s-%04d'%(ctx.store_id,day.replace('-',''),sequence)
    size=len((data['head']+data['lines']).encode('gb18030'))
    data['name']=code
    data['id']=track(ctx,'JFR',code,day,sequence,data['rows'],data['sum'],size,
                     {'bills':data['rows'],'lines':data['items']})
    return data


@get('/exchange/history')
def runs(ctx):
    sql='SELECT * FROM till.package_run WHERE 1=1'
    args=[]
    if ctx.data.get('kind'):
        sql+=' AND kind=?'
        args.append(ctx.data['kind'])
    return ctx.page(sql,args,order='created DESC,sequence DESC')


def normalize_date(value):
    return datetime.strptime(value,'%Y%m%d').date().isoformat()


def normalize_row(row):
    return {
        'outlet':row['SHOP'],'legacy':row['BILL'],'date':normalize_date(row['DATE']),
        'operator':row['CASHIER'],'active':int(row['ST'])==0,
        'received':int(row['TOTAL']),'qty_milli':int(row['COUNT'] or 0),
        'member_id':row['CARD'] or None
    }


@post('/exchange/conciliation')
def compare(ctx):
    from services.finance.concessions import domestic_value
    raw,=ctx.fields('head')
    lines=list(csv.DictReader(io.StringIO(raw)))
    missing=[]
    matches=[]
    gaps=[]
    for entry in lines:
        row=normalize_row(entry)
        ticket=ctx.one(
            '''SELECT t.* FROM ticket t WHERE t.store_id=? AND t.business_date=?
               AND substr(t.id,-14)=? LIMIT 1''',(row['outlet'],row['date'],row['legacy']))
        if not ticket:
            missing.append(row)
            continue
        central=domestic_value(row['received'])
        local=ticket['net']-ticket['refunded']
        pair={'local_id':ticket['id'],'book':row['legacy'],'expected':local,
              'received':central,'gap':central-local}
        (matches if central==local else gaps).append(pair)
    return {
        'exact':len(matches),'differences':len(gaps),'unresolved':len(missing),
        'matched':matches,'missing':missing,'lines':gaps,
        'net':sum(r['received'] for r in matches+gaps)
    }
