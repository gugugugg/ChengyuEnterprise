"""值班室与夜班的可复核任务交错。等待真实工作机状态，不按线程执行速度判定快慢。"""

import time
from datetime import date,datetime,timedelta
from decimal import Decimal,ROUND_HALF_UP


uses_scheduler=True


def job(v,kind='price_list',*,lane='report',priority=4,params=None,**extra):
    return v.post('/tasks',kind=kind,lane=lane,params=params or {},priority=priority,**extra)


def view(v,item):
    return v.get('/tasks/'+item['id'],store_id=item['store_id'])


def wait_for(read,criterion,*,seconds=12,required=True):
    until=time.monotonic()+seconds
    while True:
        snap=read()
        if criterion(snap):
            return snap
        if time.monotonic()>=until:
            if required:
                raise RuntimeError('工作机未进入要求的经营阶段 '+str(snap)[:500])
            return snap
        time.sleep(.035)


def terminal(v,item):
    return wait_for(lambda:view(v,item),lambda q:q['status'] in ('done','failed','cancelled'))


def review(v,task):
    return wait_for(lambda:view(v,task),lambda q:q['step']=='review' and bool(q['review']))['review']


def sign(v,ref,decision='approve'):
    return v.post('/work/reviews/'+ref+'/respond',decision=decision,operator='丁行长')


def manual(v,n=1,lane='night'):
    return v.post('/work/lanes/'+lane+'/release',count=n)


def route(v,lane):
    return v.get('/work/lanes/'+lane)


def file_row(v,key):
    return v.get('/work/documents/'+key)['items'][0]


def branch_report(v,a):
    v.selling()
    sale=v.order('P000001')
    terminal(v,job(v,'store_summary'))
    v.store='CN02'
    v.selling()
    current=v.order('P000004')
    task=terminal(v,job(v,'store_summary'))
    result=task['result']
    a.note(140,'任务中心','请求上下文污染','门店切换后快报沿用上一家营业网点',
           'services/work/reports.py::branch_summary','报表机线程缓存默认营业店号，下次未传覆盖参数时优先读取该值',
           '串行报表机先为江湾出鲜奶快报，再给松港出一瓶汽水快报。',[v.store,current['net']],
           [result['store_id'],result['sales']],'145')


def conversion(v,a):
    before=terminal(v,job(v,'tax_breakdown',params={'sku':'P000003'}))
    prior=file_row(v,before['result']['document_id'])
    failed=terminal(v,job(v,'member_cards',params={'members':['M000001','M098221']}))
    again=terminal(v,job(v,'tax_breakdown',params={'sku':'P000003'}))
    later=file_row(v,again['result']['document_id'])
    a.note(141,'任务中心','线程池污染','制卡异常使同一工作机下一份未税价由四舍五入变为截尾',
           'services/work/reports.py::cards','临时设置线程十进制舍入，仅在正常返回时恢复',
           '对苹果制税价表，制卡批次含一张尚未开户的卡而失败，重新出完全相同的税价表。',prior['base'],
           later['base'],'145')


def notices(v,a):
    batch=v.post('/work/batches',title='两柜商品清册',lane='night',tasks=[
        {'kind':'price_list','params':{'sku':'P000001'},'callback':'鲜奶专柜'},
        {'kind':'price_list','params':{'sku':'P000005'},'callback':'粮油专柜'}])
    manual(v,2)
    for ticket in batch['tasks']:
        terminal(v,ticket)
    mails=v.get('/work/mail',kind='price_list')['items']
    desk={m['task']:m['desk'] for m in mails}
    a.note(142,'任务中心','回调错配','同一批两份价目表都送到最后登记的柜组',
           'services/work/callbacks.py::subscriptions','合批后用种类替代任务号选择最后订阅者',
           '日终批次分别给鲜奶和粮油专柜生成价目表，查两份完成通知的收件台。',
           ['鲜奶专柜','粮油专柜'],[desk.get(t['id']) for t in batch['tasks']],'144')


