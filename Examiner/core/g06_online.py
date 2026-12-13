"""线上履约的门店、配送中心、商城及通知记录。"""

from datetime import date,timedelta

requires_office = True
MILK = 'P000001'
FRUIT = 'P000003'
RICE = 'P000005'


def buy(v,*items,**form):
    rows=[]
    for item in items or (MILK,):
        if isinstance(item,str):
            item=(item,1000)
        if isinstance(item,tuple):
            item={'sku':item[0],'qty_milli':item[1]}
        rows.append(item)
    base=dict(recipient='凌然',phone='021-55510128',delivery='delivery',address='江湾路门卫室',lines=rows)
    return v.post('/web-orders',**{**base,**form})


def act(v,ticket,actions,**values):
    result=ticket
    for name in actions.split():
        result=v.post('/web-orders/'+ticket['id']+'/'+name,operator='郑敏',**values)
    return result


def day(v,days=1):
    today=date.fromisoformat(v.get('/status')['business_date'])
    return (today+timedelta(days=days)).isoformat()


def window(v,first='12:00',last='14:00',**kw):
    return v.post('/online/windows',**{'day':day(v),'starts':first,'ends':last,'capacity':5,**kw})


def shift_route(v,a):
    midday=window(v)
    evening=window(v,'17:00','19:00')
    doc=act(v,buy(v,slot_id=midday['id']),'pay')
    act(v,doc,'reschedule',slot_id=evening['id'])
    previous=v.get('/online/windows/'+midday['id'])
    a.note(125,'电商履约','容量回滚','已付款订单改约不释放原时段名额',
           'central/commerce/cn/chengyu/commerce/DeliverySlots.java::move',
           '旧名额释放分支只覆盖待付款阶段，改约晚于收款仍可占用下一个时段',
           '创建中午和傍晚两个时段，午班订单支付成功后改约到傍晚，查午班可约剩余量。',5,previous['remaining'],'134')


def tariff(v,a):
    service='fresh-room'
    v.post('/online/tariffs',service=service,name='日间同城生鲜',base_amount=500,included_grams=2000,
           step_grams=500,step_amount=150,cold_amount=210,free_at=5800)
    line=v.post('/online/shipping-quote',service=service,weight_grams=2750,gross=2900,chilled=True)
    a.note(126,'电商履约','旧版计量','同城续重不足一档时漏记最后一档',
           'central/link/cn/chengyu/link/DeliveryRate.java::explain',
           '使用整除得到续重档数，没有将不足一档进位',
           '首重2kg费用5元，续重500克1.50元，保温箱2.10元，货重2750克。',1010,line['fee'],'232')
    free=v.post('/online/shipping-quote',service=service,weight_grams=3000,gross=5900,chilled=True)
    a.note(127,'电商履约','运费优惠','达额只免首重却连同超重费一起免除',
           'central/link/cn/chengyu/link/DeliveryRate.java::explain',
           '续重计价位于未达额分支内，免首重后不再读取续重档数',
           '同一卡3kg满免首重，仍须收两档续重和温控箱。',510,free['fee'],'232',[126])
    end=day(v)
    v.post('/online/tariffs',service='festival',name='专柜月末次日达',base_amount=400,
           start_on=day(v,0),end_on=end)
    final=v.response('/online/shipping-quote',service='festival',day=end,weight_grams=2000,gross=500)
    a.note(128,'电商履约','有效期','专柜运价表到期当日已无法试算',
           'central/commerce/cn/chengyu/commerce/DeliveryQuote.java::select',
           '生效日含当天，结束日用严格大于，整天提前停止接单',
           '发布次日到期的专柜报价表，试算次日两千克送货。',400,final.get('fee',final.get('error')),'222')


