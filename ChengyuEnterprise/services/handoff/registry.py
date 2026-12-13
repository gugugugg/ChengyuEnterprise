"""地区营业交接登记和柜组交接班记录。"""

import contextlib
from datetime import date
import json

from infrastructure.regional import office
from infrastructure.runtime import BusinessError, install, open_database
from infrastructure.transport import get,post
from services.replication import station


BOOKS={
    'sales':'零售流水',
    'ledger':'会计凭证',
    'inventory':'仓库账',
    'club':'会籍权益',
}


def setup(site):
    with contextlib.closing(open_database(site.master)) as db:
        install(db,'handoff.sql')
    with contextlib.closing(open_database(site.warehouse_db)) as db:
        install(db,'handoff_stock.sql')


def run(ctx,key):
    return ctx.one('SELECT * FROM handoff WHERE id=? AND store_id=?',
                   (key,ctx.store_id),missing='本店未登记该次交接')


def book(ctx,key,group):
    return ctx.one('SELECT * FROM handoff_book WHERE id=? AND book=?',
                   (key,group),missing='该次交接未安排这项业务')


def clerk(ctx):
    return ctx.data.get('operator','营运交接岗')


def send(ctx,route,key,**args):
    if not station.online(ctx):
        raise BusinessError('区域线路未接通，交接资料保留在本机')
    return office(ctx,'district/'+route,run=key,**{'operator':clerk(ctx),**args})


def log(ctx,key,action,note=None,group=None,before=None,after=None,reference=None):
    ctx.db.execute(
        '''INSERT INTO handoff_action(run_id,book,action,prior,current,actor,occurred,note,reference)
           VALUES(?,?,?,?,?,?,?,?,?)''',
        (key,group,action,before,after,clerk(ctx),ctx.now,note,reference))


def business(row,*states):
    if row['state'] not in states:
        raise BusinessError('当前交接进度不能办理此项业务')


def groups(ctx,key):
    return ctx.rows('SELECT * FROM handoff_book WHERE id=? ORDER BY book',(key,))


def transition(ctx,key,state,reason):
    previous=run(ctx,key)
    if state=='retired':
        ctx.db.execute('UPDATE handoff SET ended=? WHERE id=?',(ctx.now,key))
        ctx.db.execute('UPDATE wh.district_watch SET active=0 WHERE run_id=?',(key,))
    if state=='central':
        ctx.db.execute('UPDATE handoff SET moved=? WHERE id=?',(ctx.now,key))
    ctx.db.execute('UPDATE handoff SET state=?,changed=? WHERE id=?',(state,ctx.now,key))
    log(ctx,key,'transition',reason,before=previous['state'],after=state)


def book_state(ctx,key,name,target):
    existing=book(ctx,key,name)
    ctx.db.execute('UPDATE handoff_book SET state=? WHERE id=? AND book=?',(target,key,name))
    log(ctx,key,'book',ctx.data.get('reason'),group=name,before=existing['state'],after=target)


@post('/handoffs')
def create(ctx):
    name,=ctx.fields('label')
    first=date.fromisoformat(ctx.data.get('from',ctx.today))
    if first.isoformat()>ctx.today:
        raise BusinessError('交接只能从已经开业的日期开始')
    selected=ctx.data.get('books') or list(BOOKS)
    if any(b not in BOOKS for b in selected):
        raise BusinessError('请选择零售、凭证、仓库或会籍')
    key=ctx.serial('DH')
    depot=ctx.store['warehouse_id']
    ctx.db.execute(
        '''INSERT INTO handoff(id,store_id,warehouse,currency,label,first_day,as_of,
           owner,state,opened,changed,notes) VALUES(?,?,?,?,?,?,?,?,'draft',?,?,?)''',
        (key,ctx.store_id,depot,ctx.store['currency'],name,first.isoformat(),ctx.today,
         ctx.data.get('owner',clerk(ctx)),ctx.now,ctx.now,ctx.data.get('notes')))
    ctx.db.executemany("INSERT INTO handoff_book(id,book,title,state) VALUES(?,?,?,'draft')",
                       ((key,b,BOOKS[b]) for b in selected))
    log(ctx,key,'create',name,after='draft')
    return detail(ctx,key)


