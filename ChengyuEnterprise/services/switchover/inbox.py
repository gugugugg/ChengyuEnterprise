"""资料接收、柜组领用和分卷明细。"""

import json

from infrastructure.runtime import BusinessError,encode
from infrastructure.regional import office
from infrastructure.transport import get,post
from services.replication import station
from services.transition.extraction import section


def wire(ctx,route,**payload):
    if not station.online(ctx):
        raise BusinessError('线路已转离线，请在柜台复线后接收')
    return office(ctx,'circular/'+route,**payload)


def address(ctx):
    return ctx.data.get('desk','front'),ctx.data.get('family','item')


def user(ctx):
    return ctx.data.get('operator','收件岗')


def subscription(ctx,desk,family):
    return ctx.one(
        'SELECT * FROM till.delivery_subscription WHERE desk=? AND family=?',
        (desk,family),missing='服务台尚未领用这套资料')


@post('/editions/desks')
def register(ctx):
    desk,family=address(ctx)
    title=ctx.data.get('title') or desk+' · '+section(family).title
    wire(ctx,'add',desk=desk,family=family,title=title,operator=user(ctx))
    ctx.db.execute(
        """INSERT INTO till.delivery_subscription(desk,family,title,state,activated,operator)
           VALUES(?,?,?,'active',?,?) ON CONFLICT(desk,family)
           DO UPDATE SET title=excluded.title,state='active',operator=excluded.operator""",
        (desk,family,title,ctx.now,user(ctx)))
    return subscription(ctx,desk,family)


@post('/editions/desks/retire')
def retire(ctx):
    desk,family=address(ctx)
    wire(ctx,'retire',desk=desk,family=family)
    ctx.db.execute("UPDATE till.delivery_subscription SET state='retired' WHERE desk=? AND family=?",
                   (desk,family))
    return subscription(ctx,desk,family)


@get('/editions/desks')
def desks(ctx):
    sql='SELECT * FROM till.delivery_subscription WHERE 1=1'
    values=[]
    for field in ('desk','family','state'):
        if ctx.data.get(field):
            sql+=' AND '+field+'=?'
            values.append(ctx.data[field])
    return ctx.page(sql,values,order='desk,family')


@get('/editions/status')
def status(ctx):
    desk,family=address(ctx)
    data=subscription(ctx,desk,family)
    data['stock']=ctx.one(
        '''SELECT count(*) AS editions,count(distinct object_id) AS objects,min(starts) AS earliest,
           max(starts) AS latest FROM till.reading_card WHERE desk=? AND family=?''',(desk,family))
    data['tokens']=ctx.value(
        'SELECT count(*) FROM till.reading_token WHERE desk=? AND family=?',(desk,family))
    data['receipts']=ctx.rows(
        '''SELECT r.* FROM till.delivery_return r JOIN till.delivered_pack p ON r.pack=p.id
           WHERE p.desk=? AND p.family=? AND r.dispatched_at IS NULL ORDER BY r.signed_at''',(desk,family))
    if ctx.site.office and station.online(ctx):
        data['central']=wire(ctx,'status',desk=desk,family=family)
    return data


def packet(ctx,key):
    return ctx.one('SELECT * FROM till.delivered_pack WHERE id=?',(key,),missing='收件登记中没有这包资料')


def summary(ctx,key):
    data=packet(ctx,key)
    data['delivery']=ctx.rows('SELECT * FROM till.delivered_part WHERE pack=? ORDER BY part',(key,))
    data['remaining']=data['parts']-len(data['delivery'])
    data['arrived']=sum(r['n'] for r in data['delivery'])
    data['filed']=ctx.value('SELECT count(*) FROM till.delivered_token WHERE pack=?',(key,))
    return data


def reserve(ctx,envelope):
    key=envelope['id']
    ctx.db.execute(
        '''INSERT OR IGNORE INTO till.delivered_pack(id,desk,family,kind,title,created_at,low_mark,
           high_mark,parts,entries,tokens,state,registered,operator,note)
           VALUES(:id,:desk,:family,:kind,:title,:created_at,:low_mark,:high_mark,:parts,:entries,:tokens,
                  'waiting',:registered,:recipient,:note)''',
        {**envelope,'registered':ctx.now,'recipient':user(ctx)})
    return summary(ctx,key)


