"""将店内的发票存根、资金记录和库存变化按来源装订。"""

from collections import Counter
import json

from infrastructure.runtime import BusinessError,encode
from infrastructure.transport import get,post
from services.handoff import registry


def sale(ctx,row):
    record=dict(row)
    key=record['id']
    record['offers']=json.loads(record.get('offers') or '[]')
    record['lines']=ctx.rows('SELECT * FROM receipt_row WHERE ticket_id=? ORDER BY position',(key,))
    record['payments']=ctx.rows('SELECT * FROM tender WHERE ticket_id=? ORDER BY position',(key,))
    return record


def refund(ctx,row):
    record=dict(row)
    key=record['id']
    record['lines']=ctx.rows('SELECT * FROM refund_detail WHERE refund_id=? ORDER BY position',(key,))
    record['payments']=ctx.rows('SELECT * FROM refund_channel WHERE refund_id=? ORDER BY position',(key,))
    return record


def voucher(ctx,row):
    record=dict(row)
    record['lines']=ctx.rows('SELECT * FROM journal WHERE voucher_id=? ORDER BY position',(record['id'],))
    return record


def movement(ctx,row):
    record=dict(row)
    record['lots']=ctx.rows('SELECT * FROM wh.trace WHERE movement_id=? ORDER BY position',(record['id'],))
    return record


def client(ctx,row):
    fields=('id','store_id','currency','name','status','tier','joined_at','last_sale',
            'lifetime_spend','lifetime_visits','balance','points','updated_at')
    return {k:row[k] for k in fields}


def simple(ctx,row):
    return dict(row)


def catalogue(ctx,run):
    return ctx.db.execute(
        '''SELECT b.*,i.category,i.name,i.unit FROM wh.balance b JOIN item i USING(sku)
           WHERE b.warehouse_id=? ORDER BY b.sku''',(run['warehouse'],))


def stock(ctx,run,code):
    return ctx.one(
        '''SELECT b.*,i.category,i.name,i.unit FROM wh.balance b JOIN item i USING(sku)
           WHERE b.warehouse_id=? AND b.sku=?''',(run['warehouse'],code),missing='库存账缺页')


SOURCES={
    'sale':('ticket',sale),
    'refund':('refund',refund),
    'voucher':('voucher',voucher),
    'client':('customer',client),
    'move':('wh.movement',movement),
    'points':('points_log',simple),
    'purse':('purse',simple),
}


def fetch(ctx,run,kind,key):
    if kind=='stock':
        return stock(ctx,run,key)
    name,collect=SOURCES[kind]
    raw=ctx.one('SELECT * FROM '+name+' WHERE id=?',(key,),missing='请核对原始交接单号')
    return collect(ctx,raw)


def turnover(ctx,run,kind):
    source,collect=SOURCES[kind]
    stream=ctx.db.execute(
        'SELECT * FROM '+source+' WHERE store_id=? AND business_date BETWEEN ? AND ?'
        ' ORDER BY business_date,created_at,id',(run['store_id'],run['first_day'],run['as_of']))
    for row in stream:
        yield kind,row['id'],collect(ctx,row)


def initial(ctx,run,book):
    if book=='sales':
        yield from turnover(ctx,run,'sale')
        yield from turnover(ctx,run,'refund')
    elif book=='ledger':
        yield from turnover(ctx,run,'voucher')
    elif book=='inventory':
        for row in catalogue(ctx,run):
            yield 'stock',row['sku'],dict(row)
    elif book=='club':
        people=ctx.db.execute('SELECT * FROM customer WHERE currency=? ORDER BY id',(run['currency'],))
        for row in people:
            yield 'client',row['id'],client(ctx,row)


def position(ctx,run,book):
    if book=='inventory':
        return ctx.value('SELECT max(position) FROM wh.district_signal WHERE warehouse_id=?',
                         (run['warehouse'],),0)
    if book=='club':
        return ctx.value('SELECT max(position) FROM handoff_signal WHERE book=? AND currency=?',
                         (book,run['currency']),0)
    return ctx.value('SELECT max(position) FROM handoff_signal WHERE book=? AND store_id=?',
                     (book,run['store_id']),0)


def signals(ctx,run,book,after,limit):
    if book=='inventory':
        sql='''SELECT position,kind,source_no,occurred FROM wh.district_signal
               WHERE warehouse_id=? AND position>? ORDER BY position'''
        args=[run['warehouse'],after]
    else:
        where='currency' if book=='club' else 'store_id'
        sql='SELECT * FROM handoff_signal WHERE book=? AND '+where+'=? AND position>? ORDER BY position'
        args=[book,run[where],after]
    if limit:
        sql+=' LIMIT ?'
        args.append(limit)
    return ctx.rows(sql,args)


