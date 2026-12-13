"""网点库存抄送与数量冲突处理。"""

from foundation import bridge
from infrastructure.runtime import BusinessError
from infrastructure.transport import get,post
from services.replication import station
from services.stock import book
from services.stock.layout import site_of


def cloud(ctx,warehouse,sku):
    return ctx.one('SELECT * FROM hub.costing WHERE warehouse_id=? AND sku=?',(warehouse,sku))


def publish(ctx,wh,sku,value):
    ctx.db.execute(
        '''INSERT INTO hub.costing(warehouse_id,sku,q,revision,date) VALUES(?,?,?,1,?)
           ON CONFLICT(warehouse_id,sku) DO UPDATE SET q=excluded.q,revision=revision+1,
           date=excluded.date''',(wh,sku,value,ctx.now))
    return cloud(ctx,wh,sku)


@post('/sync/stock/checkpoint')
def checkpoint(ctx):
    if not station.online(ctx):
        raise BusinessError('库存抄送需要门店处于联机状态')
    wh=site_of(ctx)
    active=ctx.data.get('skus')
    if active:
        rows=[book.get_stock(ctx,wh,sku) for sku in active]
    else:
        rows=ctx.rows('SELECT * FROM wh.balance WHERE warehouse_id=?',(wh,))
    for row in rows:
        sku=row['sku']
        on_hand=row['on_hand_milli']
        remote=cloud(ctx,wh,sku)
        if not remote:
            remote=publish(ctx,wh,sku,on_hand)
        ctx.db.execute(
            '''INSERT OR REPLACE INTO till.stock_snapshot(sku,warehouse_id,baseline_milli,
               local_milli,hub_milli,observed_at,revision) VALUES(?,?,?,?,?,?,?)''',
            (sku,wh,on_hand,on_hand,remote['q'],ctx.now,remote['revision']))
    return {'warehouse_id':wh,'items':len(rows),'created':ctx.now}


@post('/sync/stock/central')
def office_correction(ctx):
    sku,value=ctx.fields('sku','on_hand_milli')
    wh=site_of(ctx)
    item=book.get_stock(ctx,wh,sku)
    on_hand=book.quantity(item,value,True)
    return publish(ctx,wh,sku,on_hand)


def propose(ctx,wh,sku,baseline):
    item=book.get_stock(ctx,wh,sku)
    remote=cloud(ctx,wh,sku)
    if remote is None:
        raise BusinessError('分仓尚无该商品的库存抄送记录')
    change=bridge.reconcile_stock(item['on_hand_milli'],remote['q'],baseline,item['reserved_milli'])
    return {
        'warehouse_id':wh,'sku':sku,
        'local_milli':item['on_hand_milli'],'hub_milli':remote['q'],
        'revision':remote['revision'],'baseline_milli':baseline,
        'available_milli':change['available'],'suggestion':change['merged'],
        'local_delta':change['local_delta'],'remote_delta':change['remote_delta'],
        'conflict':change['conflict']
    }


@get('/sync/stock')
def report(ctx):
    sql='''SELECT s.*,b.on_hand_milli AS current_milli,i.name,i.unit
           FROM till.stock_snapshot s JOIN item i USING(sku)
           JOIN wh.balance b ON s.warehouse_id=b.warehouse_id AND s.sku=b.sku
           WHERE s.warehouse_id=?'''
    params=[site_of(ctx)]
    if ctx.data.get('sku'):
        sql+=' AND s.sku=?'
        params.append(ctx.data['sku'])
    def augment(row):
        state=cloud(ctx,row['warehouse_id'],row['sku'])
        row['central_milli']=state['q'] if state else None
        return row
    return ctx.page(sql,params,order='s.sku',convert=augment)


def apply_count(ctx,wh,sku,chosen,ref):
    book.count(ctx,wh,sku,chosen,'联网盘点合并',ref)
    remote=publish(ctx,wh,sku,chosen)
    ctx.db.execute(
        '''UPDATE till.stock_snapshot SET baseline_milli=?,local_milli=?,hub_milli=?,
           observed_at=?,revision=? WHERE sku=?''',
        (chosen,chosen,chosen,ctx.now,remote['revision'],sku))


@post('/sync/stock/reconcile')
def compare(ctx):
    if not station.online(ctx):
        raise BusinessError('需先联网')
    wh=site_of(ctx)
    items=ctx.rows('SELECT * FROM till.stock_snapshot WHERE warehouse_id=?',(wh,))
    changes=[]
    for row in items:
        sku=row['sku']
        if ctx.data.get('skus') and sku not in ctx.data['skus']:
            continue
        item=propose(ctx,wh,sku,row['baseline_milli'])
        if item['local_delta']==item['remote_delta']==0:
            continue
        if item['conflict'] or item['suggestion']<0:
            ref=ctx.serial('SC')
            ctx.db.execute(
                """INSERT INTO till.stock_conflict(id,sku,warehouse_id,baseline_milli,local_milli,
                   hub_milli,suggestion,state,created_at) VALUES(?,?,?,?,?,?,?,'open',?)""",
                (ref,sku,wh,item['baseline_milli'],item['local_milli'],item['hub_milli'],
                 item['suggestion'],ctx.now))
            item.update(id=ref,state='open')
        else:
            ref=ctx.serial('SR')
            apply_count(ctx,wh,sku,item['suggestion'],ref)
            item.update(id=ref,state='applied')
        changes.append(item)
    return {'warehouse_id':wh,'changes':changes,'total':len(changes)}


@get('/sync/stock/conflicts')
def conflicts(ctx):
    query='SELECT * FROM till.stock_conflict WHERE warehouse_id=?'
    values=[site_of(ctx)]
    if ctx.data.get('state'):
        query+=' AND state=?'
        values.append(ctx.data['state'])
    return ctx.page(query,values,order='created_at DESC,id DESC')


@post('/sync/stock/conflicts/<key>/resolve')
def choose(ctx,key):
    method,=ctx.fields('method')
    rec=ctx.one("SELECT * FROM till.stock_conflict WHERE id=? AND state='open'",
                (key,),missing='未找到待解冲突')
    selected={
        'add':rec['suggestion'],'office':rec['hub_milli'],'local':rec['local_milli'],
        'stocktake':ctx.data.get('qty_milli')
    }.get(method)
    if selected is None:
        raise BusinessError('请指定采用合并、中心、网点或重新实盘')
    apply_count(ctx,rec['warehouse_id'],rec['sku'],int(selected),key)
    ctx.db.execute(
        """UPDATE till.stock_conflict SET solution=?,qty_milli=?,resolved_at=?,state='closed'
           WHERE id=?""",(method,selected,ctx.now,key))
    return ctx.one('SELECT * FROM till.stock_conflict WHERE id=?',(key,))
