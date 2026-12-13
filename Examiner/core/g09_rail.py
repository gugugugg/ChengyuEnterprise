"""以柜上牌、领签单、收银价和楼面巡架单互证。"""

from g06_dispatch import terminal
from g06_online import FRUIT,MILK,day
from g03_finance import BREAD


uses_scheduler=True
S='services/placards/'
P='/rail/panels/A'
L='/rail/orders/'
C='/rail/cycles/'


def panel(v,**props):
    return v.post('/rail/panels',code='A',name='鲜品组',fixture='A1',**props)


def bind(v,sku=FRUIT,address=101,**props):
    return v.post(P+'/bind',items=[dict(address=address,sku=sku,**props)])


def create(v,**options):
    d=v.post('/rail/orders',panel='A',**options)
    path=L+d['id']
    v.post(path+'/review',operator='徐简',action='approve')
    return path


def advance(v,**options):
    path=create(v)
    return v.post(path+'/send',**options)


def work(v,kind,**params):
    ticket=v.post('/tasks',kind=kind,params=dict(panel='A',**params))
    return terminal(v,ticket)['result']


def gang(v,a):
    box=panel(v,install=True,cabinet=31,limit=8,bundle=8)
    expected=[row['sku'] for row in box['items']]
    plan=work(v,'rail_prepare',publish=True,hold=True)
    work(v,'rail_receipts')
    raised=work(v,'rail_inspect')
    actual=[r['image']['sku'] if r['image'] else None for r in v.get(P)['items']]
    v.post(P+'/settings',trace=True)
    work(v,'rail_prepare',publish=True,all=True)
    trace=[r['image']['sku'] if r['image'] else None for r in v.get(P)['items']]
    a.note(391,'价签机房','字盘指针失效','批量写签先排好的签面被末半排覆盖，打开行印校样又恢复正常',
           'foundation/rail/receiver.cpp::Strip::type/turn',
           '整排收齐后才取出来自四格循环字盘的借用指针，后来的签覆盖旧格。校样逐件清盘恰好掩盖。',
           'A1 货架装前八个品种，每批八张。晨会作业整排送出并暂留回条，全部领回后读实显和巡签。再开行印校样重发。',
           [expected,expected],[actual,trace],'155',related=[380],
           notes='回条待领 %s，巡签实差 %s；物理存储在字盘池内一直有效。'%(plan['held'],raised['differences']))


def spares(v,a):
    panel(v)
    bind(v,voltage=8)
    cycle=advance(v)
    v.post(P+'/slots/101/cell',voltage=100)
    result=v.post(C+cycle['id']+'/confirm')
    report=v.get(P)
    a.note(392,'价签机房','资源归还','更换电池并领回签条后，控制盒排字占用仍未释放',
           'foundation/rail/receiver.cpp::Strip::turn',
           '回报待处理时提前跳过 sg_abandon，遗留的盘片数量经回报计入控制盒占用。后续确认不再经过归还逻辑。',
           '一张果蔬签低电，首次留待处理。换满电电池并取回成功回单。核对回条待领数与机房字盘在占数。',
           [1,0,0],[result['sent'],report['replies_due'],report['busy']],'234')


def distant(v,a):
    panel(v,cabinet=401)
    bind(v,sku=MILK,address=40112)
    run=advance(v)
    line=run['rows'][0]
    doc=v.get(P)
    a.note(393,'价签机房','FFI 整数符号','四楼 401 架 12 号已编到正确签面，回执却带回负地址',
           'foundation/rail_port.py::Notice.address',
           'C 的 uint16_t 地址在回执映射为有符号短整数；编版和图像仍用无符号值，落位时查不到对应夹条。',
           '四楼第 401 架 12 号位登记鲜奶，单张下发并核对签位号与下发结果。两处地址均在设备范围内。',
           [40112,40112,1],[line['address'],line['device']['address'],doc['sheets']],'144')