class Recorder:
    def __init__(self,ctx,run,book,batch):
        self.ctx=ctx
        self.key=run['id']
        self.book=book
        self.batch=batch
        self.current=ctx.value('SELECT last_notice FROM handoff WHERE id=?',(self.key,))
        self.count=Counter()
        self.first=self.current+1
        self.position=registry.book(ctx,self.key,book)['position']

    def notice(self,kind,ref,data,sequence=None):
        self.current+=1
        self.count[kind]+=1
        stamp=data.get('created_at') or data.get('modified_at') or data.get('updated_at') or self.ctx.now
        day=data.get('business_date') or stamp[:10]
        if self.batch=='opening' and kind in ('client','stock'):
            day=self.ctx.today
        return (self.key,self.current,self.book,kind,ref,self.batch,sequence,day,stamp,encode(data))

    def store(self,records):
        self.ctx.db.executemany(
            """INSERT INTO handoff_notice(run_id,seq,book,kind,ref,batch,position,day,occurred,payload,state)
               VALUES(?,?,?,?,?,?,?,?,?,?,'waiting')""",records)
        self.ctx.db.execute('UPDATE handoff SET last_notice=? WHERE id=?',(self.current,self.key))
        self.ctx.db.execute(
            '''UPDATE handoff_book SET position=?,collected_at=? WHERE id=? AND book=?''',
            (self.position,self.ctx.now,self.key,self.book))
        count=sum(self.count.values())
        if count:
            registry.log(self.ctx,self.key,'capture','%s 记录%d张'%(self.batch,count),
                         group=self.book,reference=str(self.current))
        return dict(book=self.book,counts=dict(self.count),position=self.position,entries=count,
                    first=self.first if count else None,last=self.current if count else None)


def opening(ctx,run,book):
    stream=Recorder(ctx,run,book,'opening')
    stream.position=position(ctx,run,book)
    result=stream.store(stream.notice(kind,ref,payload)
                        for kind,ref,payload in initial(ctx,run,book))
    ctx.db.execute("UPDATE handoff_book SET baseline=?,state='open' WHERE id=? AND book=?",
                   (result['entries'],run['id'],book))
    return result


def refresh(ctx,run,section,limit=None):
    group=section['book']
    stream=Recorder(ctx,run,group,'changes')
    queue=signals(ctx,run,group,section['position'],limit)
    updates={}
    for row in queue:
        index=(row['kind'],row['source_no'])
        updates[index]=row['position']
        stream.position=row['position']
    def changes():
        for (kind,ref),seq in sorted(updates.items(),key=lambda p:p[1]):
            data=fetch(ctx,run,kind,ref)
            yield stream.notice(kind,ref,data,seq)
    return stream.store(changes())


@get('/handoffs/<key>/pending')
def waiting(ctx,key):
    run=registry.run(ctx,key)
    rows=[]
    for book in registry.groups(ctx,key):
        current=position(ctx,run,book['book'])
        items=signals(ctx,run,book['book'],book['position'],None)
        rows.append(dict(book=book['book'],state=book['state'],start=book['position'],
                         latest=current,changes=len(items),kinds=dict(Counter(r['kind'] for r in items))))
    return dict(run=key,items=rows)


@post('/handoffs/<key>/collect')
def collect(ctx,key):
    run=registry.run(ctx,key)
    registry.business(run,'open','parallel','central')
    chosen=ctx.data.get('book')
    limit=int(ctx.data.get('limit',0)) or None
    results=[]
    for book in registry.groups(ctx,key):
        if chosen and chosen!=book['book']:
            continue
        if book['state']!='open':
            continue
        results.append(refresh(ctx,run,book,limit))
    return dict(run=key,items=results,count=sum(r['entries'] for r in results))


@post('/handoffs/<key>/supplement')
def replace(ctx,key):
    run=registry.run(ctx,key)
    registry.business(run,'open','parallel','central')
    ids,memo=ctx.fields('entries','memo')
    records=[]
    for item in ids:
        kind=item['kind']
        group={'sale':'sales','refund':'sales','client':'club','purse':'club','points':'club',
               'voucher':'ledger','stock':'inventory','move':'inventory'}[kind]
        registry.book(ctx,key,group)
        writer=Recorder(ctx,run,group,'supplement')
        original=fetch(ctx,run,kind,item['ref'])
        if kind in ('sale','refund','voucher') and original['store_id']!=ctx.store_id:
            raise BusinessError('原始单据非本店所有')
        records.append(writer.store([writer.notice(kind,item['ref'],original)]))
    registry.log(ctx,key,'supplement',memo,reference=str(len(records)))
    return dict(run=key,items=records,count=len(records))