@get('/handoffs')
def history(ctx):
    sql='SELECT * FROM handoff WHERE store_id=?'
    args=[ctx.store_id]
    for field in ('warehouse','state','owner'):
        if ctx.data.get(field):
            sql+=' AND '+field+'=?'
            args.append(ctx.data[field])
    return ctx.page(sql,args,order='opened DESC,id DESC')


@get('/handoffs/<key>')
def detail(ctx,key):
    header=run(ctx,key)
    header['books']=groups(ctx,key)
    header['entries']=ctx.rows(
        '''SELECT book,state,count(*) AS records,min(seq) AS first,max(seq) AS last
           FROM handoff_notice WHERE run_id=? GROUP BY book,state ORDER BY book,state''',(key,))
    return header


@get('/handoffs/<key>/history')
def activities(ctx,key):
    run(ctx,key)
    sql='SELECT * FROM handoff_action WHERE run_id=?'
    args=[key]
    if ctx.data.get('book'):
        sql+=' AND book=?'
        args.append(ctx.data['book'])
    return ctx.page(sql,args,order='seq DESC')


@post('/handoffs/<key>/open')
def establish(ctx,key):
    record=run(ctx,key)
    business(record,'draft')
    from . import capture
    sections=groups(ctx,key)
    if any(b['book']=='inventory' for b in sections):
        ctx.db.execute('INSERT INTO wh.district_watch VALUES(?,?,1)',(key,record['warehouse']))
    for section in sections:
        capture.opening(ctx,record,section['book'])
    payload={f:record[f] for f in ('owner','warehouse','label','first_day','as_of','notes')}
    payload['books']=groups(ctx,key)
    send(ctx,'open',key,**payload)
    transition(ctx,key,'open','登记期初交接额')
    return detail(ctx,key)


@get('/handoffs/<key>/regional')
def regional(ctx,key):
    run(ctx,key)
    return send(ctx,'status',key)


@post('/handoffs/<key>/state')
def change(ctx,key):
    row=run(ctx,key)
    state,reason=ctx.fields('state','reason')
    if row['state']=='draft' and state=='retired':
        transition(ctx,key,state,reason)
    else:
        send(ctx,'state',key,state=state,reason=reason)
        transition(ctx,key,state,reason)
    return detail(ctx,key)


@post('/handoffs/<key>/books/<group>')
def department(ctx,key,group):
    row=run(ctx,key)
    business(row,'open','parallel','central','paused')
    state,reason=ctx.fields('state','reason')
    send(ctx,'book',key,book=group,state=state,reason=reason)
    book_state(ctx,key,group,state)
    return book(ctx,key,group)


@get('/handoffs/<key>/notices')
def notices(ctx,key):
    run(ctx,key)
    sql='''SELECT seq,book,kind,ref,batch,position,day,occurred,state,packet,
                  send_count,received,confirmed,flag,reason
           FROM handoff_notice WHERE run_id=?'''
    args=[key]
    for f in ('kind','book','ref','state','packet','day','batch'):
        if ctx.data.get(f):
            sql+=' AND '+f+'=?'
            args.append(ctx.data[f])
    if ctx.data.get('after'):
        sql+=' AND seq>?'
        args.append(ctx.data['after'])
    return ctx.page(sql,args,order='seq')


@get('/handoffs/<key>/notices/<seq>')
def notice(ctx,key,seq):
    run(ctx,key)
    item=ctx.one('SELECT * FROM handoff_notice WHERE run_id=? AND seq=?',(key,seq),missing='未登记这张传票')
    item['payload']=json.loads(item['payload'])
    item['mail']=ctx.rows(
        '''SELECT d.id,d.created,d.state,d.sent,d.receipt,d.confirmed FROM handoff_dispatch d
           JOIN handoff_contents c ON c.packet=d.id WHERE d.run_id=? AND c.seq=?
           ORDER BY d.created,d.id''',(key,seq))
    return item
