"""分店的营业资料柜、借卷卡和封存指示。"""

from infrastructure.runtime import BusinessError
from infrastructure.transport import get,post

from . import shelf


def cabinet(ctx,box,active=False):
    found=ctx.one('SELECT * FROM film_cabinet WHERE id=?',(box,),missing='查无此柜')
    if active and found['closed_at']:
        raise BusinessError('资料柜已停用')
    return found


def holdings(ctx,box):
    sql="""
        SELECT f.id,f.label,f.branch,f.state,f.box_slot AS slot,f.start_date,f.end_date,
               f.section,f.purpose,f.template,f.currency,f.net,f.tax,f.leaves,f.originals,
               f.keeper,f.hold_until,f.sealed,t.id AS ticket,t.borrower,t.left_at,t.due,
               c.issue_no,c.confirmed
          FROM film_volume f LEFT JOIN film_leave t ON t.volume=f.id AND t.returned IS NULL
          LEFT JOIN film_catalogue c ON c.volume=f.id
         WHERE f.box=? ORDER BY f.box_slot
    """
    return ctx.rows(sql,(box,))


def describe(ctx,box):
    row=cabinet(ctx,box)
    items=holdings(ctx,box)
    occupied={r['slot'] for r in items}
    positions=range(1,row['current_limit']+1)
    available=[n for n in positions if n not in occupied]
    issues=[r for r in items if r['ticket']]
    row.update(items=items,positions=available,available=len(available),
               assigned=len(items),in_stock=len(items)-len(issues),
               issued=len(issues),overdue=sum(t['due']<ctx.today for t in issues),
               originals=sum(r['originals'] for r in items),leaves=sum(r['leaves'] for r in items))
    return row


@get('/film-boxes')
def registry(ctx):
    sql="""
        SELECT b.*,(SELECT count(*) FROM film_volume v WHERE v.box=b.id) AS assigned,
               (SELECT count(*) FROM film_volume v WHERE v.box=b.id AND v.state='out') AS issued,
               (SELECT max(h.happened) FROM film_housing h
                WHERE h.before_box=b.id OR h.after_box=b.id) AS last_action,
               (SELECT max(c.carried_out) FROM film_check c WHERE c.cabinet=b.id) AS counted_at
          FROM film_cabinet b WHERE 1=1
    """
    params=[]
    if not ctx.data.get('network'):
        sql+=' AND b.store_id=?'
        params.append(ctx.store_id)
    if not ctx.data.get('closed'):
        sql+=' AND b.closed_at IS NULL'
    if ctx.data.get('q'):
        sql+=' AND (b.title LIKE ? OR b.id LIKE ? OR b.location LIKE ? OR b.custodian LIKE ?)'
        params.extend(['%'+ctx.data['q']+'%']*4)
    if ctx.data.get('custodian'):
        sql+=' AND b.custodian=?'
        params.append(ctx.data['custodian'])

    def attach(row):
        row['available']=row['current_limit']-row['assigned']
        row['in_stock']=row['assigned']-row['issued']
        return row
    return ctx.page(sql,params,order="b.store_id,b.location,b.title",convert=attach)


@get('/film-boxes/<box>')
def lookup(ctx,box):
    value=describe(ctx,box)
    value['checks']=ctx.rows(
        'SELECT * FROM film_check WHERE cabinet=? ORDER BY carried_out DESC,id DESC',(box,))
    value['exchanges']=ctx.rows(
        '''SELECT h.*,v.label FROM film_housing h JOIN film_volume v ON h.volume=v.id
           WHERE h.before_box=? OR h.after_box=? ORDER BY happened DESC,h.id DESC LIMIT 40''',(box,box))
    return value


@post('/film-boxes')
def acquire(ctx):
    title,location=ctx.fields('title','location')
    key=ctx.serial('BK')
    custodian=ctx.data.get('custodian') or shelf.clerk(ctx)
    count=int(ctx.data.get('slots',24))
    ctx.db.execute(
        '''INSERT INTO film_cabinet(id,store_id,title,location,custodian,current_limit,created_at,notes)
           VALUES(?,?,?,?,?,?,?,?)''',
        (key,ctx.store_id,title,location,custodian,count,ctx.now,ctx.data.get('notes')))
    return describe(ctx,key)


