"""档案室调阅的登记册与机读回执。"""

from datetime import date,timedelta
import json

from infrastructure.runtime import BusinessError,encode
from infrastructure.transport import get,post

from . import shelf,indexer,reader,exposure


MEDIA={'counter':'柜台调阅','directory':'总目预约','case':'会核补件','service':'售后查询'}
ACTIVE=('requested','issued')
DONE=('returned','withdrawn','declined')


def request(ctx,key,*statuses):
    found=ctx.one(
        '''SELECT r.*,v.label,v.currency,v.box,v.box_slot,v.end_date,v.start_date,v.purpose,
                   m.media,m.edition,m.sent_at,m.acknowledged,m.pending_since,m.note
           FROM film_request r JOIN film_volume v ON v.id=r.volume
           LEFT JOIN film_circulation m ON m.request=r.id WHERE r.id=?''',
        (key,),missing='调阅单号未登记')
    if statuses and found['status'] not in statuses:
        raise BusinessError('当前调阅状态不支持此项办理')
    return found


def log(ctx,key,event,position=None,job=None,copies=None,memo=None):
    number=ctx.value('SELECT max(line) FROM film_use WHERE request=?',(key,),0)+1
    ctx.db.execute(
        '''INSERT INTO film_use(request,line,position,event,occurred,operator,store_id,job,copies,memo)
           VALUES(?,?,?,?,?,?,?,?,?,?)''',
        (key,number,position,event,ctx.now,shelf.clerk(ctx),ctx.store_id,job,copies,memo))
    return number


def choices(ctx,key):
    return ctx.rows(
        '''SELECT f.*,s.kind,s.parent,s.amount,s.tax,s.day,s.subject,s.qty_milli,s.currency,o.caption,
                  coalesce((SELECT sum(u.copies) FROM film_use u
                   WHERE u.request=f.request AND u.position=f.position AND u.event='print'),0) AS ordered
           FROM film_selection f JOIN film_request r ON f.request=r.id
           JOIN film_source s ON r.volume=s.volume AND f.serial=s.serial
           JOIN film_original o ON r.volume=o.volume AND f.serial=o.serial
           WHERE f.request=? ORDER BY f.position''',(key,))


def totals(items):
    sheets=set()
    for row in items:
        sheets.update(range(row['leaf'],row['leaf']+row['span']))
    return dict(documents=len(items),pages=len(sheets),sheets=sorted(sheets),
                net=sum(r['amount'] for r in items if r['kind'] in ('sale','refund')),
                tax=sum(r['tax'] for r in items if r['kind'] in ('sale','refund')),
                billed=sum(r['amount'] for r in items if r['kind']=='invoice'),
                posted=sum(r['amount'] for r in items if r['kind']=='voucher'))


def receipted(ctx,req):
    name=req['id']
    base=indexer.contact
    previous=req['sent_at']
    if not previous:
        source=req['edition']
        if not source:
            source=indexer.locate(ctx,req['volume'])['code']
        reply=base(ctx,'issue',request=name,folder=source,store_id=req['store_id'],operator=req['reader'],
                   serials=[r['serial'] for r in choices(ctx,name)],reason=req['reason'])
        ctx.db.execute('UPDATE film_circulation SET sent_at=?,edition=? WHERE request=?',
                       (ctx.now,source,name))
    if previous or req['status']!='requested':
        reply=base(ctx,'visitor',request=name,status=req['status'],granted=req['issued'],
                   expires=req['expires'],returned=req['returned'],impressions=req['print_count'],
                   local_copy=req['related'])
    ctx.db.execute(
        '''UPDATE film_circulation SET response=?,acknowledged=?,pending_since=NULL,note=NULL
           WHERE request=?''',(encode(reply),ctx.now,name))
    return reply


def dispatch(ctx,key):
    req=request(ctx,key)
    if req['media']=='counter':
        return
    if indexer.online(ctx):
        try:
            return receipted(ctx,req)
        except BusinessError as error:
            note=str(error)
    else:
        note='分店线路未接通'
    ctx.db.execute(
        '''UPDATE film_circulation SET pending_since=coalesce(pending_since,?),note=?
           WHERE request=?''',(ctx.now,note,key))


def pending(ctx):
    return ctx.rows(
        '''SELECT r.id,r.volume,r.store_id,r.branch,r.status,r.reader,m.pending_since,m.note,m.edition
           FROM film_circulation m JOIN film_request r ON m.request=r.id
           WHERE m.pending_since IS NOT NULL AND (r.store_id=? OR r.branch=?)
           ORDER BY m.pending_since,r.id''',(ctx.store_id,ctx.store_id))