def half_price(v,a):
    panel(v)
    bind(v,unit='jin',face='paper')
    raw=v.get('/products/'+FRUIT)['price']
    path=create(v)
    delivery=v.post(path+'/send')
    legacy=v.get(path+'/paper')['items'][0]
    a.note(394,'价签机房','交换文件计量','门店编制的半公斤纸签机读卡已经在基价上换算过一次',
           S+'rates.py::label_value',
           '机读卡的基准字段约定按公斤保留。制版发送方只对老式纸签提前按 500 克折算，独立制卡室再次折半。',
           '洛川红富士按公斤售，夹条用 500 克纸签。门店编版，整批机读卡交独立制卡室出领签单，对照基价和应显示金额。',
           [raw,(raw+1)//2],[legacy['price'],legacy['amount']],'145',related=[395],
           notes='同一版直达柜上的实显为 %s，来自发送与接收两处偏差抵消。'%delivery['rows'][0]['device']['price'])
    text=('签位,货号,印字,型号,单位,币种,正常价,附注\r\n'
          '001-01,P000003,洛川红富士,paper,500克,CNY,15.80,散称\r\n')
    from_press=v.post('/rail/punch',panel='A',text=text)
    reprint=v.post('/rail/import',panel='A',content=from_press['content'])
    link=L+reprint['id']
    v.post(link+'/review',action='approve')
    v.post(link+'/send')
    observed=v.get(P)['items'][0]['image']
    a.note(395,'价签机房','接收端计量','独立制卡台的公斤基价在旧纸签 500 克栏原样显示',
           'foundation/rail/dial.c::selling_unit',
           '旧纸签在 SG_JIN 分支直接采用公斤基价，仅双屏等机型执行 500 克换算。门店旧发送端恰好已折半。',
           '独立制卡台以每公斤 15.80 元出 500 克机读卡，门店导入、核准、下发，以领签单和称半公斤的金额比对实显。',
           [1580,790,790],[from_press['items'][0]['price'],from_press['items'][0]['amount'],observed['price']],
           '145',related=[394],notes='门店直发的标签不能因单边修复而从正常变为减半。')


def delay(v,a):
    panel(v)
    bind(v)
    first=advance(v,hold=True)
    price=v.get('/products/'+FRUIT)['price']+100
    v.post('/products/'+FRUIT+'/price',price=price,reason='第三批鲜果')
    advance(v)
    v.post(C+first['id']+'/confirm')
    image=v.get(P)['items'][0]['image']
    a.note(396,'价签机房','乱序回条','旧价格的挂起回条到达后，覆盖已写入的最新价格',
           S+'courier.py::update',
           '收件以控制盒和地址直接覆盖实显，未保留已应用的更高编版序号。',
           '原价下发先暂留回条。同一签位变价并下发，新价已显示后再领第一份回条。对照收银价与货架实显。',
           price,image['price'],'134',origin='natural')


def replacement(v,a):
    panel(v)
    bind(v)
    old=advance(v,hold=True)
    v.post(P+'/slots/101/remove',memo='端架换货')
    bind(v,sku=BREAD)
    v.post(C+old['id']+'/confirm')
    label=v.get(P)['items'][0]
    foreign=bool(label['image'] and label['image']['sku']!=label['sku'])
    a.note(397,'价签机房','插座易主','换品后旧柜回条填到了还未下发新卡的同号签位',
           S+'courier.py::update',
           '只查签位是否在用，不核对绑定序号。原插座重接另一个商品后收到的前任指示仍能点亮空签。',
           '苹果签先暂留回条。摘除后把同一位置装给面包，尚未发第二版时领回苹果签。检查是否出现外货号。',
           False,foreign,'134',related=[396],origin='natural')


def overlap(v,a):
    panel(v)
    v.post(P+'/bind',items=[dict(address=101,sku=FRUIT),dict(address=102,sku=MILK)])
    cycle=advance(v,defer=[102])
    n=cycle['held']
    receipts=v.post(P+'/collect')
    a.note(398,'价签机房','前台计数','补收一张暂留回条却把已经签收的联数也计入本次收件',
           S+'courier.py::collect',
           '按整批发送累计数汇总补领结果，先前已直接写入的签位被加到本次领回数量。',
           '两张同时下发，其中一张暂留。先看已经写入的一张，然后在控制盒批量领取剩余回条，核对本次领回数。',
           n,receipts['sent'],'223',origin='natural')


def detached(v,a):
    panel(v)
    bind(v)
    walk=v.post('/rail/surveys',panel='A',machine=True)
    root='/rail/surveys/'+walk['id']
    v.post(root+'/refer')
    advance(v)
    v.post(root+'/check',items=[{'address':101,'machine':True}])
    signed=v.response(root+'/close')
    outstanding=v.get('/floor/checks',batch=walk['id'],state='open')['total']
    a.note(399,'商品巡架','跨库协同','已转办的巡签单复读正常后可直接结单，楼面巡架仍挂待办',
           S+'survey.py::register',
           '再次读柜把已转办覆盖成相符，跳过会签，原巡架单既未同步结清也不再可从本单签回。',
           '空签开始巡签并转楼面。换签后从原单复读，尝试结单，查看是否表面已经结束而楼面还有同单待办。',
           False,signed.get('status')=='closed' and outstanding>0,'244',origin='natural')


def relayed(v,a):
    panel(v)
    bind(v)
    text=('签位,货号,印字,型号,单位,币种,正常价,附注\r\n'
          '001-01,P000003,洛川红富士,paper,千克,JPY,360,果物\r\n')
    remote=v.post('/rail/punch',text=text)
    offer=v.response('/rail/import',panel='A',content=remote['content'])
    if offer.get('id'):
        key=L+offer['id']
        if 'error' not in v.response(key+'/review',action='approve'):
            v.response(key+'/send')
    label=v.get(P)['items'][0]['image']
    a.note(400,'价签制卡','异地卡片','本店错收外币机读卡后，把外币金额直接挂到本地同号商品',
           S+'orders.py::file_rows',
           '按签位接收外店价签，使用源卡片币种和金额，已知的本地商品和币种仅用于复核表头。',
           '制卡室为日本店制作以日元标价的公斤签。江湾误选同货号、同签位的机读卡并走通常核准下发，查能否挂成日元。',
           False,bool(label and label['currency']=='JPY'),'133',origin='natural')


scenarios=[gang,spares,distant,half_price,delay,replacement,overlap,detached,relayed]