@post('/film-boxes/<box>/revise')
def revise(ctx,box):
    row=cabinet(ctx,box,True)
    count=int(ctx.data.get('slots',row['current_limit']))
    last=ctx.value('SELECT max(box_slot) FROM film_volume WHERE box=?',(box,),0)
    if count<last:
        raise BusinessError('调整格数前请先挪出末端卷袋')
    for field in ('title','location','custodian','notes'):
        if field in ctx.data:
            row[field]=ctx.data[field]
    ctx.db.execute(
        'UPDATE film_cabinet SET title=?,location=?,custodian=?,current_limit=?,notes=? WHERE id=?',
        (row['title'],row['location'],row['custodian'],count,row['notes'],box))
    return describe(ctx,box)


@post('/film-boxes/<box>/close')
def shut(ctx,box):
    cabinet(ctx,box,True)
    if holdings(ctx,box):
        raise BusinessError('柜内尚有卷号，请先办理整柜移交')
    ctx.db.execute('UPDATE film_cabinet SET closed_at=? WHERE id=?',(ctx.now,box))
    return describe(ctx,box)


def place(ctx,row,action,box,slot,notes):
    key=row['id']
    move=ctx.serial('HS')
    ctx.db.execute(
        '''INSERT INTO film_housing(id,volume,happened,action,before_box,before_slot,
              after_box,after_slot,custodian,notes) VALUES(?,?,?,?,?,?,?,?,?,?)''',
        (move,key,ctx.now,action,row['box'],row['box_slot'],box,slot,shelf.clerk(ctx),notes))
    state='shelved' if box else 'sealed'
    ctx.db.execute(
        'UPDATE film_volume SET box=?,box_slot=?,state=?,keeper=? WHERE id=?',
        (box,slot,state,shelf.clerk(ctx),key))
    shelf.log(ctx,key,action,row['state'],state,move,notes)
    return move


def destination(ctx,row,box,slot=None):
    target=describe(ctx,box)
    if target['closed_at']:
        raise BusinessError('资料柜已停用')
    if target['store_id']!=row['branch']:
        raise BusinessError('原件应移交本店保管，异店可登记副联')
    free=target['positions']
    if not slot:
        if not free:
            raise BusinessError('没有可用柜格')
        return free[0]
    number=int(slot)
    if number not in free:
        raise BusinessError('该格未编入柜内或已安排其他卷袋')
    return number


@post('/films/<key>/file')
def put(ctx,key):
    box,=ctx.fields('box')
    volume=shelf.volume(ctx,key,'shelved','sealed')
    memo=ctx.data.get('memo')
    target=destination(ctx,volume,box,ctx.data.get('slot'))
    place(ctx,volume,'transfer' if volume['box'] else 'store',box,target,memo)
    return shelf.detail(ctx,key)


@post('/films/<key>/remove')
def unshelve(ctx,key):
    memo,=ctx.fields('memo')
    row=shelf.volume(ctx,key,'shelved')
    place(ctx,row,'unfile',None,None,memo)
    return shelf.detail(ctx,key)


@post('/film-boxes/<box>/transfer')
def relocate(ctx,box):
    dest,memo=ctx.fields('destination','memo')
    origin=describe(ctx,box)
    order=ctx.data.get('volumes') or [r['id'] for r in origin['items']]
    slots=ctx.data.get('slots',{})
    sent=[]
    if box==dest:
        raise BusinessError('整批移交需选择另一资料柜')
    for key in order:
        row=shelf.volume(ctx,key,'shelved')
        if row['box']!=box:
            raise BusinessError('移交清单与实存位置不一致')
        free=destination(ctx,row,dest,slots.get(key))
        ticket=place(ctx,row,'transfer',dest,free,memo)
        sent.append(dict(volume=key,from_slot=row['box_slot'],to_slot=free,ticket=ticket))
    return dict(items=sent,origin=describe(ctx,box),destination=describe(ctx,dest))


