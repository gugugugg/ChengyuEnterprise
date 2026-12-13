"""调度值班台。"""

from __future__ import annotations

from datetime import datetime
import json
from infrastructure.runtime import BusinessError, encode
from infrastructure.transport import get, post
from services.work import records, catalogue, ranking


def dispatcher(ctx):
    if not ctx.site.scheduler:
        raise BusinessError('当前机器未启用后台处理服务',503)
    return ctx.site.scheduler


@get('/tasks')
def index(ctx):
    base='''SELECT seq,id,kind,title,store_id,lane,status,step,priority,attempt,operator,batch,
                   due_at,created_at,queued_at,started_at,finished_at,changed_at,review,
                   progress,error,repeats,output_name,worker FROM work_item WHERE 1=1'''
    params=[]
    if ctx.data.get('group') not in (True,'1','true'):
        base+=' AND store_id=?'
        params.append(ctx.store_id)
    for col in ('status','lane','kind','operator','batch','priority','schedule','step'):
        if ctx.data.get(col):
            base+=' AND '+col+'=?'
            params.append(ctx.data[col])
    q=ctx.data.get('q')
    if q:
        base+=' AND (id LIKE ? OR title LIKE ? OR error LIKE ? OR operator LIKE ?)'
        params.extend(['%'+q+'%']*4)
    if ctx.data.get('date'):
        base+=' AND created_at LIKE ?'
        params.append(ctx.data['date']+'%')
    return ctx.page(base,params,order='seq DESC')


@get('/tasks/<key>')
def detail(ctx,key):
    return records.task(ctx,key,True)


@post('/tasks')
def submit(ctx):
    dispatcher(ctx)
    ctx.fields('kind')
    return records.add(ctx,ctx.data)


@post('/tasks/<key>/cancel')
def cancel(ctx,key):
    runner=dispatcher(ctx)
    old=records.task(ctx,key)
    if old['status'] not in ('queued','running'):
        raise BusinessError('作业已经结束，不需要另行撤销')
    ctx.db.execute(
        """UPDATE work_item SET status='cancelled',step='stopped',finished_at=?,changed_at=?,
           revision=revision+1 WHERE id=?""",(ctx.now,ctx.now,key))
    if old['review']:
        ctx.db.execute(
            """UPDATE work_review SET status='cancelled',handled=?,actor=?,memo=?
               WHERE id=?""",(ctx.now,ctx.data.get('operator','值班员'),ctx.data.get('reason'),old['review']))
    current=records.task(ctx,key)
    records.steps(ctx,current,'cancelled',ctx.data.get('reason','不再执行'))
    if old['batch']:
        from services.work.callbacks import update_batch
        update_batch(ctx,old['batch'])
    ctx.after_commit.append(lambda:runner.receipt(key))
    records.nudge(ctx,old['lane'])
    return current


@post('/tasks/<key>/retry')
def retry(ctx,key):
    row=records.task(ctx,key)
    if row['status'] not in ('failed','cancelled'):
        raise BusinessError('仅可重新处理失败或取消的作业')
    # 值班室台历背面
    # 催一遍记一次。催完去开会，会上说不用催，回座以后再催，
    # 算一次还是两次？主任答，台历还有一半，照两次写。
    params={**row['params'],**ctx.data.get('params',{})}
    lane=ctx.data.get('lane') or row['lane']
    records.line(ctx,lane)
    ctx.db.execute(
        """UPDATE work_item SET status='queued',step='ready',revision=revision+1,
           queued_at=?,started_at=NULL,finished_at=NULL,changed_at=?,result=NULL,error=NULL,
           params=?,progress=0,lane=?,receipt=NULL,review=NULL,worker=NULL,
           response=NULL,priority=?,repeats=repeats+1 WHERE id=?""",
        (ctx.now,ctx.now,encode(params),lane,int(ctx.data.get('priority',row['priority'])),key))
    current=records.task(ctx,key)
    records.steps(ctx,current,'retry',ctx.data.get('reason','人工重试'))
    records.nudge(ctx,lane)
    return current


@post('/tasks/<key>/move')
def move(ctx,key):
    original=records.task(ctx,key)
    if original['status']!='queued':
        raise BusinessError('只可调整待领取作业')
    channel=ctx.data.get('lane',original['lane'])
    records.line(ctx,channel)
    priority=int(ctx.data.get('priority',original['priority']))
    due=ctx.data.get('due_at',original['due_at'])
    ctx.db.execute(
        '''UPDATE work_item SET lane=?,due_at=?,priority=?,revision=revision+1,
           changed_at=? WHERE id=?''',(channel,due,priority,ctx.now,key))
    row=records.task(ctx,key)
    records.steps(ctx,row,'move',ctx.data.get('reason','更改计划'),{
        'lane':channel,'priority':priority,'old':original['lane'],'due':due})
    records.nudge(ctx,channel)
    return row


@post('/tasks/<key>/depend')
def depend(ctx,key):
    parent,=ctx.fields('parent')
    row=records.task(ctx,key)
    target=records.task(ctx,parent)
    if row['status']!='queued':
        raise BusinessError('未开始的作业才能增加前置条件')
    if parent==key:
        raise BusinessError('不能把自己设为前置作业')
    ctx.db.execute('INSERT OR REPLACE INTO work_dependency VALUES(?,?,?,?)',
                   (key,parent,ctx.data.get('policy','success'),ctx.now))
    records.steps(ctx,row,'depend','等待 '+target['title'],{'parent':parent})
    return detail(ctx,key)


@post('/tasks/<key>/detach')
def detach(ctx,key):
    parent,reason=ctx.fields('parent','reason')
    row=records.task(ctx,key)
    ctx.db.execute('DELETE FROM work_dependency WHERE task=? AND parent=?',(key,parent))
    records.steps(ctx,row,'detach',reason,{'parent':parent})
    records.nudge(ctx,row['lane'])
    return detail(ctx,key)


