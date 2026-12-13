"""门店交换协议。

每个站点维护连续的本地序号。总部接收凭证时既保留原始报文，也更新可查询的交易索引。
旧网点断线期间继续使用自己的营业日和收银流水。
"""

from __future__ import annotations

import contextlib
import datetime as dt
import json

from infrastructure.runtime import BusinessError, open_database, install, encode
from infrastructure.transport import get, post


def start_network(site):
    site.hub_file = site.directory / 'regional.db'
    with contextlib.closing(open_database(site.hub_file)) as conn:
        install(conn,'hub.sql')
        with conn:
            conn.execute('BEGIN')
            for store in site.stores.values():
                conn.execute(
                    '''INSERT OR IGNORE INTO outlet(id,display,group_name,currency,
                       default_warehouse,endpoint,sync_profile) VALUES(?,?,?,?,?,?,?)''',
                    (store['id'],store['name'],store['region'],store['currency'],
                     store['warehouse_id'],'RET-'+store['id'],'direct'))


def link(ctx):
    return ctx.one('SELECT * FROM till.link WHERE id=1')


def online(ctx):
    return bool(ctx.value('SELECT online FROM till.link WHERE id=1'))


def envelope(ctx,kind,ref,body):
    stamp=ctx.serial('MSG')
    version=ctx.value('SELECT local_revision FROM till.link WHERE id=1')+1
    ctx.db.execute('UPDATE till.link SET local_revision=? WHERE id=1',(version,))
    ctx.db.execute(
        '''INSERT INTO till.outbound(id,kind,ref,store_id,payload,status,created_at,updated_at,revision)
           VALUES(?,?,?,?,?,'queued',?,?,?)''',
        (stamp,kind,ref,ctx.store_id,encode(body),ctx.now,ctx.now,version))
    return stamp


def accepted_sale(ctx,item,now):
    ctx.db.execute(
        '''INSERT INTO hub.tx_summary(id,store_id,source,operator,member,status,currency,net,refunded,
           tax,business_date,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
           ON CONFLICT(id) DO UPDATE SET status=excluded.status,refunded=excluded.refunded,
           updated_at=excluded.updated_at''',
        (item['id'],item['store_id'],item.get('source','pos'),item['operator'],
         item.get('member_id'),item['status'],item['currency'],item['net'],item.get('refunded',0),
         item['tax'],item['business_date'],item['created_at'],now))


def accepted_return(ctx,item,now):
    ctx.db.execute(
        '''INSERT OR IGNORE INTO hub.tx_refund(id,ticket,sale_store,store_id,amount,tax,
           currency,business_date,created_at) VALUES(?,?,?,?,?,?,?,?,?)''',
        (item['id'],item['order_id'],item['sale_store'],item['store_id'],item['amount'],
         item['tax'],item['currency'],item['business_date'],item['created_at']))
    ctx.db.execute(
        '''UPDATE hub.tx_summary SET refunded=refunded+?,
           status=CASE WHEN refunded+?>=net THEN 'refunded' ELSE 'partial' END,
           updated_at=? WHERE id=?''',
        (item['amount'],item['amount'],now,item['order_id']))


def update_index(ctx,kind,ref,payload):
    packet=json.loads(payload)
    if kind=='sale':
        accepted_sale(ctx,packet,ctx.now)
    elif kind=='refund':
        accepted_return(ctx,packet,ctx.now)
    elif kind=='contact':
        ctx.db.execute(
            '''INSERT OR IGNORE INTO hub.message(id,store_id,channel,direction,ref,title,payload,
               created_at,status,operator) VALUES(?,?,?,'up',?,?,?,?,'open',?)''',
            (ref,ctx.store_id,packet['channel'],packet.get('ref'),packet['title'],payload,
             packet['created_at'],packet.get('operator')))
    elif kind=='tender-correction':
        ctx.db.execute("UPDATE hub.tx_summary SET updated_at=? WHERE id=?",(ctx.now,ref))


def dispatch_one(ctx,row, *, confirmation=True):
    number=row['id']
    delivery=ctx.serial('ACK')
    ctx.db.execute(
        '''INSERT INTO hub.acceptance(delivery,store_id,queue_id,kind,ref,occurred,
           arrived,revision,payload) VALUES(?,?,?,?,?,?,?,?,?)''',
        (delivery,row['store_id'],number,row['kind'],row['ref'],row['created_at'],
         ctx.now,row['revision'],row['payload']))
    update_index(ctx,row['kind'],row['ref'],row['payload'])
    from services.commerce import mirror
    mirror.queue(ctx,row,delivery)
    state='sent' if confirmation else 'pending'
    failure=None if confirmation else '等待接收凭据'
    ctx.db.execute(
        '''UPDATE till.outbound SET attempts=attempts+1,status=?,updated_at=?,error=?,
           delivered_at=? WHERE id=?''',
        (state,ctx.now,failure,ctx.now if confirmation else None,number))
    if confirmation:
        ctx.db.execute('UPDATE till.link SET sent=sent+1,last_sync=? WHERE id=1',(ctx.now,))
    ctx.db.execute('UPDATE hub.outlet SET last_seen=? WHERE id=?',(ctx.now,ctx.store_id))
    return delivery