@get('/films/<key>/custody')
def trail(ctx,key):
    volume=shelf.volume(ctx,key)
    places=ctx.rows(
        '''SELECT h.*,b.location AS from_room,b.title AS source,d.location AS to_room,d.title AS destination
           FROM film_housing h LEFT JOIN film_cabinet b ON h.before_box=b.id
           LEFT JOIN film_cabinet d ON h.after_box=d.id
           WHERE h.volume=? ORDER BY happened DESC,h.id DESC''',(key,))
    tickets=ctx.rows('SELECT * FROM film_leave WHERE volume=? ORDER BY left_at DESC,id DESC',(key,))
    blocked=ctx.rows('SELECT * FROM film_hold WHERE volume=? ORDER BY raised DESC,id DESC',(key,))
    return dict(volume=key,box=cabinet(ctx,volume['box']) if volume['box'] else None,
                slot=volume['box_slot'],state=volume['state'],hold_until=volume['hold_until'],
                custody=places,tickets=tickets,holds=blocked)

@get('/film-leaves')
def leaves(ctx):
    sql="""SELECT t.*,f.label,f.branch,f.box,f.box_slot,b.title AS box_name,b.location,
                  CAST(julianday(coalesce(substr(t.returned,1,10),?))-julianday(t.due) AS INTEGER) AS days_due
           FROM film_leave t JOIN film_volume f ON t.volume=f.id
           LEFT JOIN film_cabinet b ON b.id=f.box WHERE 1=1"""
    params=[ctx.today]
    if not ctx.data.get('network'):
        sql+=' AND f.branch=?'
        params.append(ctx.store_id)
    for name in ('borrower','receiving','volume','authorized_by'):
        if ctx.data.get(name):
            sql+=' AND t.'+name+'=?'
            params.append(ctx.data[name])
    if ctx.data.get('outstanding') or ctx.data.get('overdue'):
        sql+=' AND t.returned IS NULL'
    if ctx.data.get('overdue'):
        sql+=' AND t.due<?'
        params.append(ctx.today)
    return ctx.page(sql,params,order='t.returned IS NULL DESC,t.due,t.left_at')


@post('/films/<key>/lend')
def lend(ctx,key):
    borrower,purpose,due=ctx.fields('borrower','purpose','due')
    volume=shelf.volume(ctx,key,'shelved')
    ticket=ctx.serial('LD')
    ctx.db.execute(
        '''INSERT INTO film_leave(id,volume,authorized_by,borrower,receiving,purpose,left_at,due)
           VALUES(?,?,?,?,?,?,?,?)''',
        (ticket,key,shelf.clerk(ctx),borrower,ctx.data.get('receiving'),purpose,ctx.now,due))
    ctx.db.execute("UPDATE film_volume SET state='out' WHERE id=?",(key,))
    shelf.log(ctx,key,'lend',volume['state'],'out',ticket,borrower+' / '+purpose)
    return ctx.one('SELECT * FROM film_leave WHERE id=?',(ticket,))


@post('/film-leaves/<ticket>/extend')
def prolong(ctx,ticket):
    due,memo=ctx.fields('due','memo')
    record=ctx.one('SELECT * FROM film_leave WHERE id=? AND returned IS NULL',(ticket,),missing='当前没有这笔在借记录')
    ctx.db.execute('UPDATE film_leave SET due=? WHERE id=?',(due,ticket))
    shelf.log(ctx,record['volume'],'extend',reference=ticket,notes=due+' '+memo)
    return ctx.one('SELECT * FROM film_leave WHERE id=?',(ticket,))


@post('/film-leaves/<ticket>/return')
def returned(ctx,ticket):
    record=ctx.one('SELECT * FROM film_leave WHERE id=? AND returned IS NULL',(ticket,),missing='当前没有这笔在借记录')
    key=record['volume']
    volume=shelf.volume(ctx,key,'out')
    comment=ctx.data.get('comments')
    condition=ctx.data.get('condition','完好')
    ctx.db.execute(
        'UPDATE film_leave SET returned=?,checked_in=?,condition=?,comments=? WHERE id=?',
        (ctx.now,shelf.clerk(ctx),condition,comment,ticket))
    ctx.db.execute(
        "UPDATE film_volume SET state='shelved',keeper=? WHERE id=?",(shelf.clerk(ctx),key))
    shelf.log(ctx,key,'return',volume['state'],'shelved',ticket,condition)
    return trail(ctx,key)


