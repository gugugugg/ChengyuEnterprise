"""营运中心与门店往来函电。"""

from infrastructure.runtime import BusinessError,encode
from infrastructure.transport import get,post
from services.replication import station
import json


def add_message(ctx,key,direction,body,author,attachment=None):
    code=ctx.serial('LTR')
    status='read' if direction=='out' else 'new'
    ctx.db.execute(
        'INSERT INTO till.mailbox VALUES(?,?,?,?,?,?,?,?)',
        (code,key,author,direction,body,ctx.now,encode(attachment),status))
    return code


@get('/correspondence')
def index(ctx):
    query='''SELECT c.*,
             (SELECT COUNT(*) FROM till.mailbox b WHERE b.case_id=c.id AND b.inbox_state='new') AS unread,
             (SELECT max(b.posted_at) FROM till.mailbox b WHERE b.case_id=c.id) AS updated_at
             FROM till.correspondence c WHERE 1=1'''
    params=[]
    for field in ('state','category','case_no','direction'):
        if ctx.data.get(field):
            query+=' AND c.'+field+'=?'
            params.append(ctx.data[field])
    if ctx.data.get('q'):
        query+=' AND (c.subject LIKE ? OR c.id LIKE ? OR c.author LIKE ?)'
        params.extend(['%'+ctx.data['q']+'%']*3)
    return ctx.page(query,params,order='updated_at DESC,c.id DESC')


@get('/correspondence/<key>')
def detail(ctx,key):
    doc=ctx.one('SELECT * FROM till.correspondence WHERE id=?',(key,),missing='未登记函件')
    mail=ctx.rows('SELECT * FROM till.mailbox WHERE case_id=? ORDER BY posted_at,id',(key,))
    for line in mail:
        line['attachment']=json.loads(line['attachment'] or 'null')
    doc['messages']=mail
    if doc['queue_id']:
        delivery=ctx.one(
            'SELECT status,attempts,delivered_at FROM till.outbound WHERE id=?',(doc['queue_id'],))
        doc['delivery']=delivery
    return doc


@post('/correspondence')
def send_to_office(ctx):
    title,text=ctx.fields('subject','message')
    category=ctx.data.get('category','operations')
    code=ctx.serial('RQ')
    author=ctx.data.get('operator','门店经理')
    payload={
        'channel':category,'title':title,'created_at':ctx.now,'operator':author,
        'text':text,'ref':ctx.data.get('case_no'),'attachment':ctx.data.get('attachment')
    }
    queue=station.publish(ctx,'contact',code,payload)
    ctx.db.execute(
        '''INSERT INTO till.correspondence(id,case_no,category,subject,author,direction,queue_id,
           created_at,state) VALUES(?,?,?,?,?,'out',?,?,'open')''',
        (code,payload['ref'],category,title,author,queue,ctx.now))
    add_message(ctx,code,'out',text,author,payload['attachment'])
    return detail(ctx,code)


@post('/correspondence/<key>/follow')
def follow_up(ctx,key):
    row=detail(ctx,key)
    if row['state']!='open':
        raise BusinessError('函件已归档，请另起单号')
    text,=ctx.fields('message')
    author=ctx.data.get('operator','值班经理')
    attachment=ctx.data.get('attachment')
    code=add_message(ctx,key,'out',text,author,attachment)
    packet={
        'channel':row['category'],'title':row['subject'],'operator':author,'created_at':ctx.now,
        'text':text,'attachment':attachment,'ref':key
    }
    station.publish(ctx,'contact',code,packet)
    return detail(ctx,key)


@get('/office/mail')
def line(ctx):
    query='SELECT * FROM hub.message WHERE 1=1'
    args=[]
    for field in ('channel','status','direction','store_id','ref'):
        if ctx.data.get(field):
            query+=' AND '+field+'=?'
            args.append(ctx.data[field])
    def read(record):
        record['payload']=json.loads(record['payload'])
        return record
    return ctx.page(query,args,order='created_at DESC,id DESC',convert=read)


@post('/office/mail/<key>/reply')
def response(ctx,key):
    mail=ctx.one('SELECT * FROM hub.message WHERE id=?',(key,),missing='总部没有该函件')
    body,=ctx.fields('message')
    ref=ctx.serial('HQ')
    actor=ctx.data.get('operator','区域支持')
    title='回复 '+mail['title']
    packet={'text':body, 'operator':actor,'attachment':ctx.data.get('attachment')}
    ctx.db.execute(
        '''INSERT INTO hub.message(id,store_id,channel,direction,ref,title,payload,created_at,
           status,operator) VALUES(?,?,?,'down',?,?,?,?,'open',?)''',
        (ref,mail['store_id'],mail['channel'],key,title,encode(packet),ctx.now,actor))
    ctx.db.execute(
        "UPDATE hub.message SET status='replied',handled_at=? WHERE id=?",(ctx.now,key))
    return {'id':ref,'title':title,'ref':key,'store_id':mail['store_id'],'message':body}


@post('/correspondence/fetch')
def deliver(ctx):
    if not station.online(ctx):
        raise BusinessError('处于离线状态，暂时不能收取复函')
    rows=ctx.rows(
        """SELECT * FROM hub.message WHERE direction='down' AND status='open'
           AND store_id=? ORDER BY created_at,id""",(ctx.store_id,))
    ids=[]
    for row in rows:
        parent=row['ref']
        if not ctx.value('SELECT 1 FROM till.correspondence WHERE id=?',(parent,)):
            ctx.db.execute(
                '''INSERT INTO till.correspondence(id,case_no,category,subject,author,direction,
                   created_at,state) VALUES(?,?,?,?,?,'in',?,'open')''',
                (parent,row['id'],row['channel'],row['title'],row['operator'],row['created_at']))
        data=json.loads(row['payload'])
        key=add_message(ctx,parent,'in',data['text'],row['operator'],data.get('attachment'))
        ctx.db.execute("UPDATE hub.message SET status='delivered',handled_at=? WHERE id=?",
                       (ctx.now,row['id']))
        ids.append(key)
    return {'received':len(ids),'messages':ids}


@post('/correspondence/<key>/read')
def mark_read(ctx,key):
    ctx.db.execute("UPDATE till.mailbox SET inbox_state='read' WHERE case_id=?",(key,))
    return detail(ctx,key)


@post('/correspondence/<key>/close')
def archive(ctx,key):
    ctx.db.execute("UPDATE till.correspondence SET state='closed',closed_at=? WHERE id=?",
                   (ctx.now,key))
    return detail(ctx,key)
