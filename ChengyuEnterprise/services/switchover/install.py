"""收件岗整册替换、续页装订与销号。"""

import json

from infrastructure.runtime import BusinessError,encode
from infrastructure.transport import get,post
from services.switchover import inbox


def record(ctx,pack,decision):
    no=ctx.serial('AR')
    accepted=decision=='accepted'
    ctx.db.execute(
        '''INSERT INTO till.delivery_return(id,pack,decision,records,tokens,signed_by,signed_at,comment)
           VALUES(?,?,?,?,?,?,?,?)''',
        (no,pack['id'],decision,pack['arrived'],pack['filed'],inbox.user(ctx),ctx.now,
         ctx.data.get('comment')))
    ctx.db.execute('UPDATE till.delivered_pack SET state=?,receipt=?,installed=? WHERE id=?',
                   ('installed' if accepted else 'declined',no,ctx.now if accepted else None,pack['id']))
    return no


def post_letter(ctx,receipt):
    slip=ctx.one('SELECT * FROM till.delivery_return WHERE id=?',(receipt,),missing='回单未登记')
    if slip['dispatched_at']:
        return json.loads(slip['stamp'])
    stamp=inbox.wire(ctx,'ack',id=slip['pack'],receipt_no=receipt,decision=slip['decision'],
                     records=slip['records'],tokens=slip['tokens'],operator=slip['signed_by'],
                     notes=slip['comment'])
    ctx.db.execute('UPDATE till.delivery_return SET stamp=?,dispatched_at=? WHERE id=?',
                   (encode(stamp),ctx.now,receipt))
    ctx.db.execute('UPDATE till.delivered_pack SET ack_at=? WHERE id=?',(ctx.now,slip['pack']))
    return stamp


def bind(ctx,pack):
    key=pack['id']
    desk,family=pack['desk'],pack['family']
    values=(desk,family,key)
    if pack['kind']=='full':
        ctx.db.execute('DELETE FROM till.reading_card WHERE desk=? AND family=?',(desk,family))
        ctx.db.execute('DELETE FROM till.reading_token WHERE desk=? AND family=?',(desk,family))
    else:
        ctx.db.execute(
            '''DELETE FROM till.reading_token WHERE desk=? AND family=? AND object_id IN
               (SELECT object_id FROM till.delivered_row WHERE pack=?)''',values)
    ctx.db.execute(
        """INSERT OR REPLACE INTO till.reading_card(desk,family,object_id,revision,release_no,
           local_no,starts,pack,section,name,state,body)
           SELECT ?,?,object_id,revision,release_no,local_no,starts,pack,
           coalesce(body->>'$.category',body->>'$.tier',body->>'$.grade',body->>'$.kind'),
           body->>'$.name',body->>'$.status',body FROM till.delivered_row WHERE pack=?""",values)
    ctx.db.execute(
        '''INSERT OR REPLACE INTO till.reading_token(desk,family,assignment,object_id,token,
           channel,printed,factor,starts,ends,origin,pack)
           SELECT ?,?,assignment,object_id,token,channel,printed,factor,starts,ends,origin,pack
           FROM till.delivered_token WHERE pack=?''',values)
    ctx.db.execute(
        '''UPDATE till.delivery_subscription SET last_release=?,last_packet=?,installed=?,operator=?
           WHERE desk=? AND family=?''',(pack['high_mark'],key,ctx.now,inbox.user(ctx),desk,family))


@post('/editions/packs/<key>/install')
def install(ctx,key):
    pack=inbox.summary(ctx,key)
    desk=inbox.subscription(ctx,pack['desk'],pack['family'])
    if desk['state']!='active':
        raise BusinessError('该柜组已经注销领用')
    if pack['state']!='collected':
        raise BusinessError('请先收齐册页再办理装订')
    bind(ctx,pack)
    receipt=record(ctx,pack,'accepted')
    if not ctx.data.get('hold_receipt'):
        post_letter(ctx,receipt)
    return inbox.detail(ctx,key)


@post('/editions/packs/<key>/reject')
def decline(ctx,key):
    pack=inbox.summary(ctx,key)
    if pack['state'] in ('installed','declined'):
        raise BusinessError('已办理签收或退件')
    ctx.fields('comment')
    no=record(ctx,pack,'declined')
    if not ctx.data.get('hold_receipt'):
        post_letter(ctx,no)
    return inbox.detail(ctx,key)


@post('/editions/receipts/<receipt>/send')
def notify(ctx,receipt):
    return post_letter(ctx,receipt)


@post('/editions/receipts')
def settle(ctx):
    sql='SELECT r.id FROM till.delivery_return r JOIN till.delivered_pack p ON r.pack=p.id'
    sql+=' WHERE r.dispatched_at IS NULL'
    args=[]
    for field in ('desk','family'):
        if ctx.data.get(field):
            sql+=' AND p.'+field+'=?'
            args.append(ctx.data[field])
    waiting=ctx.rows(sql+' ORDER BY r.signed_at,r.id',args)
    records=[post_letter(ctx,row['id']) for row in waiting]
    return dict(count=len(records),items=records)


@get('/editions/packs/<key>/check')
def check(ctx,key):
    current=inbox.summary(ctx,key)
    center=inbox.wire(ctx,'reconcile',id=key)
    center['received_rows']=current['arrived']
    center['received_tokens']=current['filed']
    center['remaining_parts']=current['remaining']
    center['row_gap']=current['entries']-current['arrived']
    center['code_gap']=current['tokens']-current['filed']
    return center


@post('/editions/update')
def update(ctx):
    desk,family=inbox.address(ctx)
    sub=ctx.one('SELECT * FROM till.delivery_subscription WHERE desk=? AND family=?',(desk,family))
    if not sub or sub['state']=='retired':
        inbox.register(ctx)
    delivery=inbox.order(ctx)
    if delivery['state']=='current':
        return dict(count=0,**delivery)
    key=delivery['id']
    arrivals=inbox.receive(ctx,key)
    if arrivals['remaining']:
        return dict(count=arrivals['arrived'],id=key,state=arrivals['state'])
    complete=install(ctx,key)
    return dict(id=key,desk=desk,family=family,count=complete['arrived'],tokens=complete['filed'],
                state=complete['state'],receipt=complete['receipt'],position=complete['high_mark'])
