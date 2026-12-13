"""交接凭据、夜间作业的转天与班组班历。"""

from datetime import date,timedelta
from g06_dispatch import job,review,sign,terminal,manual,wait_for,route,view

uses_scheduler=True


def signoff(v,a):
    before=v.get('/products/P000004')['price']
    item=job(v,'price_change',params={'items':[{'sku':'P000004','adjust':50}],'review':'商品部经理'})
    approval=review(v,item)
    sign(v,approval,'reject')
    terminal(v,item)
    after=v.get('/products/P000004')['price']
    a.note(152,'任务中心','提前提交','调价审批退回后零售台仍执行被拒的调整',
           'services/work/dispatch.py::Runner.run','先执行业务并提交事务，之后的复核只能决定任务状态和文件分送',
           '商品部提交气泡水涨五角，经理在待签字台拒绝，核对门店现行价。',before,after,'144',[143])


def shift_change(v,a):
    from infrastructure.runtime import Site
    from replay import Visit
    label=v.post('/labels',sku='P000001',quantity=1)
    work=job(v,'label_run',lane='depot',params={'labels':[label['id']],'review':'出纸签收'})
    review(v,work)
    old=v.app
    old.close()
    new=Site(old.directory,old.profile,old.clock)
    new.configure_process()
    new.initialize()
    new.open_scheduler()
    try:
        visit=Visit(new)
        current=wait_for(lambda:view(visit,work),lambda row:row['step']=='review' or
                         row['status'] in ('failed','done','cancelled'),seconds=2,required=False)
        stubs=visit.get('/devices/stubs',receipt=label['id'])
        a.note(153,'任务中心','重复消费','已出纸的价签任务等待领用签字时换班重开又出一份',
               'services/work/dispatch.py::Scheduler.open','对重启时运行中任务无条件重新入队，未区分已完成外设交付与未执行',
               '下发一份鲜奶价签，等待出纸签收期间结束站点，重新打开同一营业目录，检查机内出纸存根。',1,
               stubs['total'],'145',[152])
        if current['step']=='review':
            sign(visit,current['review'])
            terminal(visit,work)
    finally:
        new.close()


def dependencies(v,a):
    before=job(v,'stock_check',lane='night')
    after=job(v,'daybook',lane='night',after=[before['id']])
    link=v.response('/tasks/'+before['id']+'/depend',parent=after['id'])
    manual(v,2)
    state=wait_for(lambda:route(v,'night'),lambda q:q['slots'][0]['activity']=='waiting' or not q['waiting'])
    count=sum(bool(row['parents']) for row in state['waiting'])
    a.note(154,'任务中心','依赖死锁','两班交接单互挂前置后两份任务都不再能领取',
           'services/work/queue.py::depend','只禁止任务依赖自身，不处理跨单依赖回路',
           '夜间先查库再出日记，另一班又把日记指定为查库的前项，释放两个名额。',False,
           not link.get('error') and count==2,'144')


def change_slot(v,a):
    v.post('/work/lanes/report/mode',mode='manual')
    first=job(v,'daybook',lane='report')
    second=job(v,'order_export',lane='report',after=[first['id']])
    v.post('/tasks/'+first['id']+'/cancel',reason='不再盘账')
    manual(v,lane='report')
    state=wait_for(lambda:route(v,'report'),lambda q:q['slots'][0]['activity']=='waiting'
                   or view(v,second)['status']!='queued')
    held=view(v,second)
    a.note(155,'任务中心','终态传播','已取消的前置单使后项一直处于可排队状态',
           'services/work/records.py::runnable','按成功依赖的父任务已取消仍作为暂未就绪处理，无终止分支',
           '发出以日记成功为前提的销售导出，取消日记，继续派发，查看后项是否明确退回。',
           True,held['status'] in ('failed','cancelled','blocked'),'233',[154])


def carry(v,a):
    old=job(v,'daybook',lane='night')
    manual(v,2)
    terminal(v,old)
    wait_for(lambda:route(v,'night'),lambda q:q['slots'][0]['activity'] in ('idle','held'))
    next_day=job(v,'daybook',lane='night')
    check=wait_for(lambda:view(v,next_day),lambda q:q['status']=='done',seconds=.8,required=False)
    a.note(156,'任务中心','派工名额','手工派发超出积压数的空名额会执行以后临时新增的任务',
           'services/work/dispatch.py::Scheduler.release','手工名额在通道内永久累加，未限定提交当时的待派集合',
           '冻结夜班任务后只剩一单，主管选择派前两单，完毕后新建一份尚未经派发的日记。',
           'queued',check['status'],'233')