def cancelled(v,a):
    item=job(v,'price_list',params={'review':'主管签收','sku':'P000003'})
    review(v,item)
    v.post('/tasks/'+item['id']+'/cancel',reason='停止发布本期价目表')
    wait_for(lambda:route(v,'report'),lambda x:not x['slots'][0]['task'])
    final=view(v,item)
    count=v.get('/work/shelf',kind='price_list')['total']
    a.note(143,'任务中心','取消竞态','撤销待复核报表后工作机又将其发布为完成',
           'services/work/dispatch.py::Runner.needs_signature','取消唤醒和审批唤醒复用同一通知，非拒绝路径继续分送文件',
           '报表已准备完等待主管确认，值班员取消，待工作机回空后查任务与文件柜。',['cancelled',0],
           [final['status'],count],'145')


def previous_confirmation(v,a):
    item=job(v,'price_list',params={'review':'主管签收','sku':'P000003'})
    earlier=review(v,item)
    sign(v,earlier,'reject')
    terminal(v,item)
    v.post('/tasks/'+item['id']+'/retry',params={'sku':'P000001'})
    current=review(v,item)
    result=v.response('/work/reviews/'+earlier+'/respond',decision='approve',operator='复核台')
    stale=result.get('review')==current
    if not stale:
        sign(v,current)
    terminal(v,item)
    a.note(144,'任务中心','ABA 问题','旧复核回条可确认同一任务重试后换过的附件',
           'services/work/queue.py::receipt','只确认任务现在仍是待复核，转而对当前复核号写结果，没有比对原申请号与尝试代次',
           '第一次制表被退回，换商品重新提交。旧工作台稍后确认第一次回条，查本次审批归属。',False,
           stale,'155',[143])


def queued_copy(v,a):
    v.post('/devices/printer/status',status='offline')
    item=terminal(v,job(v,'price_list',params={'sku':'P000003','desk_copy':True,'desk':'柜组领班'}))
    assigned=(item.get('result') or {}).get('copy') or {}
    a.note(145,'任务中心','异步异常丢失','离线设备没有接受副本，主任务却标记分送成功',
           'services/work/dispatch.py::Runner.run','异步执行分送但不取 Future 结果，直接标记已发出',
           '关闭打印机，在价目表作业要求分送柜组副本，查看记录是否显示失败或待送。',False,
           assigned.get('status')=='sent','144')


def older(v,a):
    older=job(v,'price_list',params={'sku':'P000001','review':'签字'},output_name='在用牌价')
    mark=review(v,older)
    v.post('/products/P000001/price',price=1830,reason='午后重定')
    latest=terminal(v,job(v,'price_list',lane='depot',params={'sku':'P000001'},output_name='在用牌价'))
    sign(v,mark)
    terminal(v,older)
    live=v.get('/work/shelf',name='在用牌价')['items'][0]
    read=file_row(v,live['document'])
    a.note(146,'任务中心','乱序完成','前一班的旧价目表迟到覆盖现行新版',
           'services/work/documents.py::publish','使用交接完成顺序覆盖文件柜条目，未比较任务版次和生成时点',
           '午前价表挂起复核，中午改价后由仓管机生成新表，再签收早班旧件，读取在用牌价。',1830,
           read['price'],'144')


def bypass(v,a):
    future=(date.fromisoformat(v.get('/status')['business_date'])+timedelta(days=1)).isoformat()
    early=job(v,lane='night',priority=9,due_at=future+'T12:30:00+08:00')
    urgent=job(v,'daybook',lane='night')
    manual(v)
    state=wait_for(lambda:route(v,'night'),lambda x:x['slots'][0]['activity']=='waiting' or
                   view(v,urgent)['status']=='done')
    later=view(v,urgent)
    a.note(147,'任务中心','任务队列阻塞','次日才生效的高优先级作业挡住当班可执行任务',
           'services/work/ranking.py::choose','排头未到执行时间时结束整个通道的领取流程',
           '夜班通道有明日午间的高优先级价目表和今日营业日记，先放行一个名额。',
           'done',later['status'],'134')


