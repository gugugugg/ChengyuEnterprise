"""门店区域专线装袋、寄送和回执核销。"""

from collections import Counter
import json

from infrastructure.runtime import BusinessError,encode
from infrastructure.transport import get,post
from services.handoff import registry,capture


def select(ctx,key,group):
    sql="SELECT seq FROM handoff_notice WHERE run_id=? AND book=? AND state='waiting'"
    values=[key,group]
    for name in ('kind','day','batch'):
        if ctx.data.get(name):
            sql+=' AND '+name+'=?'
            values.append(ctx.data[name])
    if ctx.data.get('numbers'):
        sql+=' AND seq IN (SELECT value FROM json_each(?))'
        values.append(encode(ctx.data['numbers']))
    sql+=' ORDER BY seq'
    if ctx.data.get('entries'):
        sql+=' LIMIT ?'
        values.append(int(ctx.data['entries']))
    return [r[0] for r in ctx.db.execute(sql,values)]


def seal(ctx,key,group,positions,kind='regular',origin=None):
    packet=ctx.serial('HD')
    ctx.db.execute(
        """INSERT INTO handoff_dispatch(id,run_id,book,kind,origin,state,actor,created,entries,
           low_mark,high_mark,explanation) VALUES(?,?,?,?,?,'prepared',?,?,?,?,?,?)""",
        (packet,key,group,kind,origin,registry.clerk(ctx),ctx.now,len(positions),
         min(positions),max(positions),ctx.data.get('memo')))
    ctx.db.executemany('INSERT INTO handoff_contents VALUES(?,?,?)',
                       ((packet,n,pos) for n,pos in enumerate(positions,1)))
    if kind!='replacement':
        ctx.db.execute(
            """UPDATE handoff_notice SET packet=?,state='packed' WHERE run_id=? AND
               seq IN (SELECT seq FROM handoff_contents WHERE packet=?)""",(packet,key,packet))
    registry.log(ctx,key,'prepare','装袋%d张'%len(positions),group,reference=packet)
    return packet


def options(ctx,key):
    header=registry.run(ctx,key)
    registry.business(header,'open','parallel','central')
    return [r for r in registry.groups(ctx,key) if r['state']=='open'
            and (not ctx.data.get('book') or r['book']==ctx.data['book'])]


@post('/handoffs/<key>/pack')
def pack(ctx,key):
    limit=int(ctx.data.get('size',400))
    if limit<1:
        raise BusinessError('请填写每袋容纳的记录数')
    packets=[]
    total=Counter()
    for item in options(ctx,key):
        group=item['book']
        selected=select(ctx,key,group)
        for first in range(0,len(selected),limit):
            members=selected[first:first+limit]
            packet=seal(ctx,key,group,members)
            total[group]+=len(members)
            packets.append(dict(document=packet,book=group,entries=len(members),
                                low_mark=min(members),high_mark=max(members)))
    return dict(run=key,count=sum(total.values()),books=dict(total),items=packets)


def cover(ctx,key):
    return ctx.one(
        '''SELECT p.* FROM handoff_dispatch p JOIN handoff h ON p.run_id=h.id
           WHERE p.id=? AND h.store_id=?''',(key,ctx.store_id),missing='本店未寄送这袋资料')


def contents(ctx,packet):
    values=ctx.rows(
        '''SELECT e.seq,e.kind,e.ref,e.day,e.occurred,e.payload FROM handoff_contents l
           JOIN handoff_dispatch p ON l.packet=p.id
           JOIN handoff_notice e ON e.run_id=p.run_id AND l.seq=e.seq
           WHERE l.packet=? ORDER BY l.line_no''',(packet,))
    for row in values:
        row['payload']=json.loads(row['payload'])
    return values


@get('/handoffs/<key>/packets')
def outgoing(ctx,key):
    registry.run(ctx,key)
    sql='SELECT * FROM handoff_dispatch WHERE run_id=?'
    args=[key]
    for field in ('book','state','kind','origin','receipt'):
        if ctx.data.get(field):
            sql+=' AND '+field+'=?'
            args.append(ctx.data[field])
    return ctx.page(sql,args,order='created DESC,id DESC')


