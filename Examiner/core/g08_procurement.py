"""商品部评议。业务对象从建议量、供应商回标一直跟到采购实收。"""

from g08_supply import MILK,BREAD,BASE,stock,open_plan
from g08_sales import next_day,day


ROOT='services/purchasing/'
ALT='services/planning/alternatives.py::'
R='services/planning/release.py::'
I=ROOT+'invitations.py::'
A=ROOT+'awards.py::'
P=ROOT+'performance.py::'
QUOTES='/sourcing/events'
FIRST='S0001'
OTHER='S0026'


def event(v,qty=19000,**props):
    data={'lines':[dict(sku=MILK,qty_milli=qty)],'suppliers':[FIRST,OTHER],
          'expected':day(v,5),**props}
    opened=v.post(QUOTES,**data)
    return QUOTES+'/'+opened['id']


def reply(v,path,price,supplier=FIRST,**kwargs):
    return v.post(path+'/reply',supplier_id=supplier,
                  lines=[{'line':1,'pack_cost':price,'pack_milli':6000,'dispatch_days':1,**kwargs}])


def nominate(v,path):
    v.post(path+'/nominate')
    v.post(path+'/approve',operator='宋倩')


def split(v,a):
    stock(v)
    v.post('/stock/count',warehouse_id='WH02',sku=MILK,count_milli=25000,reason='晚间复盘')
    plan=v.post(BASE,skus=[MILK],face_milli=24000)
    path=BASE+'/'+plan['id']
    changed=v.post(path+'/distribute',pack='case')
    a.note(270,'地区调剂','建议量','同一项建议拆成调拨和采购，建议数与目标陈列倍增',
           ALT+'add_row','分拆时复制了同个货号的完整预测数，审议表直接逐行加总',
           '一笔二十四瓶的建议，十二瓶转调拨，核对整单最初建议总量。',
           plan['totals']['suggested_milli'],changed['totals']['suggested_milli'],'233',origin='natural')
    v.post(path+'/submit')
    v.post(path+'/approve')
    issues=v.post(path+'/release')['vouchers']
    for doc in issues:
        if doc['source']=='purchase':
            po='/purchases/'+doc['reference']
            v.post(po+'/receive',lines=[dict(sku=MILK,qty_milli=9000)])
            v.post(po+'/short-close',reason='缺三瓶')
        else:
            v.post('/transfers/'+doc['reference']+'/receive',
                   lines=[dict(sku=MILK,qty_milli=11000,rejected_milli=1000)])
    v.post(path+'/finish',reason='采购差三，调拨差一，合并追补')
    carry=v.post(path+'/reorder')
    a.note(271,'补货计划','差额追单','两个渠道补同种货，追单只补了最后一个渠道的不足',
           R+'carry','按货号生成追补量字典时后面的行冲掉已记的短供数量',
           '十二瓶向供应商购入只到九瓶，十二瓶调拨只收十一瓶，差额发起追单。',
           4000,carry['totals']['quantity_milli'],'134',origin='natural')


def refused(v,a):
    path=event(v)
    reply(v,path,4750)
    reply(v,path,5100,OTHER)
    v.post(path+'/decline',supplier_id=FIRST,reason='提前停产')
    winner=v.get(path+'/matrix')['rows'][0]
    a.note(272,'采购询价','回标有效性','先报价后谢绝的供应商仍排第一',
           I+'decline','谢绝记录仅写入参会表，尚未撤回的报价依然进入比价表',
           '两家报同规格鲜奶，低价供方停产退出，再打开单品比价表。',
           OTHER,winner['selected_supplier'],'133')


def version(v,a):
    path=event(v,30000)
    reply(v,path,5100,breaks=[dict(at_packs=5,pack_cost=4600)])
    reply(v,path,4900,OTHER)
    old=v.get(path+'/matrix')['rows'][0]
    form=v.get(path+'/form',supplier_id=FIRST)
    v.post(path+'/file',supplier_id=FIRST,text=form['text'])
    now=v.get(path+'/matrix')['rows'][0]
    a.note(273,'采购询价','报价往返','打印给供方复签的回单重新导入后抹掉满五件阶梯价格',
           I+'export','回单只输出基础价，按回单生成的新报价完整覆盖含阶梯的版本',
           '一供方报价五件起优惠，另一家报固定价，原表复签导回后核对中选及应付。',
           [old['selected_supplier'],old['expected_payment']],
           [now['selected_supplier'],now['expected_payment']],'134')


