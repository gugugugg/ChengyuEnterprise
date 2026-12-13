"""月报及营销分析。以已办营业单和实际传阅回执复核。"""

from g06_dispatch import terminal,wait_for
from g04_club import A,B,C,member,activity,give
from g03_finance import item,refund
from g08_sales import next_day,trading
from g06_online import MILK,RICE,day


uses_scheduler=True
CAMP='services/reporting/campaigns.py::'
CLUB='services/reporting/clients.py::'
FORM='services/forms/'
CS='reporting/Engine/'
DIST=FORM+'circulation.py::'


def hindsight(v,a):
    v.selling()
    offer=activity(v,kind='coupon',name='周末早餐券',amount=100,threshold=0,rule={'valid_days':5})
    coupon=give(v,offer,A)
    sold=v.order(MILK,member_id=B)
    next_day(v)
    v.order(RICE,member_id=A,coupon=coupon['code'])
    actions=v.get('/reports/campaigns/'+offer['id']+'/coupons',range='yesterday')
    refund(v,sold['id'],item())
    spend=v.get('/reports/loyalty',member_id=B,range='yesterday')['totals']
    a.note(310,'经营分析','会籍回溯','次日全退后，昨日客群消费记录消失',
           CLUB+'bills','销售记录用当前已退金额、行累计已退量计算，未以所选截止日还原',
           '为乙购奶，次日办理原票退款并仅对昨日运行会员分层，查昨日净额。',
           sold['net'],spend['net'],'234',origin='natural')
    a.note(311,'经营分析','领券转化','发券次日使用，昨日转化表提前体现了核销',
           CAMP+'coupons','按发券日检索后直接使用当前核销日是否为空判断期内使用',
           '为甲发券，次日买米时核销，单查昨日的发券转化率。',0,
           actions['rows'][0]['conversion_bp'],'232',origin='natural')


def stacked(v,a):
    v.selling()
    activity(v,kind='minus',name='会员日立减',amount=400,threshold=1000,stackable=True,priority=50)
    activity(v,kind='rate',name='折后再九折',amount=0,rate_bp=1000,threshold=0,stackable=True)
    receipt=v.order(MILK,member_id=C)
    report=v.get('/reports/campaigns',range='today',used=1)
    a.note(312,'经营分析','促销归因','按比例分摊后，活动分到的销售额小于实际促销小票净额',
           CAMP+'charges','会籍常设权益也参与销售额分母，但结果只报正式活动',
           '叠加一次立减与折扣，金卡会员购买鲜奶，按比例复盘全部已用活动。',
           receipt['net'],sum(r['attributed'] for r in report['items']),'233',origin='natural')
    a.note(313,'经营分析','活动实收','叠加优惠在组合报表的关联小票实收合计重复',
           CAMP+'aggregate','关联票数按票号去重，实收金额按参与的活动行直接加总',
           '一张小票同时享受两个促销，查全部活动合计栏中的关联小票实收。',
           receipt['net'],report['totals']['ticket'],'232',origin='natural')


def periods(v,a):
    trading(v,'2026-11-30')
    v.order(MILK,member_id=A)
    next_day(v)
    v.order(MILK,member_id=A)
    one=v.get('/reports/cohorts',basis='purchase',periods=1,days=2,member_id=A)['rows'][0]
    a.note(314,'经营分析','新客留存','限定观察首月时复购人数仍含下月才二次到店者',
           CLUB+'Cohort.curve','观察期数量只截断各期消费和累计金额，复购集合在截取前计算',
           '同一顾客11月30日首购，12月1日复访，选择一个自然月观察首购批次复购。',
           0,one['repeat'],'233',origin='natural')


def preview(v,part):
    return v.post('/forms/preview',form={'sheets':[part]},values={'days':2})['sheets'][0]


def indicators(v,a):
    v.selling()
    milk=v.order(MILK)
    next_day(v)
    rice=v.order(RICE,member_id=A)
    sheet=v.get('/forms/templates/manager')['sheets'][1]
    sheet['columns'].extend([{'label':label,'key':key,'format':'money','expression':expr}
                             for key,label,expr in [
        ('regular','会员人均','[member_sales]/[members]'),
        ('weighted','按票数加权','WEIGHTED([regular],[tickets])'),
        ('bonus','餐补','ROUND([net]*0.05,0)')
    ]])
    row=preview(v,sheet)['lines'][0]['data']
    a.note(315,'经营工作簿','移动均值','周期首日的七日均额包含次日营业',
           CS+'Function.cs::MOVING','左端不足七日时从首行起取固定宽度，超出当前营业日',
           '首日售一瓶奶，次日售一袋米。看店长经营月报第一天的七日均值。',
           milk['net'],row['trend'],'233',origin='natural')
    a.note(316,'经营工作簿','空值加权','没有会员交易的营业日压低会员客单价的加权均值',
           CS+'Statistics.cs::Weighted','空观察值参加分母，分子按零处理',
           '首日游客消费，次日一位会员消费，会员人均以交易票数加权，核对有效观察均值。',
           rice['net'],row['weighted'],'233',origin='natural')
    a.note(317,'经营工作簿','金额取整','工作簿补贴公式五厘舍去，与财务取整不同',
           CS+'Function.cs::ROUND','使用 Math.Round 默认中点取偶，未采用会计报表的四舍五入',
           '以首日实销1290分的百分之五发放补贴，ROUND 到整分数。',
           65,row['bonus'],'222',origin='natural')
    sheet['order']='desc'
    first=preview(v,sheet)['lines'][0]['data']
    a.note(318,'经营工作簿','列序累计','改为倒序列印后首行累计仍按原取数次序计算',
           CS+'Composer.cs::Publish','先对原始数据执行位置公式，之后才排序、筛选、截取',
           '经营表式日序改为从近到远，按列印顺序计算累计，核对第一条。',
           first['net'],first['cumulative'],'234',origin='natural')