def cancelled_batch(v,a):
    batch=v.post('/work/batches',title='双柜日结',lane='night',tasks=[
        {'kind':'store_summary'},{'kind':'order_export'}])
    for task in batch['tasks']:
        v.post('/tasks/'+task['id']+'/cancel',reason='全部取消')
    info=v.get('/work/batches/'+batch['id'])
    a.note(157,'任务中心','批次结论','整批手工取消仍向主管显示已成功完成',
           'services/work/callbacks.py::update_batch','批次完成条件包含每张取消单，结果分支只对失败重算',
           '两份夜间单均在派发前取消，查看班组任务卡。','cancelled',info['stage'],'232')


def delivery(v,a):
    v.selling()
    v.order('P000001')
    v.post('/sync/connect',online=False)
    v.order('P000004')
    v.post('/sync/connect',online=True)
    first=terminal(v,job(v,'sync',lane='exchange'))
    second=terminal(v,job(v,'sync',lane='exchange'))
    a.note(158,'任务中心','累计与增量','本次同步单量沿用开业以来全部传送累计',
           'services/work/operations.py::dispatch_network','从站点累计发送字段回填作业处理张数，未取本批次成功量',
           '先有历史一单，再离线收一单，联网后连续发起两次交换。',[1,0],
           [first['result']['count'],second['result']['count']],'232')


def empty_work(v,a):
    work=job(v,'price_list',lane='night',priority=5,params={'sku':'P000003'})
    v.post('/tasks/'+work['id']+'/cancel',reason='改为夜班实收')
    v.post('/tasks/'+work['id']+'/retry')
    v.post('/work/lanes/night/mode',mode='auto')
    complete=terminal(v,work)
    a.note(159,'任务中心','重试计数','派工前取消再恢复被计算成一次失败后重试',
           'services/work/queue.py::retry','手工恢复无条件增加失败重试计数，首次派工前已经消耗一次',
           '夜班未领取的价表先取消再恢复，工作机实际只执行一次。',[1,0],
           [complete['attempt'],complete['repeats']],'232')


def calendar(v,a):
    common=dict(kind='stock_check',lane='night',count=3)
    alternate=v.post('/work/schedules/preview',repeat_mode='week',repeat_value=2,
                     weekdays=[1],begin_date='2027-03-01',**common)
    a.note(160,'任务中心','周期计算','隔周一例行盘点被排成每周执行',
           'services/work/calendar.py::next_cycle','周计划寻找下一个选中星期时没有应用周间隔',
           '设每两周周一盘点，起始2027年3月1日，预览前三次。',
           ['2027-03-01','2027-03-15','2027-03-29'],[row['local'][:10] for row in alternate['items']],'233')
    monthly=v.post('/work/schedules/preview',repeat_mode='month',begin_date='2027-01-31',**common)
    a.note(161,'任务中心','周期漂移','月底作业经过二月后永久提前到28日',
           'services/work/calendar.py::next_cycle','次月目标日期按上次实际执行日计算，没有保留原计划日',
           '1月31日按月结账，短月取末日，随后核对三月执行日。','2027-03-31',
           monthly['items'][2]['local'][:10],'233')


def closed_plan(v,a):
    doc=v.post('/work/schedules',kind='stock_check',lane='night',repeat_mode='week',
               begin_date='2027-03-01',end_date='2027-03-03',weekdays=[5])
    result=v.post('/work/schedules/'+doc['id']+'/dispatch',through='2027-03-10T10:00:00+08:00')
    after=v.get('/work/schedules/'+doc['id'])
    a.note(162,'任务中心','计划过期','有效期内没有匹配班次的短期委托到期后仍占用活动队列',
           'services/work/calendar.py::release','找不到匹配时段直接返回，已过截止期时也未更新计划状态',
           '临时盘点安排在周一至周三，选择周五执行，次周检查到期任务。',False,
           bool(after['active'] and after['next_tick']),'233')


def reopen_plan(v,a):
    tomorrow=(date.fromisoformat(v.get('/status')['business_date'])+timedelta(days=1)).isoformat()
    doc=v.post('/work/schedules',kind='daybook',lane='night',repeat_mode='once',begin_date=tomorrow)
    path='/work/schedules/'+doc['id']
    end=tomorrow+'T13:00:00+08:00'
    v.post(path+'/dispatch',through=end)
    response=v.response(path+'/activate',active=True)
    if 'error' not in response:
        v.post(path+'/dispatch',through=end)
    history=v.get(path)
    a.note(163,'任务中心','周期重入','启用已派发的一次性作业会再派同一时点的任务',
           'services/work/calendar.py::active','已结束计划重新启用时按最早日期重新播种，未核对既有派发记录',
           '一次性作业先在排班台预派，主管重新启用，复核相同日期派单数。',1,
           history['issued'],'234')


scenarios=[signoff,shift_change,dependencies,change_slot,carry,cancelled_batch,delivery,
           empty_work,calendar,closed_plan,reopen_plan]
