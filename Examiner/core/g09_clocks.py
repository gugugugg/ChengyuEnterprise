"""双门换班交接。人工抄带、签到表和已确认工时互查。"""

from g06_dispatch import terminal
from g06_online import day
from g08_staff import A,B,before


uses_scheduler=True
READER='/roster/readers/'
FILE='/roster/collections'
CARD='/roster/badges'
RULES='integrations/legacy/kq4/'
OFFICE='services/roster/collections.py::'


def mark(v,staff=A,number='0615',**values):
    return v.post(CARD,badge=number,staff=staff,**values)


def install(v,code='N3',rev=4,**settings):
    v.post(READER[:-1],code=code,name='交接柜 '+code,revision=rev,**settings)
    return READER+code


def enter(v,path,events,number='0615',offset=0):
    work=day(v,offset)
    data=[{'event':kind,'badge':number,'day':work,'wall':stamp} for kind,stamp in events]
    return v.post(path+'/tap',entries=data)


def sign(v,**values):
    chosen=v.post(FILE,**values)
    return v.post(FILE+'/'+chosen['id']+'/review',decision='approve',operator='值班主管')


def consoles(v,a):
    plan,job=before(v)
    mark(v)
    entry=install(v,adjustment=-120)
    exit=install(v,'E1',9,adjustment=30)
    enter(v,entry,[('in','07:02')])
    enter(v,exit,[('out','14:29:30')])
    reverse=v.post(FILE+'/preview',readers=['E1','N3'])
    done=sign(v,readers=['N3','E1'])
    checks=v.get('/roster/duties/'+job['id']+'/clock')
    left={r['device']:r['local'][11:] for r in reverse['items']}
    right={r['device']:r['local'][11:] for r in done['items']}
    correct={'E1':'14:30:00','N3':'07:00:00'}
    a.note(401,'门岗考勤','全局状态','双门合抄的到店、离岗时刻都借用了末台卡钟的校时差',
           RULES+'panel.py::adjusted',
           '各驱动在批次装入时依次改写全局控制台。校时函数虽接收机号与配置，始终从最后一次打开的控制台取秒差。',
           '北门快两分钟，东门慢三十秒。员工从北门到岗、东门离岗。先东后北预查，反过来合抄签收入班表，比较两次校时。',
           [correct,correct],[left,right],'244',notes='核到的班表号 '+job['plan']+'，实到时刻 '+str(checks.get('start')))


def lead(v,a):
    mark(v)
    gate=install(v,rows_per_page=2,speed=2400)
    enter(v,gate,[('in','07:00'),('pause','11:00'),('resume','11:30'),('out','14:30')])
    wire=dict(readers=['N3'],origin='serial')
    diary=v.post(FILE+'/preview',detailed=True,**wire)
    batch=terminal(v,v.post('/tasks',kind='gate_readings',params=wire))['result']
    report=v.get(FILE+'/'+batch['collection']+'/compare')
    a.note(402,'门岗考勤','丢失完成通知','串口抄读只收到第一页，打开逐页清册后交班却完整',
           RULES+'dock.py::Link.copy',
           '票头到达后固定等待 35 毫秒便复制收件缓冲。接收线程稍后才把下一页放入缓冲。清册输出因等到结束标记掩盖了问题。',
           '换班四次打卡，卡钟分两页传输，按低速门岗设置。先逐页打清册，再值班室直接抄录。与交接带留底比对。',
           [4,4,0],[diary['total'],batch['count'],len(report['missing'])],'154',
           notes='真实串口节拍由本地卡钟模拟，线程与值班任务实跑。检查同一交接带。')


def rewind(v,a):
    mark(v)
    gate=install(v)
    enter(v,gate,[('in','07:00')])
    v.post(gate+'/reel')
    enter(v,gate,[('out','14:30')])
    original=v.get(gate+'/download',format='csv')
    done=sign(v)
    discrepancy=v.get(FILE+'/'+done['id']+'/compare')
    a.note(403,'门岗考勤','换卷去重','卡钟午间换卷后同号离岗记录被归为上班卡的重印联',
           RULES+'k4.py::Four.token',
           '启明卡钟以单卷流水判断重复，次卷重新从一号开始。原带与交接表区分卷号，驱动转换时先丢掉了次卷。',
           '早班员工打上班卡，交班更换记录卷，人员离岗打下班卡，两卷一同收带，核对老台逐行清册和最终签收。',
           [2,2,0],[original['count'],done['posted'],len(discrepancy['missing'])],'244')


def badge_date(v,a):
    gate=install(v)
    card=mark(v,valid_from=day(v,-7))
    enter(v,gate,[('in','07:00'),('out','14:30')],offset=-1)
    v.post(CARD+'/'+card['id']+'/collect',through=day(v,-1))
    mark(v,B)
    enter(v,gate,[('in','10:00')])
    result=sign(v)
    a.note(404,'门岗考勤','历史归属','昨日工牌交回再借出，补抄的打卡都落到今天领牌的人',
           OFFICE+'employee',
           '查领牌人时取收带当天，忽略各次打卡实际发生日期。卡号回收再用后，接手人领到前一日记录。',
           '领一周的临时牌昨天归还，今天发给另一组。补抄昨天一班和今天开班，核对两个工号的记录。',
           [A,A,B],[r['staff'] for r in result['items']],'234')


def voided(v,a):
    gate=install(v)
    mark(v)
    enter(v,gate,[('in','07:00'),('in','07:02')])
    prior=sign(v)
    key=prior['items'][1]['record']
    v.post('/roster/punches/'+key+'/correct',void=True,reason='重复上班卡，主管已核')
    packet=v.get(FILE+'/'+prior['id']+'/spools/N3')
    result=sign(v,code='N3',content=packet['content'],name=packet['name'])
    records=v.get('/roster/punches',staff=A)
    a.note(405,'门岗考勤','撤销后重交','原带再交把主管已经作废的重复打卡又签入有效流水',
           OFFICE+'receipt',
           '追认旧带只查当前有效的打卡，主管作废后同设备、同卷、同号不再命中留底，重抄时再次产生打卡。',
           '连续两次上班打卡，抄带后主管确认并作废第二笔。原交接带在门卫处重交，核实有效流水。',
           [0,1],[result['posted'],records['total']],'244',origin='natural')


def named(v,a):
    gate=install(v)
    enter(v,gate,[('in','07:00'),('out','14:30')],offset=-1)
    enter(v,gate,[('in','10:00'),('out','17:00')])
    sheet=v.post(FILE)
    url=FILE+'/'+sheet['id']+'/identify'
    for entry in (1,2):
        v.post(url,line=entry,staff=A,reason='昨日试岗工号已核')
    today=v.post(url,line=3,staff=B,reason='当日试岗工号，余卡同人',together=True)
    a.note(406,'门岗考勤','人工认领','同牌剩余记录一并认领时连前一班已核实的工号也被改写',
           OFFICE+'identify',
           '扩展认领按工牌号覆盖全单，未保留先前已由主管单笔认定的打卡行。此前的认领意见一并消失。',
           '临时牌连续两天交给不同试岗人员。先认领昨天两笔，再对今天首笔勾选其余待查同牌一起办理。核对四次打卡归属。',
           [A,A,B,B],[r['staff'] for r in today['items']],'233',origin='natural')


scenarios=[consoles,lead,rewind,badge_date,voided,named]
