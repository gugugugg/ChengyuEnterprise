"""前台连续扫描与补扫。门店副码和预包装称重标签通过不同的键盘驱动进入。"""

from infrastructure.transport import get, post
from infrastructure.runtime import BusinessError
from services.devices import registry, scales
from services.retail import catalog, trade, counter
from foundation import bridge


def lookup_code(ctx, unit, raw, multiple):
    profile=unit['profile']
    text=str(raw).strip()
    if profile['prefix']:
        text=text.removeprefix(profile['prefix'])
    if profile['suffix']:
        text=text.removesuffix(profile['suffix'])
    if profile['normalize']=='upper':
        text=text.upper()
    if len(text)==13 and text[:2] in ('20','21','22','23'):
        row=scales.parse(ctx,text)
        return {
            'code':text,'sku':row['sku'],'name':row['name'],'qty_milli':row['qty_milli'],
            'price':row['price'],'amount':row['amount'],'unit':row['unit'],
            'label_id':row['label_id'],'source':'scale'
        }
    found=catalog.lookup(ctx,text,for_sale=True,channel='scanner')
    factor=int(found.get('scan_pack',1))
    count=int(multiple)*factor*1000
    value=bridge.price_line(found['price'],count)['gross']
    return {
        'code':text,'sku':found['sku'],'name':found['name'],'unit':found['unit'],
        'price':found['price'],'qty_milli':count,'amount':value,'label_id':None,
        'source':'pack' if factor>1 else 'item'
    }


@post('/devices/scan')
def read(ctx):
    barcode,=ctx.fields('barcode')
    unit=registry.device(ctx,ctx.data.get('device_id','scanner'),True)
    row=lookup_code(ctx,unit,barcode,int(ctx.data.get('count',1)))
    registry.event(ctx,unit,'scan','ok',row['sku'],{'raw':barcode})
    return row


def batch(ctx,key,editable=False):
    row=ctx.one('SELECT * FROM till.scan_batch WHERE id=?',(key,),missing='扫描任务不存在')
    if editable and row['status']!='open':
        raise BusinessError('扫描已经结束')
    return row


def batch_lines(ctx,key):
    return ctx.rows(
        '''SELECT s.*,i.name,i.unit FROM till.scan s LEFT JOIN item i USING(sku)
           WHERE scan_id=? ORDER BY s.sequence''',(key,))


@get('/devices/scans')
def list_scans(ctx):
    sql='SELECT * FROM till.scan_batch WHERE 1=1'
    args=[]
    if ctx.data.get('status'):
        sql+=' AND status=?'
        args.append(ctx.data['status'])
    return ctx.page(sql,args,order='started_at DESC,id DESC')


@get('/devices/scans/<key>')
def ticket(ctx,key):
    row=batch(ctx,key)
    row['lines']=batch_lines(ctx,key)
    row['active']=sum(x['status']=='ok' for x in row['lines'])
    return row


@post('/devices/scans')
def start(ctx):
    scanner=registry.device(ctx,ctx.data.get('device_id','scanner'),True)
    ref=ctx.serial('SB')
    ctx.db.execute(
        """INSERT INTO till.scan_batch(id,device_id,operator,action,ref,status,started_at)
           VALUES(?,?,?,?,?,'open',?)""",
        (ref,scanner['id'],ctx.data.get('operator','收银员'),ctx.data.get('action','sale'),
         ctx.data.get('ref'),ctx.now))
    return ticket(ctx,ref)


@post('/devices/scans/<key>/append')
def append(ctx,key):
    doc=batch(ctx,key,True)
    scanner=registry.device(ctx,doc['device_id'],True)
    code,=ctx.fields('barcode')
    row=lookup_code(ctx,scanner,code,ctx.data.get('count',1))
    seq=ctx.value('SELECT max(sequence) FROM till.scan WHERE scan_id=?',(key,),0)+1
    ref=ctx.serial('SA')
    ctx.db.execute(
        '''INSERT INTO till.scan(id,scan_id,device_id,sequence,raw,code,sku,qty_milli,
           amount,status,label_id,at_time) VALUES(?,?,?,?,?,?,?,?,?,'ok',?,?)''',
        (ref,key,scanner['id'],seq,code,row['code'],row['sku'],
         row['qty_milli'],row['amount'],row['label_id'],ctx.now))
    ctx.db.execute(
        'UPDATE till.scan_batch SET units=units+?,amount=amount+? WHERE id=?',
        (row['qty_milli'],row['amount'],key))
    registry.event(ctx,scanner,'sequence','ok',key,{'seq':seq})
    return ticket(ctx,key)


@post('/devices/scans/<key>/remove')
def remove(ctx,key):
    batch(ctx,key,True)
    position,=ctx.fields('sequence')
    line=ctx.one("SELECT * FROM till.scan WHERE scan_id=? AND sequence=? AND status='ok'",
                 (key,int(position)),missing='该扫描行不可撤销')
    ctx.db.execute("UPDATE till.scan SET status='cancelled' WHERE id=?",(line['id'],))
    ctx.db.execute(
        'UPDATE till.scan_batch SET units=units-?,amount=amount-? WHERE id=?',
        (line['qty_milli'],line['amount'],key))
    return ticket(ctx,key)


@post('/devices/scans/<key>/finish')
def finish(ctx,key):
    doc=batch(ctx,key,True)
    rows=batch_lines(ctx,key)
    active=[r for r in rows if r['status']=='ok']
    if not active:
        raise BusinessError('尚未扫描有效商品')
    reference=doc['ref']
    operation=ctx.data.get('action',doc['action'])
    data=ctx.data
    try:
        ctx.data={**data,'lines':active}
        if operation=='sale':
            result=trade.sell(ctx)
            reference=result['id']
            ctx.db.executemany(
                'UPDATE till.weight_slip SET ticket=?,sold_at=? WHERE id=?',
                [(reference,ctx.now,row['label_id']) for row in active if row['label_id']]
            )
        elif operation=='hold':
            reference=counter.hold(ctx)['id']
        elif operation=='count':
            from services.stock import book
            warehouse=ctx.store['warehouse_id']
            reference=doc['id']
            for entry in active:
                book.count(ctx,warehouse,entry['sku'],entry['qty_milli'],'移动盘点',
                           reference,doc['operator'])
        else:
            raise BusinessError('扫描内容仅可收银、挂单或盘点')
    finally:
        ctx.data=data
    ctx.db.execute(
        "UPDATE till.scan_batch SET status='done',action=?,closed_at=?,ref=? WHERE id=?",
        (operation,ctx.now,reference,key))
    return ticket(ctx,key)