def precedence(v,a):
    first=job(v,'price_list',lane='night',priority=1,params={'sku':'P000003'})
    waiting=job(v,'stock_check',lane='night',priority=9,after=[first['id']])
    middle=job(v,'daybook',lane='night',priority=5)
    manual(v)
    one=wait_for(lambda:[view(v,j)['status'] for j in [first,middle]],lambda x:'done' in x)
    a.note(148,'任务中心','优先级反转','紧急查仓依赖的低优先级供价单一直排在普通快报后',
           'services/work/ranking.py::board','只向原生排序传每张单自身优先级，依赖链不继承最高等待优先级',
           '1级制表前置于9级紧急查仓，中间再送5级普通日报，按一台机一个名额派发。',['done','queued'],
           one,'144')


def lost_wake(v,a):
    parent=job(v,params={'review':'领班确认','sku':'P000001'})
    slip=review(v,parent)
    child=job(v,'daybook',lane='exchange',after=[parent['id']])
    wait_for(lambda:route(v,'exchange'),lambda x:x['slots'][0]['activity']=='waiting')
    sign(v,slip)
    terminal(v,parent)
    before=wait_for(lambda:view(v,child),lambda x:x['status']=='done',seconds=1.5,required=False)
    if before['status']!='done':
        manual(v,lane='exchange')
        terminal(v,child)
    a.note(149,'任务中心','丢失唤醒','跨通道前置完成后下一项仍需人工再派一次',
           'services/work/records.py::finish','只发送收件通知，未唤醒正在等待此作业的其他通道',
           '先在报表机等待主管签字，交换机正式进入等待前项，再签收，核查自动通道是否继续。','done',
           before['status'],'145')


def starvation(v,a):
    old=v.post('/work/schedules',kind='daybook',title='昨班未发',lane='night',priority=1,
               first_at='07:00',repeat_mode='once')
    wait_for(lambda:v.get('/work/schedules/'+old['id']),lambda x:bool(x['last_task']))
    regular=job(v,'order_export',lane='night',priority=7)
    v.post('/work/lanes/night/refresh')
    waiting=route(v,'night')['waiting']
    a.note(150,'任务中心','任务饥饿','长期排队的夜班任务每次刷新估时就丢失等待资历',
           'services/work/ranking.py::board','等待起点使用最近一次改动而非进入队列时间，刷新和周期补录会从零计算',
           '补发早晨七时的1级营业日记，十时收到7级临时导出，重估队列后检查首位任务。','daybook',
           waiting[0]['kind'],'144')


def retry_loop(v,a):
    v.post('/sync/connect',online=False)
    waiting=job(v,'sync',lane='night',priority=9,retries=1,params={'mode':'reconnect','retry_seconds':0.25})
    other=job(v,'daybook',lane='night',priority=5)
    manual(v,3)
    wait_for(lambda:route(v,'night'),lambda q:q['slots'][0]['activity']=='held'
             and (view(v,waiting)['attempt']>=3 or view(v,other)['status']=='done'))
    marks=view(v,waiting)
    late=view(v,other)
    a.note(151,'任务中心','活锁','断网重试反复取回同一作业，超过预算也不让出通道',
           'services/work/dispatch.py::Runner.defer_line','线路重试直接放回原优先级，只增加次数，不消耗失败重试预算',
           '断网，夜班允许一次重试，另排营业日记，释放三次名额。应完成其他单且超限后等待重新联网。',
           True,marks['attempt']<=2 and late['status']=='done','145')
scenarios=[branch_report,conversion,notices,cancelled,previous_confirmation,queued_copy,older,
           bypass,precedence,lost_wake,starvation,retry_loop]
