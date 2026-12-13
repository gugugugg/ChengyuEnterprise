"""中心平行记账、明细勾稽和不同投递次序。"""

from g03_finance import refund,item,MILK,BREAD
from g06_online import day

requires_office=True
J='central/commerce/cn/chengyu/commerce/district/'
P='services/handoff/'


def start(v,*books,post=True,**values):
    key=v.post('/handoffs',label='营业交接',books=list(books),**values)['id']
    path='/handoffs/'+key
    v.post(path+'/open')
    if post:
        v.post(path+'/run')
    return path,'/district/'+key


def queue(v,run,book):
    v.post(run+'/collect',book=book)
    receipt=v.post(run+'/pack',book=book)
    return ['/pouches/'+r['document'] for r in receipt['items']]


def case(v,**fields):
    return v.post('/finance/vouchers',memo='购物袋入账',lines=[
        {'account':'1001','debit':530},{'account':'6001','credit':530}],**fields)


def turnover(v,a):
    run,center=start(v,'sales')
    v.selling()
    paid=v.order(MILK,BREAD)
    sale=queue(v,run,'sales')[0]
    returned=refund(v,paid['id'],item())
    credit=queue(v,run,'sales')[0]
    v.post(credit+'/send')
    v.post(sale+'/send')
    record=v.get(center+'/ticket',ticket=paid['id'])
    a.note(358,'区域营业账','退票先到','退票先于销售存根送达，中心在原票上显示仍可全额退回',
           J+'TillLedger.java::write/annotations','退货只尝试更新已存在的销售头和销售行，销售随后到达时未处理已登记退单',
           '同一篮售出牛奶和吐司。原票封袋暂留，退奶后先寄退款袋，再寄原票，查看中心剩余可退金额。',
           paid['net']-returned['amount'],record['remaining'],'144')
    next_order=v.order(MILK,BREAD)
    credit=refund(v,next_order['id'],item())
    v.post(run+'/run')
    v.post(run+'/supplement',entries=[dict(kind='refund',ref=credit['id'])],memo='补齐退货单凭证')
    v.post(run+'/run')
    out=v.get(center+'/ticket',ticket=next_order['id'])
    a.note(359,'区域营业账','重送原凭证','原号退货单以更正资料补交一次，存根累计退货金额翻倍',
           J+'TillLedger.java::acceptRefund','退款行按单号去重，原销存根的退款注记却按每次受理累加',
           '售出牛奶和吐司，当场退掉牛奶。交接后按原退款号再补交一次，查票面已退金额。',
           credit['amount'],out['refunded'],'144')
    three=v.order(MILK,payments=[dict(method='cash',amount=1000),dict(method='cash',amount=500)])
    v.post(run+'/run')
    amounts=v.get(center+'/tenders',document=three['id'])
    a.note(360,'区域营业账','分次收现','同一张票分两次收现金时每一个现金分录都减去了全票找零',
           J+'TillLedger.java::tenders','付款明细循环把整单找零分别记在每个现金段',
           '售一瓶鲜奶，先收10元再收5元，查询中心该票现金实收金额。',
           three['net'],amounts['totals']['net'],'133')


def delivery(v,a):
    run,center=start(v,'sales')
    v.selling()
    first=v.order(MILK)
    late=queue(v,run,'sales')[0]
    second=v.order(BREAD)
    now=queue(v,run,'sales')[0]
    v.post(now+'/send')
    receipt=v.get(run)['books'][0]
    a.note(361,'区域营业账','跳号确认','早班封袋尚未投递，营业交接却显示已连续确认到晚班的序号',
           P+'mail.py::confirm','连续签收到的页号直接取回执最大号，未排除同册早于它且尚未收件的封签',
           '两张销售分别封袋，先让晚一袋到达并签收。查看门店的连续确认进度。',
           0,receipt['signed_through'],'244',origin='natural')
    v.post(late+'/send',defer=True)
    another=v.post(late+'/duplicate')
    v.post('/pouches/'+another['id']+'/send')
    first_notice=v.get(run+'/notices',ref=first['id'])['items'][0]
    received=v.get(center+'/events',ref_no=first['id'])['items'][0]
    a.note(362,'区域营业账','副封签回执','暂缓入账的封袋补寄后本地显示已入账，中心仍是待处理',
           P+'mail.py::confirm/duplicates','中心收到同号副件时只回重复数量，门店把未列入差异的条目全部视作已入账',
           '早班存根先收件暂缓记账，换封签补投同一张，查看两边的记账状态。',
           received['state']=='posted',first_notice['state']=='posted','144')


def stock(v,a):
    run,center=start(v,'inventory')
    held=v.post('/stock/reservations',ref='团购-27',lines=[item(count=5)])[0]
    earlier=queue(v,run,'inventory')[0]
    v.post('/stock/reservations/'+held['id']+'/release')
    later=queue(v,run,'inventory')[0]
    v.post(later+'/send')
    v.post(earlier+'/send')
    card=v.get(center+'/position',sku=MILK)
    a.note(363,'区域营业账','仓位版本','迟到的占用通知覆盖已经释放的预留量，中心差五瓶可售',
           J+'Inventory.java::write','旧序号只能阻止在库量回退，其余库存字段无条件采用最后到达的值',
           '预留鲜奶五瓶，封袋后全量释放并再次封袋。先送释放通知，再补交最早的预留通知。',
           0,card['reserved_qty'],'144')


def membership(v,a):
    run,center=start(v,'club')
    v.post('/members/M000001/topup',amount=7800,method='card')
    earlier=queue(v,run,'club')[0]
    next_one=v.post('/members/M000001/topup',amount=1700,method='wallet')
    later=queue(v,run,'club')[0]
    v.post(later+'/send')
    v.post(earlier+'/send')
    card=v.get(center+'/member',member_id='M000001')
    a.note(364,'区域营业账','延迟卡底','充值流水都到了，较早封袋的会员卡底让账户余额回退',
           J+'Club.java::write','卡底覆盖按封袋处理次序，忽略同账户最近一笔生效的交接序号',
           '原卡先后充值78元、17元，每次分别收集并封袋。区域先结第二袋再结第一袋，查中心卡底。',
           next_one['balance'],card['funds'],'144')


def accounts(v,a):
    run,center=start(v,'ledger')
    doc=case(v)
    old=queue(v,run,'ledger')[0]
    v.post('/finance/vouchers/'+doc['id']+'/post')
    ready=queue(v,run,'ledger')[0]
    v.post(ready+'/send')
    v.post(old+'/send')
    account=v.get(center+'/trial')
    a.note(365,'区域营业账','会计状态回退','人工凭证已过账，旧的草稿袋到达后借贷又从试算表消失',
           J+'Finance.java::write','同号凭证更新状态时未比较交接次序，过账态可被旧草稿覆盖',
           '手工凭证草稿封袋待送，随后审核记账再次封袋，先送过账单后送草稿，查看试算借方。',
           530,account['totals']['debit'],'144')
    draft=case(v)
    v.post(run+'/run')
    result=v.get(center+'/statements')['items']
    a.note(366,'区域营业账','未过账清单','日结凭证页永远无法显示已经收到的待审草稿',
           J+'AccountsView.java::daily','在汇总待审张数之前用已过账条件过滤了草稿行',
           '区域应收到一张新的草稿凭证。在凭证册查看当天待审合计，至少应包括刚提交的单据。',
           True,sum(d['drafts'] for d in result)>0,'232',origin='natural')


scenarios=[turnover,delivery,stock,membership,accounts]