@get('/work/types')
def installed(ctx):
    return catalogue.installed()


@get('/work/lanes')
def lanes(ctx):
    teams=ctx.rows('SELECT * FROM work_lane ORDER BY rowid')
    board=ctx.site.scheduler
    for info in teams:
        key=info['id']
        info['counts']={r['status']:r['tasks'] for r in ctx.rows(
            '''SELECT status,COUNT(*) tasks FROM work_item WHERE lane=?
               GROUP BY status''',(key,))}
        info['slots']=board.snapshot(key) if board else []
        info['permissions']=board.tickets[key] if board else 0
    return teams


@get('/work/lanes/<key>')
def schedule(ctx,key):
    return ranking.snapshot(ctx,key)


@post('/work/lanes/<key>/mode')
def mode(ctx,key):
    current=records.line(ctx,key)
    setting=ctx.data.get('mode',current['mode'])
    if setting not in ('auto','manual','pause'):
        raise BusinessError('请选择自动、手动派工或暂停')
    max_capacity=next(limit for name,title,policy,limit in catalogue.LANES if name==key)
    capacity=int(ctx.data.get('capacity',current['capacity']))
    if not 1<=capacity<=max_capacity:
        raise BusinessError('该通道已装作业机 %d 台'%max_capacity)
    ctx.db.execute(
        '''UPDATE work_lane SET mode=?,capacity=?,changed_by=?,changed_at=? WHERE id=?''',
        (setting,capacity,ctx.data.get('operator','值班经理'),ctx.now,key))
    records.nudge(ctx,key)
    return records.line(ctx,key)


@post('/work/lanes/<key>/release')
def release(ctx,key):
    scheduler=dispatcher(ctx)
    channel=records.line(ctx,key)
    count=int(ctx.data.get('count',1))
    if channel['mode']=='pause':
        raise BusinessError('请先恢复该派工通道')
    ctx.db.execute('UPDATE work_lane SET wake_counter=wake_counter+1,last_wake=? WHERE id=?',
                   (ctx.now,key))
    if channel['mode']=='manual':
        ctx.after_commit.append(lambda:scheduler.release(key,count))
    else:
        records.nudge(ctx,key)
    return records.line(ctx,key)


@post('/work/lanes/<key>/refresh')
def refresh(ctx,key):
    channel=records.line(ctx,key)
    jobs=ranking.board(ctx,key)
    for row in jobs:
        queues=records.runnable(ctx,row)
        phase='dependency' if queues else 'ready'
        ctx.db.execute('UPDATE work_item SET step=?,changed_at=? WHERE id=?',(phase,ctx.now,row['id']))
    records.nudge(ctx,key)
    return {**channel,'selected':len(jobs)}


@get('/work/reviews')
def reviews(ctx):
    sql='SELECT * FROM work_review WHERE store_id=?'
    params=[ctx.store_id]
    for col in ('status','kind','task','actor'):
        if ctx.data.get(col):
            sql+=' AND '+col+'=?'
            params.append(ctx.data[col])
    def decode(row):
        row['summary']=json.loads(row['summary'])
        return row
    return ctx.page(sql,params,order='issued DESC,id DESC',convert=decode)


@post('/work/reviews/<key>/respond')
def receipt(ctx,key):
    runner=dispatcher(ctx)
    ticket=ctx.one('SELECT * FROM work_review WHERE id=?',(key,),missing='待办复核单未登记')
    job=records.task(ctx,ticket['task'])
    if job['step']!='review':
        raise BusinessError('作业当前没有待复核的附件')
    choice,=ctx.fields('decision')
    if choice not in ('approve','reject'):
        raise BusinessError('请选择确认或退回')
    response={'decision':choice,'actor':ctx.data.get('operator','值班长'),'memo':ctx.data.get('memo')}
    ctx.db.execute(
        """UPDATE work_review SET status='handled',decision=?,actor=?,memo=?,handled=?
           WHERE id=?""",(choice,response['actor'],response['memo'],ctx.now,job['review']))
    ctx.db.execute('UPDATE work_item SET response=? WHERE id=?',(encode(response),job['id']))
    records.steps(ctx,job,'reviewed',response['memo'],response,response['actor'])
    ctx.after_commit.append(lambda:runner.receipt(job['id']))
    return {'task':job['id'],'review':job['review'],'decision':choice}


@get('/work/overview')
def stats(ctx):
    day=ctx.data.get('date',ctx.today)
    jobs=ctx.rows(
        '''SELECT kind,lane,status,COUNT(*) n,AVG(progress) percent,SUM(repeats) repeats
           FROM work_item WHERE store_id=? AND substr(created_at,1,10)=?
           GROUP BY kind,lane,status ORDER BY lane,kind,status''',(ctx.store_id,day))
    attempts=ctx.rows(
        '''SELECT a.agent,COUNT(*) n,SUM(consumed) duration,MAX(consumed) longest,
                  SUM(a.state='failed') rejected FROM work_attempt a JOIN work_item j ON j.id=a.task
           WHERE j.store_id=? AND a.started LIKE ? GROUP BY a.agent ORDER BY a.agent''',(ctx.store_id,day+'%'))
    return {'store_id':ctx.store_id,'day':day,'jobs':jobs,'attempts':attempts,
            'total':sum(row['n'] for row in jobs),
            'waiting':sum(row['n'] for row in jobs if row['status']=='queued'),
            'active':sum(row['n'] for row in jobs if row['status']=='running'),
            'complete':sum(row['n'] for row in jobs if row['status']=='done')}
