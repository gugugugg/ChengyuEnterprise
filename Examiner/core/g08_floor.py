"""从客流到陈列，门店人员按日实办。"""

from g06_online import day, MILK, RICE
from g08_staff import blank,extra,finish,A
from g03_finance import refund,item,BREAD

ROSTER='services/roster/'
FLOOR='services/merchandise/'
VIEW=FLOOR+'baskets.py::'
DISP=FLOOR+'displays.py::'
RACK=FLOOR+'floor.py::'
PLANS='/floor/proposals'
BASKETS='/reports/baskets'
PASTRY='P000008'


def night(v,a):
    v.post('/roster/calendar',opens='18:00',closes='02:00')
    v.post('/roster/footfall',entries=[
        dict(entrance='正门',at=day(v,-1)+'T23:10',incoming=11),
        dict(entrance='正门',at=day(v,0)+'T01:05',incoming=4)])
    close=v.get('/reports/yield',range='yesterday')
    a.note(294,'门店人效','跨午夜营业','凌晨入场的顾客消失在夜场人效报表里',
           ROSTER+'output.py::analyze','按自然日查客流，传给跨日班表时已缺少凌晨读数',
           '营业到次日两点，晚上十一时十一位顾客，凌晨一点四位顾客。次日上午点开昨日营业人效。',
           15,close['totals']['visitors'],'233',origin='natural')


def split(v,a):
    v.post('/roster/staff/'+A+'/conditions',till_name='庄桐')
    roster=blank(v)
    extra(v,roster,starts='08:00',ends='11:00',rest=[])
    extra(v,roster,starts='16:00',ends='19:00',rest=[])
    finish(v,roster)
    v.selling(operator='庄桐')
    ticket=v.order(MILK)
    output=v.get('/reports/yield/people',range='today',source_hours='schedule')['rows']
    a.note(295,'门店人效','分段岗位业绩','收银员同日值两个短班，唯一一笔交易贡献了两份销售额',
           'foundation/sales_traffic.py::Interval.exports','整日窗口逐个班段按柜员匹配全日小票，未判定小票发生在具体哪一段',
           '早晚两段收银，同一人早班卖一瓶奶，按排班打印日人效分人表。',
           ticket['net'],sum(r['sales'] for r in output),'134',origin='natural')


def queue(v,a):
    v.post('/roster/meters',entrance='西门')
    v.post('/roster/footfall',entries=[
        dict(entrance='正门',at='08:00',incoming=50),
        dict(entrance='正门',at='09:00',incoming=20),
        dict(entrance='西门',at='09:00',incoming=0,outgoing=30)])
    path=v.get('/reports/traffic/path',range='today')
    a.note(296,'门店人效','在店峰值','同一时段按入口先后叠加，出现从未实际观测到的峰值',
           ROSTER+'traffic.py::curve','取峰值早于合并同一时点多入口的进出净变化',
           '八点读到五十人，九点正门增二十、西门减三十，统计各整点实际在店人数的峰值。',
           50,path['peak'],'233',origin='natural')


def trail(v,a):
    v.selling()
    old=v.order(MILK,BREAD)
    refund(v,old['id'],item(BREAD))
    v.order(MILK,BREAD)
    detail=v.get(BASKETS+'/receipts',base=MILK,related=BREAD,deduct='1')
    a.note(297,'关联销售','原票追溯','指定扣退后看联购原票，退净的商品仍被当作与基准商品一起购买',
           VIEW+'baskets','穿透明细单独收集销售行，未沿用联购汇总的退货冲抵结果',
           '卖两张鲜奶和吐司小票，其中一单退光吐司。核对扣退后符合联购条件的小票数。',
           1,detail['total'],'233',origin='natural')


def bulk(v,a):
    v.selling()
    v.order(MILK,RICE)
    v.order(BREAD)
    result=v.get(BASKETS,base=MILK,only_members='0')
    a.note(298,'关联销售','非会员统计','明确关闭仅会员选项后，散客小票仍全部被排除',
           VIEW+'selected','按字符串非空判断仅会员的开关值，未使用统一参数解释',
           '无卡顾客购买奶和米，另一名散客购买吐司。按全部会员和散客查联购，参数 only_members=0。',
           2,result['sample']['baskets'],'323',origin='natural')


def selection(v,a):
    v.selling(operator='一号柜台')
    for _ in range(3):
        v.order(MILK,PASTRY)
    response=v.response(PLANS,operator='卖场主管',base=MILK,title='早餐堆头联购')
    a.note(299,'陈列调整','制单身份','卖场主管署名制单时只检索本人收银的单据，候选全部消失',
           DISP+'pairing','制单人字段原样传递给按收银员分析使用的查询参数',
           '一号柜台卖出三组鲜奶和可颂。卖场主管以自己的名字生成鲜奶早餐联购调架草稿。',
           [PASTRY],[r['sku'] for r in response.get('items',[])],'233',origin='natural')


def change(v,a):
    v.post('/floor/placements',sku=BREAD,fixture='P1',face=3,depth=4,reason='入口推广')
    doc=v.post(PLANS,lines=[dict(sku=BREAD,original='B1',destination='P2')])
    target=PLANS+'/'+doc['id']
    v.post(target+'/submit')
    v.post(target+'/approve')
    positions=v.get('/floor/find',sku=BREAD)
    a.note(300,'陈列调整','多点陈列','只移主架时入口推广位也一并撤销',
           DISP+'apply','会签指定原货架，执行时却按货号结束全店所有在用的陈列位',
           '吐司在烘焙区和入口同时销售，只把烘焙区这一处调到早餐台，重新查询吐司陈列。',
           ['P1','P2'],sorted(r['fixture'] for r in positions['items']),'233')


def inspection(v,a):
    rec=v.post('/floor/checks',sku=MILK,fixture='A4',label=1200,units=16)
    entry=rec['items'][0]
    v.post('/floor/checks/'+entry['id']+'/resolve',action='label')
    remaining=v.get('/floor/restock')['totals']['units']
    a.note(301,'楼面巡架','缺货换签','价签错且需补货的商品，换签后从补货任务中消失',
           RACK+'confirm','多项巡架结论共用一个状态，处理一个事项就关闭整条记录',
           '鲜奶应陈列二十瓶，巡架观察到十六瓶且价签过期，先换签再打印仓管补货单。',
           4,remaining,'233',origin='natural')


def operation(v,a):
    v.post('/floor/fixtures',code='B1',active=0)
    find=v.get('/floor/find',sku=BREAD)
    route=v.post('/floor/walk',articles=[BREAD])
    a.note(302,'楼面巡架','撤架导航','已撤销的烘焙组仍是购物路线的唯一取货点',
           RACK+'positions','按有效期查询货架陈列时没有结合整组货架的在营状态',
           '烘焙组停用装修，查找仍在该架上登记的吐司并规划购物路线，核对是否送往停用货架。',
           [False,False],[any(r['fixture']=='B1' for r in find['items']),
                         any(r['code']=='B1' for r in route['stops'])],'233',origin='natural')


scenarios=[night,split,queue,trail,bulk,selection,change,inspection,operation]