@get('/pouches/<packet>')
def detail(ctx,packet):
    header=cover(ctx,packet)
    if header['reply']:
        header['reply']=json.loads(header['reply'])
    header['contents']=ctx.rows(
        '''SELECT l.line_no,e.seq,e.kind,e.ref,e.day,e.state,e.flag,e.reason,e.packet
           FROM handoff_contents l JOIN handoff_notice e ON e.run_id=? AND e.seq=l.seq
           WHERE l.packet=? ORDER BY l.line_no''',(header['run_id'],packet))
    header['proofs']=ctx.rows('SELECT * FROM handoff_receipt WHERE packet=?',(packet,))
    return header


@post('/pouches/<packet>/release')
def release(ctx,packet):
    header=cover(ctx,packet)
    if header['state']!='prepared':
        raise BusinessError('已寄出的资料请按重发或补交处理')
    ctx.db.execute("UPDATE handoff_notice SET packet=NULL,state='waiting' WHERE packet=?",(packet,))
    ctx.db.execute("UPDATE handoff_dispatch SET state='void' WHERE id=?",(packet,))
    registry.log(ctx,header['run_id'],'release',ctx.data.get('reason'),header['book'],reference=packet)
    return detail(ctx,packet)


@post('/pouches/<packet>/duplicate')
def replacement(ctx,packet):
    source=cover(ctx,packet)
    positions=[r[0] for r in ctx.db.execute(
        'SELECT seq FROM handoff_contents WHERE packet=? ORDER BY line_no',(packet,))]
    if ctx.data.get('numbers'):
        subset=set(ctx.data['numbers'])
        positions=[n for n in positions if n in subset]
    if not positions:
        raise BusinessError('请核对需补寄的传票序号')
    key=seal(ctx,source['run_id'],source['book'],positions,'replacement',packet)
    return detail(ctx,key)


def dispatch(ctx,header):
    packet=header['id']
    if header['state']=='void':
        raise BusinessError('封签已取消')
    entries=contents(ctx,packet)
    key=header['run_id']
    reply=registry.send(
        ctx,'receive',key,document=packet,entries=entries,book=header['book'],kind=header['kind'],
        created=header['created'],origin=header['origin'],note=header['explanation'],
        defer=ctx.data.get('defer',False))
    ctx.db.execute(
        """UPDATE handoff_dispatch SET attempts=attempts+1,sent=?,
           state=CASE WHEN confirmed IS NULL THEN 'sent' ELSE state END WHERE id=?""",
        (ctx.now,packet))
    ctx.db.execute(
        """UPDATE handoff_notice SET send_count=send_count+1,received=?,
           state=CASE WHEN confirmed IS NULL THEN 'received' ELSE state END
           WHERE run_id=? AND seq IN (SELECT seq FROM handoff_contents WHERE packet=?)""",
        (ctx.now,key,packet))
    if not header['sent']:
        ctx.db.execute('UPDATE handoff_book SET sent=sent+? WHERE id=? AND book=?',
                       (header['entries'],key,header['book']))
    registry.log(ctx,key,'send',reply['state'],header['book'],reference=packet)
    return reply


def confirm(ctx,header,reply):
    packet,key=header['id'],header['run_id']
    number=reply.get('reply')
    if not number or ctx.value('SELECT 1 FROM handoff_receipt WHERE receipt=?',(number,)):
        return False
    ctx.db.execute(
        '''INSERT INTO handoff_receipt(receipt,run_id,packet,accepted_at,posted,held,duplicates,message)
           VALUES(?,?,?,?,?,?,?,?)''',
        (number,key,packet,ctx.now,reply['n_posted'],reply['n_held'],reply['n_duplicates'],encode(reply)))
    ctx.db.execute('UPDATE handoff_dispatch SET state=?,receipt=?,confirmed=?,reply=? WHERE id=?',
                   (reply['state'],number,ctx.now,encode(reply),packet))
    ctx.db.execute(
        """UPDATE handoff_notice SET state='posted',confirmed=?,flag=NULL,reason=NULL WHERE run_id=?
           AND seq IN (SELECT seq FROM handoff_contents WHERE packet=?)""",(ctx.now,key,packet))
    for entry in reply['differences']:
        ctx.db.execute(
            'UPDATE handoff_notice SET state=?,flag=?,reason=? WHERE run_id=? AND seq=?',
            (entry['state'],entry['flag'],entry['complaint'],key,entry['sequence_no']))
    ctx.db.execute(
        '''UPDATE handoff_book SET signed=signed+?,signed_through=max(signed_through,?),latest_receipt=?
           WHERE id=? AND book=?''',
        (reply['n_posted'],header['high_mark'],number,key,header['book']))
    registry.log(ctx,key,'ack','回执 '+number,header['book'],reference=packet)
    return True


