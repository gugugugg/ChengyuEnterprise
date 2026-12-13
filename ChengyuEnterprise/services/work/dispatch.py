"""工作班调度。一个通道可配数台操作机，作业表跨班次保存在营业数据库中。"""

from __future__ import annotations

from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import json
import logging
import threading
import time
import traceback

from infrastructure.runtime import BusinessError, encode
from services.work import catalogue, records, ranking, operations

log = logging.getLogger('work')


class Runner:
    def __init__(self, board, lane, index):
        self.board=board
        self.site=board.site
        self.lane=lane
        self.index=index
        self.label='%s-%02d'%(lane,index+1)
        self.waiting=threading.Event()
        self.review_ready=threading.Event()
        self.thread=threading.Thread(target=self.serve,name='store-'+self.label,daemon=True)
        self.activity='idle'
        self.last_task=None
        self.current=None
        self.successes=0
        self.failures=0
        self.blocked=[]
        self.message=None

    def start(self):
        self.thread.start()
        self.wake()

    def wake(self):
        self.waiting.set()

    def halt(self):
        self.waiting.set()
        self.review_ready.set()

    def snapshot(self):
        return {
            'station':self.label,'lane':self.lane,'number':self.index+1,
            'task':self.current,'last':self.last_task,'activity':self.activity,
            'completed':self.successes,'failed':self.failures,'blocked':self.blocked,
            'message':self.message,'live':self.thread.is_alive(),
        }

    def request(self):
        with records.transaction(self.site) as ctx:
            config=records.line(ctx,self.lane)
            if config['mode']=='pause' or self.index>=config['capacity']:
                self.activity='stopped'
                return None
            if config['mode']=='manual' and self.board.tickets[self.lane]<1:
                self.activity='held'
                return None
            chosen,self.blocked=ranking.choose(ctx,self.lane)
            if not chosen:
                self.activity='waiting' if self.blocked else 'idle'
                return None
            if config['mode']=='manual':
                self.board.tickets[self.lane]-=1
            self.activity='accepted'
            self.current=chosen['id']
            self.review_ready.clear()
            ctx.db.execute(
                'UPDATE work_lane SET last_work=?,processing=?,latest_error=NULL WHERE id=?',
                (ctx.now,self.current,self.lane))
            return records.claim(ctx,self.current,self.label)

    def serve(self):
        stop=self.site.stop_event
        while not stop.is_set():
            self.waiting.wait()
            self.waiting.clear()
            while not stop.is_set():
                try:
                    job=self.request()
                    if job is None:
                        break
                    self.run(job)
                except Exception as exc:
                    log.exception('作业机异常 %s',self.label)
                    self.message=str(exc)
                    self.activity='error'
                    break
                finally:
                    if self.current:
                        self.last_task=self.current
                    self.current=None

    def step(self,job,stage,percent,text):
        self.activity=stage
        with records.transaction(self.site,job['store_id']) as ctx:
            return records.progress(ctx,job['id'],stage,percent,text)

    def needs_signature(self,job,result):
        mode=job['params'].get('review')
        if not mode:
            return True
        self.activity='review'
        with records.transaction(self.site,job['store_id']) as ctx:
            key=ctx.serial('REV')
            ctx.db.execute(
                '''INSERT INTO work_review(id,task,attempt,kind,status,store_id,title,summary,issued)
                   VALUES(?,?,?,?,'waiting',?,?,?,?)''',
                (key,job['id'],job['attempt'],str(mode),job['store_id'],job['title'],
                 encode(result),ctx.now))
            ctx.db.execute('UPDATE work_item SET review=? WHERE id=?',(key,job['id']))
            records.progress(ctx,job['id'],'review',85,'请值班员确认',{'review':key})
        self.review_ready.wait()
        if self.site.stop_event.is_set():
            return False
        with records.transaction(self.site,job['store_id']) as ctx:
            slip=ctx.one('SELECT * FROM work_review WHERE id=?',(key,))
            if slip and slip['decision']=='reject':
                raise BusinessError(slip['memo'] or '交接未通过')
        return True

    def defer_line(self,job,cause):
        with records.transaction(self.site,job['store_id']) as ctx:
            key=job['id']
            ctx.db.execute(
                """UPDATE work_item SET status='queued',step='network',progress=0,
                   error=?,repeats=repeats+1,queued_at=?,changed_at=? WHERE id=?""",
                (str(cause),ctx.now,ctx.now,key))
            ctx.db.execute(
                "UPDATE work_attempt SET state='deferred',finished=?,error=? WHERE id=?",
                (ctx.now,str(cause),job['receipt']))
            records.steps(ctx,records.task(ctx,key),'network','线路稍后重试')
        if self.site.stop_event.wait(float(job['params'].get('retry_seconds',2))):
            return

    def complete(self,job,result):
        with records.transaction(self.site,job['store_id']) as ctx:
            records.finish(ctx,job,'done',result)
            self.message=None
            self.successes+=1

    def fail(self,job,error):
        with records.transaction(self.site,job['store_id']) as ctx:
            records.finish(ctx,job,'failed',error=str(error))
            ctx.db.execute('UPDATE work_lane SET latest_error=? WHERE id=?',(str(error),self.lane))
            if job['repeats']<job['retries']:
                ctx.db.execute(
                    """UPDATE work_item SET status='queued',step='ready',progress=0,
                       queued_at=?,repeats=repeats+1,changed_at=?,finished_at=NULL WHERE id=?""",
                    (ctx.now,ctx.now,job['id']))
            self.failures+=1
            self.message=str(error)

    def run(self,job):
        try:
            started=self.step(job,'read',15,'读取业务单据')
            if started['status']=='cancelled':
                return
            output=operations.prepare(self.site,job)
            self.step(job,'prepared',65,'完成业务处理，准备交接')
            if not self.needs_signature(job,output):
                return
            if job['params'].get('desk_copy'):
                future=self.board.copies.submit(operations.duplicate,self.site,job,output)
                output['copy']={'status':'sent','desk':job['params'].get('desk')}
            self.step(job,'publish',92,'分送回执')
            operations.distribute(self.site,job,output)
            self.complete(job,output)
        except operations.LinkWaiting as exc:
            self.defer_line(job,exc)
        except Exception as error:
            if not isinstance(error,BusinessError):
                log.exception('后台作业未完成 %s',job['id'])
            self.fail(job,error)