@post('/editions/packs')
def order(ctx):
    desk,family=address(ctx)
    subscription(ctx,desk,family)
    request={k:ctx.data[k] for k in ('title','note','part_size','full') if k in ctx.data}
    batch=wire(ctx,'assemble',desk=desk,family=family,operator=user(ctx),**request)
    if batch['state']=='current':
        return batch
    return reserve(ctx,batch)


@get('/editions/packs')
def mail(ctx):
    args=[]
    sql='SELECT * FROM till.delivered_pack WHERE 1=1'
    for field in ('desk','family','kind','state'):
        if ctx.data.get(field):
            sql+=' AND '+field+'=?'
            args.append(ctx.data[field])
    return ctx.page(sql,args,order='registered DESC,id DESC')


@get('/editions/packs/<key>')
def detail(ctx,key):
    info=summary(ctx,key)
    info['returns']=ctx.rows('SELECT * FROM till.delivery_return WHERE pack=? ORDER BY signed_at,id',(key,))
    return info


@get('/editions/packs/<key>/rows')
def entries(ctx,key):
    sql='SELECT * FROM till.delivered_row WHERE pack=?'
    args=[key]
    for field in ('part','line_no','local_no','object_id'):
        if ctx.data.get(field):
            sql+=' AND '+field+'=?'
            args.append(ctx.data[field])
    def expand(row):
        row['body']=json.loads(row['body'])
        row['aliases']=ctx.rows(
            'SELECT * FROM till.delivered_token WHERE pack=? AND object_id=? ORDER BY assignment',
            (key,row['object_id']))
        return row
    return ctx.page(sql,args,order='line_no',convert=expand)


@get('/editions/outgoing')
def pending(ctx):
    return wire(ctx,'packets',**ctx.data)


@get('/editions/outgoing/<key>')
def outgoing(ctx,key):
    return wire(ctx,'packet',id=key)


@post('/editions/outgoing/<key>/withdraw')
def stop(ctx,key):
    reason,=ctx.fields('reason')
    return wire(ctx,'withdraw',id=key,reason=reason)


@post('/editions/outgoing/<key>/recover')
def recover(ctx,key):
    return reserve(ctx,outgoing(ctx,key))


def store_part(ctx,key,n):
    pack=wire(ctx,'part',id=key,part=n)
    ctx.db.executemany(
        '''INSERT OR REPLACE INTO till.delivered_row(pack,line_no,part,release_no,object_id,revision,
           local_no,starts,body) VALUES(?,?,?,?,?,?,?,?,?)''',
        ((key,row['line_no'],n,row['release_no'],row['object_id'],row['revision'],
          row['local_no'],row['starts'],encode(row['body'])) for row in pack['records']))
    ctx.db.executemany(
        '''INSERT OR REPLACE INTO till.delivered_token(pack,object_id,assignment,channel,token,printed,
           factor,starts,ends,origin) VALUES(?,?,?,?,?,?,?,?,?,?)''',
        ((key,t['object_id'],t['assignment'],t['channel'],t['token'],t['display_text'],str(t['factor']),
          t['starts'],t['ends'],t['origin']) for t in pack['aliases']))
    ctx.db.execute('INSERT OR REPLACE INTO till.delivered_part VALUES(?,?,?,?,?)',
                   (key,n,ctx.now,len(pack['records']),len(pack['aliases'])))


@post('/editions/packs/<key>/receive')
def receive(ctx,key):
    record=summary(ctx,key)
    if record['state'] not in ('waiting','collecting','collected'):
        raise BusinessError('资料已经过领用或退回处理')
    selected=ctx.data.get('parts')
    existing={r['part'] for r in record['delivery']}
    for n in range(1,record['parts']+1):
        if selected is not None and n not in selected:
            continue
        if n in existing and not ctx.data.get('repeat'):
            continue
        store_part(ctx,key,n)
    info=summary(ctx,key)
    state='collecting' if info['remaining'] else 'collected'
    ctx.db.execute('UPDATE till.delivered_pack SET state=? WHERE id=?',(state,key))
    info['state']=state
    return info
