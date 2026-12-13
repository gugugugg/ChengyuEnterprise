"""营业卷送总目。柜台保管原件，总部收到目录后签回登记卡。"""

import base64
import json

from infrastructure.regional import office
from infrastructure.runtime import BusinessError,encode
from infrastructure.transport import get,post
from services.replication import station

from . import shelf,exposure


COVER=('edition','branch','label','section','start_date','end_date','template',
       'purpose','encoding','origin','box','box_slot','hold_until','originals',
       'net','tax','notes')


def online(ctx):
    return bool(station.online(ctx) and ctx.site.office)


def contact(ctx,route,**values):
    if not online(ctx):
        raise BusinessError('未接通阅卷中心，可在柜台按原号查本地卷')
    values.setdefault('operator',shelf.clerk(ctx))
    return office(ctx,'microfilm/'+route,**values)


def ask(ctx,route):
    return contact(ctx,route,**ctx.data)


def current(ctx,key,optional=False):
    row=ctx.one('SELECT * FROM film_catalogue WHERE volume=?',(key,))
    if not row:
        if optional:
            return None
        raise BusinessError('本卷尚未送总目')
    return json.loads(row['summary'])


def docket(ctx,row,transmit=False):
    key=row['volume']
    rec=ctx.one('SELECT * FROM film_catalogue WHERE volume=?',(key,))
    if not transmit and rec and rec['issue_no']!=row['code']:
        # 退回旧批复时，门店可以另送新一批。
        return row
    status=row['status']
    confirmation=ctx.now if status!='received' else None
    ctx.db.execute(
        '''INSERT INTO film_catalogue(volume,issue_no,edition,transmitted,confirmed,clerk,summary,notes)
           VALUES(?,?,?,?,?,?,?,?)
           ON CONFLICT(volume) DO UPDATE SET issue_no=excluded.issue_no,edition=excluded.edition,
             transmitted=excluded.transmitted,confirmed=excluded.confirmed,clerk=excluded.clerk,
             summary=excluded.summary,notes=excluded.notes''',
        (key,row['code'],row['version_no'],row['submitted'],confirmation,
         row['sender'],encode(row),row['memo']))
    previous=json.loads(rec['summary'])['status'] if rec else None
    if transmit or status!=previous:
        shelf.log(ctx,key,'publish' if transmit else 'acknowledge',reference=row['code'],
                  notes=' / '.join([x for x in (status,row['memo']) if x]))
    return row


@post('/films/<key>/publish')
def publish(ctx,key):
    volume=shelf.volume(ctx,key,'sealed','shelved','out')
    cover={name:volume[name] for name in COVER}
    if ctx.data.get('memo'):
        cover['notes']=ctx.data['memo']
    content=exposure.load(ctx,key,False)['directory']
    sent=contact(ctx,'catalogue',volume=key,directory=base64.b64encode(content).decode('ascii'),**cover)
    return docket(ctx,sent,True)


@post('/films/<key>/receive')
def receive(ctx,key):
    copy=current(ctx,key)
    return docket(ctx,contact(ctx,'read',code=copy['code']))


@post('/films/<key>/location')
def location(ctx,key):
    volume=shelf.volume(ctx,key)
    copy=current(ctx,key)
    row=contact(ctx,'site',code=copy['code'],box=volume['box'],slot=volume['box_slot'],
                hold_until=volume['hold_until'],memo=ctx.data.get('memo'))
    shelf.log(ctx,key,'location',reference=row['code'],notes=ctx.data.get('memo'))
    return docket(ctx,row)


@get('/film-index')
def history(ctx):
    return ask(ctx,'history')


@get('/film-index/search')
def find(ctx):
    return ask(ctx,'search')


@get('/film-index/stats')
def summary(ctx):
    return ask(ctx,'stats')


@get('/film-index/links')
def links(ctx):
    return ask(ctx,'links')


@get('/film-index/notices')
def notices(ctx):
    return ask(ctx,'notices')


@get('/film-index/<code>')
def entry(ctx,code):
    return contact(ctx,'read',code=code)


@post('/film-index/<code>/change')
def change(ctx,code):
    status,memo=ctx.fields('status','memo')
    return contact(ctx,'change',code=code,status=status,memo=memo)


def locate(ctx,key):
    available=contact(ctx,'history',volume=key,status='listed')
    if not available['items']:
        raise BusinessError('本卷尚未列入营业总目')
    return available['items'][0]


def reconcile(ctx,key,remote=None):
    row=shelf.volume(ctx,key)
    if remote is None:
        remote=entry(ctx,current(ctx,key)['code'])
    base={k:row[k] for k in ('branch','label','box','box_slot','hold_until','net','tax',
                            'start_date','end_date','edition','leaves','originals','payload_bytes')}
    mapping={'branch':'home','box_slot':'slot','start_date':'start_day',
             'end_date':'through','payload_bytes':'bytes_used'}
    changes=[]
    for field,value in base.items():
        target=remote[mapping.get(field,field)]
        if value!=target:
            changes.append(dict(field=field,local=value,central=target))
    return dict(volume=key,code=remote['code'],parts=remote['parts'],status=remote['status'],
                local=base,central=remote,changes=changes)


@get('/films/<key>/registration')
def registration(ctx,key):
    return reconcile(ctx,key)