def inherited(v,a):
    stock(v)
    plan=open_plan(v)
    path=BASE+'/'+plan['id']
    source=v.post(QUOTES,plan_id=plan['id'],suppliers=[FIRST,OTHER])
    compare=QUOTES+'/'+source['id']
    reply(v,compare,5000)
    reply(v,compare,5200,OTHER)
    nominate(v,compare)
    contract=v.get(compare+'/statement')['sums']
    v.post(compare+'/assign')
    v.post(path+'/submit')
    v.post(path+'/approve')
    release=v.post(path+'/release')['vouchers'][0]
    paid=v.post('/purchases/'+release['reference']+'/receive')
    a.note(274,'采购询价','整件计价','每件五十元共四件，采购回单比成交确认少八分',
           A+'unit_cost','整件拆算成每瓶两位小数后回传，再按整批数量相乘，原件金额没有分配尾差',
           '六瓶每件五十元，采购二十四瓶，成交回填补货单并全部验收，核对应付。',
           contract['payment'],paid['received_cost'],'134',origin='natural')


def freight(v,a):
    stock(v)
    plan=open_plan(v)
    source=v.post(QUOTES,plan_id=plan['id'],suppliers=[FIRST])
    path=QUOTES+'/'+source['id']
    reply(v,path,5100,carriage=750)
    nominate(v,path)
    expected=v.get(path+'/statement')['sums']['payment']
    v.post(path+'/assign')
    plan_path=BASE+'/'+plan['id']
    v.post(plan_path+'/submit')
    v.post(plan_path+'/approve')
    batch=v.post(plan_path+'/dispatch-note')
    a.note(275,'采购询价','费用回填','询价议定的配送费在回填补货计划后消失',
           A+'deliver_to_review','转回审议表只修改单价和交期，没有递交已经确认的承运费用',
           '货款二百零四元、运费七元五角，按询价结果更新计划，试开采购单。',
           expected,batch['total'],'133',origin='natural')


def assessed(v,a):
    v.selling()
    first=day(v,0)
    po=v.post('/purchases',supplier_id=FIRST,lines=[
        dict(sku=MILK,qty_milli=2000,expected=first),dict(sku=BREAD,qty_milli=3000,expected=day(v,1))])
    path='/purchases/'+po['id']
    v.post(path+'/receive',lines=[dict(sku=MILK,qty_milli=2000)])
    next_day(v)
    v.post(path+'/receive')
    report=v.get('/reports/procurement',supplier_id=FIRST,group='sku')
    score=next(r for r in report['rows'] if r['key']==MILK)
    a.note(276,'供应商考评','交期','同一采购单分日按时交货，首批被错误计迟到',
           P+'tally','以整单结清日计算各行迟到天数，覆盖了较早的实收日',
           '一张单牛奶今日交、面包明日交，各自按期收齐，按货号回看牛奶的准时比例。',
           10000,score['timely_bp'],'234')


def bulk(v,a):
    path=event(v,lines=[dict(sku=MILK,qty_milli=2000),dict(sku=BREAD,qty_milli=1000)])
    v.post(path+'/reply',supplier_id=FIRST,lines=[
        dict(line=1,pack_cost=800,deposit_per_case=50),dict(line=2,pack_cost=1200)])
    nominate(v,path)
    sheet=v.get(path+'/statement')
    assigned=v.post(path+'/assign')['documents'][0]
    a.note(277,'采购询价','周转箱押金','周转箱押金计入询价应付，转采购后未随单或另行挂账',
           A+'deliver_to_purchase','生成采购参数时只纳入商品与运费，逐笔抽取的包装押金未入应付',
           '两瓶奶各有五角包装押金，与一份面包一起成交，核对转出款项与确认书。',
           sheet['sums']['payment'],assigned['total']+assigned.get('deposit',0),'133',origin='natural')


scenarios=[split,refused,version,inherited,freight,assessed,bulk]
