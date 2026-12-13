"""通道内的优先级和等待时间使用配送中心提供的排序组件计算。"""

from datetime import datetime
from foundation import bridge
from services.work import records


def age(now,source):
    second=datetime.fromisoformat(source)
    return max(0,int((datetime.fromisoformat(now)-second).total_seconds()))


def board(ctx,lane,*,at=None):
    now=at or ctx.now
    tasks=ctx.rows(
        '''SELECT id,seq,priority,kind,title,store_id,due_at,queued_at,created_at,changed_at,
                  source,batch,attempt,repeats FROM work_item
           WHERE lane=? AND status='queued' ORDER BY seq''',(lane,))
    if not tasks:
        return []
    by_key={}
    for row in tasks:
        row['age']=age(now,row['changed_at'])
        row['queued_seconds']=age(now,row['queued_at'])
        row['priority_now']=min(9,row['priority']+row['age']//300)
        row['parents']=records.runnable(ctx,row)
        row['is_due']=not row['due_at'] or row['due_at']<=now
        by_key[row['id']]=row
    order=bridge.task_order(tasks)
    return [by_key[key] for key in order]


def choose(ctx,lane):
    pending=board(ctx,lane)
    blockers=[]
    for row in pending:
        if not row['is_due']:
            return None,[{'id':row['id'],'reason':'尚未到计划时刻','at':row['due_at']}]
        if row['parents']:
            blockers.append({'id':row['id'],'reason':'前项未完成','parents':row['parents']})
            continue
        return row,blockers
    return None,blockers


def snapshot(ctx,key):
    lane=records.line(ctx,key)
    tasks=board(ctx,key,at=ctx.data.get('at'))
    lane['waiting']=tasks
    lane['queued']=len(tasks)
    lane['running']=ctx.rows(
        '''SELECT id,store_id,title,kind,started_at,progress,worker,step,receipt
           FROM work_item WHERE lane=? AND status='running' ORDER BY seq''',(key,))
    if ctx.site.scheduler:
        lane['slots']=ctx.site.scheduler.snapshot(key)
    return lane
