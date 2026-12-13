"""租区与联营核算。经营动作经主程序完成，账证比对使用原单、值班室和总账。"""

from g03_finance import refund,item,BREAD
from g06_online import MILK,RICE,FRUIT,day
from g08_sales import trading,next_day


PATH='services/concessions/'
COUNTER='CN01-L01'
COFFEE='CN01-L02'
CUP='P000006'
BAKER='CN-M01'


def locate(module):
    return PATH+module.replace('::','.py::')


def accept(v,path,**params):
    return v.post(path+'/review',action='approve',operator='计会芳',**params)


def open_shop(v,ends=None):
    day0=day(v,0)
    lease=v.post('/mall/leases',unit='B1-15',tenant='CN-M02',starts=day0,ends=ends,
                 trade_name='云间·小站',space=1320)
    root='/mall/leases/'+lease['id']
    v.post(root+'/review',action='reserve')
    draft=v.post(root+'/contracts',plan='F01',terms={'commission_bp':1200})
    accept(v,'/mall/contracts/'+draft['id'])
    hand=v.post(root+'/handovers',kind='enter',effective=day0)
    folder='/mall/handovers/'+hand['id']
    items=[dict(id=r['id'],actual=r['agreed'] or 78) for r in hand['items']]
    v.post(folder+'/inspect',items=items)
    v.post(folder+'/complete',received='季茗')
    return root


def day_book(v,**where):
    doc=v.post('/mall/daily',**where)
    return accept(v,'/mall/folios/'+doc['id'])


def term(v,a):
    last=day(v,29)
    root=open_shop(v,last)
    final=v.get('/mall/contracts',lease=root.split('/')[-1],date=last)
    expected=final['items'][0]['id']
    from infrastructure.runtime import BusinessError
    actual=None
    try:
        actual=v.get(root+'/terms',date=last)['id']
    except (BusinessError,RuntimeError) as error:
        actual=str(error)
    a.note(324,'招商与联营','合同有效期','合约末日仍列在合同簿，取当天费率却无合同',
           locate('agreements::match'),'费用取数按不含末日处理，与登记簿及有效期约定不符',
           '短期展位签约30个营业日，并完成钥匙点交。用租期最后一天查合同和当日条款。',
           expected,actual,'232',origin='natural')
    closing=v.post(root+'/handovers',kind='leave',effective=day(v,12))
    v.post('/mall/handovers/'+closing['id']+'/cancel',memo='恢复原展期')
    a.note(325,'招商与联营','撤回退场','短租柜撤回提前离场申请后长期占住铺位',
           locate('handover::cancel'),'离场申请直接覆盖原终止时间，撤回按无终止时间恢复',
           '临展原定月底结束，提前离场申请撤回，再查最初租期和空铺日历。',
           last,v.get(root)['ends'],'233',origin='natural')


def allocate(v,a):
    v.selling()
    for section in (COUNTER,COFFEE):
        v.post('/mall/leases/'+section+'/assign',kind='sku',value=FRUIT,share_bp=5000)
    receipt=v.order((FRUIT,750))
    primary=v.get('/mall/receipts/'+receipt['id'])['assigned']
    values=v.get('/mall/movements',sku=FRUIT)['items']
    a.note(326,'招商与联营','同序分摊','两个专柜共同承担一件散称商品，尾差从一个柜组移到另一个',
           locate('posting::movements'),'取回原标记按租约号另排序再次分摊，丢掉开票时各柜的已分金额',
           '两柜分别认领苹果五成，各自对照750克苹果的收银分摊和联营流水。',
           {r['lease']:r['amount'] for r in primary},{r['lease']:r['net'] for r in values},
           '234',origin='natural')
    directly=v.order(MILK)
    v.post('/mall/leases/'+COUNTER+'/assign',kind='sku',value=MILK)
    historical=v.get('/mall/movements',sku=MILK)['items']
    a.note(327,'招商与联营','归属切换','午间转入专柜的商品连同上午自营销售也计入柜款',
           locate('posting::register'),'自营商品没有成交时归属记录，日清将缺少标记者按新规则重新匹配',
           '先在自营柜卖奶，后将此货号当日起分给烘焙柜，核对已售原单归属和日清。',
           0,sum(r['net'] for r in historical if r['ticket']==directly['id']),'134',origin='natural')