def deliver(ctx,header):
    reply=dispatch(ctx,header)
    if not ctx.data.get('hold_receipt'):
        confirm(ctx,header,reply)
    return reply


@post('/pouches/<packet>/send')
def send(ctx,packet):
    header=cover(ctx,packet)
    reply=deliver(ctx,header)
    return dict(local=cover(ctx,packet),central=reply)


@post('/pouches/<packet>/post')
def record(ctx,packet):
    header=cover(ctx,packet)
    reply=registry.send(ctx,'post',header['run_id'],document=packet)
    if not ctx.data.get('hold_receipt'):
        confirm(ctx,header,reply)
    return reply


@post('/pouches/<packet>/ack')
def pickup(ctx,packet):
    header=cover(ctx,packet)
    reply=registry.send(ctx,'ack',header['run_id'],document=packet)
    saved=confirm(ctx,header,reply)
    return dict(updated=saved,local=cover(ctx,packet),central=reply)


@get('/pouches/<packet>/district')
def envelope(ctx,packet):
    header=cover(ctx,packet)
    return registry.send(ctx,'envelope',header['run_id'],document=packet)


@post('/handoffs/<key>/dispatch')
def dispatch_all(ctx,key):
    ready=options(ctx,key)
    groups=[r['book'] for r in ready]
    queue=ctx.rows(
        """SELECT * FROM handoff_dispatch WHERE run_id=? AND state='prepared' ORDER BY created,id""",(key,))
    if ctx.data.get('reverse'):
        queue.reverse()
    results=[]
    for row in queue:
        if row['book'] not in groups:
            continue
        reply=deliver(ctx,row)
        results.append({k:reply[k] for k in ('document','reply','book','state','n_posted','n_held',
                                             'n_duplicates','n_received')})
    return dict(run=key,items=results,count=sum(r['n_received'] for r in results),
                posted=sum(r['n_posted'] for r in results),held=sum(r['n_held'] for r in results))


@post('/handoffs/<key>/confirm')
def check_all(ctx,key):
    registry.run(ctx,key)
    pending=ctx.rows(
        """SELECT * FROM handoff_dispatch WHERE run_id=? AND state='sent' ORDER BY created,id""",(key,))
    waiting=[]
    entries=[]
    for row in pending:
        if ctx.data.get('book') and ctx.data['book']!=row['book']:
            continue
        route='post' if ctx.data.get('post') else 'ack'
        reply=registry.send(ctx,route,key,document=row['id'])
        if confirm(ctx,row,reply):
            entries.append(reply['reply'])
        else:
            waiting.append(row['id'])
    return dict(run=key,receipts=entries,waiting=waiting,count=len(entries))


@post('/handoffs/<key>/run')
def cycle(ctx,key):
    incoming=capture.collect(ctx,key)
    pending=pack(ctx,key)
    sent=dispatch_all(ctx,key)
    proof=None
    if not ctx.data.get('hold_receipt') and not ctx.data.get('defer'):
        proof=check_all(ctx,key)
    return dict(run=key,collected=incoming['count'],prepared=pending['count'],packets=len(pending['items']),
                sent=sent['count'],posted=sent['posted'],held=sent['held'],receipts=proof)


def scheduled(ctx):
    key,=ctx.fields('run')
    result=cycle(ctx,key)
    result['count']=result['sent']
    return result


def scheduled_confirm(ctx):
    key,=ctx.fields('run')
    return check_all(ctx,key)
