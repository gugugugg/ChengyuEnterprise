"""夹条排发和柜上回条。机房可在下发键上选暂留回条，待巡签后再收。"""

from collections import Counter
import json

from foundation import rail_port as driver
from infrastructure.runtime import BusinessError, encode
from infrastructure.transport import get,post
from services.merchandise.baskets import codes

from . import rack,orders


def receivers(ctx,box):
    return {r['address']:r for r in rack.sockets(ctx,box['code'],idle=True)}


def configure(box,data):
    return driver.Panel(
        channel=box['channel'],bundle=int(data.get('bundle') or box['bundle']),workers=box['workers'],
        trace=bool(data.get('trace',box['trace'])),palette=box['palette'],
    )


def take(ctx,doc,options):
    all_rows=doc['items']
    positions={int(s) for s in codes(options.get('positions'))}
    if positions:
        return [r for r in all_rows if r['position'] in positions]
    return [r for r in all_rows if r['outcome'] in ('open','failed','waiting','cancelled')]


def unpack(row):
    for key in ('device','notice'):
        row[key]=json.loads(row[key])
    return row


@get('/rail/cycles')
def cycles(ctx):
    sql='SELECT * FROM till.rail_cycle WHERE 1=1'
    args=[]
    for field in ('panel','booklet','status','operator','mode'):
        if ctx.data.get(field):
            sql+=' AND '+field+'=?'
            args.append(ctx.data[field])
    return ctx.page(sql,args,order='started DESC,id DESC',convert=summary)


def summary(row):
    row['route']=json.loads(row['route'])
    if row['stats']:
        row['stats']=json.loads(row['stats'])
    return row


def cycle(ctx,key):
    return summary(ctx.one('SELECT * FROM till.rail_cycle WHERE id=?',(key,),missing='未查到下发批次'))


@get('/rail/cycles/<key>')
def one(ctx,key):
    head=cycle(ctx,key)
    head['rows']=[unpack(r) for r in ctx.rows(
        'SELECT * FROM till.rail_reply WHERE cycle=? ORDER BY ordinal',(key,))]
    head['states']=dict(Counter(r['state'] for r in head['rows']))
    return head


@get('/rail/replies')
def inbox(ctx):
    sql='SELECT * FROM till.rail_reply WHERE 1=1'
    args=[]
    if ctx.data.get('due'):
        sql+=" AND state IN ('waiting','posted')"
    for field in ('panel','cycle','booklet','address','sku','state'):
        if ctx.data.get(field):
            sql+=' AND '+field+'=?'
            args.append(ctx.data[field])
    return ctx.page(sql,args,order='issued DESC,cycle DESC,ordinal',convert=unpack)


def receipt(ctx,number):
    return unpack(ctx.one('SELECT * FROM till.rail_reply WHERE ticket=?',(number,),missing='未发此签'))


def scene(ctx,row,state,note,finished):
    day=ctx.now if finished else None
    signed=rack.clerk(ctx) if finished else None
    ctx.db.execute(
        'UPDATE till.rail_reply SET state=?,arrived=?,signature=?,memo=? WHERE ticket=?',
        (state,day,signed,note,row['ticket']))
    ctx.db.execute(
        '''UPDATE till.rail_letter SET outcome=?,instruction=?,last_memo=?,film=?
           WHERE booklet=? AND position=?''',
        (state,row['ticket'],note,encode(row['device']) if state=='written' else None,
         row['booklet'],row['place']))
    rack.motion(ctx,row['panel'],state,address=row['address'],document=row['ticket'],memo=note)


def update(ctx,box,row):
    address=row['address']
    board=box['code']
    image=row['device']
    if not ctx.value('SELECT active FROM till.rail_socket WHERE panel=? AND address=?',(board,address)):
        scene(ctx,row,'failed','签位不存在或已拔除',True)
        return 'failed'
    if image['visible']:
        ctx.db.execute(
            '''INSERT OR REPLACE INTO till.rail_image(panel,address,revision,article,amount,alternate,
               title,image,packet,batch,ticket,seen) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)''',
            (board,address,image['printing'],image['sku'],image['price'],image['alternate'],
             image['title'],encode(image),row['booklet'],row['cycle'],row['ticket'],ctx.now))
    else:
        ctx.db.execute('DELETE FROM till.rail_image WHERE panel=? AND address=?',(board,address))
    scene(ctx,row,'written','机上写入',True)
    return 'written'


def finish(ctx,key):
    current=cycle(ctx,key)
    states={r['state']:r['n'] for r in ctx.rows(
        'SELECT state,count(*) AS n FROM till.rail_reply WHERE cycle=? GROUP BY state',(key,))}
    outstanding=states.get('waiting',0)+states.get('posted',0)
    written=states.get('written',0)
    failed=current['total']-outstanding-written
    stage='active' if outstanding else 'returned' if failed else 'completed'
    ctx.db.execute(
        'UPDATE till.rail_cycle SET sent=?,held=?,failed=?,status=?,ended=? WHERE id=?',
        (written,outstanding,failed,stage,None if outstanding else ctx.now,key))
    refresh(ctx,current['booklet'])


def refresh(ctx,document):
    doc=orders.header(ctx,document)
    result=Counter(r['outcome'] for r in ctx.rows(
        'SELECT outcome FROM till.rail_letter WHERE booklet=?',(document,)))
    if result['written']==doc['pieces']:
        status='completed'
    elif result['posted']+result['waiting']>0:
        status='on_air'
    elif result['written']==0 and result['cancelled']==doc['pieces']:
        status='withdrawn'
    else:
        status='partial'
    ctx.db.execute(
        'UPDATE till.rail_order SET status=?,finished=?,successes=?,exceptions=?,updated=? WHERE id=?',
        (status,ctx.now if status=='completed' else None,result['written'],result['failed'],ctx.now,document))


