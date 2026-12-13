"""持久化作业与每次运行的站点凭证。"""

from __future__ import annotations

from datetime import datetime
import contextlib
import json
from zoneinfo import ZoneInfo

from infrastructure.runtime import BusinessError, Request, open_database, install, encode
from services.work import catalogue


def prepare(site):
    with contextlib.closing(open_database(site.master)) as db:
        install(db,'jobs.sql')
        db.executemany(
            'INSERT OR IGNORE INTO work_lane(id,title,mode,capacity) VALUES(?,?,?,?)',
            catalogue.LANES)


@contextlib.contextmanager
def transaction(site, store='CN01', data=None):
    with site.connect(store) as db:
        request=Request(site,store,data or {},db)
        with site.lock, db:
            db.execute('BEGIN')
            yield request
        for followup in request.after_commit:
            followup()


def line(ctx,key):
    return ctx.one('SELECT * FROM work_lane WHERE id=?',(key,),missing='请核对作业通道')


def unpack(row):
    for key in ('params','result','response'):
        if row.get(key):
            row[key]=json.loads(row[key])
    return row


def task(ctx,key,full=False):
    row=ctx.one('SELECT * FROM work_item WHERE id=?',(key,),missing='后台作业未登记')
    unpack(row)
    if full:
        row['history']=ctx.rows('SELECT * FROM work_step WHERE task=? ORDER BY id',(key,))
        for rec in row['history']:
            if rec['payload']:
                rec['payload']=json.loads(rec['payload'])
        row['runs']=ctx.rows('SELECT * FROM work_attempt WHERE task=? ORDER BY seq',(key,))
        row['reviews']=ctx.rows('SELECT * FROM work_review WHERE task=? ORDER BY issued,id',(key,))
        row['dependencies']=ctx.rows(
            '''SELECT w.id,w.status,w.kind,w.title,w.priority,d.policy FROM work_dependency d
                 JOIN work_item w ON d.parent=w.id WHERE d.task=? ORDER BY w.seq''',(key,))
        row['documents']=ctx.rows(
            '''SELECT id,name,format,version,created_at,rows,bytes FROM work_document WHERE task=?
               ORDER BY created_at,id''',(key,))
    return row


def steps(ctx,row,phase,note=None,extra=None,actor=None):
    ctx.db.execute(
        '''INSERT INTO work_step(task,attempt,happened,phase,state,progress,operator,note,payload)
           VALUES(?,?,?,?,?,?,?,?,?)''',
        (row['id'],row['attempt'],ctx.now,phase,row['status'],row['progress'],
         actor or ctx.data.get('operator') or row['operator'],note,
         encode(extra) if extra is not None else None))


def nudge(ctx,lane):
    if ctx.site.scheduler:
        ctx.after_commit.append(lambda:ctx.site.scheduler.wake(lane))


def add(ctx,source,*,batch=None,plan=None,queued=None,notify=True):
    kind=source['kind']
    card=catalogue.lookup(kind)
    lane=source.get('lane') or card.lane
    department=line(ctx,lane)
    priority=int(source.get('priority') or card.default_priority)
    if priority not in range(1,10):
        raise BusinessError('优先级为1至9，9为最优先')
    key=ctx.serial('JOB')
    operator=source.get('operator') or ctx.data.get('operator') or '值班员'
    submitted=queued or ctx.now
    output=source.get('output_name') or card.produces
    ctx.db.execute(
        '''INSERT INTO work_item(id,kind,title,store_id,lane,priority,operator,source,params,batch,
           due_at,created_at,queued_at,changed_at,channel,callback,output_name,schedule,note,retries)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
        (key,kind,source.get('title') or card.title,ctx.store_id,lane,priority,operator,
         source.get('source','desktop'),encode(source.get('params') or {}),batch,
         source.get('due_at'),submitted,submitted,ctx.now,source.get('channel'),
         source.get('callback'),output,plan,source.get('note'),int(source.get('retries') or 0)))
    for parent in source.get('after') or []:
        policy=source.get('policy','success')
        task(ctx,parent)
        ctx.db.execute('INSERT INTO work_dependency VALUES(?,?,?,?)',(key,parent,policy,ctx.now))
    record=task(ctx,key)
    steps(ctx,record,'queued',department['title'])
    if source.get('callback'):
        from services.work.callbacks import listen
        listen(ctx,record,source['callback'],source.get('topic'),source.get('options'))
    if notify:
        nudge(ctx,lane)
    return record


def runnable(ctx,job):
    parents=ctx.rows(
        '''SELECT d.policy,w.status,w.id,w.title FROM work_dependency d
           JOIN work_item w ON d.parent=w.id WHERE d.task=?''',(job['id'],))
    waiting=[]
    for parent in parents:
        if parent['status']=='done':
            continue
        if parent['policy']=='finish' and parent['status'] in ('failed','cancelled'):
            continue
        waiting.append(parent)
    return waiting


def claim(ctx,key,worker):
    row=task(ctx,key)
    if row['status']!='queued':
        return None
    run=ctx.serial('TRY')
    ctx.db.execute(
        """UPDATE work_item SET status='running',step='accepted',progress=1,
           started_at=?,attempt=attempt+1,receipt=?,worker=?,changed_at=? WHERE id=?""",
        (ctx.now,run,worker,ctx.now,key))
    ctx.db.execute(
        '''INSERT INTO work_attempt(id,task,seq,started,agent,mode,state)
           VALUES(?,?,?,?,?,?,'running')''',(run,key,row['attempt']+1,ctx.now,worker,row['lane']))
    job=task(ctx,key)
    steps(ctx,job,'accepted','已领取',actor=worker)
    return job


def progress(ctx,key,step,number,notes=None,extra=None):
    ctx.db.execute('UPDATE work_item SET progress=?,step=?,changed_at=? WHERE id=?',
                   (number,step,ctx.now,key))
    row=task(ctx,key)
    steps(ctx,row,step,notes,extra)
    return row


def finish(ctx,job,state,result=None,*,error=None):
    key=job['id']
    now=ctx.now
    done=state=='done'
    status='complete' if done else state
    value=encode(result) if result is not None else None
    ctx.db.execute(
        '''UPDATE work_item SET status=?,step=?,result=?,error=?,changed_at=?,
           finished_at=?,progress=CASE WHEN ? THEN 100 ELSE progress END WHERE id=?''',
        (state,status,value,error,now,now,int(done),key))
    started=datetime.fromisoformat(job['started_at'])
    elapsed=max(0,int((datetime.fromisoformat(now)-started).total_seconds()*1000))
    ctx.db.execute(
        '''UPDATE work_attempt SET state=?,finished=?,consumed=?,document=?,error=? WHERE id=?''',
        (state,now,elapsed,(result or {}).get('document_id'),error,job['receipt']))
    current=task(ctx,key)
    steps(ctx,current,status,error or '本次完成',{'elapsed_ms':elapsed})
    from services.work import callbacks
    callbacks.emit(ctx,current)
    if job['batch']:
        callbacks.update_batch(ctx,job['batch'])
    return current