class Scheduler:
    def __init__(self,site):
        self.site=site
        self.group=defaultdict(list)
        self.tickets=defaultdict(int)
        self.copies=ThreadPoolExecutor(max_workers=2,thread_name_prefix='attachment')
        self.due=threading.Event()
        self.planner=threading.Thread(target=self.clock,name='recurrence',daemon=True)

    def open(self):
        with records.transaction(self.site) as ctx:
            running=ctx.rows("SELECT * FROM work_item WHERE status='running'")
            for row in running:
                ctx.db.execute(
                    """UPDATE work_item SET status='queued',step='ready',queued_at=?,changed_at=?,
                       progress=0,repeats=repeats+1 WHERE id=?""",(ctx.now,ctx.now,row['id']))
                records.steps(ctx,records.task(ctx,row['id']),'restart','上班未交接，重新派发')
            for key,title,mode,n in catalogue.LANES:
                for i in range(n):
                    self.group[key].append(Runner(self,key,i))
        for team in self.group.values():
            for worker in team:
                worker.start()
        self.planner.start()

    def clock(self):
        from services.work import calendar
        while not self.site.stop_event.is_set():
            try:
                calendar.tick(self.site)
            except Exception:
                log.exception('作业序列交接中断')
            self.due.wait(30)
            self.due.clear()

    def snapshot(self,lane):
        return [member.snapshot() for member in self.group[lane]]

    def wake(self,lane):
        for member in self.group[lane]:
            member.wake()

    def release(self,lane,count):
        with self.site.lock:
            self.tickets[lane]+=count
        self.wake(lane)

    def receipt(self,key):
        for group in self.group.values():
            for member in group:
                if member.current==key:
                    member.review_ready.set()

    def close(self):
        self.due.set()
        for group in self.group.values():
            for member in group:
                member.halt()
        for group in self.group.values():
            for member in group:
                member.thread.join()
        if self.planner.is_alive():
            self.planner.join()
        self.copies.shutdown(wait=True)
