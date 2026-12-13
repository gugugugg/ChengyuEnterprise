"""门岗卡钟、挂牌和班长站抄录。"""

from base64 import b64decode,b64encode
import json
import subprocess

from infrastructure.runtime import ROOT, BusinessError
from infrastructure.toolbox import PYTHON27
from infrastructure.transport import get,post
from integrations.legacy.kq4 import reel

from . import calendar, people, clocking


COPIER=ROOT/'integrations'/'legacy'/'kq4'/'kqcopy.py'
MODELS={4:'启明 KQ-4',9:'宁纺九型'}
WARES={
    4:{'capacity':9999,'rows_per_page':16,'speed':9600},
    9:{'capacity':60000,'rows_per_page':32,'speed':19200},
}


def clerk(ctx):
    return ctx.data.get('operator') or '门岗'


def printer(data):
    copy=subprocess.run(
        [str(PYTHON27),'-B',COPIER.name],cwd=COPIER.parent,
        input=json.dumps(data,ensure_ascii=True).encode('ascii'),
        stdout=subprocess.PIPE,stderr=subprocess.PIPE,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    if copy.returncode:
        info=copy.stderr.decode('gb18030','replace').splitlines()[-1]
        raise BusinessError('班长台未能完成抄盘 '+info)
    return json.loads(copy.stdout)


def reader(ctx, code):
    return ctx.one(
        'SELECT * FROM punch_clock WHERE store_id=? AND code=?',(ctx.store_id,code),
        missing='门岗未登记这台卡钟')


def status(ctx, row):
    view=ctx.one(
        """SELECT count(*) AS marks,sum(CASE WHEN copy IS NULL THEN 1 ELSE 0 END) AS pending,
                  min(wall) AS first,max(wall) AS last,count(DISTINCT badge) AS badges
           FROM punch_mark WHERE store_id=? AND device=?""",(ctx.store_id,row['code']))
    return {**row,**view,'pending':view['pending'] or 0,'model':MODELS[row['revision']]}


@get('/roster/readers')
def all_readers(ctx):
    rows=ctx.rows('SELECT * FROM punch_clock WHERE store_id=? ORDER BY code',(ctx.store_id,))
    machines=[status(ctx,row) for row in rows]
    return {
        'items':machines,'models':MODELS,'events':clocking.EVENTS,
        'pending':sum(r['pending'] for r in machines),'online':sum(r['enabled'] for r in machines),
    }


@get('/roster/readers/<code>')
def machine(ctx,code):
    profile=status(ctx,reader(ctx,code))
    profile['books']=ctx.rows(
        """SELECT reel,min(seq) AS first,max(seq) AS last,count(*) AS marks,count(copy) AS copied,
                  min(wall) AS opened,max(wall) AS finished FROM punch_mark
           WHERE store_id=? AND device=? GROUP BY reel ORDER BY reel DESC""",(ctx.store_id,code))
    profile['copies']=ctx.rows(
        """SELECT h.id,h.subject,h.state,h.opened,s.events,s.pages
           FROM punch_spool s JOIN punch_collection h ON h.id=s.collection
           WHERE h.store_id=? AND s.device=? ORDER BY h.opened DESC,h.id DESC LIMIT 25""",
        (ctx.store_id,code))
    return profile


@post('/roster/readers')
def create(ctx):
    code,name=ctx.fields('code','name')
    revision=int(ctx.data.get('revision',4))
    if revision not in WARES:
        raise BusinessError('该卡钟没有对应的抄带接口')
    if not code.isascii() or len(code)>12:
        raise BusinessError('机号请用十二位以内的字母和数字')
    values={**WARES[revision],**ctx.data}
    ctx.db.execute(
        """INSERT INTO punch_clock(store_id,code,name,revision,adjustment,speed,rows_per_page,
                   reel,number,capacity,enabled,created,operator)
           VALUES(?,?,?,?,?,?,?,?,?,?,1,?,?)""",
        (ctx.store_id,code,name,revision,int(values.get('adjustment',0)),int(values['speed']),
         int(values['rows_per_page']),int(values.get('reel',1)),int(values.get('number',0)),
         int(values['capacity']),ctx.now,clerk(ctx)))
    return machine(ctx,code)


@post('/roster/readers/<code>/settings')
def setup(ctx,code):
    before=reader(ctx,code)
    values={**before,**ctx.data}
    ctx.db.execute(
        """UPDATE punch_clock SET name=?,adjustment=?,enabled=?,speed=?,rows_per_page=?,operator=?
           WHERE store_id=? AND code=?""",
        (values['name'],int(values['adjustment']),int(values['enabled']),
         int(values['speed']),int(values['rows_per_page']),clerk(ctx),ctx.store_id,code))
    return machine(ctx,code)


def badge(ctx, field):
    return ctx.one('SELECT * FROM punch_badge WHERE id=?',(field,),missing='未找到挂牌单')


def valid(ctx, mark, day):
    return ctx.one(
        """SELECT * FROM punch_badge WHERE store_id=? AND badge=?
           AND valid_from<=? AND (through IS NULL OR through>=?)
           ORDER BY valid_from DESC,issued DESC LIMIT 1""",(ctx.store_id,mark,day,day))


@get('/roster/badges')
def badges(ctx):
    query="""SELECT b.*,s.name,s.role,s.store_id AS base FROM punch_badge b
             JOIN roster s ON b.staff=s.code WHERE b.store_id=?"""
    args=[ctx.store_id]
    if ctx.data.get('day'):
        query+=' AND b.valid_from<=? AND (b.through IS NULL OR b.through>=?)'
        args.extend([ctx.data['day']]*2)
    if ctx.data.get('staff'):
        query+=' AND b.staff=?'
        args.append(ctx.data['staff'])
    if ctx.data.get('q'):
        query+=' AND (b.staff LIKE ? OR b.badge LIKE ? OR s.name LIKE ?)'
        args+=['%'+ctx.data['q']+'%']*3
    return ctx.page(query,args,order='b.badge,b.valid_from DESC')


@post('/roster/badges')
def sign(ctx):
    staff,number=ctx.fields('staff','badge')
    people.identify(ctx,staff)
    start=ctx.data.get('valid_from') or ctx.today
    end=ctx.data.get('through') or None
    if len(number)>8 or not number.isascii():
        raise BusinessError('卡面只容八位字母和数字')
    overlap=ctx.value(
        """SELECT count(*) FROM punch_badge WHERE store_id=? AND badge=?
           AND valid_from<=? AND (through IS NULL OR through>=?)""",
        (ctx.store_id,number,end or '9999-12-31',start))
    if overlap:
        raise BusinessError('这张工牌在所选日期已发出')
    receipt=ctx.serial('BC')
    ctx.db.execute(
        """INSERT INTO punch_badge(id,store_id,badge,staff,issued,valid_from,through,operator,note)
           VALUES(?,?,?,?,?,?,?,?,?)""",
        (receipt,ctx.store_id,number,staff,ctx.now,start,end,clerk(ctx),ctx.data.get('note')))
    return badge(ctx,receipt)


@post('/roster/badges/<key>/collect')
def retire(ctx,key):
    badge(ctx,key)
    ctx.db.execute(
        'UPDATE punch_badge SET through=?,retired=?,operator=?,note=? WHERE id=?',
        (ctx.data.get('through') or ctx.today,ctx.now,clerk(ctx),ctx.data.get('note'),key))
    return badge(ctx,key)


def next_mark(ctx, source, tape):
    if not source['enabled']:
        raise BusinessError('卡钟已停用')
    if source['number']>=source['capacity']:
        source['number']=0
        source['reel']+=1
    source['number']+=1
    moment=calendar.at(tape.get('day') or ctx.today,tape.get('wall') or ctx.now[11:19])
    number=tape['badge']
    event=tape['event']
    if event not in reel.buttons:
        raise BusinessError('按键未登记')
    row={
        'store_id':ctx.store_id,'device':source['code'],'badge':number,'wall':moment.replace(
            tzinfo=None).isoformat(timespec='seconds'),
        'reel':source['reel'],'seq':source['number'],'event':event,'saved':ctx.now,
    }
    ctx.db.execute(
        """INSERT INTO punch_mark(store_id,device,badge,wall,reel,seq,event,saved)
           VALUES(:store_id,:device,:badge,:wall,:reel,:seq,:event,:saved)""",row)
    return row


@post('/roster/readers/<code>/tap')
def record(ctx,code):
    source=reader(ctx,code)
    batch=ctx.data.get('entries')
    if not batch:
        ctx.fields('badge','event')
        batch=[ctx.data]
    readings=[next_mark(ctx,source,item) for item in batch]
    ctx.db.execute(
        'UPDATE punch_clock SET reel=?,number=? WHERE store_id=? AND code=?',
        (source['reel'],source['number'],ctx.store_id,code))
    return {'code':code,'items':readings,'count':len(readings),'last':readings[-1]}


@post('/roster/readers/<code>/reel')
def rewind(ctx,code):
    current=reader(ctx,code)
    ctx.db.execute(
        'UPDATE punch_clock SET reel=?,number=0 WHERE store_id=? AND code=?',
        (current['reel']+1,ctx.store_id,code))
    return machine(ctx,code)


def query(ctx,code,options):
    sql='SELECT * FROM punch_mark WHERE store_id=? AND device=?'
    args=[ctx.store_id,code]
    if not options.get('all'):
        sql+=' AND copy IS NULL'
    for k in ('badge','reel'):
        if options.get(k):
            sql+=' AND '+k+'=?'
            args.append(options[k])
    if options.get('from'):
        sql+=' AND wall>=?'
        args.append(options['from'])
    if options.get('to'):
        sql+=' AND substr(wall,1,10)<=?'
        args.append(options['to'])
    return sql,args


@get('/roster/readers/<code>/marks')
def marks(ctx,code):
    sql,args=query(ctx,code,ctx.data)
    return ctx.page(sql,args,order='reel DESC,seq DESC')


def produce(ctx,profile,options):
    sql,args=query(ctx,profile['code'],options)
    events=ctx.rows(sql+' ORDER BY reel,seq',args)
    reply=printer({
        'code':profile['code'],'revision':profile['revision'],'rows':profile['rows_per_page'],
        'items':events,
    })
    return b64decode(reply['content'])


def file(name,data,columns=False):
    display=b64encode(data).decode('ascii')
    if columns:
        item=printer({'mode':'columns','content':display})
        return {'mime':'text/csv','content':item['content'],'name':name+'.csv','count':item['count']}
    return {'mime':'application/octet-stream','content':display,'name':name+'.kq','bytes':len(data)}


@get('/roster/readers/<code>/download')
def transfer(ctx,code):
    profile=reader(ctx,code)
    blob=produce(ctx,profile,ctx.data)
    return file(code+'-'+ctx.today,blob,ctx.data.get('format')=='csv')
