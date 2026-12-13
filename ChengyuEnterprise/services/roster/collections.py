"""班长台取带。原始时印、工牌归属和主管认领分栏交接。"""

import base64
from collections import Counter
from datetime import datetime
import json

from infrastructure.runtime import BusinessError,encode
from infrastructure.transport import get,post
from integrations.legacy.kq4 import dock,reel
from services.merchandise.baskets import codes
from . import clocking,people,readers


def journal(ctx, key, kind, message, line=None, device=None):
    ctx.db.execute(
        """INSERT INTO punch_witness(collection,line,device,stamp,operator,kind,detail)
           VALUES(?,?,?,?,?,?,?)""",(key,line,device,ctx.now,readers.clerk(ctx),kind,message))


def source(ctx,key):
    return ctx.one(
        'SELECT * FROM punch_collection WHERE id=?',(key,),missing='没有该交接单')


def draft(ctx,key):
    doc=source(ctx,key)
    if doc['state']!='draft':
        raise BusinessError('该交接单已经签收或退回')
    return doc


def identifier(ctx,clock):
    return ctx.store_id+'/'+clock


def receipt(ctx,clock,number):
    return ctx.one(
        """SELECT * FROM clock_record WHERE channel=? AND token=? AND effective=1""",
        (identifier(ctx,clock),number))


def ticket(entry):
    return '%03d.%04d'%(entry['reel'],entry['seq'])


def labor(ctx,staff,moment,event):
    return clocking.find(ctx,staff,moment[:10],moment,event)


def employee(ctx,entry):
    card=readers.valid(ctx,entry['badge'],ctx.today)
    if not card:
        return {'staff':None,'credential':None,'duty':None,'state':'unknown'}
    duty=labor(ctx,card['staff'],entry['at'],entry['event'])
    return {'staff':card['staff'],'credential':card['id'],'duty':duty,'state':'matched'}


def inspect(ctx,entry):
    result=employee(ctx,entry)
    number=ticket(entry)
    recorded=receipt(ctx,entry['device'],number)
    if recorded:
        result.update(staff=recorded['staff'],state='repeat',duty=recorded['duty'])
    return {
        **entry,**result,'token':number,'local':entry['at'],
        'record':recorded['id'] if recorded else None,'explanation':None,'approved_by':None,
    }


def density(rows):
    kinds=Counter(r['state'] for r in rows)
    return {
        'total':len(rows),'matched':kinds['matched']+kinds['manual'],
        'unassigned':kinds['unknown'],'repeats':kinds['repeat'],'posted':kinds['posted'],
    }


def select(ctx):
    if ctx.data.get('content'):
        return [ctx.fields('code')[0]]
    choices=codes(ctx.data.get('readers') or ctx.data.get('code'))
    if not choices:
        choices=[row['code'] for row in readers.all_readers(ctx)['items'] if row['enabled']]
    return choices


def inspect_all(ctx):
    cards=select(ctx)
    files=[]
    for code in cards:
        device=readers.reader(ctx,code)
        if ctx.data.get('content'):
            data=base64.b64decode(ctx.data['content'])
        else:
            data=readers.produce(ctx,device,ctx.data)
        if data:
            files.append((device,data))
    mode='file' if ctx.data.get('content') else ctx.data.get('origin','cartridge')
    detailed=bool(ctx.data.get('detailed'))
    try:
        reports,log=dock.read_all(files,serial=mode=='serial',detailed=detailed)
    except (ValueError,KeyError) as exc:
        raise BusinessError('读带时请核对卡钟型号和记录页。'+str(exc)) from exc
    rows=[]
    pages=[]
    for part in reports:
        code=part['code']
        rows.extend(inspect(ctx,r) for r in part['rows'])
        pages.append({
            'device':code,'revision':part['revision'],'pages':part['pages'],'scanned':part['scanned'],
            'events':len(part['rows']),'repeated':len(part['repeats']),
            'summary':[r for r in log if r['reader']==code],
        })
    for n,row in enumerate(rows,1):
        row['line']=n
    totals=density(rows)
    received=sum(reel.open_band(part)['count'] for device,binary in files for part in reel.bands(binary))
    name=ctx.data.get('subject') or ctx.today+' 门岗收带'
    return {
        'store_id':ctx.store_id,'operator':readers.clerk(ctx),'subject':name,'origin':mode,'detailed':detailed,
        'memo':ctx.data.get('memo'),'day':ctx.data.get('day') or ctx.today,'consoles':len(pages),
        'presented':received,'spools':pages,'items':rows,**totals,
    }, {r['code']:data for r,data in files}


@post('/roster/collections/preview')
def preview(ctx):
    report,_=inspect_all(ctx)
    return report


