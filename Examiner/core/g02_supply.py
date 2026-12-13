"""集采、仓储和门店三方对账。接口按实际作业顺序调用。"""

MILK = 'P000001'
TEA = 'P000015'
TOAST = 'P000002'


def po(v, count, sku=MILK, **extras):
    supplier = extras.pop('supplier_id', 'S0001')
    amount = {'sku': sku, 'qty_milli': count}
    return v.post('/purchases', supplier_id=supplier, lines=[amount], **extras)


def receive(v, order, rows=None):
    path = '/purchases/' + order['id'] + '/receive'
    return v.post(path, lines=rows) if rows else v.post(path)


def lots(v, sku, **data):
    return v.get('/stock/lots', sku=sku, **data)['items']


def on_hand(v, sku):
    return v.get('/stock', sku=sku)['items'][0]['on_hand_milli']


def partial(v, a):
    order = po(v, 10000)
    receive(v, order, [dict(sku=MILK, qty_milli=7000, rejected_milli=2000, reason='封膜破损')])
    replen = v.get('/stock/replenish', sku=MILK)
    a.note(15, '采购管理', '在途', '分批验收后补货建议仍计入全量采购',
           'services/stock/inquiry.py::replenish', '求和用订货数量，未扣累计实收',
           '订十瓶，到七瓶拒收两瓶，查看补货建议的在途。',
           5000, replen['incoming_milli'], '232')
    source = v.post('/stock/transfer', to_warehouse_id='WH02',
                    lines=[dict(sku=TOAST, qty_milli=5000)])
    detail = v.post('/transfers/' + source['id'] + '/receive',
                    lines=[dict(sku=TOAST, qty_milli=2000, rejected_milli=1000)])
    totals = v.get('/stock/overview', warehouse_id='WH02')
    a.note(16, '仓储管理', '调拨', '部分签收退回后调入仓的在途汇总偏高',
           'services/stock/inquiry.py::overview', '在途看板只减已收量，未排除退回原仓的拒收量',
           '发五袋吐司到松港，签收两袋，退回一袋，核对调拨单与松港看板。',
           detail['in_transit_milli'], totals['in_transit'], '222')
    v.post('/transfers/' + source['id'] + '/cancel', reason='余货返仓')
    after = v.get('/transfers/' + source['id'])
    a.note(17, '仓储管理', '单据追溯', '撤销剩余调拨后丢失首批入库流水指针',
           'services/stock/transfer.py::admit', '返仓单元将已写入的 receiver_movement 更新为空值',
           '同笔调拨部分签收后撤回剩余数量，查询曾经入库的明细。',
           True, bool(after['lines'][0]['receiver_movement']), '333')


def terms(v, a):
    today = v.get('/status')['business_date']
    choice = v.get('/sourcing/offers', sku=MILK, qty_milli=1000)[0]
    a.note(18, '采购管理', '单位换算', '一瓶鲜奶报价已达到整单包邮门槛',
           'services/purchasing/vendors.py::compare', '最小货币单位乘千分数量，忘记除以一千再比较',
           '查看晨牧乳业供应一瓶鲜奶的运费提示，门槛为1000元。',
           False, choice['free_freight'], '222')
    v.post('/suppliers/S0001/agreements', sku=MILK, price=630,
           start='2026-01-01', end=today, min_milli=6000)
    first = po(v, 6000)
    a.note(19, '采购管理', '日期边界', '到期日的整箱协议价提前失效',
           'services/purchasing/vendors.py::lookup', '协议截止日被当成右开端点',
           '登记今天到期的协议价6.30，起订6瓶，当天下单六瓶。',
           630, first['lines'][0]['cost'], '222')
    v.post('/suppliers/S0001/agreements', sku=MILK, price=640,
           start='2025-01-01', end='2027-07-10', priority=2, delivery_days=0)
    express = v.get('/sourcing/offers', sku=MILK, qty_milli=20000)[0]
    a.note(20, '采购管理', '合同', '当日送达条款被供应商常规时效覆盖',
           'services/purchasing/vendors.py::compare', '将协议的零天承诺误作未填写',
           '给默认1天交付的供方签当日到货协议，查看采购比价页。',
           0, express['delivery_days'], '322')
    receive(v, first)
    score = v.get('/suppliers/S0001/performance')['purchasing']
    po(v, 3000)
    rated = v.get('/suppliers/S0001/performance')['purchasing']
    a.note(21, '采购管理', '绩效口径', '未到交货日的在订合同拉低准时率',
           'services/purchasing/vendors.py::performance', '分母包含待交付订单，与已送达口径不一致',
           '首单提前到，追加一笔未到期的订单，比较送达准时率。',
           score['on_time_bp'], rated['on_time_bp'], '332')