def expired(v,a):
    doc=act(v,buy(v,delivery='pickup'),'pay')
    until=day(v)+'T10:00:00+08:00'
    v.post('/stock/reservations/expire',until=until)
    reservation=v.get('/stock/reservations',ref=doc['id'])['items'][0]
    a.note(129,'电商履约','保留期限','付款成功后仍按未付款时限自动释放商品',
           'services/commerce/postings.py::receive_money','支付后仅记资金渠道，未将仓储预留转换为履约占用',
           '付款后选择次日自提，仓库按次日到期预留清单核销，再查询仍未提货的订单。','held',
           reservation['status'],'144',['JUDGE-008'])


def wrong_address(v,a):
    doc=act(v,buy(v),'pay pick ship',tracking='QP-1262')
    amended=v.response('/web-orders/'+doc['id']+'/modify',address='新街2号')
    seen=v.get('/online/register/'+doc['id'])['deliveries'][0]
    mixed='error' not in amended and seen['address']!=amended['address']
    a.note(130,'电商履约','地址分叉','已交承运商的订单事后改址只更新商城',
           'central/commerce/cn/chengyu/commerce/Fulfilment.java::modify',
           '已发货仍算未完结状态，变更时无承运确认或禁止直接改址的分支',
           '订单出库后客户要求改址，比较客服页与发给配送员的运单是否矛盾。',False,mixed,'134')


def pickup_counter(v,a):
    doc=act(v,buy(v,delivery='pickup'),'pay pick ship',point='门口一号柜')
    path='/web-orders/'+doc['id']
    moved=v.post(path+'/point',point='二层冻品柜',shelf='B29')
    ready=v.get('/online/notices',order_id=doc['id'],topic='ready')['items']
    a.note(131,'电商履约','通知内容','顾客尚未收到通知时换柜，待发短信仍引导去旧柜',
           'central/commerce/cn/chengyu/commerce/Fulfilment.java::changePoint',
           '移柜只写自提表和事件，没有撤换未发出的提货通知',
           '自提消息在队列时由一楼移交二楼，检查短信待发表。',True,
           any(moved['pickup']['point'] in r['message'] for r in ready),'233')
    changed=v.post(path+'/modify',phone='021-55510688',recipient='方静')
    point=changed['pickup']
    a.note(132,'电商履约','代收信息','更正自提联系人未修改柜台持有的代收登记',
           'central/commerce/cn/chengyu/commerce/Fulfilment.java::modify',
           '改动商城联系人后未同步已备妥的自提记录',
           '自提商品已到柜，客户更换到店人和电话号码，对照自提簿。',
           [changed['recipient'],changed['phone']],[point['owner'],point['notify_to']],'233',[131])


def box_labels(v,a):
    doc=act(v,buy(v,(RICE,5000)),'pay pick',capacity_grams=18000)
    maximum=max(p['weight_grams'] for p in doc['parcels'])
    a.note(133,'电商履约','包装拆分','五袋五千克大米被装入一个额定18kg的箱子',
           'central/link/cn/chengyu/link/ParcelClass.java::include','整行视为一件，超过容量时只重开一箱，未按可分件数拆分',
           '购买五袋5kg大米，按18kg标准箱拣货，在装箱单上核对每箱毛重。',True,maximum<=18000,'234')
    ref=doc['parcels'][0]['id']
    v.post('/online/boxes/'+ref+'/seal',seal='QC-4157')
    replacement=v.response('/web-orders/'+doc['id']+'/repack',capacity_grams=15000)
    before=v.get('/web-orders/'+doc['id'])
    trace=any('QC-4157' in str(row) for row in before['events']+before['parcels'])
    a.note(134,'电商履约','封签交接','封箱后重新装箱丢失原封签核销记录',
           'central/commerce/cn/chengyu/commerce/PackingBench.java::repack',
           '按订单删除全部箱记录再装，未保留封签或拆封凭据',
           '质量员签封，拣货岗要求调小周转箱重装。应拒绝或保留旧封签去向。',True,
           'error' in replacement or trace,'233')


