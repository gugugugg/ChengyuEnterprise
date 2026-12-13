"""柜台交接目录和分卷到件清单。"""

from base64 import b64decode,b64encode
from collections import Counter,defaultdict
import json

from infrastructure.runtime import BusinessError, encode
from infrastructure.transport import get, post
from integrations.legacy.depstore.folder import Folder, compile_folder
from . import daily, exchange, office


HEADER = '''id,store_id,reference,machine,source_date,direction,arrived,status,sheets,
            positions,net,operator,instructions,length(payload) AS bytes'''


def create(ctx, key, folder, action, contents, net, status):
    card = folder.list()
    ctx.db.execute(
        '''INSERT INTO mall.mall_package(id,store_id,reference,machine,source_date,direction,
           arrived,status,sheets,positions,net,operator,instructions,payload)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
        (key,ctx.store_id,card['reference'],card['machine'],card['day'],action,ctx.now,status,
         card['items'],card['records'],net,office.clerk(ctx),ctx.data.get('memo'),folder.data))
    for record in contents:
        ctx.db.execute(
            '''INSERT INTO mall.mall_component(id,volume,slot,reference,prior,generation,action,
               station,state,printed,arrival,notes) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)''',
            (ctx.serial('MPC'),key,record['sequence'],record['ref'],record.get('original'),
             record.get('revision',1),record['step'],record['station'],record['state'],
             record.get('printed'),record.get('arrival'),record.get('reason')))
    office.log(ctx,'volume',key,action,'专柜移交 '+card['reference'],
               body={'sheets':card['items'],'positions':card['records'],'amount':net})


def content(ctx, key):
    data = ctx.value('SELECT payload FROM mall.mall_package WHERE id=? AND store_id=?',(key,ctx.store_id))
    if not data:
        raise BusinessError('没有该卷交接资料')
    return data


@get('/mall/packages')
def index(ctx):
    query = 'SELECT '+HEADER+' FROM mall.mall_package WHERE store_id=?'
    args = [ctx.store_id]
    for k in ('direction','reference','machine','source_date','operator','status'):
        if ctx.data.get(k):
            query += ' AND '+k+'=?'
            args.append(ctx.data[k])
    return ctx.page(query,args,order='arrived DESC,id DESC')


@get('/mall/packages/<key>')
def list_receipts(ctx, key):
    header = ctx.one(
        'SELECT '+HEADER+' FROM mall.mall_package WHERE id=?',(key,),missing='没有该卷交接资料')
    records = ctx.rows(
        '''SELECT c.*,a.status AS receiving,a.folio AS internal,a.business_date AS trading_day,
                  f.status AS approved,f.creator AS handler
           FROM mall.mall_component c LEFT JOIN mall.mall_arrival a ON a.id=c.arrival
           LEFT JOIN mall.mall_folio f ON a.folio=f.id WHERE c.volume=? ORDER BY c.slot''',(key,))
    states = Counter()
    for record in records:
        states[record['approved'] or record['receiving'] or record['state']] += 1
    return {**header,'items':records,'states':dict(states)}


@get('/mall/packages/<key>/download')
def download(ctx, key):
    record = list_receipts(ctx,key)
    return {'name':record['reference']+'.dpb','bytes':record['bytes'],
            'content':b64encode(content(ctx,key)).decode('ascii')}


@get('/mall/packages/<key>/contents')
def details(ctx, key):
    raw = content(ctx,key)
    records = Folder.open(raw).unpack(originals=bool(ctx.data.get('text')))
    return records


def directory(ctx, entries):
    for row in entries:
        if isinstance(row,str):
            row = {'folio':row}
        step = row.get('step','post')
        base = row.get('folio')
        item = {'station':row.get('station','counter'),'step':step}
        if step!='void':
            metadata = daily.header(ctx,base)
            item.update(
                source=daily.raw(ctx,base).decode('gb18030'),revision=row.get('revision',metadata['cycle']),
                original=row.get('original') or metadata['original'] or '',
                ref=row.get('reference') or base)
        else:
            item.update(ref=row['reference'],original=row['original'],revision=row.get('revision',1))
        if 'status' in row:
            item['status'] = row['status']
        yield item


@post('/mall/packages')
def dispatch(ctx):
    materials, = ctx.fields('folios')
    number = ctx.serial('MPK')
    reference = ctx.data.get('reference',number)
    machine = ctx.data.get('machine') or ctx.store_id
    stamp = ctx.data.get('date') or ctx.today
    docs = list(directory(ctx,materials))
    reply = compile_folder(machine,reference,stamp,docs)
    archive = Folder.open(b64decode(reply['data']))
    review = archive.unpack()
    rows = []
    for record,raw in zip(reply['index'],materials):
        rows.append({**record,'printed':raw if isinstance(raw,str) else raw.get('folio')})
    create(ctx,number,archive,'dispatch',rows,review['control'].get('net',0),'ready')
    return list_receipts(ctx,number)


@post('/mall/packages/read')
def inspect(ctx):
    body, = ctx.fields('content')
    folder = Folder.open(b64decode(body))
    return folder.unpack(originals=bool(ctx.data.get('text')))


def previous(ctx, reference, machine):
    return ctx.one(
        """SELECT id,folio,status FROM mall.mall_arrival WHERE store_id=? AND machine=?
           AND reference=? AND status='received' ORDER BY arrived DESC LIMIT 1""",
        (ctx.store_id,machine,reference))


def intake(ctx, number, machine, data):
    articles = []
    needed = {}
    for component in data['documents']:
        outline = {
            k:component[k] for k in ('ref','original','sequence','step','revision','station','state')
        }
        if component['state']!='ready':
            outline['reason'] = '待发送方复核'
        elif component['step']=='void':
            old = previous(ctx,component['original'],machine)
            if old:
                outline.update(state='request_cancel',arrival=old['id'],printed=old['folio'])
            else:
                outline.update(state='unresolved',reason='找不到原签收单')
        else:
            if component.get('original'):
                original = previous(ctx,component['original'],machine)
                if original:
                    outline['printed'] = original['folio']
                else:
                    outline['reason'] = '需原签收联'
            stamp = component['business_day']
            if stamp not in needed:
                needed[stamp] = daily.plan(ctx,stamp,{})
            name = component['ref']+'.dps'
            raw = component['text'].encode('gb18030')
            linked = exchange.append(ctx,machine,component['ref'],name,raw,number,needed[stamp])
            outline.update(arrival=linked['id'],state='duplicate' if linked['repeat'] else 'review')
        articles.append(outline)
    for bad in data['review']:
        articles.append({**bad,'state':'damaged'})
    return articles


@post('/mall/packages/receive')
def receive(ctx):
    body, = ctx.fields('content')
    folder = Folder.open(b64decode(body))
    records = folder.unpack(originals=True)
    number = ctx.serial('MPK')
    rows = intake(ctx,number,records['machine'],records)
    create(ctx,number,folder,'arrival',rows,records['control'].get('net',0),'received')
    return list_receipts(ctx,number)


@post('/mall/packages/<key>/acknowledge')
def confirm(ctx, key):
    volume = list_receipts(ctx,key)
    if volume['direction']!='arrival':
        raise BusinessError('只能为收件卷册开具回执')
    checks = []
    for row in volume['items']:
        issue = None
        if row['state'] in ('pending','rejected','damaged','unresolved','request_cancel'):
            issue = row['notes'] or row['state']
        if row['receiving']=='review':
            issue = '尚未核收'
        if row['approved']=='pending':
            issue = '待联营会计复核'
        checks.append({
            'reference':row['reference'],'seq':row['slot'],'received':row['arrival'],
            'decision':row['receiving'] or row['state'],'folio':row['internal'],'note':issue
        })
    status = 'partial' if any(r['note'] for r in checks) else 'closed'
    ctx.db.execute('UPDATE mall.mall_package SET status=? WHERE id=?',(status,key))
    office.log(ctx,'volume',key,'signed','交接卷回执',body=checks)
    return {
        'reference':volume['reference'],'machine':volume['machine'],'day':ctx.today,'status':status,
        'operator':office.clerk(ctx),'arrived':volume['arrived'],'reply':checks
    }


@post('/mall/components/<ref>/review')
def cancellation(ctx, ref):
    from . import closing
    row = ctx.one('SELECT * FROM mall.mall_component WHERE id=?',(ref,),missing='没有该卷内件')
    if row['state']!='request_cancel':
        raise BusinessError('仅处理已找到原件的作废通知')
    decision,reason = ctx.fields('decision','reason')
    if decision=='approve':
        if row['printed']:
            closing.withdraw(ctx,row['printed'],ctx.today,'withdrawn',reason)
        state = 'cancelled'
    else:
        state = 'declined'
    ctx.db.execute('UPDATE mall.mall_component SET state=?,notes=? WHERE id=?',(state,reason,ref))
    office.log(ctx,'volume',row['volume'],state,reason,body={'reference':ref})
    return list_receipts(ctx,row['volume'])
