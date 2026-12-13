"""异店服务和归属恢复。"""

from g03_finance import item,MILK,BREAD
from g06_online import day
from g08_sales import next_day
from g09_district import start

requires_office=True
J='central/commerce/cn/chengyu/commerce/agency/'
P='services/assistance/'


def office(v,**props):
    v.store='CN01'
    run,hub=start(v,'sales')
    v.post(run+'/state',state='parallel',reason='开始会办')
    notice=v.post(run+'/delegate',clerk='张蝶',**props)
    base='/agency/mandates/'+notice['id']
    v.post(base+'/review',state='signed',memo='办理跨店售后')
    v.post(run+'/state',state='central',reason='地区售后承办')
    return run,base


def order(v,run):
    v.store='CN01'
    v.selling()
    ticket=v.order(MILK,BREAD)
    v.post(run+'/run')
    return ticket


def leave(v,sale,store='CN03'):
    v.store=store
    v.selling()
    record=v.post('/agency/requests',ticket=sale['id'],lines=[item()],reason='包装挤压',customer='郭蓝')
    return '/agency/requests/'+record['id']


def agree(v,path):
    return v.response(path+'/review',action='approve',memo='按原票办理')


def market(v):
    return dict(origin='CN01',beneficiary='CN03',rate_bp=150)


def run_out(v,a):
    last=day(v,1)
    run,desk=office(v,valid_until=last)
    v.store='CN03'
    today=v.get('/agency/source',book='sales',home='CN01')
    final=v.get('/agency/source',book='sales',home='CN01',on_date=last)
    a.note(372,'联合柜面','末日承办','通知有效期最后一个营业日，受理席提前回落到原门店',
           J+'Assignment.java::find','受理席按右开区间读截止日，通知及按日查席位均为含首尾的营业日',
           '签发今天启用明天截止的主办通知，营业簿切到区域。按日期查询两天的销售承办人。',
           ['central','central'],[today['route'],final['route']],'222')


def second_desk(v,a):
    run,desk=office(v)
    sale=order(v,run)
    first=leave(v,sale,'CN02')
    other=leave(v,sale,'CN03')
    v.store='CN01'
    one=agree(v,first)
    two=agree(v,other)
    regional=v.get('/agency/lookup/sales/'+sale['id'])['region']
    a.note(373,'联合柜面','同票分店','顾客转店继续办理，两个待审申请都取得了同一瓶牛奶的退款授权',
           J+'ReturnDesk.java::review/checkLines','额度检查仅在提交申请时执行，主管签批不再核验前序批复占用的原票行',
           '江湾销售一奶一吐司，先提交未审申请，换店再交一份同一瓶牛奶的申请。原店依次签批，查询各店可退额度之和。',
           1290,sum(doc['amount'] for doc in (one,two) if doc.get('state')=='approved'),'145')


def custody(v,a):
    run,desk=office(v)
    sale=order(v,run)
    path=leave(v,sale)
    agree(v,path)
    package=v.post(path+'/check-in')
    batch='/agency/inspections/'+package['id']
    lot='QH-20261210-M1'
    v.post(batch+'/receive',lines=[dict(line=1,kind='inspect',lot=lot,appearance='标签完好')])
    v.post(batch+'/seal')
    result=v.post(path+'/pay',inspection=package['id'])
    received=v.get('/refunds/'+result['refund']['id'])
    a.note(374,'联合柜面','实收批次','验货时核实了实物批次，但入库凭条沿用了原店推测的旧批次',
           'services/orders/returns.py::allocate','按原票和货号重新推测批次，联合柜组回传的逐行验收批次在落库前被覆盖',
           '受理店凭已核准回执清点牛奶。把包装上的实际批号写入待验行，签封、实付后核对退款入库原联。',
           lot,received['lines'][0]['batch'],'234',origin='natural')


def old_counter(v,a):
    run,desk=office(v)
    sale=order(v,run)
    path=leave(v,sale)
    receipt=agree(v,path)
    result=v.response('/cases/'+receipt['local_case']+'/refund')
    check=v.get(path)
    a.note(375,'联合柜面','原工单入口','会办退货通过传统服务单实付，地区仍保留未兑付的额度',
           'services/orders/desk.py::refund_case','旧工单退款调用原收银处理器，没有回写已关联的会办回执和付款通知',
           '异店取得区域授权，从传统服务工单的退款入口付款，检查区域回执。若入口转为提示使用会办台，原单不应实付。',
           True,bool(result.get('error')) or check['state']=='paid','144',origin='natural')


