"""补货例会与入仓跟单。计划号、到货批次、采购和调拨走正常业务流程。"""

from g06_online import day,MILK,FRUIT,RICE
from g08_sales import trading,next_day

ROOT='services/planning/'
MOV='services/reporting/movement.py::'
DEMAND=ROOT+'demand.py::'
RULE=ROOT+'rules.py::'
PLAN=ROOT+'reviews.py::'
OUT=ROOT+'release.py::'
BREAD='P000002'
BASE='/planning/reviews'
ANALYZE='/planning/demand/'+MILK


def stock(v,qty=5000,sku=MILK):
    v.post('/stock/count',sku=sku,count_milli=qty,reason='班后复盘')


def open_plan(v,skus=None,**opts):
    return v.post(BASE,skus=skus or [MILK],show='all',pack_milli=1000,face_milli=24000,**opts)


def card(v,a):
    v.selling()
    day_one=day(v,0)
    before=v.get('/reports/inventory/aging',sku=MILK,as_of=day_one)
    order=v.post('/stock/transfer',to_warehouse_id='WH02',lines=[dict(sku=MILK,qty_milli=3000)])
    left=v.get('/reports/inventory/aging',sku=MILK,as_of=day_one)
    next_day(v)
    v.post('/transfers/'+order['id']+'/receive')
    status=v.get('/reports/inventory/bridge',sku=MILK,range='today')
    a.note(259,'库存分析','跨日在途','次日才收到的调拨使集团期末在途数为负',
           MOV+'bridge','只把统计期内的调出和调入相加，没有期初仍在途的发运',
           '昨晚发出三瓶奶，今日收齐，查询今天日终的在途数。',0,status['in_transit_milli'],'234')
    v.order(MILK)
    after=v.get('/reports/inventory/aging',sku=MILK,as_of=day_one)
    a.note(260,'库存分析','账龄切片','今日售出的鲜奶也从昨日库龄金额中消失',
           MOV+'aging','以今天的批次余量回算历史账龄，仅按入库日筛选',
           '保存昨晚库龄分布，次日销售一瓶后回看昨晚的余额。',left['total'],after['total'],'234')


def proposal(v,a):
    stock(v,10000)
    v.post('/stock/reservations',ref='周末团购',lines=[dict(sku=MILK,qty_milli=2000)])
    value=v.get(ANALYZE,face_milli=10000,pack_milli=1000)
    a.note(261,'补货计划','预留','团购预留已从可用量扣除，再从预计余量扣了一次',
           DEMAND+'Demand.estimate','计算可用量时已扣预留，又把同笔数量作为尚未分配的占用传给预测库',
           '实盘十瓶奶，团购保留两瓶，无近期销量，要求货架始终有十瓶可售。',
           2000,value['advice_milli'],'134')
    active=v.post('/planning/rules',sku=MILK,title='冬季陈列',face_milli=18000)
    v.post('/planning/rules',sku=MILK,title='元旦陈列',face_milli=26000,starts=day(v,12),
           supersedes=active['id'])
    current=v.get(ANALYZE)
    a.note(262,'补货计划','规则换版','预约下周换版使原陈列数提前失效',
           RULE+'publish','登记后继方案时立即把当前规则改成停用，未保留到接班日',
           '本周按十八瓶陈列，提前发布十二天后的二十六瓶口径，复核明日陈列标准。',
           18000,current['policy']['face_milli'],'233')


def horizon(v,a):
    v.selling()
    v.order((MILK,3000))
    trading(v,day(v,6))
    recent=v.get(ANALYZE,history_days=3)
    a.note(263,'补货计划','销量口径','三日预测卡附带上周的出库量',
           DEMAND+'Demand.estimate','已发数量加总了批处理最长的历史窗，未使用本商品实际采用的观察天数',
           '售出三瓶后六天没有销售，取最近三日做需求回顾。',0,recent['issued_milli'],'223')
    for count,offset in [(1000,2),(8000,5)]:
        v.post('/purchases',supplier_id='S0001',expected=day(v,offset),
               lines=[dict(sku=MILK,qty_milli=count)])
    dates=v.get(ANALYZE)
    actual=[[r['date'],r['inbound']] for r in dates['planning']['calendar'] if r['inbound']]
    a.note(264,'补货计划','交货日历','两次约定到货都提前到第一次交货日',
           DEMAND+'arrivals','分日到货表送预测引擎时被压成合计量和最早一天，下游逐日可用曲线提前跳升',
           '安排两日后一瓶、五日后八瓶，核对每日到货曲线和采购承诺。',
           [[day(v,2),1000],[day(v,5),8000]],actual,'234')


