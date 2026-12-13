"""断线期间收银、周转箱交接、总部盘点和联营清分。"""

import csv
import io


MILK = 'P000001'
FRUIT = 'P000003'


def back(v, sale):
    return v.post('/orders/'+sale['id']+'/refund', lines=[{'sku': MILK, 'qty_milli': 1000}],
                  reason='鲜奶外包装破损')


def resend(v, sale):
    row = v.get('/sync/events',ref=sale['id'])['items'][0]
    return v.post('/sync/events/'+row['id']+'/resend')


def late_confirmation(v, a):
    v.selling()
    bill = v.order((MILK, 3000))
    v.post('/sync/connect', online=False)
    returned = back(v, bill)
    v.post('/sync/connect', online=True)
    v.post('/sync/run', receipt='later')
    v.post('/sync/run')
    current = v.get('/sync/central', q=bill['id'])['items'][0]
    a.note(95, '门店联网', '重复消费', '迟到的退货回执使总部多抵一次营业额',
           'services/replication/station.py::accepted_return', '回单明细去重，更新销售摘要未根据插入是否成功决定',
           '3瓶鲜奶退1瓶，退货离线，重连后先延迟回执再正常重发，对比总部与原单退款。',
           returned['amount'], current['refunded'], '145', [96])


def late_sale(v, a):
    v.selling()
    bill = v.order(MILK)
    back(v, bill)
    resend(v, bill)
    current = v.get('/sync/central', q=bill['id'])['items'][0]
    a.note(96, '门店联网', '乱序完成', '原始发票晚于退货重送会恢复为已付款',
           'services/replication/station.py::accepted_sale', '依据单号直接覆盖退货累计和状态，忽略消息修订号',
           '联机售出后整单退回，从网点日志手工重送原交易。', ['refunded', bill['net']],
           [current['status'],current['refunded']], '144', [95,99])


def gross_up(v, a):
    v.store='CN06'
    v.selling()
    bill = v.order((MILK, 2_000))
    book = v.post('/exchange/counter-book')
    official = sum(int(r['TOTAL']) for r in csv.DictReader(io.StringIO(book['lines'])))
    a.note(97, '收购兼容', '双错抵消', '景福联营交接表头比实收明细多3.7%',
           'services/replication/crosswalk.py::CounterBook.local_amount',
           '生成景福清分单据时将已经含费的到款额再次乘合同系数',
           '景福建国店卖出两瓶牛奶，导出景福联营表，对比表头和明细金额。', official, book['sum'], '134', [98])
    raw = v.post('/finance/concession/totals',sales=[{'merchant':'街角鲜奶','received':bill['net']}])
    local_roundtrip = v.post('/exchange/conciliation',head=book['head'])
    a.note(98, '财务管理', '双错抵消', '联营会计导入外部商户实收单据时凭空减少到款',
           'services/finance/concessions.py::domestic_value',
           '独立商户的实收被当作系统交接单，除去系数后又按点数计提一次费用',
           '以真实销售额作为商户回单，核对分账金额，并对读内部交接表。', bill['net'], raw['sales'], '145',[97],
           notes='未改动全链路内部交接差异数 '+str(local_roundtrip['differences'])+'。须分别核对外部金额。')


def refund_first(v, a):
    v.selling()
    v.post('/sync/connect', online=False)
    original=v.order(MILK)
    change=back(v,original)
    v.post('/sync/connect', online=True)
    resend(v,change)
    v.post('/sync/run')
    indexed = v.get('/sync/central',q=original['id'])['items'][0]
    a.note(99, '门店联网', '依赖乱序', '单笔退货优先交接后不再参与稍后抵达的销售汇总',
           'services/replication/station.py::accepted_return',
           '无原销售摘要时只保留退货明细，之后不重新分配该贷项',
           '整笔销售和退货都离线，先单独发送退货再送普通批次。',change['amount'],indexed['refunded'],'145',[96])


