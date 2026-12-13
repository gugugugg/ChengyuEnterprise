"""柜员开班、现金室签收、外币刷卡、机构回帖。"""

from g06_online import day,MILK,RICE
from g07_rates import HOME


D=HOME+'drawer.py::'
C=HOME+'cashroom.py::'
M=HOME+'cashier.py::'
I=HOME+'clearing.py::'


def till(v):
    v.selling(opening=10000)
    return '/money/drawers/'+v.post('/money/drawers',currency='USD',notes={'100':10})['id']


def usd(v,cents=200):
    return v.post('/money/checkout',lines=[dict(sku=MILK,qty_milli=1000)],
                  foreign=[dict(currency='USD',amount=cents)])


def hand(v,drawer,keep=1000):
    expected=v.get(drawer)['expected']
    v.post(drawer+'/count',amount=expected)
    result=v.post(drawer+'/close',retain=keep)
    return v.post('/money/pouches/'+result['envelope']+'/receive')


def counts(v,a):
    p=till(v)
    usd(v)
    v.post(p+'/count',notes={'100':12})
    w=v.post(p+'/resume',reason='顾客临时再加购一件')
    a.note(231,'资金中心','点钞复核','撤回复点后，交接联仍打印原复点的张数和金额',
           D+'resume','清空钱箱实点数字但没有撤回对应券别表，交接联沿用失效行',
           '美元格取入2美元后点12张一元，恢复营业，再查看待填写的交接联。',
           False,'× 12' in v.get(p+'/slip')['text'],'233')
    v.post(p+'/count',notes={'100':12})
    closed=v.post(p+'/close',retain=1000)
    position=v.get('/money/cash-position')
    actual=next(r for r in position['rows'] if r['currency']=='USD')
    a.note(232,'资金中心','备用金滚存','交班后柜内留存的备用金从门店外币头寸消失',
           C+'position','只计入仍在点收的柜格与已交封袋，未承接已结柜格的留用备用金',
           '开班10美元后收2美元，点清12美元，留10美元、封袋2美元，查门店在手现钞。',
           1200,actual['physical'],'134')


def pouches(v,a):
    active=till(v)
    usd(v)
    bag=hand(v,active)
    divided=v.post('/money/pouches/'+bag['id']+'/repack',reason='两柜台分别送存',amount=100)
    original=v.get('/money/pouches/'+bag['id'])
    a.note(233,'资金中心','封袋拆分','正常拆袋后留存袋记录出现无实际依据的短款',
           C+'repack','拆出部分只扣实际金额，原袋承诺额不调整也未记录拆出差额的归属',
           '签收2美元无差异，拆1美元另交。查剩余原袋的柜员长短款。',
           0,original['difference'],'233')
    remit=v.post('/money/remittances',pouches=[divided['id']])
    v.post('/money/remittances/'+remit['id']+'/recall',reason='银行当日暂停现钞业务')
    bag=v.get('/money/pouches/'+divided['id'])
    a.note(234,'资金中心','缴款冲销','退回缴存后状态恢复可用，已转金额未冲回导致二次无法提交',
           C+'recall','回退现金室只移除批次与状态，没有撤掉 transferred',
           '将拆出的1美元送存后银行要求撤回，检查可再次缴款金额。',
           divided['actual'],bag['available'],'133')


def retained(v,a):
    active=till(v)
    payment=usd(v)
    v.post('/money/slips/'+payment['id']+'/refund',lines=[dict(sku=MILK,qty_milli=1000)],reason='换购')
    bag=hand(v,active,keep=0)
    proposal=v.post('/money/remittances/preview',pouches=[bag['id']])
    opening=v.post('/fx/convert',source='USD',amount=1000)['booked']
    sales=v.get('/money/day')['booked']
    a.note(235,'资金中心','初始成本','缴款中包含备用金时整袋沿用净营业收付的尾差比例',
           C+'value_of_bag','按净收款的外币与账面比例估算整袋成本，缺少非营业资金的账面来源',
           '开班10美元，顾客交2美元买牛奶后按外币原路退款，连同备用金整袋缴款。对比原入账与当天净额。',
           opening+sales,proposal['valuation'],'144')