@get('/roster/collections')
def register(ctx):
    query='SELECT * FROM punch_collection WHERE store_id=?'
    args=[ctx.store_id]
    for k in ('origin','operator','state','day'):
        if ctx.data.get(k):
            query+=' AND '+k+'=?'
            args.append(ctx.data[k])
    if ctx.data.get('q'):
        query+=' AND (id LIKE ? OR subject LIKE ?)'
        args+=['%'+ctx.data['q']+'%']*2
    if ctx.data.get('device'):
        query+=' AND id IN (SELECT collection FROM punch_spool WHERE device=?)'
        args.append(ctx.data['device'])
    return ctx.page(query,args,order='opened DESC,id DESC')


def contents(ctx,key):
    return ctx.rows(
        """SELECT l.*,r.name FROM punch_line l LEFT JOIN roster r ON r.code=l.staff
           WHERE collection=? ORDER BY line""",(key,))


@get('/roster/collections/<key>')
def record(ctx,key):
    entry=source(ctx,key)
    entry['items']=contents(ctx,key)
    entry['spools']=ctx.rows(
        """SELECT device,revision,pages,scanned,events,repeated,source,summary,length(data) AS bytes
           FROM punch_spool WHERE collection=? ORDER BY device""",(key,))
    for item in entry['spools']:
        item['summary']=json.loads(item['summary'])
    entry['log']=ctx.rows('SELECT * FROM punch_witness WHERE collection=? ORDER BY id',(key,))
    return entry


def update(ctx,key):
    values=density(contents(ctx,key))
    ctx.db.execute(
        """UPDATE punch_collection SET matched=:matched,unassigned=:unassigned,
           repeats=:repeats,posted=:posted,total=:total WHERE id=:id""",{**values,'id':key})
    return values


def new_record(ctx,report,files):
    key=ctx.serial('KQ')
    ctx.db.execute(
        """INSERT INTO punch_collection(id,store_id,origin,day,opened,operator,state,subject,memo,
                   detailed,consoles,presented,total,repeats,matched,unassigned,posted)
           VALUES(:id,:store_id,:origin,:day,:opened,:operator,'draft',:subject,:memo,:detailed,
                  :consoles,:presented,:total,:repeats,:matched,:unassigned,:posted)""",
        {**report,'id':key,'opened':ctx.now})
    for spool in report['spools']:
        code=spool['device']
        ctx.db.execute(
            """INSERT INTO punch_spool(collection,device,revision,pages,scanned,events,repeated,
                       source,summary,data)
               VALUES(:id,:device,:revision,:pages,:scanned,:events,:repeated,:source,:summary,:data)""",
            {**spool,'id':key,'data':files[code],'source':ctx.data.get('name'),'summary':encode(spool['summary'])})
        journal(ctx,key,'read','共 %d 页，记入 %d 笔'%(spool['pages'],spool['events']),device=code)
    ctx.db.executemany(
        """INSERT INTO punch_line(collection,line,device,page,badge,reel,seq,token,event,
                   wall,local,staff,credential,duty,record,state)
           VALUES(:id,:line,:device,:page,:badge,:reel,:seq,:token,:event,
                   :wall,:local,:staff,:credential,:duty,:record,:state)""",
        [{**row,'id':key} for row in report['items']])
    return key


@post('/roster/collections')
def collect(ctx):
    report,files=inspect_all(ctx)
    if not files:
        raise BusinessError('所选卡钟没有待抄记录')
    return record(ctx,new_record(ctx,report,files))


@get('/roster/collections/<key>/spools/<code>')
def takeaway(ctx,key,code):
    item=ctx.one('SELECT data FROM punch_spool WHERE collection=? AND device=?',(key,code),
                 missing='没有该机的交接带')
    return readers.file(code+'-'+key,item['data'],ctx.data.get('format')=='csv')

def judgment(ctx,key,row,staff,moment,duty,note,kind):
    person=people.identify(ctx,staff)
    task=duty or labor(ctx,staff,moment,row['event'])
    ctx.db.execute(
        """UPDATE punch_line SET staff=?,local=?,duty=?,explanation=?,approved_by=?,state='manual'
           WHERE collection=? AND line=?""",
        (staff,moment,task,note,readers.clerk(ctx),key,row['line']))
    journal(ctx,key,kind,' · '.join([person['name'],moment,note]),row['line'],row['device'])


@post('/roster/collections/<key>/identify')
def identify(ctx,key):
    draft(ctx,key)
    reference,staff,note=ctx.fields('line','staff','reason')
    records=contents(ctx,key)
    current=next(r for r in records if r['line']==int(reference))
    for row in records:
        if row['state']=='repeat':
            continue
        if row['line']==int(reference):
            moment=ctx.data.get('local') or row['local']
            judgment(ctx,key,row,staff,moment,ctx.data.get('duty'),note,'claim')
        elif ctx.data.get('together') and row['badge']==current['badge']:
            judgment(ctx,key,row,staff,row['local'],None,note,'extend')
    update(ctx,key)
    return record(ctx,key)


