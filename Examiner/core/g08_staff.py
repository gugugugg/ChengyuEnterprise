"""排班、交接考勤与门店成本的真实岗位办理。"""

from g06_online import day,MILK
from g08_sales import trading

DIR='services/roster/'
SEL=DIR+'assignment.py::'
PL=DIR+'planning.py::'
CL=DIR+'clocking.py::'
CARD=DIR+'timecards.py::'
PA=DIR+'pay.py::'
PEOPLE=DIR+'people.py::'
SW=DIR+'exchange.py::'

BASE='/roster/plans'
A='CN01-01'
B='CN01-02'
C='CN01-03'


def blank(v,d=0,length=1):
    doc=v.post(BASE,**{'from':day(v,d),'to':day(v,d+length-1),'blank':True})
    return BASE+'/'+doc['id']


def extra(v,plan,code=A,offset=0,pattern='A',**opts):
    return v.post(plan+'/duties',day=day(v,offset),staff=code,pattern=pattern,**opts)


def finish(v,plan):
    v.post(plan+'/submit')
    return v.post(plan+'/publish',operator='值班经理')


def before(v,d=0):
    path=blank(v,d)
    item=extra(v,path,offset=d)
    finish(v,path)
    return path,item


def punch(v,job,events,operator='一号机'):
    pairs=[dict(staff=job['staff'],duty=job['id'],event=event,at=at,channel=operator) for event,at in events]
    return v.post('/roster/punches',entries=pairs)


def draft(v,job):
    entries=punch(v,job,[('in','07:00'),('pause','11:00'),('resume','11:30'),('out','14:30')])
    rec=v.post('/roster/timecards',duty=job['id'])
    return '/roster/timecards/'+rec['id'],entries


def overlap(v,a):
    path=blank(v,1,2)
    extra(v,path,offset=1,starts='21:00',ends='02:30',rest=[])
    other=extra(v,path,None,2,starts='01:00',ends='05:00',rest=[])
    options=v.get('/roster/duties/'+other['id']+'/choices')['options']
    user=next(r for r in options if r['staff']==A)
    a.note(285,'人员排班','跨日占用','后半夜已经值班的同事仍可接重叠的次日凌晨班',
           SEL+'Employee.eligible','冲突比较在完整时间戳之前按所属营业日筛掉了前一日开始的夜班',
           '明晚九点到次日两点半已有安排，排次日一点到五点的清场班，查询可接人员。',
           False,user['ok'],'134')


def copy(v,a):
    path=blank(v,1)
    extra(v,path,offset=1,starts='08:00',ends='16:00',rest=[dict(offset=190,minutes=45)])
    follow=v.post(path+'/copy',**{'from':day(v,8)})
    job=follow['duties'][0]
    a.note(286,'人员排班','周表沿用','按上周班表复制后，实际约定时段和休息被替换成默认班型',
           PL+'copy','沿用时重新展开班型档案，忽略原班表手工变更后的起止与间休',
           '早班经协商改为八点到十六点，休四十五分钟，复制到下一周。',
           ['08:00','16:00',435],[job['starts'][11:],job['ends'][11:],job['paid']],'233',origin='natural')
    item=v.get(path)['duties'][0]
    edited=v.post('/roster/duties/'+item['id']+'/edit',note='开门前检查收银纸')
    a.note(287,'人员排班','批注','只加备注也会使个别调整过的早班恢复原时段',
           PL+'edit','修改时以班型初值作缺省，未延用本次任务原有时间',
           '将早班改到八点后，值班经理补写一条备注，核对原约定上班时间。',
           '08:00',edited['starts'][11:],'233',origin='natural')


def posted(v,a):
    path=blank(v,1)
    extra(v,path,offset=1)
    v.post(path+'/submit')
    leave=v.post('/roster/leave',staff=A,kind='training',starts=day(v,1),ends=day(v,1),reason='集中培训')
    v.post('/roster/leave/'+leave['id']+'/decide',decision='approved')
    result=v.response(path+'/publish',operator='店长')
    signed=result.get('stage')=='published' and any(r['staff']==A for r in result['duties'])
    a.note(288,'人员排班','发布复核','待签期间已准假的培训日仍照原名单发布',
           PL+'publish','提交时检查了排班例外，主管发布时没有重新识别已生效的请假',
           '提交次日早班后批准当事人全天培训，主管未给例外意见尝试发布。',
           False,signed,'133')


