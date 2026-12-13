"""联营独立收款机、签账函与出纳回柜。"""

from g03_finance import BREAD
from g06_online import day
from g08_sales import next_day
from g09_mall import COUNTER,COFFEE,BAKER,locate,day_book,funds,payment,mature,accept


def packet(v,counter='B1-11',amount=2400):
    from integrations.legacy.depstore import turnover
    item=dict(code=counter,sales=amount,refunds=0,cost=1200,tickets=2,commission_bp=1500,hold_bp=1000)
    return turnover([item],day(v,0),v.store,'current')['text']


def numbering(v,a):
    one=v.post('/mall/arrivals',machine='X01',reference='1208-01',text=packet(v))
    two=v.post('/mall/arrivals',machine='X02',reference='1208-01',text=packet(v,'B1-12',3600))
    sources=v.get('/mall/arrivals',reference=one['reference'])
    a.note(336,'联营交接','机台编号','独立收款机沿用相同班次流水号时，后一台日报被当作重送',
           locate('exchange::append'),'接收历史按门店和单号查找，缺少发出工作站的本地编号域',
           '同一门店两台独立收款机使用自己的首张交接单号1208-01，核对总台到单金额。',
           6000,sum(r['total'] for r in sources['items']),'233',origin='natural')
    alias='东侧'
    v.post('/mall/aliases',printed=alias,lease=COUNTER,terminal='X01',starts=day(v,-21))
    v.post('/mall/aliases',printed=alias,lease=COFFEE,terminal='*',starts=day(v,-10))
    row=v.post('/mall/arrivals/preview',text=packet(v,alias),machine='X01')['items'][0]
    a.note(337,'联营交接','机台别号','统一对照启用后覆盖独立柜的专用机号',
           locate('exchange::resolve'),'营业机编号的明确映射排在生效日期之后，通用号优先于专用对照',
           'X01 有效柜名东侧对应烘焙，后新增全店通用东侧映射到咖啡。核对 X01 的交接预览。',
           COUNTER,row['lease'],'233',origin='natural')


def closures(v,a):
    from integrations.legacy.depstore.folder import compile_folder
    f=compile_folder('DP-2','DP12',day(v,0),[dict(ref='ET12',source=packet(v))])
    arrival=v.post('/mall/packages/receive',content=f['data'])
    item=arrival['items'][0]
    path='/mall/arrivals/'+item['arrival']
    v.post(path+'/lines',items=[{'line':1,'decision':'accept'}])
    original=v.post(path+'/sign')['folio']
    v.post('/mall/folios/'+original+'/review',action='return',memo='柜组需要补具发票')
    report=v.post('/mall/packages/'+arrival['id']+'/acknowledge')
    a.note(338,'联营交接','卷内回执','交接签收后被会计退回的日报在卷册回执中按办妥处理',
           locate('volumes::confirm'),'回执只看会计是否尚待审核，退回件未列为待补件',
           '独立柜交来一份日报，收件岗接账，会计退回，柜台申请本卷签收回执，核对积压状态。',
           'partial',report['status'],'233',origin='natural')


def period_invoice(v,a):
    from g08_sales import trading
    trading(v,'2026-11-30')
    v.order(BREAD)
    daily=day_book(v)
    monthly=v.post('/mall/letters',month='2026-11')
    seller=monthly['items'][0]
    invoice=v.get('/mall/letter/'+seller['id'])['overview']['invoices'][0]
    next_day(v)
    paper=v.post('/mall/invoices',tenant=BAKER,number='十二月01',folio=daily['id'],
                 payable=invoice['contract'])
    v.post('/mall/invoices/'+paper['items'][0]['id']+'/review',decision='accept')
    reported=v.get('/mall/invoice-check',notice=monthly['id'])
    a.note(339,'商户往来','次月到票','月末日报的票据在次月开具并确认后仍显示未到',
           locate('invoices::received'),'按所查日报期间限制了开票日期，未按原日报编号和实际收到日认领',
           '十一月末日清打印商户函，次月商户按该日报开票，财务接受后重查十一月核对函。',
           'matched',reported['details'][0]['state'],'233',origin='natural')


def assignment(v,a):
    v.selling()
    v.order(BREAD)
    day_book(v)
    s=v.post('/mall/letters',range='today')
    ref=s['items'][0]['id']
    path='/mall/letter/'+ref
    next_day(v)
    v.post(path+'/sign',signed=True,contact='叶子',date=day(v,0))
    v.post(path+'/sign',signed=False,contact='高韵',date=day(v,-1),memo='补录原扫描件')
    document=v.get(path)
    overview=v.get('/mall/letters/'+s['id'])['items'][0]
    a.note(340,'商户往来','回签补录','补录较早的未签副联会把已经签收的对账函改回未签',
           locate('letters::receipt'),'批次按签收日期选最近回联，单函状态按录入次序直接覆盖',
           '已签收后补录同号较早未签件，对照汇总最新回执和单函状态。',
           True,document['state']=='received' and overview['receipt']['signed'],'232',origin='natural')


def balance(v,a):
    mature(v)
    account=funds(v)
    mark=day(v,0)
    path,slip=payment(v)
    v.post(path+'/reconcile',receipts=[{'day':mark,'action':'paid','ref':slip['id'],
             'receipt':'GX-12501','amount':slip['amount'],'fee':slip['fee']}])
    first=v.get('/mall/funds/'+account['id'])['available']
    v.order(BREAD)
    day_book(v)
    from g08_sales import trading
    trading(v,'2026-12-23')
    payment(v)
    previous=v.get('/mall/funds/'+account['id'],as_of=mark)
    a.note(341,'资金室','资金日记','查询历史专户可支余额时减去了以后才授权的付款',
           locate('cash::as_of'),'分日查询只过滤存款流水，预占清单没有按授权时点还原',
           '当日首批回盘核销，后续新柜款到期另行审批但未到账，回看首批回盘日的可支余额。',
           first,previous['available'],'234',origin='natural')


scenarios=[numbering,closures,period_invoice,assignment,balance]