def amendment(v,a):
    v.selling()
    v.order(BREAD,CUP)
    signed=day_book(v)
    narrow=v.post('/mall/daily',lease=COUNTER,original=signed['id'])
    v.response('/mall/folios/'+narrow['id']+'/review',action='approve')
    status=v.get('/mall/check-days',range='today')
    gone=[r['lease'] for r in status['rows'] if r['state']=='missing']
    a.note(328,'招商与联营','日报改报','整店日报只补报一柜时，另一柜的已签账记录一起冲销',
           locate('closing::sign'),'按来源单号撤销所有分项，签回时仅登记新单上的柜组',
           '烘焙、咖啡柜一起日清，烘焙柜重发其部分，同日复核两柜的原票覆盖。',
           [],gone,'134',origin='natural')


def past(v,a):
    v.selling()
    v.order(BREAD)
    day0=day(v,0)
    form=day_book(v)
    next_day(v)
    v.post('/mall/folios/'+form['id']+'/withdraw',memo='有待确认的附联')
    check=v.get('/mall/controls',tenant=BAKER,as_of=day0)
    a.note(329,'商户往来','期后冲销','次日冲销以后，回看上一日商户余额与同期总账不符',
           locate('payables::partners'),'应付只查仍为已过账的单据，忽略冲销所在会计日期',
           '烘焙日清签账，次日撤回。以签账当天为截止日重查商户余额与总账。',
           0,check['totals']['variance'],'134',origin='natural')


def damage(v,a):
    root=open_shop(v)
    hand=v.post(root+'/handovers',kind='leave',effective=day(v,2))
    ref='/mall/handovers/'+hand['id']
    lines=[dict(id=r['id'],actual=r['agreed'],damage=350 if r['name']=='卷闸' else 0)
           for r in hand['items']]
    v.post(ref+'/inspect',items=lines)
    v.post(ref+'/complete',received='窦定')
    for _ in range(2):
        doc=v.response(ref+'/assess')
        if doc.get('id'):
            v.response('/mall/charges/'+doc['id']+'/review',action='approve')
    bills=v.get('/mall/charges',reference=hand['id'],state='approved')['items']
    a.note(330,'商户往来','交接报损','楼面和财务重复转交同一份退场签单后商户被扣两次',
           locate('adjustments::collect'),'交接单转费用没有使用原点交号识别已转的赔付',
           '退场核定卷闸折损350分，不同岗位先后按同一签回单转费用，复核获准扣收合计。',
           -350,sum(r['amount'] for r in bills),'133',origin='natural')


def mature(v,merchant=BAKER):
    trading(v,'2026-11-26')
    v.order(BREAD)
    day_book(v)
    item=v.get('/mall/obligations',tenant=merchant,kind='goods')['items'][0]
    trading(v,'2026-12-10')
    return item


def claims(v,a):
    order=mature(v)
    path='/mall/obligations/'+order['id']
    for stmt,n in [('分摊的促销折让',700),('商品质量争议',800)]:
        opening=v.response(path+'/claims',statement=stmt,amount=n)
        if opening.get('id'):
            v.response('/mall/claims/'+opening['id']+'/decide',finding='核减确认',deduction=n)
    summary=v.get('/mall/controls',tenant=BAKER)
    a.note(331,'商户往来','分次核减','同一应付先后发生两项核减后总账和商户账扣款不同',
           locate('adjustments::decision'),'核销簿最多扣减剩余可用金额，凭证直接使用本次申请核定额',
           '一张吐司柜款先处理促销差额七元，后处理质量异议八元，再核对总账及可核减余额。',
           0,summary['totals']['variance'],'134',origin='natural')


def funds(v,opening=80000):
    return v.post('/mall/funds',name='结算户',source='JG-T9',bank='城北银行',opening=opening,
                  fixed=25,max_pay=50000)


def payment(v):
    doc=v.post('/mall/instructions',tenant=BAKER)
    path='/mall/instructions/'+doc['id']
    accept(v,path)
    v.post(path+'/send')
    return path,doc['rows'][0]


