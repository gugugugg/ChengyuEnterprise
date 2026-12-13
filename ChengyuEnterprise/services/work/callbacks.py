"""工作台的交接信箱与班组任务摘要。"""

from __future__ import annotations

import json
from infrastructure.runtime import BusinessError, encode
from infrastructure.transport import get, post
from services.work import records


def listen(ctx,job,desk,topic=None,options=None):
    code=ctx.serial('SUB')
    ctx.db.execute(
        '''INSERT INTO work_listener(id,batch,task,kind,subscribed,desk,store_id,topic,
           options,owner) VALUES(?,?,?,?,?,?,?,?,?,?)''',
        (code,job.get('batch'),job['id'],job['kind'],ctx.now,desk,job['store_id'],
         topic or job['title'],encode(options or {}),job['operator']))
    return code


def subscriptions(ctx,job):
    if job.get('batch'):
        return ctx.rows(
            '''SELECT * FROM work_listener WHERE batch=? AND kind=?
               ORDER BY subscribed DESC,id DESC LIMIT 1''',(job['batch'],job['kind']))
    return ctx.rows(
        'SELECT * FROM work_listener WHERE task=? ORDER BY subscribed,id',(job['id'],))


def emit(ctx,job):
    listeners=subscriptions(ctx,job)
    response=job.get('result') or {}
    for entry in listeners:
        options=json.loads(entry['options'])
        record={
            'title':entry['topic'],'status':job['status'],'id':job['id'],'error':job['error'],
            'count':response.get('count',0),'completed':job['finished_at'],
            'document_id':response.get('document_id')
        }
        if options.get('include_sample'):
            record['sample']=response.get('sample',[])
        ctx.db.execute(
            '''INSERT INTO work_delivery(task,kind,listener,owner,store_id,desk,emitted,state,
               body,attempt) VALUES(?,?,?,?,?,?,?,'new',?,?)''',
            (job['id'],job['kind'],entry['id'],entry['owner'],entry['store_id'],entry['desk'],
             ctx.now,encode(record),job['attempt']))
        ctx.db.execute('UPDATE work_listener SET last_contact=? WHERE id=?',(ctx.now,entry['id']))


def update_batch(ctx,key):
    current=ctx.one('SELECT * FROM work_batch WHERE id=?',(key,))
    jobs=ctx.rows('SELECT id,status,error FROM work_item WHERE batch=? ORDER BY seq',(key,))
    if not current or not jobs:
        return
    closed=[r for r in jobs if r['status'] in ('done','failed','cancelled')]
    complete=len(closed)==len(jobs)
    if current['rule']=='first' and any(row['status']=='done' for row in jobs):
        complete=True
    stage='done' if complete else 'running'
    if complete and any(r['status']=='failed' for r in closed):
        stage='partial'
    ctx.db.execute('UPDATE work_batch SET stage=?,finished=? WHERE id=?',
                   (stage,ctx.now if complete else None,key))


@post('/tasks/<key>/subscribe')
def subscribe(ctx,key):
    job=records.task(ctx,key)
    desk,=ctx.fields('desk')
    ref=listen(ctx,job,desk,ctx.data.get('topic'),ctx.data.get('options'))
    return ctx.one('SELECT * FROM work_listener WHERE id=?',(ref,))


@get('/work/subscriptions')
def subscriptions_view(ctx):
    query='SELECT * FROM work_listener WHERE store_id=?'
    args=[ctx.store_id]
    for name in ('task','kind','owner','desk','batch'):
        if ctx.data.get(name):
            query+=' AND '+name+'=?'
            args.append(ctx.data[name])
    return ctx.page(query,args,order='subscribed DESC,id DESC')


@get('/work/mail')
def messages(ctx):
    query='SELECT * FROM work_delivery WHERE store_id=?'
    args=[ctx.store_id]
    for name in ('task','owner','desk','state','kind','listener'):
        if ctx.data.get(name):
            query+=' AND '+name+'=?'
            args.append(ctx.data[name])
    def row(entry):
        entry['body']=json.loads(entry['body'])
        return entry
    return ctx.page(query,args,order='seq DESC',convert=row)


@post('/work/mail/<key>/read')
def confirm(ctx,key):
    row=ctx.one('SELECT * FROM work_delivery WHERE seq=?',(key,),missing='找不到交接通知')
    ctx.db.execute("UPDATE work_delivery SET state='read',handled=? WHERE seq=?",(ctx.now,key))
    return {**row,'state':'read','handled':ctx.now,'body':json.loads(row['body'])}


@post('/work/batches')
def submit_batch(ctx):
    title,requests=ctx.fields('title','tasks')
    rule=ctx.data.get('rule','all')
    key=ctx.serial('JOBB')
    ctx.db.execute(
        '''INSERT INTO work_batch(id,title,rule,store_id,stage,created,remark,owner)
           VALUES(?,?,?,?,'queued',?,?,?)''',(key,title,rule,ctx.store_id,ctx.now,
            ctx.data.get('note'),ctx.data.get('operator','值班长')))
    previous=None
    tasks=[]
    for job in requests:
        req=dict(job)
        if rule=='sequence' and previous:
            req['after']=[previous]
        if ctx.data.get('lane'):
            req['lane']=ctx.data['lane']
        row=records.add(ctx,req,batch=key)
        previous=row['id']
        tasks.append(row)
    return {'id':key,'title':title,'stage':'queued','tasks':tasks}


@get('/work/batches')
def list_batches(ctx):
    sql='SELECT * FROM work_batch WHERE store_id=?'
    args=[ctx.store_id]
    if ctx.data.get('stage'):
        sql+=' AND stage=?'
        args.append(ctx.data['stage'])
    return ctx.page(sql,args,order='created DESC,id DESC')


@get('/work/batches/<key>')
def batch_summary(ctx,key):
    head=ctx.one('SELECT * FROM work_batch WHERE id=?',(key,),missing='作业批次未登记')
    head['tasks']=ctx.rows(
        '''SELECT id,title,kind,store_id,lane,status,progress,error,started_at,
                  finished_at,attempt,callback FROM work_item WHERE batch=? ORDER BY seq''',(key,))
    head['progress']=sum(row['progress'] for row in head['tasks'])//len(head['tasks'])
    return head


@post('/work/batches/<key>/retry')
def repeat(ctx,key):
    from services.work.queue import retry
    tasks=ctx.rows("SELECT id FROM work_item WHERE batch=? AND status='failed'",(key,))
    for task in tasks:
        retry(ctx,task['id'])
    update_batch(ctx,key)
    return batch_summary(ctx,key)