@post('/films/<key>/hold')
def retain(ctx,key):
    reason,=ctx.fields('reason')
    until=ctx.data.get('until')
    row=shelf.volume(ctx,key,'sealed','shelved','out')
    number=ctx.serial('FA')
    ctx.db.execute(
        '''INSERT INTO film_hold(id,volume,docket,raised,issued_by,reason,prior,extended_to)
           VALUES(?,?,?,?,?,?,?,?)''',
        (number,key,ctx.data.get('docket'),ctx.now,shelf.clerk(ctx),reason,row['hold_until'],until))
    if until and until>(row['hold_until'] or ''):
        ctx.db.execute('UPDATE film_volume SET hold_until=? WHERE id=?',(until,key))
    shelf.log(ctx,key,'retain',reference=number,notes=reason)
    return trail(ctx,key)


@post('/film-holds/<number>/release')
def release(ctx,number):
    memo,=ctx.fields('memo')
    row=ctx.one('SELECT * FROM film_hold WHERE id=? AND released IS NULL',(number,),missing='未见有效的封存通知')
    ctx.db.execute('UPDATE film_hold SET released=?,handler=?,resolution=? WHERE id=?',
                   (ctx.now,shelf.clerk(ctx),memo,number))
    ctx.db.execute('UPDATE film_volume SET hold_until=? WHERE id=?',(row['prior'],row['volume']))
    shelf.log(ctx,row['volume'],'release',reference=number,notes=memo)
    return trail(ctx,row['volume'])


@get('/film-retention')
def calendar(ctx):
    cutoff=ctx.data.get('date') or ctx.today
    sql="""
        SELECT f.id,f.label,f.start_date,f.end_date,f.purpose,f.box,f.box_slot,f.section,f.branch,
               f.hold_until,f.keeper,f.leaves,f.originals,f.state,
               b.title AS box_label,b.location,
               (SELECT count(*) FROM film_hold v WHERE v.volume=f.id AND v.released IS NULL
                AND (v.extended_to IS NULL OR v.extended_to>=?)) AS pending,
               (SELECT count(*) FROM film_request r WHERE r.volume=f.id
                AND r.status IN ('issued','requested')) AS reading,
               CAST(julianday(?) - julianday(f.hold_until) AS INTEGER) AS gap
          FROM film_volume f LEFT JOIN film_cabinet b ON f.box=b.id
         WHERE f.state IN ('sealed','shelved','out')
    """
    values=[cutoff,cutoff]
    if not ctx.data.get('network'):
        sql+=' AND f.branch=?'
        values.append(ctx.store_id)
    for name in ('box','section','keeper','purpose','branch'):
        if ctx.data.get(name):
            sql+=' AND f.'+name+'=?'
            values.append(ctx.data[name])
    if ctx.data.get('q'):
        sql+=' AND (f.label LIKE ? OR f.id LIKE ?)'
        values.extend(['%'+ctx.data['q']+'%']*2)
    sql="""SELECT d.*,CASE WHEN state='out' OR reading>0 THEN 'in_use'
                  WHEN pending>0 THEN 'reserved' WHEN gap>0 THEN 'review'
                  WHEN gap IS NULL THEN 'indefinite' ELSE 'retained' END AS disposition
           FROM ("""+sql+') d'
    result=ctx.rows('SELECT disposition,count(*) AS items,sum(leaves) AS leaves,sum(originals) AS originals FROM ('+
                    sql+') GROUP BY disposition',values)
    if ctx.data.get('disposition'):
        sql+=' WHERE disposition=?'
        values.append(ctx.data['disposition'])
    return dict(ctx.page(sql,values,order='gap DESC,id'),summary=result,date=cutoff)
