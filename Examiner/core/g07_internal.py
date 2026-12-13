"""两家经营机构之间开票、交单、银行在途和月末往来。"""

from g06_online import day, MILK
from g07_rates import HOME


P=HOME+'partners.py::'
I=HOME+'intercompany.py::'
N=HOME+'netting.py::'
E=HOME+'exposure.py::'
BASE='/intercompany'
DOC=BASE+'/orders'
AGREEMENTS=BASE+'/agreements'
BATCH=BASE+'/runs'
LETTERS=BASE+'/confirmations'


def charge(v,ref,amount=10900,**kwargs):
    form={'agreement':'GT01','destination':'CN02','document':ref,'amount':amount}
    return DOC+'/'+v.post(DOC,**{**form,**kwargs})['id']


def accepted(v,ref,amount=10900,**kwargs):
    kwargs.setdefault('issued',day(v,-10))
    received=kwargs.pop('delivered',day(v,-9))
    p=charge(v,ref,amount,**kwargs)
    return v.post(p+'/accept',store_id=kwargs.get('destination','CN02'),delivered=received)


def released(v):
    result=v.post(BATCH)
    p=BATCH+'/'+result['id']
    v.post(p+'/release')
    return p,result['sheet']['instructions'][0]


def reply(row,sending=True,ref=None,**kwargs):
    base={
        'account':row['from_account' if sending else 'to_account'],
        'bank_ref':ref or ('X1' if sending else 'Y1'),
        'direction':'debit' if sending else 'credit',
        'amount':row['amount'],'currency':row['currency'],'fee':row['fee'] if sending else 0
    }
    return {**base,**kwargs}


def agreements(v,a):
    v.post(AGREEMENTS,code='CW30',name='柜台策展',settlement='CNY',active_from=day(v,-30),
           active_to=day(v,0))
    form=v.get(AGREEMENTS,destination='CN02')
    a.note(241,'机构往来','合约期限','截止日当天开单无法使用仍有效的委托协议',
           P+'applicable','有效期包含起止日，但协议适用性查询将终日从范围内剔除',
           '录入当日到期的协议，在约定最后一天查本店可选协议。',
           True,any(r['code']=='CW30' for r in form),'223')
    v.post(AGREEMENTS,code='PORT',name='港区联营',settlement='CNY',credit_limit=100000)
    charge(v,'S-91',10000,agreement='PORT',currency='USD')
    state=v.post(BASE+'/quote',destination='CN02',agreement='PORT',document='S-92',
                 amount=18000,currency='CNY')
    a.note(242,'机构往来','协议额度','多币种未清费用占用额度错误',
           I+'in_use','应按协议结算币种统一折算，账龄表直接累加开单原币数值',
           '人民币1000元额度下先开100美元，再试开180元。按7.10折算应剩110元。',
           11000,state['credit_available'],'134')


def adjustments(v,a):
    p=charge(v,'YT200')
    v.post(p+'/cancel',reason='抬头登记错门店，重新开单')
    redone=v.response(DOC,document='YT200',amount=10900,agreement='GT01',destination='CN03')
    a.note(243,'机构往来','重开','撤销误开的联络单后，原业务编号不能用于更正',
           I+'issue','以来源号找最近一次申请，没有将已经撤销的单据从占用项剔除',
           '先开给松港，撤销后把同一委托凭据改开给清河里。',
           'pending',redone.get('status','rejected'),'223')
    p=charge(v,'YT201')
    v.post(p+'/dispute',store_id='CN02',reason='扣除对方承担的安装费',amount=9500)
    v.post(p+'/resolve',decision='accept',response='核减安装支出')
    booked=v.post(p+'/accept',store_id='CN02')
    a.note(244,'机构往来','异议函','已核减并记账的联络单留存联仍为原价',
           I+'resolve','核减只写回头额，留存联从原项目明细计价，未产生核减项目',
           '开109元，双方协商为95元并确认，调出收款单位留存联。',
           booked['amount'],v.get(p+'/counterfoil')['amount'],'133')