def order_maintenance(v, a):
    order = po(v, 18000, freight=800, discount=500, expected='2027-01-15')
    revised = v.post('/purchases/' + order['id'] + '/revise',
                     notes='更换收货窗口', expected='2027-01-16')
    a.note(22, '采购管理', '金额', '仅改到货日期便丢失整单折让',
           'services/purchasing/ordering.py::revision', '重算应付金额时未扣除原有折扣',
           '18瓶整单优惠5元运费8元，只修订预计收货日。', order['total'], revised['total'], '122')
    a.note(23, '采购管理', '日期同步', '整单顺延后到货跟踪表仍按原日期催货',
           'services/purchasing/ordering.py::revision', '预计到货日只写表头，未更新继承表头的行',
           '未单独设置行日期的采购单从1月15日顺延到16日，查看催货明细。',
           '2027-01-16', v.get('/sourcing/outstanding')['items'][0]['expected'], '233')
    receive(v, order, [dict(sku=MILK, qty_milli=15000)])
    reduced = v.post('/purchases/' + order['id'] + '/revise',
                     lines=[dict(sku=MILK, qty_milli=15000)])
    a.note(24, '采购管理', '订单生命周期', '把分批订单缩到已收量后仍挂在待收列表',
           'services/purchasing/ordering.py::revision', '收货时更新整单状态，修订订货量时未重新判断',
           '18瓶收到15瓶，双方同意订货量降到15瓶再打开采购单。',
           'received', reduced['status'], '232')


def receiver(v, a):
    order = po(v, 3000)
    note = receive(v, order, [dict(sku=MILK,qty_milli=3000,rejected_milli=3000,reason='无冷链凭据')])
    a.note(25, '采购管理', '订单生命周期', '全批拒收后采购单被标为实收部分货品',
           'services/purchasing/receipt.py::receive', '任意未完结的验收都写成 partial',
           '到货三瓶无冷链凭据，整单拒收，检查实际收货进度。', 'ordered', note['status'], '232')
    other = po(v,3000)
    received = receive(v,other)
    detail = v.get('/receipts/' + received['note_id'])
    line = detail['lines'][0]
    lot = lots(v, MILK, receipt=received['note_id'])[0]
    a.note(26, '采购管理', '批次凭证', '按保质期自动计算的到期日未进入验收凭证',
           'services/purchasing/receipt.py::receive_line', '保存了原始空日期，没有回读批次计算值',
           '鲜奶使用默认保质期收货，对照验收凭证和对应实物批次到期日。',
           lot['expires'], line['expires'], '332')
    before = on_hand(v, MILK)
    claim = v.post('/purchases/' + other['id'] + '/return', sku=MILK,qty_milli=1000,reason='外包装破损')
    v.post('/vendor-claims/' + claim['id'] + '/settle', method='replace')
    a.note(27, '采购管理', '退补货', '采用实物换货销账后可用库存未恢复',
           'services/purchasing/receipt.py::settle', '补货销账仅标注结案，没有办理替换品入库',
           '退供一瓶，收妥同规格替换商品并选择补货结清，对照账面量。',
           before, on_hand(v, MILK), '133')


def batch_control(v, a):
    import datetime
    end = datetime.date.fromisoformat(v.get('/status')['business_date']) + datetime.timedelta(days=3)
    note = receive(v, po(v, 3000), [
        dict(sku=MILK,qty_milli=3000,batch='MM01',expires=end.isoformat(),grade='B')
    ])
    lot = lots(v, MILK, batch='MM01')[0]
    nearing = lots(v, MILK, days=3, batch='MM01')
    a.note(28, '仓储管理', '有效期', '临期清单漏掉恰好第三天到期的商品',
           'services/stock/inquiry.py::lots', '到期查询只比较严格小于指定日期',
           '收一批三日后到期的乳品，查看今天起三日内含当日的临期清单。',
           1, len(nearing), '322')
    target = v.post('/stock/lots/'+lot['id']+'/relocate', bin='D02-03',qty_milli=1000)
    a.note(29, '仓储管理', '品质记录', '移出部分批次将二级品恢复为一级品',
           'services/stock/quality.py::relocate', '拆分新建库位批次时省略原 grade，沿用新建默认值',
           'B 级批次三瓶分出一瓶到另一冷藏库位，比较成色等级。',
           'B', target['grade'], '232')
    a.note(30, '仓储管理', '批次追溯', '拆分移库后采购入库记录不能反查全部库存',
           'services/stock/quality.py::relocate', '新批次用移库单代替到货收据，货源查询漏算',
           '按采购验收回单查询所有在库批次，核对移库前后总量。',
           3000, sum(p['qty_milli'] for p in lots(v,MILK,receipt=note['note_id'])), '233')
    bad_move = v.response('/stock/lots/'+target['id']+'/relocate', bin='B02-04')
    a.note(31, '仓储管理', '储位策略', '实际移库忽略冷藏温层',
           'services/stock/quality.py::relocate', '候选位只列冷藏区，确认移库时查询仅检查开放与容量',
           '直接扫描常温整件位 B02-04，将一瓶冷藏鲜奶移入该位。',
           True, 'error' in bad_move, '232')