@post('/film-delivery')
def resend(ctx):
    sent=[]
    deferred=[]
    for row in pending(ctx):
        if ctx.data.get('request') and ctx.data['request']!=row['id']:
            continue
        response=dispatch(ctx,row['id'])
        if response:
            sent.append(response)
        else:
            deferred.append(row['id'])
    return dict(sent=sent,deferred=deferred,pending=pending(ctx))


@get('/film-delivery')
def backlog(ctx):
    return dict(items=pending(ctx),online=indexer.online(ctx))


@get('/film-readers')
def journal(ctx):
    sql="""
        SELECT r.*,v.label,v.currency,v.box,v.box_slot,m.edition,m.pending_since,m.acknowledged,
             (SELECT count(*) FROM film_selection s WHERE s.request=r.id) AS originals,
             (SELECT min(s.reference) FROM film_selection s WHERE s.request=r.id) AS first_slip
          FROM film_request r JOIN film_volume v ON v.id=r.volume
          LEFT JOIN film_circulation m ON m.request=r.id WHERE 1=1
    """
    args=[]
    seat=ctx.data.get('desk')
    if seat=='archive':
        sql+=' AND r.branch=?'
        args.append(ctx.store_id)
    elif seat=='outlet':
        sql+=' AND r.store_id=?'
        args.append(ctx.store_id)
    elif not ctx.data.get('network'):
        sql+=' AND (r.branch=? OR r.store_id=?)'
        args.extend([ctx.store_id]*2)
    for field in ('branch','reader','related','status','source','reviewer','volume'):
        if ctx.data.get(field):
            sql+=' AND r.'+field+'=?'
            args.append(ctx.data[field])
    if ctx.data.get('outlet'):
        sql+=' AND r.store_id=?'
        args.append(ctx.data['outlet'])
    if ctx.data.get('reference'):
        sql+=' AND r.id IN (SELECT request FROM film_selection WHERE reference=?)'
        args.append(ctx.data['reference'])
    if ctx.data.get('overdue'):
        sql+=" AND r.status='issued' AND r.expires<?"
        args.append(ctx.today)
    if ctx.data.get('pending'):
        sql+=' AND m.pending_since IS NOT NULL'
    if ctx.data.get('q'):
        sql+=' AND (r.id LIKE ? OR r.reader LIKE ? OR r.volume LIKE ? OR r.reason LIKE ? OR v.label LIKE ?)'
        args.extend(['%'+ctx.data['q']+'%']*5)
    return ctx.page(sql,args,order='r.opened DESC,r.id DESC')


@get('/film-readers/<key>')
def detail(ctx,key):
    entry=request(ctx,key)
    items=choices(ctx,key)
    mirror=ctx.value('SELECT response FROM film_circulation WHERE request=?',(key,))
    entry.update(items=items,summary=totals(items),mirror=json.loads(mirror) if mirror else None,
                 actions=ctx.rows('SELECT * FROM film_use WHERE request=? ORDER BY line',(key,)),
                 overdue=bool(entry['status']=='issued' and entry['expires'] and entry['expires']<ctx.today))
    return entry

def application(ctx,key,numbers,reason,source,related=None):
    volume=shelf.volume(ctx,key,'shelved','sealed','out')
    issue=ctx.serial('RQF')
    customer=ctx.data.get('reader') or shelf.clerk(ctx)
    edition=ctx.data.get('folder')
    remote=source=='directory' or edition or volume['branch']!=ctx.store_id
    if remote and not edition:
        entry=indexer.current(ctx,key,True)
        edition=entry['code'] if entry and entry['status']=='listed' else None
    items=[]
    for index in dict.fromkeys(numbers):
        found=ctx.one(
            '''SELECT s.reference,s.title,o.leaf,o.span FROM film_source s
               JOIN film_original o ON s.volume=o.volume AND s.serial=o.serial
               WHERE s.volume=? AND s.serial=?''',(key,index),missing='请按卷内编号申请调阅')
        items.append((issue,len(items)+1,index,found['reference'],found['leaf'],found['span'],found['title']))
    if not items:
        raise BusinessError('未选出需要调阅的凭单')
    ctx.db.execute(
        '''INSERT INTO film_request(id,volume,store_id,branch,reader,opened,status,source,
               related,reason,copies) VALUES(?,?,?,?,?,?,'requested',?,?,?,?)''',
        (issue,key,ctx.store_id,volume['branch'],customer,ctx.now,source,related,
         reason,int(ctx.data.get('copies',1))))
    ctx.db.executemany(
        '''INSERT INTO film_selection(request,position,serial,reference,leaf,span,label)
           VALUES(?,?,?,?,?,?,?)''',items)
    ctx.db.execute('INSERT INTO film_circulation(request,media,edition) VALUES(?,?,?)',
                   (issue,'directory' if remote else 'counter',edition))
    log(ctx,issue,'request',memo=reason)
    shelf.log(ctx,key,'request',reference=issue,notes=reason)
    dispatch(ctx,issue)
    return detail(ctx,issue)


