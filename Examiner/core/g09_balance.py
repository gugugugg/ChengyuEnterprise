"""两侧账册对照与会核室转单。"""

from g03_finance import MILK,BREAD,refund,item
from g09_district import start

requires_office=True
P='services/balancing/'


def proof(v,run,*tables,**params):
    return v.post(run+'/balance',tables=list(tables),**params)


def by_sheet(v,doc):
    batch=v.post('/balance/'+doc['id']+'/allocate',group='sheet',responsible='会计',due_date='2026-12-14')
    return ['/settlement-cases/'+x['id'] for x in batch['cases']]


def open_books(v,a):
    run,region=start(v,'club','inventory')
    v.post('/members/M000001/topup',amount=1900,method='card')
    v.selling()
    v.order(MILK)
    queued=v.get(run+'/pending')
    inputs={row['book']:row['kinds'] for row in queued['items']}
    doc=proof(v,run,'changes','moves')
    actual={row['kind']:row['n_missing'] for row in doc['sheets']}
    a.note(367,'营业会核','未收件的单据','两本增量账的对照左表漏了还未被交接员收集的原流水',
           P+'balances.py::movements/transfers/batches','以交接员已提取的通知作为原始账的唯一取数条件；尚在收集队列的原单在核对两侧同时消失',
           '开会籍与仓库账后充值19元并卖一瓶鲜奶，保留本轮未收的通知。直接核对权益与收发，左表应列出本期未到件。',
           {'changes':inputs['club']['purse'],'moves':inputs['inventory']['move']},actual,'144')


def omitted(v,a):
    run,region=start(v,'sales','ledger')
    v.selling()
    v.order(BREAD)
    original=proof(v,run,'tickets','vouchers')
    ticket,finance=by_sheet(v,original)
    v.post(ticket+'/state',state='working',memo='接办')
    v.post(ticket+'/state',state='answered',memo='已交地区收件处，等候核实')
    second=v.post('/balance/'+original['id']+'/repeat',tables=['vouchers'])
    review=v.get(ticket+'/recheck',comparison=second['id'])
    a.note(368,'营业会核','复查少表','只重核总账，未曾复查的销售小票也被当成已消差',
           P+'followup.py::difference','复核不区分未编制该分表与本次该行相符，两种情况都走无明细的相符分支',
           '新售一份面包暂不递送，第一次对照小票和凭证并分单。只复核凭证，查看小票差异单的复查结论。',
           1,review['unresolved'],'133')


def transfers(v,a):
    run,region=start(v,'sales')
    v.selling()
    first=v.order(MILK)
    second=v.order(BREAD)
    survey=proof(v,run,'tickets')
    group=by_sheet(v,survey)[0]
    records=v.get(group)['entries']
    individual=v.post(group+'/split',title='后班交接',entries=records[:1],responsible='钱涵')
    child='/settlement-cases/'+individual['id']
    item=v.post(child+'/notes',title='后班签收单',source=records[0]['reference'],content='读卡设备更换中，已封袋。')
    parent=v.post(group+'/combine',cases=[item['id']],memo='同一台退换设备，一并请款')
    a.note(369,'营业会核','差异单合并','按柜组拆单再合单，主办人员查看不到被合入的凭单附件',
           P+'cases.py::merge/detail','归并只迁移比较行并关闭原单，附件查询只匹配目标单号',
           '新收两张小票，按表转办，再分一张交末班。末班给子单附签收单后重新合并，从主单的附件栏核验两单材料。',
           [x['title'] for x in item['attachments']],[x['title'] for x in parent['attachments']],'233')
    due=v.response(child+'/state',state='working',memo='转回末班核实签字')
    a.note(370,'营业会核','恢复并案','原办理人重开合并办结的子单后没有任何相关差异，母单仍独占全部资料',
           P+'cases.py::status/split','重开只修改状态，合并时没有保留哪些行来自原子单，也没有恢复分工',
           '两张小票分办后合并，再由子单经办人重新接办原单。若按并案维持办结可拒绝重开，恢复办理需保有原事项。',
           True,bool(due.get('entries')) or bool(due.get('error')) or due.get('state')=='closed','233',related=[369])


def policy(v,a):
    run,region=start(v,'sales')
    v.selling()
    sale=v.order(MILK,BREAD)
    v.post(run+'/run')
    refund(v,sale['id'],item())
    policy=v.post('/balance-policies',title='柜台小额退款在途',items=[
        {'kind':'tickets','field':'refunded','tolerance':1500,'reason':'待末班开袋'}])
    path='/balance-policies/'+policy['id']
    v.post(path+'/review',state='active')
    doc=proof(v,run,'tickets',policy=policy['id'])
    v.post(path+'/review',state='withdrawn')
    now=v.post('/balance/'+doc['id']+'/repeat')
    a.note(371,'营业会核','撤销尾差','尾差口径撤回以后的新复核沿用已撤销的容许额',
           P+'series.py::again/conduct','归档只存阈值，重做时将阈值当作显式填写，绕过原口径的启用状态和有效期',
           '原小票已送，退掉一瓶奶暂不寄退款。批准15元在途容许额，算出一组尾差。撤回该口径，再按原底稿复查。',
           [1,0,1],[doc['summary']['allowed'],now['summary']['allowed'],now['summary']['disputes']],'144')


scenarios=[open_books,omitted,transfers,policy]
