"""纸面单据按本地营业资料取得，各自登记参照号。"""

from collections import Counter
from dataclasses import dataclass
from datetime import date, timedelta
from importlib import import_module
from typing import Iterable

from infrastructure.runtime import BusinessError, encode
from services.retail import counter,trade
from services.orders import returns
from services.finance import invoices,journal


BINDINGS={
    'sale':('营业小票','Counterfoil'),
    'refund':('退货单','ReturnSlip'),
    'invoice':('开票记录','TaxPaper'),
    'voucher':('会计凭证','Booking'),
    'movement':('仓库收发','Transfer'),
    'shift':('交班单','ShiftBook'),
}
SOURCES={'pos':'收银台','mobile':'线上商城','kiosk':'自助收银','exchange':'换货柜'}
FIELDS=[
    'kind','reference','parent','day','occurred','operator','title','client','shift','status',
    'currency','amount','tax','qty_milli','marks','subject','payload'
]


@dataclass
class Period:
    start: str
    end: str
    kinds: list[str]
    references: list[str]
    operator: str
    shift: str
    after: str
    through: str

    @classmethod
    def selection(cls,ctx,settings=None):
        scope=ctx.data if settings is None else settings
        start=scope.get('from') or scope.get('date') or ctx.today
        finish=scope.get('to') or scope.get('date') or start
        kinds=scope.get('kinds') or ['sale','refund']
        if isinstance(kinds,str):
            kinds=kinds.split(',')
        terms=scope.get('references') or []
        if isinstance(terms,str):
            terms=terms.split(',')
        return cls(start,finish,list(dict.fromkeys(kinds)),terms,scope.get('author'),
                   scope.get('shift'),scope.get('after'),scope.get('through'))

    @property
    def day_after(self):
        return (date.fromisoformat(self.end)+timedelta(days=1)).isoformat()

    def rules(self):
        return {
            'from':self.start,'to':self.end,'kinds':self.kinds,'references':self.references,
            'author':self.operator,'shift':self.shift,'after':self.after,'through':self.through,
        }

    def admits(self,row):
        if self.references and not ({row['reference'],row['parent']}&set(self.references)):
            return False
        if self.operator and row['operator']!=self.operator:
            return False
        if self.shift and row['shift']!=self.shift:
            return False
        clock=row['occurred'][11:16]
        if self.after and clock<self.after:
            return False
        if self.through and clock>self.through:
            return False
        return True


def merchandise(lines):
    return sum(row['qty_milli'] for row in lines)


def ties(document):
    for line in document.get('lines',[]):
        if line.get('sku'):
            yield 'sku',line['sku'],line['position'],line.get('name')
        if line.get('ticket_id'):
            yield 'sale',line['ticket_id'],line['position'],None
        if line.get('account'):
            yield 'account',line['account'],line['position'],line.get('account_name')
        if line.get('movement'):
            yield 'movement',line['movement'],line['position'],line.get('batch')
    for i,payment in enumerate(document.get('payments',[]),1):
        if payment.get('reference'):
            yield 'tender',payment['reference'],i,payment.get('method')
    for field,family in [('member_id','member'),('shift_id','shift'),('service_id','service'),
                         ('reversed_by','voucher'),('original','invoice')]:
        if document.get(field):
            yield family,document[field],0,None


class Original:
    date_field='business_date'
    created_field='created_at'
    branch_field='store_id'
    clock_range=False
    criteria=''
    table=''

    def __init__(self,ctx,kind):
        self.ctx=ctx
        self.kind=kind
        self.name=BINDINGS[kind][0]

    def branch(self):
        return self.ctx.store_id

    def query(self,period):
        where=self.branch_field+'=?'
        if self.clock_range:
            where+=' AND %s>=? AND %s<?'%(self.created_field,self.created_field)
            values=[self.branch(),period.start,period.day_after]
        else:
            where+=' AND '+self.date_field+' BETWEEN ? AND ?'
            values=[self.branch(),period.start,period.end]
        if self.criteria:
            where+=' AND '+self.criteria
        if period.references:
            refs=period.references
            where+=' AND id IN ('+','.join('?' for k in refs)+')'
            values.extend(refs)
        return 'FROM '+self.table+' WHERE '+where,values

    def subjects(self,period):
        sql,values=self.query(period)
        for row in self.ctx.db.execute('SELECT * '+sql,values):
            item=self.describe(dict(row))
            if period.admits(item):
                yield item

    def basic(self,row):
        second=row[self.created_field]
        return dict(
            kind=self.kind,reference=row['id'],parent=None,day=row.get(self.date_field,second[:10]),
            occurred=second,operator=row.get('operator'),title=self.name,client=row.get('member_id'),
            shift=row.get('shift_id'),status=row.get('status'),currency=row.get('currency',self.ctx.store['currency']),
            amount=0,tax=row.get('tax',0),qty_milli=0,marks=[],subject=self.name
        )

    def describe(self,row):
        raise NotImplementedError(self.table)

    def get(self,key):
        return self.ctx.one('SELECT * FROM '+self.table+' WHERE id=?',(key,),missing='未找到原始记录')

    def capture(self,row):
        detail=self.get(row['reference'])
        row['payload']=detail
        if detail.get('lines') and 'qty_milli' in detail['lines'][0]:
            row['qty_milli']=merchandise(detail['lines'])
        if row['client']:
            row['marks'].append('client')
        if row['status'] in ('void','cancelled'):
            row['marks'].append('cancelled')
        return row


