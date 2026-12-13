"""区域营业簿与集团收银索引之间按批发送。"""

import json
import logging
from infrastructure.regional import office
from infrastructure.runtime import Request, BusinessError
from infrastructure.transport import get,post
from services.replication import station

logger = logging.getLogger('register.link')


def queue(ctx,row,delivery):
    if row['kind'] not in ('sale','refund','tender-correction'):
        return
    info=json.loads(row['payload'])
    ctx.db.execute(
        '''INSERT INTO regional_upload(envelope,store_id,kind,ref,business_day,revision,
           legacy_id,archived,payload) VALUES(?,?,?,?,?,?,?,?,?)''',
        (delivery,row['store_id'],row['kind'],row['ref'],info.get('business_date',ctx.today),
         row['revision'],row['id'],ctx.now,row['payload']))
    if ctx.site.office and not getattr(ctx,'forwarding',False):
        ctx.forwarding=True
        ctx.after_commit.append(lambda: push_in_background(ctx.site,ctx.store_id))


def push_in_background(site,store_id):
    with site.connect(store_id) as db:
        with site.lock, db:
            db.execute('BEGIN')
            ctx=Request(site,store_id,{},db)
            try:
                put(ctx)
            except (OSError,BusinessError) as error:
                logger.info('集团收银簿待报 %s',error)


def batch(ctx,entries):
    items=[]
    for row in entries:
        items.append({
            'id':row['legacy_id'], 'store_id':row['store_id'],'kind':row['kind'],
            'ref':row['ref'],'day':row['business_day'],'revision':row['revision'],
            'envelope':row['envelope'],'payload':json.loads(row['payload'])
        })
    office(ctx,'register/batch',items=items)


@post('/online/register-upload')
def put(ctx):
    if not station.online(ctx):
        raise BusinessError('尚未联网')
    limit=int(ctx.data.get('batch_size',300))
    uploads=ctx.rows(
        '''SELECT * FROM regional_upload WHERE store_id=? AND forwarded IS NULL
           ORDER BY seq LIMIT ?''',(ctx.store_id,limit))
    if not uploads:
        return {'submitted':0,'pending':0}
    try:
        batch(ctx,uploads)
    except (OSError,BusinessError) as error:
        ctx.db.executemany(
            'UPDATE regional_upload SET attempts=attempts+1,last_error=? WHERE seq=?',
            ((str(error),row['seq']) for row in uploads))
        raise
    ctx.db.executemany(
        'UPDATE regional_upload SET forwarded=?,attempts=attempts+1,last_error=NULL WHERE seq=?',
        ((ctx.now,row['seq']) for row in uploads))
    left=ctx.value(
        'SELECT COUNT(*) FROM regional_upload WHERE store_id=? AND forwarded IS NULL',(ctx.store_id,))
    return {'submitted':len(uploads),'pending':left}


@get('/online/register-upload')
def history(ctx):
    sql='SELECT * FROM regional_upload WHERE store_id=?'
    params=[ctx.store_id]
    if ctx.data.get('pending'):
        sql+=' AND forwarded IS NULL'
    for k in ('kind','ref','business_day','legacy_id'):
        if ctx.data.get(k):
            sql+=' AND '+k+'=?'
            params.append(ctx.data[k])
    return ctx.page(sql,params,order='seq DESC')


@get('/office/register')
def register(ctx):
    return office(ctx,'register/index',**ctx.data)


@get('/office/register/summary')
def totals(ctx):
    return office(ctx,'register/summary',**ctx.data)
