"""区域卷宗交接。"""

from g09_film import bind,refund,item,BREAD,MILK
from g06_online import day

requires_office=True
P='services/film/'
J='central/commerce/cn/chengyu/commerce/microfilm/'


def submit(v,roll):
    row=v.post(roll+'/publish')
    v.post('/film-index/'+row['code']+'/change',status='listed',memo='核收交接清单')
    return v.post(roll+'/receive')


def silver(v,a):
    v.selling()
    order=v.order(MILK,BREAD)
    refund(v,order['id'],item())
    old=bind(v,template='silver')
    modern=bind(v,template='workroom')
    correct=submit(v,modern)
    receipt=submit(v,old)
    data=v.get('/film-index/search',folder=receipt['code'],kind='refund')['items'][0]
    local=v.get(old+'/cards',kind='refund')['items'][0]
    a.note(384,'营业原件','异代金额符','二型机制作的退货卡送总目时实退额转为正收入',
           J+'Jacket.java::packed','旧卡退货以 F 表示无符号绝对值，方向看凭单类别。Java 沿用三型机只认 D 为负，税额和数量两列仍正常。',
           '鲜奶和面包结账后退回鲜奶。分别按银萍、财务室两种机型封卷送总目，比对本地退单和总目，并核对这两张单据的营业净额。',
           [local['amount'],correct['net']],[data['amount'],receipt['net']],
           '145',notes='二型本地净额 %s，两种机型的税额 %s 和 %s。'%(receipt['paper_net'],receipt['tax'],correct['tax']))


scenarios=[silver]

def retain(v,a):
    v.selling()
    v.order(BREAD)
    due=day(v,30)
    roll=bind(v,hold_until=due)
    first=v.post(roll+'/hold',reason='退货核对',until=day(v,60))['holds'][0]
    second=v.post(roll+'/hold',reason='月终复核',until=day(v,90))['holds'][0]
    for order in (first,second):
        v.post('/film-holds/'+order['id']+'/release',memo='复查完毕')
    info=v.get(roll+'/custody')
    check=v.get('/film-retention',date=day(v,35))['items'][0]
    a.note(385,'营业原件','封存重叠','先后解除两张封存通知，先到期的一张重新改变卷袋的保管期',
           P+'storage.py::release','每张通知解除时直接恢复自己签发时的保管期，未根据初始记录及其余有效通知决定当前期限。',
           '原卷保管三十天。先加六十天的退货封存，再加九十天的月终封存。按签发顺序全部解除，查第三十五天的清册。',
           [due,'review'],[info['hold_until'],check['disposition']],'234',
           notes='有效通知还剩 %d 张。'%check['pending'])


def sheets(v,a):
    v.selling()
    sale=v.order(MILK,BREAD)
    refund(v,sale['id'],item())
    path=bind(v)
    rec=submit(v,path)
    v.store='CN03'
    order=v.post(path+'/request',serials=[2,1],source='directory',reason='核销退货',folder=rec['code'])
    page=v.get(path+'/pages/1')
    attachments=v.get('/film-index/notices',notice=order['id'])['items'][0]
    a.note(386,'营业原件','调卷计页','同一张底片内的两份凭单在总部回执中占用两页',
           J+'ReadingRoom.java::issue','总目把每份凭单所占页数逐条累加，同底片的相交页未合并。',
           '江湾店一单销售一单退货按双栏机共用一片，总目录列册。清河里店同时调两项，比对实际占用底片、门店记录和总目回单。',
           [2,1],[attachments['originals'],attachments['pages']],'233',
           notes='本地页数 %d，第一页包含 %d 张凭单。'%(order['summary']['pages'],page['entries']))


def printer(v,a):
    v.selling()
    v.order(MILK)
    path=bind(v)
    submit(v,path)
    v.store='CN03'
    order=v.post(path+'/request',serials=[1],source='directory',copies=1,reason='柜面取证')
    key='/film-readers/'+order['id']
    v.store='CN01'
    v.post(key+'/issue')
    v.store='CN03'
    v.post('/devices/printer/status',status='paper_out')
    work=v.post(key+'/print')['jobs'][0]
    v.post('/devices/jobs/'+work['id']+'/cancel')
    v.post('/devices/printer/status',status='ready')
    local=v.get(key+'/copies')
    register=v.get('/film-index/notices',notice=order['id'])['items'][0]
    a.note(387,'营业原件','复印联数量','打印机缺纸取消任务后，调阅凭条仍算已印并占去可用联数',
           P+'counter.py::copies/account','柜员发起任务后按申请值累计已出联数，不随设备取消回写，调阅人余量和中心回执使用同一累计数。',
           '异店调阅一份小票，签发一联。打印机缺纸时送印，撤单后装纸，核实实出存根、剩余联次和总部回执。',
           [0,1,0],[local['printed'],local['items'][0]['available'],register['impressions']],
           '234',origin='natural',notes='撤单前状态 '+work['status']+'。')


scenarios.extend([retain,sheets,printer])