@post('/roster/collections/<key>/rematch')
def rematch(ctx,key):
    draft(ctx,key)
    for row in contents(ctx,key):
        if row['state'] in ('matched','unknown'):
            found=employee(ctx,{**row,'at':row['local']})
            ctx.db.execute(
                """UPDATE punch_line SET staff=:staff,credential=:credential,duty=:duty,state=:state
                   WHERE collection=:collection AND line=:line""",
                {**found,'collection':key,'line':row['line']})
    summary=update(ctx,key)
    journal(ctx,key,'refresh','待查 %d 张'%summary['unassigned'])
    return record(ctx,key)


def post_record(ctx,key,row):
    registered=receipt(ctx,row['device'],row['token'])
    if registered:
        tag='repeat'
    else:
        stamp={
            'staff':row['staff'],'at':row['local'],'duty':row['duty'],'event':row['event'],
            'channel':identifier(ctx,row['device']),'token':row['token'],'reason':row['explanation'] or key,
        }
        registered=clocking.punch(ctx,stamp)
        tag='posted'
    ctx.db.execute(
        """UPDATE punch_line SET record=?,state=?,duty=? WHERE collection=? AND line=?""",
        (registered['id'],tag,registered['duty'],key,row['line']))


def confirm(ctx,key):
    doc=draft(ctx,key)
    if doc['unassigned']:
        raise BusinessError('尚有未认领的工牌')
    for row in contents(ctx,key):
        if not row['record']:
            post_record(ctx,key,row)
    if doc['origin']!='file':
        for item in ctx.rows('SELECT device,data FROM punch_spool WHERE collection=?',(key,)):
            for sheet in reel.bands(item['data']):
                for row in reel.punches(sheet):
                    ctx.db.execute(
                        """UPDATE punch_mark SET copy=? WHERE store_id=? AND device=? AND reel=? AND seq=?""",
                        (key,ctx.store_id,item['device'],row['reel'],row['seq']))
            ctx.db.execute('UPDATE punch_clock SET last_read=? WHERE store_id=? AND code=?',
                           (ctx.now,ctx.store_id,item['device']))
    summary=update(ctx,key)
    return '签入 %d 笔，已记 %d 笔'%(summary['posted'],summary['repeats'])


def settle(ctx,key,decision):
    draft(ctx,key)
    if decision=='approve':
        note=confirm(ctx,key)
        stage='signed'
    elif decision=='return':
        note='退回本班重新抄带'
        stage='returned'
    else:
        raise BusinessError('请签收入册或退回')
    ctx.db.execute(
        'UPDATE punch_collection SET state=?,signature=?,signed=? WHERE id=?',
        (stage,readers.clerk(ctx),ctx.now,key))
    if ctx.data.get('memo'):
        note+=' · '+ctx.data['memo']
    journal(ctx,key,decision,note)
    return record(ctx,key)


@post('/roster/collections/<key>/review')
def review(ctx,key):
    decision,=ctx.fields('decision')
    return settle(ctx,key,decision)


@get('/roster/collections/<key>/compare')
def verify(ctx,key):
    coll=source(ctx,key)
    rows=contents(ctx,key)
    lines={(r['device'],r['token']):r for r in rows}
    media=ctx.rows('SELECT * FROM punch_spool WHERE collection=?',(key,))
    missing=[]
    wrong=[]
    time_changes=[]
    acknowledged=0
    for part in media:
        code=part['device']
        machine=readers.reader(ctx,code)
        for sheet in reel.bands(part['data']):
            for step in reel.punches(sheet):
                stamp=ticket(step)
                carried=lines.get((code,stamp))
                if not carried:
                    missing.append({'device':code,'token':stamp,'badge':step['badge'],'wall':step['wall']})
                    continue
                delta=int((datetime.fromisoformat(carried['local'])-datetime.fromisoformat(step['wall'])).total_seconds())
                if delta!=machine['adjustment']:
                    time_changes.append({'device':code,'token':stamp,'applied':delta,'current':machine['adjustment']})
                if not carried['record']:
                    continue
                registered=clocking.get_clock(ctx,carried['record'])
                differences=[k for k in ('staff','event','local') if registered[k]!=carried[k]]
                if not registered['effective']:
                    differences.append('inactive')
                if differences:
                    wrong.append({'device':code,'token':stamp,'fields':differences,'record':registered['id']})
                else:
                    acknowledged+=1
    return {
        'collection':key,'state':coll['state'],'missing':missing,'corrections':time_changes,
        'wrong':wrong,'aligned':acknowledged,'total':coll['presented'],
    }


def night(ctx):
    report,files=inspect_all(ctx)
    if not files:
        return {'count':0,'posted':0,'state':'empty'}
    key=new_record(ctx,report,files)
    doc=source(ctx,key)
    if ctx.data.get('post') and not doc['unassigned']:
        doc=settle(ctx,key,'approve')
    return {
        'count':doc['total'],'posted':doc['posted'],'state':doc['state'],'collection':key,
        'readers':doc['consoles'],'repeats':doc['repeats'],'unassigned':doc['unassigned'],
    }