def account_changed(v,a):
    order=mature(v)
    fund=funds(v)
    request=v.post('/mall/tenants/'+BAKER+'/accounts',channel='bank',reference='JX-新收款')
    accept(v,'/mall/accounts/'+request['id'])
    current=v.get('/mall/tenants/'+BAKER)['terms']['accounts']['CNY']
    path,slip=payment(v)
    a.note(332,'资金室','重签收款指示','尚未制单的往来沿用商户已替换的收款去向',
           locate('payables::journal_row'),'下达指示时优先使用立账时缓存的去向，商户有效收款指示只用来补空缺',
           '柜款到期前签发新收款指示，出纳首次据此出批，对照商户当日有效档与清单账户。',
           current,slip['destination'],'134',origin='natural')


def funding(v,a):
    order=mature(v)
    fund=funds(v)
    path,slip=payment(v)
    value=500
    change=v.post(path+'/reconcile',receipts=[dict(ref=slip['id'],receipt='C3',day=day(v,0),
                                                    action='paid',amount=value,fee=25)])
    balance=v.get('/mall/funds/'+fund['id'])
    a.note(333,'资金室','部分入账','部分到账的首笔已扣全额手续费，仍重复预占此费用',
           locate('cash::pending'),'对每条部分付款继续全数预留原估计手续费，未扣除随首笔付出的费用',
           '付款分次到账，首笔500分并收完25分手续费。查专户在途与已扣流水。',
           slip['amount']-value,balance['reserved'],'233',origin='natural')


def double_authorization(v,a):
    order=mature(v)
    fund=funds(v)
    proposals=[v.post('/mall/instructions',tenant=BAKER,operator=who) for who in ('江言','罗菁')]
    for doc in proposals:
        v.response('/mall/instructions/'+doc['id']+'/review',action='approve')
    balance=v.get('/mall/funds/'+fund['id'])
    a.note(334,'资金室','制单交错','两份待复核草案分开复核，已授权金额达到应付的两倍',
           locate('instructions::authorize'),'预占只在申请测算时扣除，审批没有重新确认明细对应的可付款余额',
           '两名出纳同时编完同一柜的付款申请，依次批准，查专户预留的本金。',
           order['amount'],balance['promised'],'134',origin='natural')


def cash_window(v,a):
    order=mature(v)
    account=funds(v)
    for _ in range(2):
        v.response('/mall/remittances',reference=order['id'],amount=order['amount'],
                   fund=account['id'],transaction_no='JX0306')
    log=v.get('/mall/remittances',transaction_no='JX0306')
    a.note(335,'资金室','手工回单','交班再次登记同一张银行回单，专户两次扣款',
           locate('cash::upon_receipt'),'手工入口按新付款流水号过账，未像文件回盘按渠道和回单号认领',
           '两班出纳先后登记同一专户同一银行回单，检查登记笔数。',1,log['total'],'133',
           origin='natural')


scenarios=[term,allocate,amendment,past,damage,claims,account_changed,funding,double_authorization,cash_window]

def clerks(v,a):
    v.selling(operator='方晴')
    left=v.order(BREAD,BREAD,operator='方晴')
    right=v.order(BREAD,operator='周蔚')
    total=v.get('/mall/daily',lease=COUNTER)['totals']
    sent=v.response('/mall/daily',lease=COUNTER,operator='周蔚',edition='current')
    if 'id' in sent:
        tickets=v.get('/mall/folios/'+sent['id']+'/lines')['items']
        observed=[sent['creator'],sent['totals']['net'],sorted({t['ticket'] for t in tickets})]
    else:
        observed=sent['error']
    a.note(390,'联营日报','请求上下文污染','制表人的经办身份被当作收银筛选，送签日报漏掉其他经办人的成交',
           locate('daily::issue'),'制表转交整份请求给营业取数，facts.rows 把 operator 当作收银员限制，GET 试算没有此字段',
           '江湾同一柜两人分别销售两件和一件吐司，第二人以自己的经办身份将柜组当日试算送签，核对制表人、合计和签账明细。',
           ['周蔚',total['net'],sorted([left['id'],right['id']])],observed,'143',
           origin='natural')


scenarios.append(clerks)