def batch_distribution(v, a):
    receive(v, po(v, 4000),
            [dict(sku=MILK,qty_milli=2000,batch='CC81',expires='2026-12-15'),
             dict(sku=MILK,qty_milli=2000,batch='CC82',expires='2026-12-18')])
    doc = v.post('/stock/transfer', to_warehouse_id='WH02', lines=[dict(sku=MILK,qty_milli=4000)])
    v.post('/transfers/'+doc['id']+'/receive')
    got = [l for l in lots(v,MILK,warehouse_id='WH02') if l['receipt']==doc['id']]
    a.note(32, '仓储管理', '批次追溯', '跨仓调出两个有效期的货物被合成同一批',
           'services/stock/transfer.py::admit', '验收单用源出库记录首批作为全部数量的来源',
           '各收两瓶先到期乳品两批共四瓶，调入松港并签收，按调拨单核对批号。',
           ['CC81','CC82'], sorted(row['batch'] for row in got), '134')
    v.selling()
    v.order('P000001','P000002')
    detail = v.get('/stock/trace', sku=MILK, batch='K00001')
    a.note(33, '仓储管理', '批次追溯', '同一批号不同品种的售出记录混入单品召回清单',
           'services/stock/inquiry.py::trace_batch', '批存按 sku 过滤而销售追溯只过滤批号',
           '买牛奶和面包各一件，两个开仓品种批号相同，按鲜奶货号和批号反查。',
           [MILK], sorted(r['sku'] for r in detail['sold']), '232')


def inventory_day(v, a):
    v.selling()
    current = on_hand(v, TEA)
    plan = v.post('/cycles', operator='林佳', title='早班临盘', scope={'skus':[TEA]})
    path = '/cycles/'+plan['id']
    v.post(path+'/count', operator='林佳', lines=[dict(sku=TEA,count_milli=current)])
    v.order(TEA)
    v.post(path+'/close', operator='店长')
    a.note(34, '仓储管理', '并发作业', '营业盘点抹去实点后发生的零售出库',
           'services/stock/cycle.py::complete', '将盘点绝对值覆盖当前结存，不折算点数后的流水',
           '茶饮初盘账实相符，上报后发生一笔销售，随后盘点过账。',
           current-1000, on_hand(v, TEA), '143')
    plan = v.post('/cycles', operator='陈平', title='报损复盘', scope={'skus':[TOAST]})
    path = '/cycles/'+plan['id']
    v.post(path+'/count', operator='陈平', lines=[dict(sku=TOAST,count_milli=1000)])
    v.post(path+'/review')
    v.post(path+'/count', operator='王宁', lines=[dict(sku=TOAST,count_milli=0)])
    v.post(path+'/close', operator='店长')
    a.note(35, '仓储管理', '空值与零', '复盘确定零库存仍按初盘过账',
           'services/stock/cycle.py::complete', 'recount_milli取真值回退，复盘为零退回初盘数',
           '初盘登记1袋吐司，复盘确定已售罄，将复盘结果过账。',
           0, on_hand(v, TOAST), '222')


def reserve_day(v, a):
    stock = on_hand(v, MILK)
    v.post('/stock/threshold', sku=MILK,reorder_milli=stock-1000)
    holds = v.post('/stock/reservations', ref='学生餐配送', lines=[dict(sku=MILK,qty_milli=5000)])
    listed = v.get('/stock', sku=MILK,low='1')['total']
    a.note(36, '仓储管理', '有效库存', '低库存清单忽略团购占用',
           'services/stock/inquiry.py::inventory', '警戒线用实物数过滤，汇总和销售使用可用数',
           '补货阈值为现存减1，预留5瓶后查看低库存名单。', 1, listed, '222')
    v.post('/stock/reservations/'+holds[0]['id']+'/release',qty_milli=3000)
    row = v.get('/stock/reservations',ref='学生餐配送')['items'][0]
    a.note(37, '仓储管理', '预留状态', '团购部分释放后仍显示原待拣量',
           'services/stock/reservations.py::list_items', '待拣计算只扣实际发货，未扣释放数量',
           '预留5瓶再释放3瓶，复核待拣行。', 2000, row['pending_milli'], '222')
    lot = lots(v, MILK)[0]
    blocked = v.response('/stock/lots/'+lot['id']+'/condition',status='held',reason='抽检取样')
    quantity = v.get('/stock',sku=MILK)['items'][0]['available_milli']
    a.note(38, '仓储管理', '冻结顺序', '整批质检冻结造成负可用量并遗留有效预留',
           'services/stock/quality.py::reclassify', '冻结批次时仅累加不可用数，预留未转缺货或待协调状态',
           '仅有一个批次，预留2瓶，再冻结此批次，查询剩余可用数。',
           True, 'error' in blocked or quantity>=0, '133')


scenarios = [partial, terms, order_maintenance, receiver, batch_control,
             batch_distribution, inventory_day, reserve_day]