def publish(ctx,kind,ref,payload):
    key=envelope(ctx,kind,ref,payload)
    conn=link(ctx)
    if conn['online'] and conn['mode']=='direct':
        raw=ctx.one('SELECT * FROM till.outbound WHERE id=?',(key,))
        dispatch_one(ctx,raw)
    return key


@get('/sync')
def overview(ctx):
    row=link(ctx)
    totals=ctx.one(
        '''SELECT COALESCE(SUM(status IN ('queued','pending')),0) AS pending,
                  COALESCE(SUM(status='pending'),0) AS unconfirmed,
                  COALESCE(SUM(status='failed'),0) AS failed,MAX(seq) AS last_seq
           FROM till.outbound''')
    conflicts=ctx.value("SELECT COUNT(*) FROM till.incoming WHERE state='conflict'")
    adjustments=ctx.value("SELECT COUNT(*) FROM till.stock_conflict WHERE state='open'")
    return {
        'store_id':ctx.store_id,'online':bool(row['online']),
        'mode':row['mode'],'last_sync':row['last_sync'],'sent':row['sent'],
        'received':row['received'],'reconnects':row['reconnects'],
        'high_water':row['high_water'],'conflicts':conflicts+adjustments,
        **totals
    }


@post('/sync/connect')
def connect(ctx):
    requested,=ctx.fields('online')
    was=link(ctx)
    mode=ctx.data.get('mode',was['mode'])
    if mode not in ('direct','batch','manual'):
        raise BusinessError('请使用直连、定时或手动交换方式')
    transition=int(bool(requested) and not was['online'])
    ctx.db.execute(
        'UPDATE till.link SET online=?,mode=?,reconnects=reconnects+? WHERE id=1',
        (int(requested),mode,transition))
    if transition:
        ctx.db.execute('UPDATE hub.outlet SET last_seen=? WHERE id=?',(ctx.now,ctx.store_id))
    return overview(ctx)


@get('/sync/events')
def events(ctx):
    sql='''SELECT id,seq,kind,ref,store_id,status,attempts,created_at,updated_at,delivered_at,
           revision,error FROM till.outbound WHERE 1=1'''
    args=[]
    for field in ('status','kind','ref'):
        if ctx.data.get(field):
            sql+=' AND '+field+'=?'
            args.append(ctx.data[field])
    if ctx.data.get('q'):
        sql+=' AND (id LIKE ? OR ref LIKE ?)'
        args.extend(['%'+ctx.data['q']+'%']*2)
    return ctx.page(sql,args,order='seq DESC')


@get('/sync/events/<key>')
def event_detail(ctx,key):
    row=ctx.one('SELECT * FROM till.outbound WHERE id=?',(key,),missing='交换序号不存在')
    row['payload']=json.loads(row['payload'])
    row['acks']=ctx.rows(
        'SELECT delivery,arrived FROM hub.acceptance WHERE store_id=? AND queue_id=? ORDER BY arrived',
        (ctx.store_id,key))
    return row


@post('/sync/events/<key>/resend')
def resend(ctx,key):
    raw=ctx.one('SELECT * FROM till.outbound WHERE id=?',(key,),missing='请核对重送编号')
    if not online(ctx):
        raise BusinessError('尚未联网')
    dispatch_one(ctx,raw)
    return event_detail(ctx,key)


def measure(ctx,direction,selected,done,total_bytes,details):
    seq=ctx.serial('NET')
    ctx.db.execute(
        '''INSERT INTO till.conversation(id,direction,status,started_at,finished_at,selected,applied,
           failed,bytes_sent,details,operator) VALUES(?,?,?,?,?,?,?,?,?,?,?)''',
        (seq,direction,'complete' if selected==done else 'partial',ctx.now,
         ctx.site.clock.iso(ctx.zone),selected,done,selected-done,total_bytes,encode(details),
         ctx.data.get('operator','交换员')))
    return seq


def transmit(ctx,limit,confirm):
    pending=ctx.rows(
        """SELECT * FROM till.outbound WHERE status IN ('queued','pending') ORDER BY seq LIMIT ?""",
        (limit,))
    n=0
    amount=0
    records=[]
    for row in pending:
        ack=dispatch_one(ctx,row,confirmation=confirm)
        n+=int(confirm)
        amount+=len(row['payload'].encode('utf-8'))
        records.append({'id':row['id'],'ack':ack if confirm else None})
    return measure(ctx,'up',len(pending),n,amount,records)