def channel_receipts(v,a):
    sale=act(v,buy(v),'pay')
    one=v.get('/online/notices',order_id=sale['id'])['items'][0]
    v.post('/online/notices/'+one['id']+'/send',external_number='000116')
    v.store='CN02'
    other=act(v,buy(v),'pay')
    two=v.get('/online/notices',order_id=other['id'])['items'][0]
    v.post('/online/notices/'+two['id']+'/send',external_number='000116')
    v.store='CN01'
    found=v.post('/online/notification-receipt',external_number='000116',received=True)
    a.note(135,'电商履约','回执错配','不同营业厅的短信平台流水相同，回执发给最新一单',
           'central/commerce/cn/chengyu/commerce/NoticeDesk.java::receipt',
           '按本地服务商序号跨营业厅查询最新任务，缺失渠道归属',
           '两店各自的服务商流水均为000116，先确认第一家，查看回写的订单。',True,
           found['order_id']==sale['id'],'144')


def same_channel(v,a):
    ref='082117'
    first=buy(v,external_id=ref,channel='telephone')
    v.store='CN02'
    other=buy(v,FRUIT,external_id=ref,channel='telephone')
    a.note(136,'电商履约','多店序号','同日来电单号相同，第二家门店收到第一家的实单',
           'central/commerce/cn/chengyu/commerce/OrderEntry.java::existing',
           '工作站用本店渠道序号查重，总部用全体网点渠道序号查重',
           '所属营业厅各自出具相同电话订货序号，江湾买鲜奶，松港买苹果。',
           ['CN02',FRUIT],[other['store_id'],other['lines'][0]['sku']],'144')


def co_load(v,a):
    doc=act(v,buy(v,{'sku':MILK,'qty_milli':1000,'warehouse_id':'WH02'},FRUIT),'pay pick')
    for item in doc['parcels']:
        line={row['position']:row['warehouse_id'] for row in doc['lines']}
        sources=[line[p['position']] for p in item['contents']]
        if any(x!=item['warehouse_id'] for x in sources):
            mismatch=True
            break
    else:
        mismatch=False
    a.note(137,'电商履约','多仓拆分','两仓分别备货却共用一个主仓冷藏箱',
           'central/commerce/cn/chengyu/commerce/PackingBench.java::pack',
           '按温层合箱，写箱号时无条件登记订单主仓，忽略每行预留仓库',
           '一个冷藏订单分配远仓牛奶和本仓水果，核对物理装箱单是否有异地混装。',False,mismatch,'144')


def shift_capacity(v,a):
    time=window(v,capacity=2)
    doc=act(v,buy(v,slot_id=time['id']),'pay pick ship')
    other=act(v,buy(v,MILK,slot_id=time['id']),'pay pick ship complete')
    response=v.response('/online/windows/'+time['id']+'/adjust',capacity=1)
    a.note(138,'电商履约','配送容量','已发车和已送达占位被忽略，主管可把当班容量调成负余量',
           'central/commerce/cn/chengyu/commerce/DeliverySlots.java::adjust',
           '变更仅校验未发车预约数，未参照在途和已完成名额',
           '两单中一单在途一单已送达，临时缩减时段容量至1，检查能否维持非负余量。',
           True,'error' in response or response['remaining']>=0,'233')


def same_store_slot(v,a):
    earlier=window(v)
    v.store='CN02'
    result=v.response('/web-orders',recipient='江女士',phone='021-55510251',delivery='delivery',
         address='松港东路',slot_id=earlier['id'],lines=[{'sku':MILK,'qty_milli':1000}])
    a.note(139,'电商履约','跨店改派','切换下单门店后沿用旧店选择的时段仍能成交',
           'central/commerce/cn/chengyu/commerce/DeliverySlots.java::book',
           '时段校验仅查看名额、启用及截止时间，未核验配送门店',
           '下单前在江湾选好时段，改为松港店继续提交，确认分配给当前店或要求重选。',True,
           'error' in result or result.get('slot',{}).get('store_id')==v.store,'233')


scenarios=[shift_route,tariff,expired,wrong_address,pickup_counter,box_labels,channel_receipts,
           same_channel,co_load,shift_capacity,same_store_slot]