def revise(v,a):
    stock(v)
    stock(v,5000,BREAD)
    plan=open_plan(v,[MILK,BREAD])
    path=BASE+'/'+plan['id']
    v.post(path+'/edit',lines=[dict(position=1,planned_milli=10000,explanation='鲜奶半箱')])
    fresh=v.post(path+'/refresh',skus=[BREAD])
    line=fresh['lines'][0]
    a.note(265,'补货计划','重算','缩小货号范围后，面包沿用了原第一行鲜奶的采购批示',
           PLAN+'recalculate','保留采购员手调时用序位存取前次行数据，没有按实际货号关联',
           '在两行计划首行减订鲜奶，回到筛选只看面包，重算时保留批示。',
           [19000,None],[line['planned_milli'],line['explanation']],'134')
    signed=open_plan(v,ceiling=20000)
    path=BASE+'/'+signed['id']
    v.post(path+'/submit')
    v.post(path+'/edit',lines=[dict(position=1,planned_milli=30000)])
    reviewed=v.response(path+'/approve',operator='商品主管')
    bad=reviewed.get('stage')=='approved' and reviewed['totals']['purchase']>reviewed['ceiling']
    a.note(266,'补货计划','审批','待审计划改量越过额度后仍按旧金额签发',
           PLAN+'approve','提交时保留金额，待审中可继续改行，签批不核对当前版本的金额和额度',
           '额度二百元的订单提交后增至三十瓶，办理主管签批，核对能否按原金额放行。',
           False,bad,'133')


def file(v,a):
    plan=open_plan(v,[FRUIT])
    path=BASE+'/'+plan['id']
    v.post(path+'/edit',lines=[dict(position=1,planned_milli=1001)])
    table=v.get(path+'/file')
    reloaded=v.post(path+'/import',text=table['text'])
    a.note(267,'补货计划','称重回写','苹果采购量原样导出再导入差一克',
           PLAN+'overwrite','表格小数先转二进制浮点再截为克，1.001 千克少记一克',
           '采购员填入 1.001 千克，按原表往返一次。',1001,reloaded['lines'][0]['planned_milli'],'223')


def deliveries(v,a):
    stock(v)
    plan=open_plan(v)
    path=BASE+'/'+plan['id']
    v.post(path+'/submit')
    v.post(path+'/approve')
    first=v.post(path+'/release',lines=[dict(position=1,qty_milli=10000)])
    order=first['vouchers'][0]['reference']
    v.post('/purchases/'+order+'/receive')
    carry=v.response(path+'/reorder')
    more=carry.get('totals',{}).get('quantity_milli',0)
    a.note(268,'补货计划','分批追单','尚未下达的第二批在追补时被当成供应短缺',
           OUT+'compare','追补基数用获批量减去实收及在途，漏扣当前计划中还能继续下达的余量',
           '十九瓶分两次下单，第一批十瓶签收，第二批尚未转采购，查看追补是否多开九瓶。',
           0,more,'134')
    rest=v.post(path+'/release')
    order=rest['vouchers'][0]['reference']
    v.post('/purchases/'+order+'/receive')
    v.post(path+'/finish')
    extra=open_plan(v,[MILK,BREAD])
    path=BASE+'/'+extra['id']
    v.post(path+'/edit',lines=[
        dict(position=1,planned_milli=3000,supplier='S0001',expected=day(v,1)),
        dict(position=2,planned_milli=4000,supplier='S0001',expected=day(v,2))])
    grouped=v.post(path+'/dispatch-note',charges={'S0001':650})
    a.note(269,'补货计划','运费','按供应商约定的一次运费被每张分期送货单重复计入',
           OUT+'record','每个到货日的分单都取用同一份供应商级整单运费',
           '同一供方两个交期，计划约定运费合计六元五角，试算两张交办单。',
           650,sum(r['shipping'] for r in grouped['batches']),'233')


scenarios=[card,proposal,horizon,revise,file,deliveries]