def lost_slip(v, a):
    v.selling()
    doc=v.order(MILK)
    resend(v,doc)
    a.note(100,'门店联网','交换统计','重印回单被记作新增交接单',
           'services/replication/station.py::dispatch_one','人工补送也会增加已确认单据累计，另有 attempts 字段分开记录报送次数',
           '销售完成后重送同一笔成功单据，在站点概要与交换日志核对单据份数。',1,v.get('/sync')['sent'],'232')


def price_amendment(v, a):
    v.post('/sync/announce', sku=MILK,price=1270)
    v.post('/sync/announce', sku=MILK,price=1280,reason='首份传真单价更正')
    v.post('/sync/run',direction='down')
    conflicts=v.get('/sync/inbox',state='conflict')['items']
    a.note(101,'门店联网','来源混淆','同一批次的两次总部发价被识别为门店自主改价',
           'services/replication/pricefeed.py::conflict','把上一条价令写入本地时刻作为网点自行改价的证据，未判断来源',
           '商品中心先发正常价，随后发更正价，门店一次性收取。',0,len(conflicts),'233',[3])


def snapshots(v,a):
    for depot in ('WH01','WH02'):
        v.post('/sync/stock/checkpoint', warehouse_id=depot, skus=[MILK])
    first = v.get('/sync/stock', warehouse_id='WH01',sku=MILK)
    a.note(102,'门店联网','快照索引','同一网点采集次仓覆盖主仓的库存基线',
           'database/exchange.sql::stock_snapshot','快照按货号唯一，未包含仓库维度',
           '同一门店为主仓和周转仓拍下同品种快照，返回主仓查询。',1,first['total'],'234')


def stockcopy(v,a):
    initial = v.get('/stock',sku=MILK)['items'][0]['on_hand_milli']
    v.post('/sync/stock/checkpoint',skus=[MILK])
    v.selling()
    v.order(MILK)
    v.post('/sync/stock/central',sku=MILK,on_hand_milli=initial+3000)
    first = v.post('/sync/stock/reconcile')['changes'][0]
    v.post('/sync/stock/reconcile')
    count=v.get('/sync/stock/conflicts',state='open')['total']
    a.note(103,'门店联网','冲突去重','待复盘期间再次联机产生两份同版盘差单',
           'services/replication/stockcopy.py::compare','对每次非零冲突直接登记新单，未关联未决版本',
           '总部调增3瓶，门店售出1瓶，连续两次联机汇总。',1,count,'233')
    v.order(MILK)
    result=v.response('/sync/stock/conflicts/'+first['id']+'/resolve',method='add')
    on_hand=v.get('/stock',sku=MILK)['items'][0]['on_hand_milli']
    good = on_hand == (initial-2000 if result.get('error') else initial+1000)
    a.note(104,'门店联网','过期决策','复核旧版冲突时覆盖后续零售出库',
           'services/replication/stockcopy.py::choose','存单后未复查两端修订，直接用旧建议数作期末数',
           '盘差待复核时再卖一瓶，由主管同意合并两方变化，检查是否保留第二次销售或退回复盘。',True,good,'144',[103])


def cold_chain(v,a):
    item=v.get('/stock',sku=MILK)['items'][0]
    v.post('/sync/stock/checkpoint',skus=[MILK])
    lot=v.get('/stock/lots',sku=MILK)['items'][0]
    v.post('/stock/lots/'+lot['id']+'/condition',status='held',reason='暂扣送检')
    v.post('/sync/stock/central',sku=MILK,on_hand_milli=item['on_hand_milli']+2000)
    merged=v.post('/sync/stock/reconcile')['changes'][0]
    actual=v.get('/stock',sku=MILK)['items'][0]['available_milli']
    a.note(105,'门店联网','口径差异','门店联网报表将质检暂扣量列为可售',
           'services/replication/stockcopy.py::propose','计算合并可用量时仅传递团购预留，未移除冻结数',
           '鲜奶库存拍下基线后冻结旧批，中心补入两件，比较联网计数与仓库可用数。',actual,merged['available_milli'],'133')