class Counterfoil(Original):
    table='ticket'

    def get(self,key):
        return trade.get_ticket(self.ctx,key)

    def describe(self,row):
        data=self.basic(row)
        data.update(amount=row['net'],parent=row['shift_id'],subject=SOURCES.get(row['source'],row['source']))
        if row['source']=='mobile':
            data['marks'].append('online')
        return data


class ReturnSlip(Original):
    table='refund'

    def get(self,key):
        return returns.show(self.ctx,key)

    def describe(self,row):
        data=self.basic(row)
        data.update(amount=-row['amount'],tax=-row['tax'],parent=row['order_id'],subject=row['reason'])
        if row['store_id']!=row['sale_store']:
            data['marks'].append('cross')
        return data

    def capture(self,row):
        result=super().capture(row)
        result['qty_milli']=-result['qty_milli']
        return result


class TaxPaper(Original):
    table='fp_document'
    clock_range=True
    created_field='issued_at'

    def get(self,key):
        return invoices.detail(self.ctx,key)

    def describe(self,row):
        data=self.basic(row)
        data.update(amount=row['total'],parent=row['original'],client=row['customer'],subject=row['title'])
        if row['original']:
            data['marks'].append('reversed')
        return data

    def capture(self,row):
        result=super().capture(row)
        if not result['parent'] and result['payload']['lines']:
            result['parent']=result['payload']['lines'][0]['ticket_id']
        return result


class Booking(Original):
    table='voucher'

    def get(self,key):
        return journal.detail(self.ctx,key)

    def describe(self,row):
        data=self.basic(row)
        data.update(parent=row['ref'],amount=row['total'],subject=row['memo'])
        if row.get('reversed_by'):
            data['marks'].append('reversed')
        if row['kind'] in ('adjustment','manual'):
            data['marks'].append('adjustment')
        return data


class Transfer(Original):
    table='wh.movement'
    branch_field='warehouse_id'
    clock_range=True

    def branch(self):
        return self.ctx.store['warehouse_id']

    def describe(self,row):
        data=self.basic(row)
        qty=row['delta_milli']
        price=row.get('cost') or 0
        amount=((abs(qty)*price+500)//1000)*(-1 if qty<0 else 1)
        data.update(parent=row['ref'],amount=amount,qty_milli=qty,status=row['kind'],subject=row['sku'])
        return data

    def capture(self,row):
        result=super().capture(row)
        source=result['payload']
        product=self.ctx.one('SELECT name,unit FROM item WHERE sku=?',(source['sku'],))
        if product:
            source.update(product)
        return result


class ShiftBook(Original):
    table='till.shift'
    created_field='closed_at'
    clock_range=True
    criteria="status='closed'"

    def get(self,key):
        return counter.accounts(self.ctx,key)

    def describe(self,row):
        data=self.basic(row)
        data['shift']=row['id']
        data['amount']=row['sales']-row['refunds']
        data['subject']=row['operator']
        data['marks'].append('shift_end')
        return data


def adapter(ctx,kind):
    if kind not in BINDINGS:
        raise BusinessError('没有这类调阅凭单')
    _,name=BINDINGS[kind]
    return getattr(import_module(__name__),name)(ctx,kind)


def list_sources(ctx,scope:Period,order='time'):
    records=[]
    for kind in scope.kinds:
        source=adapter(ctx,kind)
        records.extend(source.subjects(scope))
    if order=='department':
        positions={x:n for n,x in enumerate(scope.kinds)}
        records.sort(key=lambda r:(positions[r['kind']],r['day'],r['occurred'],r['reference']))
    elif order=='reference':
        records.sort(key=lambda r:(r['parent'] or r['reference'],r['occurred'],r['kind'],r['reference']))
    elif order=='shift':
        records.sort(key=lambda r:(r['shift'] or '',r['day'],r['occurred'],r['reference']))
    else:
        records.sort(key=lambda r:(r['day'],r['occurred'],r['reference']))
    return records


def freeze(ctx,volume,rows):
    providers={}
    insert='INSERT INTO film_source(volume,serial,'+','.join(FIELDS)+') VALUES('+','.join('?' for _ in range(len(FIELDS)+2))+')'
    links=[]
    for n,row in enumerate(rows,1):
        kind=row['kind']
        if kind not in providers:
            providers[kind]=adapter(ctx,kind)
        paper=providers[kind].capture(row)
        ctx.db.execute(insert,[volume,n]+[encode(paper[f]) if f in ('marks','payload') else paper[f] for f in FIELDS])
        for family,key,position,label in ties(paper['payload']):
            links.append((volume,n,family,key,position,label))
        if kind=='movement':
            links.append((volume,n,'sku',paper['subject'],0,paper['payload'].get('name')))
    ctx.db.executemany(
        'INSERT OR IGNORE INTO film_relation(volume,serial,kind,reference,position,label) VALUES(?,?,?,?,?,?)',links)


def catalogue(rows:Iterable[dict]):
    parts={}
    for row in rows:
        group=parts.setdefault(row['kind'],Counter())
        group['count']+=1
        group['amount']+=row['amount']
        group['tax']+=row['tax']
    return [dict(value,kind=k,title=BINDINGS[k][0]) for k,value in parts.items()]
