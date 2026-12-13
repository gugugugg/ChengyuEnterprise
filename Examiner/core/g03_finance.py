"""收款、退换、结算期间、发票及手工凭证。"""

MILK = 'P000001'
BREAD = 'P000002'


def item(code=MILK, count=1, **opts):
    return {'sku':code,'qty_milli':count*1000,**opts}


def refund(v, key, *lines, **options):
    return v.post('/orders/'+key+'/refund', reason='顾客退回', lines=list(lines), **options)


def several_returns(v, a):
    v.selling()
    incoming = [dict(method='card',amount=1000),dict(method='cash',amount=2870)]
    sold = v.order(item(count=3),payments=incoming)
    docs = [refund(v, sold['id'], item()) for n in range(3)]
    a.note(39,'售后中心','税额尾差','分次退回全部商品后应交销售税有尾差',
           'services/orders/returns.py::allocate','数量累计用于商品金额，税额仍按每次退货量独立四舍五入',
           '鲜奶三瓶整单，连续三次每次退一瓶，求各退款单税额之和。',
           sold['tax'],sum(r['tax'] for r in docs),'133')
    bank = sum(p['amount'] for r in docs for p in r['payments'] if p['method']=='card')
    a.note(40,'售后中心','渠道分摊','多次按原路退款导致银行卡少退一分',
           'services/orders/returns.py::return_methods','渠道按单笔退款切分，不考虑已退渠道累计值',
           '三瓶共3870，刷卡1000现金2870，每次退一瓶直至全部退完，核对银行卡总退款。',
           1000,bank,'133')
    statement = v.get('/finance/trial')
    sales = next(r for r in statement['lines'] if r['account']=='6001')
    a.note(41,'售后中心','累计金额','订单含随单赠品时实收退完即关闭赠品退回入口',
           'services/orders/returns.py::persist','用剩余货款代替剩余可退行判断全部退货状态',
           '售出鲜奶和全额折让的吐司。顾客先退鲜奶再拿回未开封赠品，查票面是否还有可退行。',
           'partial', free_return(v), '233')


def free_return(v):
    sold = v.order(item(), item(BREAD,discount_bp=10000))
    refund(v, sold['id'],item())
    return v.get('/orders/'+sold['id'])['status']


def stock_return(v,a):
    import datetime
    v.selling()
    today = datetime.date.fromisoformat(v.get('/status')['business_date'])
    expires = (today+datetime.timedelta(days=2)).isoformat()
    p = v.post('/purchases',supplier_id='S0001',lines=[item(count=12,cost=440)])
    v.post('/purchases/'+p['id']+'/receive',lines=[item(count=12,expires=expires,batch='C051')])
    priced = v.get('/stock',sku=MILK)['items'][0]
    sold = v.order(MILK)
    links = v.get('/orders/'+sold['id']+'/links')
    issue = next(row['cost'] for row in links['stock'] if row['kind']=='sale')
    outgoing = v.get('/ledger',account='6401',ref=sold['id'])['items'][0]
    a.note(42,'财务总账','成本传递','促销进货拉低移均成本后销售仍结转原主档价',
           'services/retail/trade.py::normalize_lines','小票拷贝主档成本，成本凭证未使用出库流水估值',
           '低价补货12瓶，销售1瓶，在库存流水核对本次发出成本和科目6401借方。',
           issue,outgoing['debit'],'133')
    returned=refund(v,sold['id'],item(), disposition='inspect')
    lot=v.get('/stock/lots',receipt=returned['id'])['items'][0]
    a.note(43,'售后中心','批次追溯','原批退回被延长保质期',
           'services/orders/returns.py::restore','只回传批号没有沿用原批效期，入库按退货日重算',
           '两日后失效批次由卖场售出后原样退回待验，核对批号相同的商品失效日。',
           expires,lot['expires'],'133')
    v.post('/stock/lots/'+lot['id']+'/condition', status='available', reason='验收合格')
    account = next(row for row in v.get('/finance/trial')['lines'] if row['account']=='1407')
    a.note(44,'财务总账','仓财不一致','待验退回转正常库存后在检退货科目没有转回',
           'services/stock/quality.py::reclassify','质检结论只改变批次可用量，未对在检存货作会计重分类',
           '将当天唯一一笔待验退货放行，核对1407在检退货余额。',
           0,account['balance'],'134')