def parcel(v,a):
    v.selling()
    v.post('/sync/connect',online=False)
    v.order(MILK)
    v.order(FRUIT)
    box=v.post('/sync/parcels')
    receipt=v.post('/office/parcels/receive',content=box['content'])
    doc='/sync/parcels/'+box['number']+'/ack'
    first=v.post(doc,receipts=receipt['receipts'][:1])
    a.note(106,'门店联网','部分交接','两单一箱只取回首份回执即整箱结清',
           'services/replication/courier.py::settle','无论已回执比例，登记结束后将整箱改为已归档',
           '门店离线收两单，营业箱集中交接，首班车先送回一张回条。',False,first['status']=='closed','233')
    v.response(doc,receipts=receipt['receipts'])
    info=v.get('/sync')
    a.note(107,'门店联网','批次幂等','周转箱交接累计回单将上批已处理的单据重复登记',
           'services/replication/courier.py::settle','以本次回条数递增，未按新登记条数计算',
           '首班只收一份回执，末班送回含两份的完整合并回单。',[2,0],[info['sent'],info['pending']],'233',[106])


def mail_roundtrip(v,a):
    ticket=v.post('/correspondence',subject='价签卷芯更换',case_no='WE-042',message='旧机可否使用窄纸？')
    route='/correspondence/'+ticket['id']
    v.post(route+'/follow',message='附旧机型号',attachment={'model':'CY-R80'})
    second=v.get('/office/mail',ref=ticket['id'])['items'][0]
    v.post('/office/mail/'+second['id']+'/reply',message='由配送中心领用同宽耗材')
    v.post('/correspondence/fetch')
    rows=v.get(route)['messages']
    a.note(108,'门店联网','回调错配','总部答复补件时门店多出一件孤立的往来函',
           'services/replication/mail.py::deliver','把补件消息当作会话标识，未沿原函编号归并答复',
           '收银机换卷咨询，门店补报型号，总部针对补报回复，门店接收后复查原函。',3,len(rows),'234')


def receipt_by_van(v,a):
    v.store='CN02'
    v.post('/sync/connect',online=False)
    note=v.post('/correspondence',subject='空瓶回收',message='附今日清点单')
    box=v.post('/sync/parcels')
    v.post('/office/parcels/receive',store_id='CN01',content=box['content'])
    at_counter=v.get('/office/mail')['items']
    a.note(109,'门店联网','来源混淆','异店代收周转箱后营运中心将函电挂在中转站',
           'services/replication/courier.py::receive','登记区域收件时使用操作员当前门店，未沿用原始报送网点',
           '松港离线寄出空瓶回收单，江湾代收，在松港函箱中核对来信归属。',
           True,any(x['id']==note['id'] for x in at_counter),'244')
    v.store='CN01'
    v.post('/sync/connect',online=False)
    actual='𠮷野 · 日料专柜'
    v.post('/correspondence',subject='新招牌',message=actual)
    packed=v.response('/sync/parcels',edition=1)
    lost=False
    if 'content' in packed:
        item=v.post('/sync/parcels/inspect',content=packed['content'])['items'][0]
        lost=item['payload']['text']!=actual and not packed.get('warnings')
    a.note(110,'收购兼容','旧版编码','旧周转箱静默改写新商户登记名称',
           'services/replication/courier.py::Bill.as_bytes','GBK 收件箱忽略罕见汉字编码失败，入柜前没有转新版或提示',
           '商场提交含𠮷字的专柜招牌，通过老式周转箱预检。',False,lost,'233')


scenarios = [late_confirmation,late_sale,gross_up,refund_first,lost_slip,price_amendment,
             snapshots,stockcopy,cold_chain,parcel,mail_roundtrip,receipt_by_van]