@post('/sync/run')
def cycle(ctx):
    from services.replication import pricefeed
    if not online(ctx):
        raise BusinessError('请先恢复门店连接',409)
    direction=ctx.data.get('direction','both')
    confirm=ctx.data.get('receipt','immediate')!='later'
    limit=int(ctx.data.get('batch_size',500))
    outbound=inbound=None
    if direction in ('both','up'):
        outbound=transmit(ctx,limit,confirm)
    if direction in ('both','down'):
        inbound=pricefeed.collect(ctx,limit)
    ctx.db.execute('UPDATE till.link SET last_sync=? WHERE id=1',(ctx.now,))
    return {**overview(ctx),'outbound':outbound,'inbound':inbound}


@post('/sync/acknowledge')
def confirm(ctx):
    if not online(ctx):
        raise BusinessError('当前离线')
    rows=ctx.rows(
        '''SELECT DISTINCT o.id FROM till.outbound o JOIN hub.acceptance a
           ON o.id=a.queue_id WHERE o.status='pending' ''')
    ctx.db.executemany(
        """UPDATE till.outbound SET status='sent',error=NULL,delivered_at=?,updated_at=? WHERE id=?""",
        ((ctx.now,ctx.now,r['id']) for r in rows))
    ctx.db.execute('UPDATE till.link SET last_sync=?,sent=sent+? WHERE id=1',(ctx.now,len(rows)))
    return {**overview(ctx),'confirmed':len(rows)}


@get('/sync/runs')
def sessions(ctx):
    return ctx.page('SELECT * FROM till.conversation',order='started_at DESC,id DESC')


@get('/sync/runs/<key>')
def run_details(ctx,key):
    row=ctx.one('SELECT * FROM till.conversation WHERE id=?',(key,),missing='本机无此交换批次')
    row['details']=json.loads(row['details'])
    return row


@get('/sync/central')
def central(ctx):
    sql='SELECT * FROM hub.tx_summary WHERE store_id=?'
    params=[ctx.store_id]
    if ctx.data.get('date'):
        sql+=' AND business_date=?'
        params.append(ctx.data['date'])
    if ctx.data.get('q'):
        sql+=' AND id LIKE ?'
        params.append('%'+ctx.data['q']+'%')
    return ctx.page(sql,params,order='created_at DESC,id DESC')


@get('/sync/journal')
def accepted(ctx):
    sql='SELECT delivery,store_id,kind,ref,queue_id,occurred,arrived,revision FROM hub.acceptance WHERE store_id=?'
    args=[ctx.store_id]
    for name in ('ref','kind','queue_id'):
        if ctx.data.get(name):
            sql+=' AND '+name+'=?'
            args.append(ctx.data[name])
    return ctx.page(sql,args,order='arrived DESC,delivery DESC')


@get('/sync/compare')
def compare(ctx):
    day=ctx.data.get('date',ctx.today)
    local=ctx.one(
        '''SELECT count(*) AS tickets,COALESCE(SUM(net),0) AS sales,
           COALESCE(SUM(refunded),0) AS refunds FROM ticket
           WHERE store_id=? AND business_date=?''',(ctx.store_id,day))
    received=ctx.one(
        '''SELECT count(*) AS tickets,COALESCE(SUM(net),0) AS sales,
           COALESCE(SUM(refunded),0) AS refunds FROM hub.tx_summary
           WHERE store_id=? AND business_date=?''',(ctx.store_id,day))
    missing=ctx.rows(
        '''SELECT t.id,t.created_at,t.net,t.refunded FROM ticket t LEFT JOIN hub.tx_summary s
           ON t.id=s.id WHERE t.store_id=? AND t.business_date=? AND s.id IS NULL''',(ctx.store_id,day))
    differences=ctx.rows(
        '''SELECT t.id,t.net AS shop_net,s.net AS hq_net,
           t.refunded AS shop_refunds,s.refunded AS hq_refunds FROM ticket t
           JOIN hub.tx_summary s ON s.id=t.id WHERE t.store_id=? AND t.business_date=?
           AND (t.refunded<>s.refunded OR t.status<>s.status OR t.net<>s.net)''',(ctx.store_id,day))
    return {
        'date':day,'store_id':ctx.store_id,'local':local,'received':received,
        'missing':missing,'differences':differences,'balanced':local==received and not differences
    }


@post('/sync/republish')
def copy_day(ctx):
    from services.retail.trade import get_ticket
    day,=ctx.fields('date')
    items=ctx.rows('SELECT id FROM ticket WHERE business_date=? AND store_id=? ORDER BY id',
                   (day,ctx.store_id))
    for item in items:
        row=get_ticket(ctx,item['id'])
        envelope(ctx,'sale',item['id'],row)
    return {'date':day,'queued':len(items)}
