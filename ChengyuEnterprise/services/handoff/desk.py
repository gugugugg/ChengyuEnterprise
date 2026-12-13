"""区域柜台查账，按业务单号查回交接记录。"""

from infrastructure.runtime import BusinessError
from infrastructure.transport import get,post
from services.handoff import registry


INDEX={
    'sales':('sales','ticket','returns','refund','tenders','takings','daily','turnover','visits'),
    'inventory':('stock','position','moves','movement','lots','storehouses','count','balance-sheet'),
    'club':('members','member','changes','rights','external','benefits','rewards'),
    'ledger':('vouchers','voucher','journal','trial','statements','account','matching'),
    'post':('status','inbox','envelope','events','event','pending','held','ack'),
}


def view(ctx,key,column,**params):
    if not any(column in views for views in INDEX.values()):
        raise BusinessError('未找到区域台账')
    registry.run(ctx,key)
    params.setdefault('operator',None)
    return registry.send(ctx,column,key,**params)


@get('/district')
def available(ctx):
    from infrastructure.regional import office
    return office(ctx,'district/runs',**ctx.data)


@get('/district/<key>')
def index(ctx,key):
    details=registry.run(ctx,key)
    active=[g['book'] for g in registry.groups(ctx,key)]+['post']
    return dict(id=key,label=details['label'],views={k:INDEX[k] for k in active})


@get('/district/<key>/<column>')
def lookup(ctx,key,column):
    args={k:v for k,v in ctx.data.items() if k not in ('run','key')}
    return view(ctx,key,column,**args)


@post('/district/<key>/review')
def review(ctx,key):
    registry.run(ctx,key)
    warning,decision,memo=ctx.fields('warning','decision','memo')
    reply=registry.send(ctx,'review',key,warning=warning,decision=decision,memo=memo,
                        owner=ctx.data.get('owner'),replacement=ctx.data.get('replacement'))
    registry.log(ctx,key,'review',memo,reference=str(warning))
    return reply


@get('/district/<key>/trace/<ref>')
def trace(ctx,key,ref):
    sources=view(ctx,key,'events',ref_no=ref)
    history=[]
    for record in sources['items']:
        history.append(view(ctx,key,'event',seq=record['sequence_no']))
    actions=ctx.rows(
        '''SELECT seq,book,kind,ref,state,packet,send_count,received,confirmed
           FROM handoff_notice WHERE run_id=? AND ref=? ORDER BY seq''',(key,ref))
    return dict(local=actions,central=history)
