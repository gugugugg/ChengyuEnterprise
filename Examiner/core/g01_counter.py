"""同一营业日先看档案、再到收银台办业务、最后对账。"""


def price_desk(v, a):
    sku = 'P000001'
    path = '/products/' + sku + '/price'
    then = v.post(path, price=1600, reason='冷链运费调整')
    label = v.post('/labels', sku=sku, quantity=3)
    a.note(1, '价格计算', '业务契约', '改价后重打的陈列签仍印集团定价',
           'services/retail/catalog.py::label', '排队时取 list_price，略过已经生效的店价',
           '江湾店将鲜奶改价 16 元，当天打印三张价签并与成交价比对。',
           1600, label['price'], '222')
    seq = v.get('/products', sort='price', limit=600)['items']
    actual = [r['price'] for r in seq]
    a.note(2, '商品中心', '多级价格', '按售价排序时店价只影响显示',
           'services/retail/catalog.py::search', '取页前按集团原价排序，取页后才载入店价',
           '将鲜奶改价为16元后按售价从低到高显示全部在售商品。',
           True, all(x<=y for x,y in zip(actual,actual[1:])), '322')
    v.post(path, price=1390, reason='运费回调')
    latest = v.get('/products/' + sku)
    a.note(3, '价格计算', '时序', '一天内多次改价保留第一次指令',
           'services/retail/catalog.py::price_at', '同日记录按创建时间升序取第一笔',
           '同店同日两次改价16元、13.90元，重新扫码核对价牌。', 1390, latest['price'], '222')
    got = v.response('/prices/' + then['id'] + '/cancel')
    a.note(4, '价格计算', '营业日', '生效中的调价单可直接作废',
           'services/retail/catalog.py::cancel', '只拦截早于当天的改价单，遗漏当日已生效记录',
           '当日改价生效后尝试取消，门店正常流程应另开反向改价单。', True, 'error' in got, '232')
    change = v.post('/products/P000002/price', price=1800, effective='2027-01-05')
    next_change = v.post('/products/P000002/price', price=1920, effective='2027-01-08')
    a.note(5, '价格计算', '生效区间', '连续排期的调价差额没有承接前一档价格',
           'services/retail/catalog.py::adjust_price', '用录入日而非生效日前的现价填写原价',
           '连续预排1月5日18元和1月8日19.20元，两次调价差分别核算。',
           change['price'], next_change['old_price'], '332')


def import_catalog(v, a):
    made = v.post('/products', sku='CT119', barcode='2009765100019', name='本地菜篮',
                  category='新鲜果蔬', price=1280, tax_bp=0, weighted=True, unit='kg')
    a.note(6, '商品中心', '默认值', '免税档案自动套用品类税率',
           'services/retail/catalog.py::register', '新增时将明确的零税率视为空值',
           '录入零税率生鲜组合，查看保存后的计税参数。', 0, made['tax_bp'], '122')
    pack = v.post('/quote', lines=[{'barcode': '9010601', 'qty_milli': 1000}])
    a.note(7, 'POS收银', '单位换算', '扫描六瓶装副码按单瓶计价',
           'services/retail/trade.py::normalize_lines', '取到副码比例后没有乘入销售数量',
           '鲜奶整组六瓶装扫码9010601，柜台输入1组，查看小票明细的瓶数。',
           6000, pack['lines'][0]['qty_milli'], '132')
    old = v.get('/products/P000003')
    added = v.response('/products/P000001/codes', code=old['barcode'], ratio=6)
    a.note(8, '商品中心', '数据一致性', '已有主码仍能绑定到不同商品的包装',
           'services/retail/catalog.py::link_code', '校验副码时未同时核对主档条码表',
           '维护牛奶包装，误填苹果标签上的条码，保存在用副码应被拒绝。',
           True, 'error' in added, '232')
    v.post('/assortments', name='早市', skus=['P000006','P000001','P000004'])
    items = v.get('/products', group='早市')['items']
    a.note(9, '商品中心', '配置生效', '常用商品顺序与柜台排位表不一致',
           'services/retail/catalog.py::search', '商品组筛选只取集合，未读取配置的 sequence',
           '按6、1、4号商品保存早市键盘，重新加载时检查首屏顺序。',
           ['P000006','P000001','P000004'], [r['sku'] for r in items], '322')


def counter_shift(v, a):
    shift = v.selling()
    basket = [{'sku':'P000002','qty_milli':1000,'discount_bp':3000}]
    suspended = v.post('/holds', name='二号客人', lines=basket)
    taken = v.post('/holds/' + suspended['id'] + '/take')
    a.note(10, 'POS收银', '状态恢复', '临期商品挂单后柜台折让被清除',
           'services/retail/counter.py::hold', '保存挂单时只保留货号与数量',
           '吐司七折，先报价，再挂单、取单，检查原折让率。',
           3000, taken['lines'][0].get('discount_bp',0), '222')
    v.post('/shift/float', direction='out', reason='移交保险柜', amount=1000)
    order = v.order('P000001', 'P000008', 'P000002', payments=[{'method':'cash','amount':5000}])
    key = '/shifts/' + shift['id']
    day = v.get(key + '/summary')
    a.note(11, 'POS收银', '现金对账', '班次净现金营业额重复扣减转出款',
           'services/retail/counter.py::accounts', '钱箱净额已减转出款，倒推时再次作减法',
           '开班后向保险柜转出10元，然后现金完成一笔消费。对比净现金营业额与票面应收。',
           order['net'], day['cash_revenue'], '122')
    a.note(12, 'POS收银', '现金对账', '按支付渠道对账未扣顾客找零',
           'services/retail/counter.py::accounts', '汇总 tender.amount 时未扣除 ticket.change',
           '单纯现金支付50元购买牛奶、可颂、吐司，核对现金渠道净收。',
           order['net'], day['payments'][0]['amount'], '222')
    depts = {r['category']:r for r in v.get(key + '/by-department')}
    a.note(13, 'POS收银', '报表口径', '烘焙部按明细行数统计交易笔数',
           'services/retail/trade.py::department_sales', '联接商品行后计数未去重小票',
           '同一笔销售含可颂和吐司两种烘焙品，部组应各按小票计算一笔。', 1,
           depts['现烤烘焙']['tickets'], '322')
    v.post('/shift/close', actual_cash=0, note='全部现金已移交，实物盘点为0')
    summary = v.get(key + '/summary')
    a.note(14, 'POS收银', '空值与零', '实点零元时长短款被抹平',
           'services/retail/counter.py::accounts', '实点零元被当作未提交，用应有金额代入',
           '有现金余额完成交班，实点录入0，查交班汇总。',
           -summary['expected_cash'], summary['difference'], '122')


scenarios = [price_desk, import_catalog, counter_shift]