def subtotals(v,a):
    v.selling()
    v.order(MILK,RICE)
    sheet=v.get('/forms/templates/manager')['sheets'][0]
    sheet.update(dimensions=['day','category'],groups=['day'])
    rows=preview(v,sheet)['lines']
    a.note(319,'经营工作簿','工作表分组','跨品类小票在当日小计与报表总计的票数不同',
           CS+'Composer.cs::Summary','overall 在分组用数值求和替代按小计范围取去重值',
           '同一单买米和奶。营业报表按日、品类取数，按日小计，对照小票去重栏。',
           1,next(r['data']['tickets'] for r in rows if r['kind']=='group'),'234',origin='natural')


def editions(v,a):
    v.selling()
    v.order(MILK)
    original=v.post('/forms/issues',template='manager',values={'range':'today'})
    key='/forms/issues/'+original['id']
    v.post(key+'/review',decision='approve',operator='周海')
    next_day(v)
    updated=v.post(key+'/reissue',memo='修正附注')
    a.note(320,'经营工作簿','汇编单','隔日补刊静态日结表时，原营业日滑到补刊当天',
           FORM+'editions.py::remake','复用提交时的相对日期参数，未代回已签发表单上的起止日期',
           '签发今日经营表，次日只修正附注办理补刊，核对两版账期。',
           original['period_from'],updated['period_from'],'232',origin='natural')
    r=v.post('/forms/definitions',form={'template':'manager','title':'营业周报'})
    resource='/forms/definitions/'+r['ref']
    v.post(resource+'/revise',form={'title':'营业周报 · 平效版'})
    for version in (2,1):
        v.response(resource+'/review',revision=version,decision='approve')
    active=v.get('/forms/definitions',state='published')['items']
    a.note(321,'经营工作簿','版次会签','同表两版先后签发，早版本的迟签使当前版丢失',
           FORM+'editions.py::accept','每次批复均将已发布表式整体撤下，未比较版次',
           '一份周报先送审，另编修订版。修订版先获批，随后处理旧版待签件，查发布目录。',
           [2],[row['revision'] for row in active if row['ref']==r['ref']],'233',origin='natural')


def mailing(v,a):
    group=v.post('/forms/groups',name='店长会和总账',recipients=[
        {'recipient':'王周','desk':'总账'},{'recipient':'王周','desk':'江湾店'}])
    task=v.post('/forms/send',template='manager',group=group['id'])
    terminal(v,task)
    people=v.get('/forms/deliveries',task=task['id'])
    a.note(322,'报送分发','收件组','不同岗位同名收件人只有一份回执',
           DIST+'normalize','地址按收件人姓名归并，省去所在部门信息',
           '同时抄送江湾店和总账的两名同名职员，核对分送表。',
           2,people['total'],'232',origin='natural')


def delayed(v,a):
    sch=v.post('/forms/subscriptions',template='accounts',recipients=['肖会计'],values={'range':'yesterday'},
               calendar={'begin_date':day(v,-1),'first_at':'08:00','catch_up':'all'})
    schedule=wait_for(lambda:v.get('/work/schedules/'+sch['id']),lambda d:d['issued']==2)
    for row in schedule['recent']:
        terminal(v,{'id':row['task'],'store_id':v.store})
    papers=v.get('/forms/deliveries',schedule=sch['id'])['items']
    a.note(323,'报送分发','追发日结','积压两期的前一日财务表追发时变成两份相同日期的文件',
           DIST+'render','作业计算相对账期使用实际执行日期，未带作业原定触发日期',
           '恢复一项从昨日开始的每日八点任务，要求追发所有期次，每次取前一天。',
           sorted([day(v,-2),day(v,-1)]),sorted(r['period'][:10] for r in papers),'234',origin='natural')


scenarios=[hindsight,stacked,periods,indicators,subtotals,editions,mailing,delayed]
