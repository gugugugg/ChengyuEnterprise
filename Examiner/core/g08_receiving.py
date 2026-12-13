"""排车、卸货和承运联交接。"""

from g08_supply import MILK,day

PATH='/inbound/visits'
DIR='services/inbound/'
DOCK=DIR+'office.py::'
HAND=DIR+'handling.py::'
SLOT=DIR+'capacity.py::'
LOG=DIR+'diary.py::'


def book(v,qty=24000,**kw):
    po=v.post('/purchases',supplier_id='S0001',expected=day(v,0),
              lines=[dict(sku=MILK,qty_milli=qty,cost=900)])
    entry={'purchase':po['id'],'carrier':'叶青冷运','trailer':11000,'earliest':'08:30',
           'latest':'12:00','duration':50,**kw}
    reservation=v.post(PATH,**entry)
    return PATH+'/'+reservation['id']


def admit(v,path):
    v.post(path+'/arrive',at='08:24')
    v.post(path+'/unload',at='08:32')


def between(v,a):
    first=book(v)
    v.post('/inbound/schedule')
    arrival=v.get(first)
    second=book(v)
    v.post('/inbound/schedule')
    actual=v.get(second)
    a.note(278,'收货月台','排车间隔','分两次排车时后车占用前车的清洁时段',
           LOG+'intervals','追加派位把原预约的卸货结束作为释放时刻，漏了已分配给清洁班的时间',
           '两辆十一米长的冷藏车同一窗口到货，分两次排入唯一可接的大车月台。核对次车首个空位。',
           arrival['release'],actual['arrival'],'134')
    v.post(first+'/reserve')
    v.post(first+'/absent',reason='供方未发车')
    held=v.get('/inbound/capacity',area='chilled')['areas'][0]
    a.note(279,'收货月台','资源释放','供方失约，已取消预约的箱位仍被占用',
           DOCK+'absent','失约只解除运输预约，和正常取消路径不同，已持有的计划占位继续计算',
           '冷藏车已预留库位，但未到场，月台标记失约，复核冷藏区待卸货体积。',
           0,held['committed'],'233')


def batch(v,a):
    path=book(v)
    v.post('/inbound/schedule')
    v.post(path+'/reserve')
    admit(v,path)
    v.post(path+'/accept',at='09:11',lines=[dict(sequence=1,temperature=3,batch='MZ603')])
    label=v.get(path+'/putaway')['route'][0]['tasks'][0]
    a.note(280,'入库指引','实物批次','验收改用实物生产批号后，上架单仍印预约临时批号',
           HAND+'record_parts','验收批号传给批次账，更新货位任务时只覆盖数量和状态',
           '未报批号先预留四箱位置，卸车登记包装上的 MZ603，核对上架任务。','MZ603',label['batch'],'133',
           origin='natural')


def cartons(v,a):
    v.post('/inbound/cartons/'+MILK,per_case=12000,gross=12900)
    path=book(v)
    v.post('/inbound/schedule')
    manifest=v.post(path+'/pallets')['totals']
    admit(v,path)
    v.post(path+'/accept',at='09:25')
    actual=v.post(path+'/costs',per_case=75)
    a.note(281,'装卸费','实物箱规','供应商改为每箱十二瓶，仍按零售六连包计卸货费',
           HAND+'fees','计算箱数时绕过收货岗的包装实测档案，使用商品主档的销售包装',
           '二十四瓶换为十二瓶一箱，按每箱七角五分结算，比较托盘清单箱数和费用。',
           manifest['cartons']*75,actual['total'],'133',origin='natural')


def short(v,a):
    path=book(v)
    v.post('/inbound/schedule')
    v.post(path+'/reserve')
    admit(v,path)
    v.post(path+'/accept',at='09:21',lines=[dict(sequence=1,qty_milli=18000)])
    summary=v.get(path+'/putaway')['route'][0]['tasks'][0]
    a.note(282,'入库指引','短交','实际到货少一箱，完成的上架指引仍列原四箱重量',
           HAND+'record_parts','缩减实收数量后原货位任务的箱数、体积和毛重没有重算',
           '报到四箱，实际只带来十八瓶共三箱，复核已完成的上架计划。',
           [3,18300],[summary['cartons'],summary['weight']],'233',origin='natural')
    fee=v.post(path+'/depart',at='09:26',charges={'per_case':100})['settlement']
    a.note(283,'装卸费','实装数量','实到三箱仍按预约四箱结算装卸费',
           HAND+'fees','计费基数取预约量，未改为实卸的验收和拒收之和',
           '预约二十四瓶只带来十八瓶，按每箱一元离场结账。',300,fee['total'],'133',origin='natural')


def change(v,a):
    path=book(v)
    v.post('/inbound/schedule')
    v.post(path+'/reserve')
    v.post(path+'/reschedule',day=day(v,4),reason='改为下周到')
    report=v.get('/inbound/capacity',area='chilled')
    a.note(284,'收货月台','改约','改到下周重新排队，原时段预留量一直留在当天库容',
           DOCK+'change','恢复未排期状态时清空了月台日期，却沿用不带生效日期的原上架预占',
           '当日已排车并预占库位，供方改至四天后重新排车，查询当日承诺给已排车次的库容。',
           0,report['areas'][0]['committed'],'234',origin='natural')


scenarios=[between,batch,cartons,short,change]