def services(v,a):
    v.selling()
    sold = v.order(item(count=4))
    key = sold['id']
    path='/orders/'+key
    case = v.post('/cases',kind='quality',order_id=key,customer='王女士',
                  reason='瓶盖受挤压',lines=[item(kind='damaged')])
    v.post('/cases/'+case['id']+'/assign',assigned='陈青')
    result=v.post('/cases/'+case['id']+'/refund',operator='陈青')
    flow=v.get('/refunds/'+result['refund_id'])
    a.note(45,'售后中心','状态传递','从质量工单退款会将破损品当成可售品',
           'services/orders/desk.py::refund_case','从服务单投成退货行时只选原行号、货号和数量',
           '受理破损退货，登记商品状态为 damaged，在服务台确认退款，查询退货批次状态。',
           'damaged',flow['lines'][0]['kind'],'133')
    reopened=v.post('/cases/'+case['id']+'/reopen',reason='顾客反馈异议')
    a.note(46,'售后中心','状态重开','重新受理的工单仍显示为上次已解决结论',
           'services/orders/desk.py::reopen','重开仅追加事件，没有清空当前结论，历史已由 events 保留',
           '已解决售后单接到新意见后重新受理，查看当前处理结果。',
           None,reopened['resolution'],'322')
    swap=v.post(path+'/exchange',reason='更换口味',lines=[item()],replacement=[item(BREAD)])
    linked=v.get('/orders/'+swap['replacement_id']+'/links')
    a.note(47,'订单中心','换货追溯','从换出新票无法回溯原小票',
           'services/orders/desk.py::exchange','仅在旧单上挂接新票，反向查单找不到换货来源',
           '凭鲜奶小票换吐司，从新票的关联单据和履历追溯旧单。',
           True, key in str(linked)+str(v.get('/orders/'+swap['replacement_id']+'/timeline')),'333')


def cash_change(v,a):
    start=v.selling()
    sold=v.order(MILK,method='cash')
    v.post('/orders/'+sold['id']+'/correct-payment',position=1,method='card',reason='顾客实际刷卡')
    a.note(48,'POS收银','跨模块对账','现金改刷卡后交班钱箱未扣除原收款',
           'services/orders/history.py::correct','更正了支付渠道和凭证但没有刷新班次的预计现金',
           '整额现金开票，随后凭顾客签购单更正为银行卡，无找零。核对钱箱。',
           start['opening'],v.get('/shift')['expected_cash'],'133')
    related = v.get('/orders/'+sold['id']+'/links')
    a.note(49,'订单中心','关联链','更正收款的凭证未出现在小票对应账务凭证中',
           'services/orders/history.py::references','更正凭证以更正单号为来源，关联查询仅看小票和退货号',
           '查看已经纠正渠道的小票关联单据，核对原销售与更正凭证。',
           ['payment-correction','sale'],sorted(d['kind'] for d in related['vouchers']),'333')


def manual(v,code='1002',counterpart='北门支店',total=12500):
    return v.post('/finance/vouchers',memo='门店暂收转银行',lines=[
        {'account':code,'debit':total,'dimension':'礼品区','counterpart':counterpart},
        {'account':'2242','credit':total,'counterpart':counterpart}
    ])


def reverse(v,a):
    slip=manual(v)
    path='/finance/vouchers/'+slip['id']
    v.post(path+'/post')
    new=v.post(path+'/reverse',reason='据原始单据更正')
    row=v.get('/finance/statement',account='1002')
    a.note(50,'财务总账','凭证冲销','人工凭证冲销后明细账只剩镜像金额',
           'services/finance/journal.py::statement','明细排除reversed，试算保留原凭证和反向凭证',
           '手工记银行存款125元再全额冲销，核对明细账期末余额。',
           0,row['closing'],'132')
    line=next(l for l in new['lines'] if l['account']=='1002')
    a.note(51,'财务总账','辅助核算','冲销凭证丢失门店往来单位及部门',
           'services/finance/journal.py::offset','重建 Entry 未保留维度和往来单位',
           '以礼品区和北门支店登记人工单，冲销后检查红字行辅助明细。',
           ['礼品区','北门支店'],[line['dimension'],line['counterpart']],'232')
    v.post('/finance/accounts',parent='1002',code='100209',title='临展账户')
    slip=manual(v,'100209')
    v.post('/finance/accounts/100209/status',enabled=False)
    action=v.response('/finance/vouchers/'+slip['id']+'/post')
    a.note(52,'财务总账','科目生命周期','停用科目仍可通过早先保存的草稿过账',
           'services/finance/journal.py::submit','只在录入检查启用状态，记账时未核对',
           '先存临展科目草稿，再停用该子目，尝试过账。',True,'error' in action,'232')


def period(v,a):
    day = v.get('/status')['business_date']
    month=day[:7]
    v.selling()
    v.order(MILK)
    v.post('/shift/close',actual_cash=5000)
    lock=v.post('/finance/close',date=day,period='day')
    inbound=po_basic(v)
    got=v.response('/purchases/'+inbound['id']+'/receive')
    recheck=v.get('/finance/trial',**{'from':day,'to':day})
    a.note(53,'财务总账','关账顺序','日结后采购入库直接向已结账日期补记凭证',
           'services/finance/journal.py::procurement','采购凭证没有经过零售和人工凭证共用的期间判断',
           '当日交班日结后采购到货，对比关账试算存档与同日试算。',
           sum(i['debit'] for i in lock['lines']),recheck['totals']['debit'],'133')
    v.post('/finance/close',period='month',date=month)
    reply=v.response('/finance/closings/'+lock['id']+'/reopen',reason='补录代垫款')
    a.note(54,'财务总账','账期嵌套','未先反月结就能反日结',
           'services/finance/closing.py::reopen','反结账没有核对上层锁定期间',
           '先完成日结和包含该日的月结，再试图单独重开日结单。',
           True,'error' in reply,'233')
    state=v.get('/finance/preview',date=day,period='day')
    a.note(55,'财务总账','期间状态','营业日预览忽略月度结账状态',
           'services/finance/closing.py::preview','查询仅用日结标识，没有汇总上层会计期间',
           '当月完成月结后，查看没有独立日结单的1日账期可用状态。',
           'closed',v.get('/finance/preview',date=month+'-01',period='day')['status'],'233')