def contract(v,method='card',**kwargs):
    return v.post('/money/contracts',**{
        'provider':'云开收单','bank':'北区分行','currency':'USD','code':'外滩01','fee_bp':50,
        'method':method,**kwargs})


def card(v,trace,method='card'):
    return v.post('/money/checkout',lines=[dict(sku=MILK,qty_milli=1000)],
                  foreign=[dict(currency='USD',amount=100,method=method,provider='云开收单',reference=trace)],
                  payments=[dict(method='cash',amount=580)])


def channel(v,a):
    v.selling()
    first=contract(v)
    second=contract(v,'wallet',fee_bp=300)
    one=card(v,'M932')
    a.note(236,'资金中心','商户协议','同机构手机钱包费率被用于银行卡收款',
           M+'route','只按币别和机构选最近合同，未按本次支付渠道取合同',
           '同一收单机构先开通银行卡万分之50再开手机钱包万分之300，刷1美元，验明手续费。',
           4,one['fee'],'133')
    v.post('/money/contracts/'+first['id']+'/renew',starts=day(v),fee_bp=75)
    candidates=v.get('/money/open-payments',to=day(v))
    expected=sum(r['booked'] for r in one['foreign'])
    a.note(237,'资金中心','合同换期','续签合约后待清算汇总将当月既有记录重复列入旧合同和续约',
           I+'outside','取未清记录只认渠道和币种，未按合同有效区间或原签约号归属',
           '月内已有一笔按旧协议收单，约定明日换约，按次日结算窗口预查待清算交易，核对是否重复。',
           expected,candidates['unsettled'],'134')


def late(v,a):
    v.selling()
    row=contract(v)
    v.post('/money/contracts/'+row['id']+'/end',until=day(v,7),reason='下周末终止收单')
    answer=v.response('/money/checkout',lines=[dict(sku=MILK,qty_milli=1000)],
                      foreign=[dict(currency='USD',amount=100,method='card',provider='云开收单')],
                      payments=[dict(method='cash',amount=580)])
    a.note(238,'资金中心','协议终止','预约下周终止商户合同却使本周收单立即失效',
           I+'terminate','保存日后到期日的同时立即把 enabled 清零',
           '有本周待收款的商户预约七天后终止协议，当日刷卡。',
           True,'id' in answer,'233')


def charges(v,a):
    v.selling()
    partner=contract(v,refund_bp=0)
    doc=card(v,'KX-201')
    result=v.post('/money/slips/'+doc['id']+'/refund',reason='顾客退货',
                  lines=[dict(sku=MILK,qty_milli=1000)])
    a.note(239,'资金中心','退款费率','约定手续费不退的银行卡交易被按全额返还手续费',
           M+'distribution','反向金额分摊直接采用原生默认回收费率，未传入原收单协议的退款比例',
           '合同约定退货不返收单手续费，刷1美元并补本币，整单原路退回。查看外币退货附联费用。',
           0,result['fee'],'134')
    batch=v.post('/money/clearing',route=partner['id'])
    p='/money/clearing/'+batch['id']
    entries=[{'reference':'KX-201','booked':row['booked'],'fee':row['fee']} for row in batch['lines']]
    report=v.post(p+'/receive',lines=entries)
    a.note(240,'资金中心','对账对应','退款与原刷卡流水共用参考号时，一条机构回执覆盖另一条',
           I+'reconcile','无内部收单号时以机构参考号生成一对一字典，未按收退方向消歧',
           '导入同一交易的刷卡和冲退银行联，均只列同一原参考号，金额符号相反，查待回执数。',
           0,report['waiting'],'134')


scenarios=[counts,pouches,retained,channel,late,charges]
