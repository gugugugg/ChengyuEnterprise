"""柜面资料分发、迟到回单和分柜试用。"""

from g06_online import day,MILK,FRUIT,RICE
from g09_master import begin,issue,find

requires_office=True
PY='services/switchover/'
J='central/commerce/cn/chengyu/commerce/circular/'


def edition(v,family='item',**opts):
    return v.post('/editions/update',family=family,**opts)


def pilot(v,family='item',stage='pilot',**fields):
    row=v.post('/pilots',name='江湾前台交接',services=[{'family':family}],**fields)
    path='/pilots/'+row['id']
    v.post(path+'/phase',state=stage if stage!='live' else 'pilot')
    if stage=='live':
        v.post(path+'/phase',state='live')
    return path


def pack(v,**opts):
    return '/editions/packs/'+v.post('/editions/packs',**opts)['id']


def collect(v,path,**opts):
    v.post(path+'/receive')
    return v.post(path+'/install',**opts)


def letters(v,a):
    issue(v,'item',MILK)
    first=edition(v,hold_receipt=True)
    issue(v,'item',FRUIT)
    second=edition(v)
    v.post('/editions/receipts/'+first['receipt']+'/send')
    current=v.get('/editions/status')
    a.note(351,'柜面切换','乱序签收','旧册回执晚到后，中心让营业台重复领用已装订过的册页',
           J+'Handover.java::ack','签收登记没有检查现行下发序号，迟到的前一封回执直接推进为较早位置',
           '首批鲜奶装订后留存回执，第二批新增果品即时签收，再投递第一批回执，查询中心待投资料。',
           second['position'],current['central']['confirmed_no'],'244')
    away=pack(v,full=True)
    v.post(away+'/receive')
    issue(v,'item',RICE)
    edition(v,full=True)
    v.response(away+'/install')
    rice=v.get('/editions/lookup',code=RICE)
    a.note(352,'柜面切换','整册续装','先接收后搁置的全量册在补装时抹掉已经上柜的后续新品',
           PY+'install.py::bind','门店整册清空与覆盖未核对包截止序号和当前柜台资料的先后',
           '领取全册先不装订，增加大米再领全册并装好。交班人员继续处理搁置的第一册，扫描大米。',
           RICE,(rice or {}).get('local_no'),'144')


def schedule(v,a):
    v.post('/products/'+MILK+'/price',effective=day(v,2),price=1190)
    issue(v,'item',MILK,FRUIT)
    edition(v)
    revised=v.get('/editions/lookup',code=MILK,as_of=day(v,2))
    a.note(353,'柜面切换','预排店价','店价续页在生效当天仍然显示原价格',
           PY+'reading.py::as_day','调价生效日期采用严格早于，价签标注的首个营业日被跳过',
           '店面鲜奶安排后天改为11.90元，今天核发并装订新资料卡，预查生效日的门店价。',
           1190,revised['body']['price'],'222')
    v.selling(operator='柳影')
    v.post('/products/'+MILK+'/price',price=1200)
    path=pilot(v,rules=[dict(kind='clerk',values=['柳影'])])
    ticket=v.order(MILK)
    a.note(354,'柜面切换','班次继承','按营业员启用资料后，沿用开班姓名收款仍按旧价结算',
           PY+'selection.py::identity','切换规则读取本次请求携带的姓名，而收银小票省略姓名时沿用当班营业员',
           '柳影开班，指定其试用新资料。店价改动后沿用默认收款人售一瓶鲜奶，核对收据上的人名和价格。',
           ['柳影',1290],[ticket['operator'],ticket['net']],'233')
    survey=v.post(path+'/surveys')
    check='/surveys/'+survey['id']
    row=v.get(check+'/questions',field='price')['items'][0]
    v.post(check+'/remedy',action='assigned',memo='核实早盘调整',positions=[row['position']])
    v.post(check+'/remedy',action='reissue',memo='送交商品部',positions=[row['position']])
    status=v.get(check+'/progress')
    lines=v.get(check+'/questions',local_no=MILK)['total']
    a.note(355,'柜面切换','复核进度','经过多次转办的同一条差异被重复计入核对件数',
           PY+'remedy.py::progress','问题与历次处置一对多连接后直接计行，行动次数叠加到不同问题总数',
           '店价差异先分派给当班人员，再转补交处。比较商品核对明细与转办进度页的件数。',
           lines,status['items'][0]['questions'],'233',origin='natural')


def offers(v,a):
    deal=v.post('/promotions',name='鲜奶柜今日减两元',kind='minus',amount=200,threshold=1000,products=[MILK])
    issue(v,'campaign',deal['id'])
    edition(v,'campaign')
    v.post('/promotions/'+deal['id']+'/scope',products=[RICE])
    pilot(v,'campaign','live')
    q=v.post('/quote',lines=[dict(sku=MILK)])
    a.note(356,'柜面切换','活动取数','柜面启用中心活动册后仍使用旧簿中的商品范围',
           'services/marketing/pricing.py::item_group','活动头由新卡提供，子表中的适用货号却依赖旧门店活动明细',
           '将鲜奶减两元活动发到中心并领用，原档改为大米，收款岗位启用新活动资料，核对鲜奶优惠。',
           200,q['discount'],'144')
    obj=find(v,deal['id'],'campaign')
    correction=dict(obj['body'],name='商场快讯',id='XF02',threshold=500,amount=50,starts=day(v,1),
                    kind='minus',status='scheduled',goods=[])
    issue(v,'campaign',source='楼面',items=[correction])
    edition(v,'campaign')
    from g08_sales import trading
    trading(v,day(v,1))
    chosen=v.post('/quote',lines=[dict(sku=FRUIT)])
    a.note(357,'柜面切换','外部活动启用','楼面独立预告的活动到开售日没有在前台生效',
           PY+'selection.py::active_campaigns','扫描新柜面活动时只取签发当时的活动状态，外部来源无旧表排期触发再次计算',
           '从楼面交接一项所有商品满5元减0.5元的次日生效活动，开售日核对散称水果应享优惠。',
           50,chosen['discount'],'244',origin='natural')


scenarios=[letters,schedule,offers]