def po_basic(v):
    return v.post('/purchases',supplier_id='S0001',lines=[item(count=2)])


def channel(v,a):
    v.selling()
    order=v.order(MILK)
    single={'order_id':order['id'],'amount':order['net']}
    bill=v.post('/finance/statements',method='card',batch='渠道流水-01',lines=[single,single])
    result=v.post('/finance/statements/'+bill['id']+'/match')
    a.note(56,'财务总账','重复匹配','同批两条收单记录可重复占用一笔付款',
           'services/finance/settlement.py::match','按单号命中候选后未消耗已匹配收单记录',
           '渠道同一笔销售回单不慎重复两行，核对自动匹配后待审核数。',
           1,result['pending'],'132')
    correction=refund(v,order['id'],item())
    rev=v.post('/finance/statements',method='card',batch='退款回单',
               lines=[dict(order_id=order['id'],amount=-correction['amount'])])
    check=v.post('/finance/statements/'+rev['id']+'/match')
    a.note(57,'财务总账','逆向结算','负金额退款回单与原收款抵错方向',
           'services/finance/settlement.py::payment_candidates','对账只提取销售明细，未读取同渠道退款单',
           '银行卡全额退回，导入该渠道带原单号的负款回单，执行匹配。',
           'matched',check['lines'][0]['match_type'],'233')
    split = v.order(BREAD, payments=[
        {'method':'card','amount':1000,'reference':'BK-S1'},
        {'method':'card','amount':650,'reference':'BK-S2'}])
    partials=[dict(p,order_id=split['id']) for p in split['payments']]
    bill=v.post('/finance/statements',method='card',batch='双卡支付',lines=partials)
    result=v.post('/finance/statements/'+bill['id']+'/match')
    a.note(58,'财务总账','渠道单号','同票双卡支付只匹配到最后一张卡',
           'services/finance/settlement.py::assign','有原单号时丢弃更精确的收单参考号',
           '分两张卡支付同一张小票，再以各自交易号和同一票号导入渠道账。',
           0,result['pending'],'232')


def invoice(v,a):
    v.selling()
    one=v.order(MILK,BREAD)
    doc=v.post('/finance/invoices',orders=[one['id']],title='个人')
    summary=v.get('/finance/invoice-summary')
    a.note(59,'财务总账','发票计数','多税率分栏使同一张发票被累计两次',
           'services/finance/invoices.py::summary','分别按税档去重后再相加，合计未按发票去重',
           '不同税率的牛奶和吐司开一张发票，核对本月开票张数。',1,summary['totals']['documents'],'322')
    two=v.order(BREAD)
    repeated=v.response('/finance/invoices',orders=[two['id'],two['id']],title='二楼接待')
    a.note(60,'财务总账','合并开票','重复扫描同一采购小票会开出两倍金额',
           'services/finance/invoices.py::create','合并时只扣除历史开票数量，没有排除此单已选小票',
           '收银员扫描两次同一张票，合并确认，检查是否被拒或只开一次。',
           True, 'error' in repeated or repeated.get('total')==two['net'],'132')
    pair=[v.order(s)['id'] for s in (MILK,BREAD)]
    joined=v.post('/finance/invoices',orders=pair,title='北门培训')
    path = '/finance/invoices/'+joined['id']+'/reverse'
    v.post(path,orders=pair[:1],reason='第一张退货')
    again=v.response(path,orders=pair[1:],reason='第二张退货')
    a.note(61,'财务总账','红字发票','合并发票部分冲减后剩余小票无法继续红冲',
           'services/finance/invoices.py::reverse','按整张发票是否有红单判定，不检查可冲明细余额',
           '两张小票合并开票，分两次分别红冲第一和第二张。', True,'error' not in again,'233')


def expense(v,a):
    form=v.post('/finance/expenses',applicant='汤小',dept='收银组',purpose='票纸',lines=[
        {'type':'paper','amount':6900}])
    path='/finance/expenses/'+form['id']
    v.post(path+'/reject',reason='应扣掉包装费')
    updated=v.post(path+'/amend',lines=[{'type':'paper','amount':6200}])
    a.note(62,'财务总账','审批修订','费用退回重报后表头金额仍为初次申报值',
           'services/finance/expense.py::amend','替换费用明细后未更新申请合计',
           '申请69元退回后减至62元，复核重报金额。',6200,updated['amount'],'222')


scenarios=[several_returns,stock_return,services,cash_change,reverse,period,channel,invoice,expense]