def issue(ctx,document,data):
    doc=orders.record(ctx,document)
    if doc['status'] not in ('approved','on_air','partial','withdrawn'):
        raise BusinessError('请核实编版审批及传送状态')
    panel=doc['panel']
    box=rack.panel(ctx,panel)
    participants=receivers(ctx,box)
    selected=take(ctx,doc,data)
    if not selected:
        raise BusinessError('没有选中待下发的签位')
    controls=configure(box,data)
    stamp=data.get('day') or doc['day']
    run=ctx.serial('SND')
    n=ctx.value('SELECT count(*) FROM till.rail_cycle WHERE booklet=?',(document,))+1
    mode='receipt' if data.get('hold') or box['signoff'] else 'direct'
    ctx.db.execute(
        """INSERT INTO till.rail_cycle(id,panel,booklet,started,operator,mode,route,total,status,sequence,memo)
           VALUES(?,?,?,?,?,?,?,?,'active',?,?)""",
        (run,panel,document,ctx.now,rack.clerk(ctx),mode,encode(vars(controls)),len(selected),n,data.get('memo')))
    if not doc['started']:
        ctx.db.execute('UPDATE till.rail_order SET started=? WHERE id=?',(ctx.now,document))
    jobs=[]
    for letter in selected:
        port=participants.get(letter['address'])
        weak=port and port['voltage']<box['battery']
        jobs.append(dict(letter['desired'],memory=bool(weak or not box['connected'])))
    held={int(addr) for addr in codes(data.get('defer'))}
    log=[]
    result=driver.write(jobs,stamp,controls,log.append)
    ctx.db.execute('UPDATE till.rail_cycle SET stats=? WHERE id=?',(encode(result['meter']),run))
    ctx.db.execute('UPDATE till.rail_panel SET busy=busy+? WHERE code=?',(result['meter']['ribbon'],panel))
    # 电台实到序号和编排顺序分列，交接簿按编排序号查。
    for incoming,entry in enumerate(log,1):
        link=entry['source']
        original=selected[link-1]
        ticket='%s.%03d'%(run,link)
        target=entry['address']
        image=entry['image']
        ctx.db.execute(
            """INSERT INTO till.rail_reply(ticket,cycle,booklet,panel,address,place,ordinal,page,coming,slot,
               printer,sku,notice,device,state,issued)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,'open',?)""",
            (ticket,run,document,panel,target,original['position'],link,entry['page'],incoming,entry['row'],
             entry['channel'],original['sku'],encode({k:v for k,v in entry.items() if k!='image'}),encode(image),ctx.now))
        row=receipt(ctx,ticket)
        if entry['state']=='waiting':
            scene(ctx,row,'waiting','控制盒脱机' if not box['connected'] else '电池待换',False)
        elif entry['state']!='written':
            scene(ctx,row,'failed','排字未完成',True)
        elif mode=='receipt' or target in held:
            scene(ctx,row,'posted','回条暂留',False)
        else:
            update(ctx,box,row)
    finish(ctx,run)
    rack.motion(ctx,panel,'broadcast',document=run,memo=doc['title'],new=result['meter'])
    return one(ctx,run)


@post('/rail/orders/<key>/send')
def dispatch(ctx,key):
    return issue(ctx,key,ctx.data)


def pending(ctx,key):
    addresses={int(s) for s in codes(ctx.data.get('addresses'))}
    rows=one(ctx,key)['rows']
    for row in rows:
        if row['state'] in ('waiting','posted') and (not addresses or row['address'] in addresses):
            yield row


@post('/rail/cycles/<key>/confirm')
def acquire(ctx,key):
    head=cycle(ctx,key)
    box=rack.panel(ctx,head['panel'])
    enabled=receivers(ctx,box)
    for row in pending(ctx,key):
        port=enabled.get(row['address'])
        if row['state']=='waiting' and (not box['connected'] or port and port['voltage']<box['battery']):
            continue
        update(ctx,box,row)
    finish(ctx,key)
    return one(ctx,key)


@post('/rail/cycles/<key>/stop')
def withdraw(ctx,key):
    reason,=ctx.fields('reason')
    for row in pending(ctx,key):
        scene(ctx,row,'cancelled',reason,True)
    finish(ctx,key)
    return one(ctx,key)


@post('/rail/panels/<code>/collect')
def collect(ctx,code):
    candidates=ctx.rows(
        "SELECT id FROM till.rail_cycle WHERE panel=? AND status='active' ORDER BY started,id",(code,))
    replies=[acquire(ctx,r['id']) for r in candidates]
    return {
        'panel':code,'cycles':len(candidates),'sent':sum(r['sent'] for r in replies),
        'held':sum(r['held'] for r in replies),'failed':sum(r['failed'] for r in replies),
        'active':[r['id'] for r in replies if r['held']],
    }


@post('/rail/panels/<code>/reset')
def restart(ctx,code):
    old=rack.panel(ctx,code)
    ctx.db.execute('UPDATE till.rail_panel SET busy=0,connected=1,updated=? WHERE code=?',(ctx.now,code))
    rack.motion(ctx,code,'reset',memo=ctx.data.get('reason'),old=old['busy'],new=0)
    return rack.details(ctx,code)