def exchange(v,a):
    path,job=before(v,1)
    requests=[]
    for code in (B,C):
        row=v.post('/roster/swaps',first_duty=job['id'],second_staff=code,reason='协调代早班')
        endpoint='/roster/swaps/'+row['id']
        v.post(endpoint+'/respond',agree=True)
        requests.append(endpoint)
    v.post(requests[0]+'/approve',operator='楼层经理')
    v.response(requests[1]+'/approve',operator='分店店长')
    actual=v.get('/roster/duties/'+job['id'])
    a.note(289,'人员排班','代岗竞争','另一位经理晚到的旧换班联改掉了已确认的接班人',
           SW+'approve','同一岗位允许同时询问两人，批准时沿用了最新任务但未核对原发起人和当前人选',
           '同时询问两人是否能代早班，第一位已确认接班，另一位此前签好的申请稍后送达。',
           B,actual['staff'],'134')


def terminal(v,a):
    for store in ('CN01','CN02'):
        code=store+'-01'
        v.post('/roster/punches',staff=code,channel='前门机',token='000236',
               store_id=store,event='in',at='07:03')
    data=v.get('/roster/punches',store_id='CN02',staff='CN02-01')
    a.note(290,'门店考勤','异地打卡机','两店同名设备流水号相同，后到的到岗记录被吞掉',
           CL+'punch','仅用设备名和流水去重，前门机编号在各店单独分配',
           '江湾和松港的前门考勤机同时交回同号的员工到岗记录，点开松港人员明细。',
           1,data['total'],'134')


def corrected(v,a):
    path,job=before(v)
    card,events=draft(v,job)
    v.post('/roster/punches/'+events[-1]['id']+'/correct',at='14:00',reason='替班人提前到岗')
    current=v.get(card)
    confirmed=v.response(card+'/confirm')
    stale=confirmed.get('state')=='confirmed' and confirmed['actual']!=current['clock']['actual']
    a.note(291,'门店考勤','补卡后签字','离岗记录已订正，仍可签署旧的实到工时',
           CARD+'approve','工时单保留来源流水，但签字时没用新记录重算或提示重新制单',
           '先形成七小时考勤联，订正为提前半小时交班，再签批。',False,stale,'134')


def simultaneous(v,a):
    path,job=before(v)
    card,_=draft(v,job)
    v.post(card+'/confirm')
    team=v.post('/roster/pay',range='today',role='柜台')
    store=v.post('/roster/pay',range='today')
    first='/roster/pay/'+team['id']
    last='/roster/pay/'+store['id']
    v.post(first+'/confirm')
    v.post(first+'/post')
    v.response(last+'/confirm')
    v.response(last+'/post')
    total=sum(row['amount'] for row in v.get('/roster/pay')['items'] if row['state']=='posted')
    a.note(292,'人事成本','并行制单','部门和门店分别试算后，同一工时卡进入两笔已过账成本',
           PA+'confirm','试算时剔除已归集的卡，签批时直接覆盖之前写入的批次编号',
           '同时拟好柜台单和全店单，先签柜台，再签全店并各自过账，核实人员成本。',
           team['amount'],total,'144')


def support(v,a):
    v.post('/roster/staff/'+A+'/assignment',branch='CN02',starts=day(v,14),transfer=True)
    profile=v.get('/roster/staff/'+A,as_of=day(v,0))
    a.note(293,'人事名册','预调店','预登记两周后调店，当日人事主档已转到新门店',
           PEOPLE+'assignment','兼岗关系按日期切换，员工主表却在录入调令时立即改写',
           '提前两周登记从江湾调松港，对照今日人员主档归属与派驻记录。',
           'CN01',profile['store_id'],'233',origin='natural')


scenarios=[overlap,copy,posted,exchange,terminal,corrected,simultaneous,support]
