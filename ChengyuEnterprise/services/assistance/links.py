"""服务席位通知、值班记录和网络查询。"""

import json

from infrastructure.regional import office
from infrastructure.runtime import BusinessError,Request,encode
from infrastructure.transport import get,post
from services.handoff import registry
from services.replication import station


def operator(ctx):
    return ctx.data.get('operator','顾客服务中心')


def available(ctx):
    return bool(station.online(ctx) and ctx.site.office)


def connect(ctx,route,**payload):
    if not available(ctx):
        raise BusinessError('会办线路未接通，请调阅本地留存联')
    payload.setdefault('operator',operator(ctx))
    return office(ctx,'agency/'+route,**payload)


def call(ctx,route,**extras):
    return connect(ctx,route,**{**ctx.data,**extras})


def action(ctx,role,home=None,ticket=None,ref=None,source=None,note=None,result=None):
    ctx.db.execute(
        '''INSERT INTO agency_operation(outlet,home,receipt,role,source,issuer,reference,
           submitted,notes,result) VALUES(?,?,?,?,?,?,?,?,?,?)''',
        (ctx.store_id,home,ticket,role,source,operator(ctx),ref,ctx.now,note,encode(result) if result else None))


def notice(ctx,document):
    sender=document['home']
    if sender==ctx.store_id:
        ctx.db.execute(
            '''INSERT INTO agency_notice(id,store_id,run_id,label,effective,valid_until,
               comparison,state,checked_at,notice) VALUES(?,?,?,?,?,?,?,?,?,?)
               ON CONFLICT(id) DO UPDATE SET notice=excluded.notice,state=excluded.state,
               checked_at=excluded.checked_at''',
            (document['id'],sender,document['run_id'],document['label'],document['effective'],
             document['valid_until'],document['comparison'],document['state'],ctx.now,encode(document)))
    return document


@get('/agency/history')
def log(ctx):
    sql='SELECT * FROM agency_operation WHERE outlet=?'
    args=[ctx.store_id]
    for name in ('home','receipt','role','source','issuer','reference'):
        if ctx.data.get(name):
            sql+=' AND '+name+'=?'
            args.append(ctx.data[name])
    def load(row):
        if row['result']:
            row['result']=json.loads(row['result'])
        return row
    return ctx.page(sql,args,order='seq DESC',convert=load)


@post('/handoffs/<key>/delegate')
def delegate(ctx,key):
    run=registry.run(ctx,key)
    books=registry.groups(ctx,key)
    staff={r['book']:r['title'] for r in books}
    items=ctx.data.get('items') or [{'book':book} for book in staff]
    request=[]
    for data in items:
        entry={'book':data} if isinstance(data,str) else data.copy()
        entry.setdefault('clerk',ctx.data.get('clerk',run['owner']))
        entry.setdefault('office',ctx.data.get('office',staff[entry['book']]))
        request.append(entry)
    comparison=ctx.data.get('comparison',run['last_check'])
    document=call(ctx,'issue',run=key,items=request,comparison=comparison)
    registry.log(ctx,key,'delegate',document['label'],reference=document['id'])
    action(ctx,'issue',ctx.store_id,ref=document['id'],source=key,note=document['label'])
    return notice(ctx,document)


@get('/agency/mandates')
def mandates(ctx):
    if not available(ctx) or ctx.data.get('local'):
        sql='SELECT id,store_id AS home,run_id,label,effective,valid_until,comparison,state,checked_at FROM agency_notice WHERE store_id=?'
        args=[ctx.store_id]
        if ctx.data.get('state'):
            sql+=' AND state=?'
            args.append(ctx.data['state'])
        return ctx.page(sql,args,order='checked_at DESC,id DESC')
    return call(ctx,'index')


@get('/agency/mandates/<key>')
def detail(ctx,key):
    if not available(ctx) or ctx.data.get('local'):
        data=ctx.one('SELECT notice,checked_at FROM agency_notice WHERE store_id=? AND id=?',
                     (ctx.store_id,key),missing='本店没有留存这份主办通知')
        return {**json.loads(data['notice']),'checked_at':data['checked_at']}
    return connect(ctx,'detail',id=key)


@post('/agency/mandates/<key>/review')
def review(ctx,key):
    state,memo=ctx.fields('state','memo')
    document=connect(ctx,'review',id=key,state=state,memo=memo)
    action(ctx,'review',document['home'],ref=key,source=document['run_id'],note=memo,result={'state':state})
    return notice(ctx,document)


@post('/agency/mandates/<key>/seats/<group>')
def adjust(ctx,key,group):
    document=call(ctx,'adjust',id=key,book=group)
    seat=next(r for r in document['items'] if r['book']==group)
    action(ctx,'seat',document['home'],ref=key,source=group,note=ctx.data['memo'],result=seat)
    return notice(ctx,document)


@post('/agency/mandates/<key>/receive')
def receive(ctx,key):
    return notice(ctx,connect(ctx,'detail',id=key))


@get('/agency/counters')
def counters(ctx):
    return call(ctx,'counters')


@get('/agency/network')
def index(ctx):
    return call(ctx,'region')


@get('/agency/source')
def source(ctx):
    return call(ctx,'source')


def local_context(ctx,data=None,home=None):
    return Request(ctx.site,home or ctx.store_id,data if data is not None else ctx.data,ctx.db)