def delayed(v,a):
    run,desk=office(v)
    sale=order(v,run)
    path=leave(v,sale)
    agree(v,path)
    received=day(v,0)
    next_day(v)
    paid=v.post(path+'/pay')
    current=paid['refund']['business_date']
    actual=[]
    for date in (received,current):
        actual.append(v.get('/agency/unsettled',**market(v),**{'from':date,'to':date})['count'])
    a.note(376,'异店清算','跨日应付','申请次日才实付，垫付款回到申请日清算，实付日少列一笔',
           J+'Clearing.java::proposal','以受理营业日筛选待清算的已付退款，没有使用实际付款日',
           '首日提交异店申请并核准，次日交款。按两个营业日分别查未结单，垫付应在实付日形成。',
           [0,1],actual,'134')


def post(v,path,store,action):
    v.store=store
    return v.post(path+'/book',kind=action)


def past(v,a):
    run,desk=office(v)
    sale=order(v,run)
    path=leave(v,sale)
    agree(v,path)
    v.post(path+'/pay')
    date=day(v,0)
    doc=v.post('/agency/agreements',**market(v))
    deal='/agency/agreements/'+doc['id']
    v.post(deal+'/sign',status='approved')
    post(v,deal,'CN01','obligation')
    post(v,deal,'CN03','claim')
    before=v.get('/agency/aging',through=date)
    next_day(v)
    post(v,deal,'CN01','disburse')
    post(v,deal,'CN03','collect')
    earlier=v.get('/agency/aging',through=date)
    a.note(377,'异店清算','历史账龄','次日结清后，回看前一天的清算账龄，未结往来消失',
           J+'Clearing.java::aging','用单据当前结清态整体过滤历史查询，早于实收付款的余额没有参与计算',
           '首日记录退货和应收应付，次日才拨付并收款。查询首日关账时应收和应付，仍应显示首日结余。',
           [before['receivables'],before['payables']],[earlier['receivables'],earlier['payables']],'134')


scenarios=[run_out,second_desk,custody,old_counter,delayed,past]
def cross_file(v,a):
    run,desk=office(v)
    sale=order(v,run)
    v.store='CN03'
    peer,receiving=start(v,'sales')
    path=leave(v,sale)
    agree(v,path)
    result=v.post(path+'/pay')
    v.post(peer+'/run')
    captured=v.get(receiving+'/refund',refund_no=result['refund']['id'])
    v.store='CN01'
    v.post(run+'/run')
    outgoing=v.get('/district/'+run.split('/')[-1]+'/ticket',ticket=sale['id'])
    a.note(378,'区域营业账','异店存根注记','异店实付并同步，受理店区域退货簿可查，原销售店区域存根已退额仍为零',
           J.replace('/agency/','/district/')+'TillLedger.java::acceptRefund/annotations',
           '退款只在受理店的交接号内寻找销售单，异店申领时该交接号下没有对应的销售存根',
           '先把原店一奶一吐司的销售存根交到中心，再在另一家已经开账的分店退掉鲜奶。两家均完成递送，查退货簿与原存根。',
           captured['amount'],outgoing['refunded'],'145',origin='natural',related=[358,359],
           notes='销售先到且仅投一次。据联合柜面中的退款额和原始凭条检查，不能将销售店再计入一笔负向销售额。')


scenarios.append(cross_file)

def reissued(v,a):
    run,desk=office(v)
    path=leave(v,order(v,run))
    agree(v,path)
    paid=v.post(path+'/pay',defer=True)
    number=paid['refund']['id']
    before=v.get(path,copy=1)
    v.post(path+'/receive')
    copy=v.get(path,copy=1)
    open_rows=v.get('/agency/copies',waiting=1)['items']
    joined=[r['id'] for r in open_rows if r['id']==before['id']]
    v.post('/agency/dispatch',kind='refund')
    reported=v.get(path,copy=1)
    a.note(379,'联合柜面','回执重领','已实付的本地回执在交班前重领，退回到可付款状态',
           P+'requests.py::store','旧进度按申请号覆盖本地付款状态，只保留了退款号。重新领用后该单又列入未完结。',
           '营业中先实付并选交班递送，柜员重领当前申请回执，查看留存联和本店未完结。交班再递送。',
           ['paid','paid',number,[],'paid'],
           [before['state'],copy['state'],copy['refund_no'],joined,reported['state']],
           '134',origin='natural',notes='付款走联办窗口且已扣班次。仍有退款号阻止同一申请再付，未按重复扣款计分。')


scenarios.append(reissued)
