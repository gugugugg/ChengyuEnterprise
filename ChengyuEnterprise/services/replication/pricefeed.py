"""营运中心下发价令，门店接收后进入原有价目表。"""

from infrastructure.runtime import BusinessError,encode
from infrastructure.transport import get,post
from services.retail.catalog import lookup
from services.replication import station


@post('/sync/announce')
def publish(ctx):
    sku,price=ctx.fields('sku','price')
    product=lookup(ctx,sku)
    destination=ctx.data.get('destination',ctx.store_id)
    if destination!='*' and destination not in ctx.site.stores:
        raise BusinessError('目的门店不存在')
    revision=ctx.value(
        'SELECT max(revision) FROM hub.catalogue_update WHERE sku=? AND destination=?',
        (product['sku'],destination),0)+1
    cur=ctx.db.execute(
        '''INSERT INTO hub.catalogue_update(destination,sku,new_price,active_from,source,announced_at,
           note,revision) VALUES(?,?,?,?,?,?,?,?)''',
        (destination,product['sku'],int(price),ctx.data.get('effective',ctx.today),
         ctx.data.get('operator','商品中心'),ctx.now,ctx.data.get('reason','总部统一价'),revision))
    return ctx.one('SELECT * FROM hub.catalogue_update WHERE seq=?',(cur.lastrowid,))


@get('/sync/announcements')
def editions(ctx):
    sql="SELECT * FROM hub.catalogue_update WHERE destination IN ('*',?)"
    args=[ctx.store_id]
    if ctx.data.get('sku'):
        sql+=' AND sku=?'
        args.append(ctx.data['sku'])
    return ctx.page(sql,args,order='seq DESC')


def install_price(ctx,row):
    item=lookup(ctx,row['sku'])
    key=ctx.serial('CPX')
    ctx.db.execute(
        '''INSERT INTO rate_change(id,sku,store_id,old_price,price,effective,operator,reason,created_at)
           VALUES(?,?,?,?,?,?,?,?,?)''',
        (key,row['sku'],ctx.store_id,item['price'],row['new_price'],
         row['active_from'],row['source'],row['note'],ctx.now))
    return key


def conflict(ctx,row):
    # 店方有专用改价簿。总部发价走价目表，不经过改价簿。
    # 记录时间晚于通知抬头的，一律按门店自行变更处理。
    return ctx.one(
        '''SELECT * FROM rate_change WHERE sku=? AND store_id=? AND effective=? AND state='valid'
           AND created_at>? ORDER BY created_at DESC LIMIT 1''',
        (row['sku'],ctx.store_id,row['active_from'],row['announced_at']))


def collect(ctx,limit):
    previous=station.link(ctx)
    queue=ctx.rows(
        """SELECT * FROM hub.catalogue_update WHERE destination IN ('*',?) AND seq>?
           ORDER BY seq LIMIT ?""",(ctx.store_id,previous['high_water'],limit))
    watermark=previous['high_water']
    applied=0
    amount=0
    records=[]
    for message in queue:
        watermark=message['seq']
        amount+=len(encode(message).encode('utf-8'))
        collision=conflict(ctx,message)
        key=None
        if collision:
            action='conflict'
            local=collision['id']
        else:
            action='applied'
            local=None
            key=install_price(ctx,message)
            applied+=1
        ctx.db.execute(
            '''INSERT INTO till.incoming(message_id,sku,new_price,effective,accepted,state,conflicting,
               price_id) VALUES(?,?,?,?,?,?,?,?)''',
            (message['seq'],message['sku'],message['new_price'],message['active_from'],
             ctx.now,action,local,key)
        )
        records.append({'seq':watermark,'sku':message['sku'],'action':action,'price':key})
    ctx.db.execute(
        'UPDATE till.link SET high_water=?,received=received+? WHERE id=1',
        (watermark,len(queue)))
    return station.measure(ctx,'down',len(queue),applied,amount,records)


@get('/sync/inbox')
def inbox(ctx):
    sql='''SELECT a.*,d.source,d.announced_at,d.note,d.revision FROM till.incoming a
           LEFT JOIN hub.catalogue_update d ON a.message_id=d.seq WHERE 1=1'''
    values=[]
    for key in ('state','sku'):
        if ctx.data.get(key):
            sql+=' AND a.'+key+'=?'
            values.append(ctx.data[key])
    return ctx.page(sql,values,order='a.message_id DESC')


@post('/sync/inbox/<key>/decide')
def resolve(ctx,key):
    choice,operator=ctx.fields('decision','operator')
    order=ctx.one("SELECT * FROM till.incoming WHERE message_id=? AND state='conflict'",
                  (key,),missing='没有此项待处理冲突')
    if choice not in ('local','head_office','custom'):
        raise BusinessError('请选择采用店价、总部价或重定价')
    price_id=order['conflicting']
    if choice!='local':
        update=ctx.one('SELECT * FROM hub.catalogue_update WHERE seq=?',(key,))
        ctx.db.execute("UPDATE rate_change SET state='superseded' WHERE id=?",(order['conflicting'],))
        if choice=='custom':
            chosen,=ctx.fields('price')
            update['new_price']=int(chosen)
        price_id=install_price(ctx,update)
    ctx.db.execute(
        '''UPDATE till.incoming SET state='resolved',price_id=?,decision=?,resolved_by=?
           WHERE message_id=?''',(price_id,choice,operator,key))
    return ctx.one('SELECT * FROM till.incoming WHERE message_id=?',(key,))