def goods(v,a):
    move=v.post('/stock/transfer',to_warehouse_id='WH02',lines=[dict(sku=MILK,qty_milli=5000)])
    confirmed=v.post('/transfers/'+move['id']+'/receive',
        lines=[dict(sku=MILK,qty_milli=3000,rejected_milli=2000)])
    order=v.post(DOC,destination='CN02',agreement='GT01',kind='stock',document=move['id'])
    unit=confirmed['lines'][0]['cost']
    a.note(245,'机构往来','调拨发票','调入仓退回的破损数量仍向收货方计费',
           I+'inventory_rows','筛出已收货的项目后按调出件数计价，遗漏同项目中的拒收数量',
           '一批5瓶到货收3瓶，破损退2瓶，向调入店开内部货款联。',
           3*unit,order['amount'],'134')


def remittance(v,a):
    accepted(v,'D5')
    p,ins=released(v)
    form=v.post(p+'/post',entries=[reply(ins)])
    cancelled=v.response(p+'/cancel',reason='误发，申请撤回')
    a.note(246,'机构往来','清算撤回','付款行已扣款而收款行未入账的批次可直接撤销并重新发起',
           N+'recall','仅按收款方已收金额判断银行是否执行，未覆盖单边扣款在途',
           '发出委托，付款账户回单已确认，收款仍在途时申请普通撤回。',
           False,cancelled.get('status')=='cancelled','134')


def same_bank(v,a):
    accepted(v,'X6')
    p,ins=released(v)
    state=v.post(p+'/post',entries=[reply(ins,True,'00077'),reply(ins,False,'00077')])
    a.note(247,'机构往来','回单导入','同一银行的收付两侧共用凭据编号，后到的一侧被当作重复',
           N+'receive','以批次和银行号查重，未区分开户账户与方向',
           '一笔同行转账，两账户都收到编号00077的借方及贷方回执，导入后查看在途。',
           0,state['in_transit'][0]['in_transit'],'134')


def fee(v,a):
    accepted(v,'A2',currency='USD',agreement='GT03')
    p,ins=released(v)
    state=v.post(p+'/post',entries=[reply(ins,fee=0),reply(ins,False)])
    a.note(248,'机构往来','费用勾兑','手续费尚缺回单的支付委托提前标成结清',
           N+'reconcile','状态换算时只判断往来本金，不采用银行联同时核对手续费的结果',
           '按含最低50美分手续费的协议开单，只导入双方等额本金回单，核对手续费待办。',
           1,state['waiting'],'133')


def allocation(v,a):
    accepted(v,'SC1',201)
    accepted(v,'SC2',201)
    p,ins=released(v)
    v.post(p+'/post',entries=[reply(ins,amount=201)])
    detail=v.get(p+'/allocations')
    a.note(249,'机构往来','分次回执','合并委托首笔部分扣款回摊到联络单后总额少一分',
           N+'allocation','逐行独立四舍五入到分，未把剩余分值分配给任何原单',
           '同一到期日两笔各201分合并支付，银行先扣201分，查按来源分解的在途合计。',
           201,sum(r['sent'] for r in detail),'233')


def letter(v,a):
    accepted(v,'P3',65000)
    obj=v.post(LETTERS,partner='CN02',month=day(v,0)[:7],currency='CNY')
    response=v.post(LETTERS+'/'+obj['id']+'/reply',store_id='CN02',balance=-65000)
    a.note(250,'机构往来','询证回函','双方余额方向相反、绝对值一致，询证工作台仍标记有差异',
           E+'reply','将收函方以本店为正的应收余额直接与对方应收相减',
           '开函方应收650元，收函方填应付650元，比较函证结论。',
           1,response['approved'],'223')


def audit(v,a):
    last=day(v,-25)
    accepted(v,'PH6',22000,issued=last,delivered=last)
    p,ins=released(v)
    v.post(p+'/post',entries=[reply(ins),reply(ins,False)])
    v.post(p+'/close')
    result=v.post(LETTERS,partner='CN02',month=last[:7],currency='CNY')
    a.note(251,'机构往来','历史询证','跨月结清后补发上月询证函时，月末未结项目消失',
           E+'make_letter','期末函按当前是否已付款排除原单，忽略实际核销所在期间',
           '上月已确认的220元本月付讫，再补发上月末余额询证函。',
           22000,result['balance'],'134')


scenarios=[agreements,adjustments,goods,remittance,same_bank,fee,allocation,letter,audit]