@post('/films/<key>/request')
def apply(ctx,key):
    reason,=ctx.fields('reason')
    source=ctx.data.get('source','counter')
    related=ctx.data.get('related')
    return application(ctx,key,reader.numbers(ctx),reason,source,related)


@post('/film-readers/<key>/issue')
def grant(ctx,key):
    row=request(ctx,key,'requested')
    if row['branch']!=ctx.store_id:
        raise BusinessError('请由保管门店确认本次申请')
    deadline=ctx.data.get('expires') or (date.fromisoformat(ctx.today)+timedelta(days=3)).isoformat()
    clerk=shelf.clerk(ctx)
    copies=int(ctx.data.get('copies',row['copies']))
    reply=ctx.data.get('reply')
    ctx.db.execute(
        '''UPDATE film_request SET issued=?,expires=?,reviewer=?,copies=?,reply=?,status='issued'
           WHERE id=?''',(ctx.now,deadline,clerk,copies,reply,key))
    ctx.db.execute('UPDATE film_volume SET issued_count=issued_count+1 WHERE id=?',(row['volume'],))
    log(ctx,key,'issue',memo=reply)
    shelf.log(ctx,row['volume'],'issue',reference=key,notes=reply)
    dispatch(ctx,key)
    return detail(ctx,key)


@post('/film-readers/<key>/extend')
def prolong(ctx,key):
    expiry,reason=ctx.fields('expires','reason')
    row=request(ctx,key,'issued')
    ctx.db.execute('UPDATE film_request SET expires=? WHERE id=?',(expiry,key))
    note=row['expires']+' → '+expiry+' '+reason
    log(ctx,key,'extend',memo=note)
    shelf.log(ctx,row['volume'],'extend',reference=key,notes=note)
    dispatch(ctx,key)
    return detail(ctx,key)


@post('/film-readers/<key>/decline')
def decline(ctx,key):
    note,=ctx.fields('reply')
    row=request(ctx,key,'requested')
    ctx.db.execute("UPDATE film_request SET status='declined',reply=?,reviewer=? WHERE id=?",
                   (note,shelf.clerk(ctx),key))
    log(ctx,key,'decline',memo=note)
    shelf.log(ctx,row['volume'],'decline',reference=key,notes=note)
    dispatch(ctx,key)
    return detail(ctx,key)


@post('/film-readers/<key>/withdraw')
def withdraw(ctx,key):
    row=request(ctx,key,'requested')
    note=ctx.data.get('memo')
    ctx.db.execute("UPDATE film_request SET status='withdrawn' WHERE id=?",(key,))
    log(ctx,key,'withdraw',memo=note)
    shelf.log(ctx,row['volume'],'cancel_request',reference=key,notes=note)
    dispatch(ctx,key)
    return detail(ctx,key)


@post('/film-readers/<key>/return')
def receive(ctx,key):
    row=request(ctx,key,'issued')
    memo=ctx.data.get('memo')
    ctx.db.execute("UPDATE film_request SET returned=?,status='returned' WHERE id=?",(ctx.now,key))
    log(ctx,key,'return',memo=memo)
    shelf.log(ctx,row['volume'],'return_issue',reference=key,notes=memo)
    dispatch(ctx,key)
    return detail(ctx,key)


def active(ctx,key):
    row=request(ctx,key,'issued')
    if row['expires']<ctx.today:
        raise BusinessError('请办理续借后再调阅')
    return row


def slip(ctx,row,position):
    item=ctx.one('SELECT * FROM film_selection WHERE request=? AND position=?',
                 (row['id'],position),missing='调阅清单内没有该凭单')
    sample=exposure.extract(ctx,row['volume'],item['serial'])
    return dict(item,**sample)


@post('/film-readers/<key>/view')
def view(ctx,key):
    position,=ctx.fields('position')
    row=active(ctx,key)
    copy=slip(ctx,row,int(position))
    log(ctx,key,'view',position)
    ctx.db.execute('UPDATE film_request SET view_count=view_count+1 WHERE id=?',(key,))
    return dict(copy,volume=row['volume'],reader=row['reader'],date=ctx.today)
