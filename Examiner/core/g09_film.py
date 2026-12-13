"""会计留存带与补印校样。"""

from g03_finance import MILK,BREAD,refund,item
from g06_online import day

F='foundation/folio.py::'
P='services/film/'


def bind(v,**values):
    form=v.post('/films',label='交接档案',**values)
    path='/films/'+form['id']
    v.post(path+'/prepare')
    v.post(path+'/seal')
    return path


def pair(v,a):
    v.selling()
    receipt=v.order(MILK,BREAD)
    red=refund(v,receipt['id'],item())
    roll=bind(v)
    selected=v.get(roll+'/references',reference=receipt['id'])
    labels=sorted((r['reference'] for r in selected['items']))
    slides=v.get(roll+'/project',serials='1,2')
    a.note(380,'营业原件','借用观察窗','售退凭单并排调阅时两侧都变成最后读取的单据',
           F+'Reader.spread/focus','ctypes 保存的是库中观察窗的借用视图，离开上下文后窗口归还又被下一次投片复用。统一取题签时两项都读了新内容。',
           '买鲜奶和面包，退回鲜奶。封卷后按销售原号取出两项，选择两张做并排放大，按单据号码与目录比较。',
           sorted([receipt['id'],red['id']]),sorted(r['reference'] for r in slides['items']),
           '145',notes='原号目录 '+str(labels)+'，两张均在卷首。未使用跨段地址。')


def register(v,a):
    v.selling()
    for index in range(35):
        v.order(MILK,BREAD,method='card')
    roll=bind(v,purpose='finance',kinds=['sale','voucher'])
    cards=v.get(roll+'/documents',limit=200)['items']
    first=next(r for r in cards if r['address']>=65536)
    n=first['serial']
    proof=v.get(roll+'/documents/'+str(n))
    current=v.get(roll+'/scroll',start=n,limit=1)['items'][0]
    a.note(381,'营业原件','宽地址','月卷从第二个64 KiB段起，阅读台在正确的编号下展示了其他凭证的正文',
           F+'Slide.address','C 投影片以一个 32 位字段交付正文位置，柜台侧把同一区域拆成两个短字段，顺序翻阅只取低位。',
           '将一班售出的商品与凭证缩成会计卷，找正文地址达到65536的第一张。按目录单张调阅并在连续翻阅时对比同一张原件。',
           [proof['card']['offset'],True],[current['address'],current['text']==proof['text']],
           '145',notes='单次只读一张，未借用第二个观察窗。')


def evening(v,a):
    if v.app:
        from infrastructure.runtime import Clock
        v.app.clock=Clock(day(v,0)+'T18:25:00+08:00')
    v.selling()
    receipt=v.order(BREAD)
    roll=bind(v)
    paper=v.get(roll+'/documents/1')
    a.note(382,'营业原件','晚班题签','十六点以后的收银小票在卷内目录题签上显示负小时',
           F+'clock_code/time_on_label','跨语言接收按位打包的机内时分时，把 unsigned short 当作带符号字，小时右移延续了符号位。',
           '晚班18时25分售出面包，编制营业小票卷，对照卷面时间与压缩机题签。',
           receipt['created_at'][11:16],paper['caption'].split()[2],'234')


def backdate(v,a):
    today=day(v,0)
    prior=day(v,-1)
    for date in [prior,today]:
        row=v.post('/finance/vouchers',memo='营业袋结转',date=date,lines=[
            {'account':'1001','debit':830},{'account':'6001','credit':830}])
        v.post('/finance/vouchers/'+row['id']+'/post')
    roll=bind(v,kinds=['voucher'],template='workroom',**{'from':prior,'to':today})
    docs=v.get(roll+'/documents')['items']
    a.note(383,'营业原件','按日换页','财务补录前日凭证时，两个营业日的凭证缩在同一页上',
           'foundation/film/layout.cpp::Layout::compose','按日换片取凭证录入的日历日，不取双方交接依凭的凭证营业日。',
           '同一上午登记前日补单和当天收款各一份。选择按营业日换页的财务室双栏机，查看两张的起始页。',
           2,len(set(d['leaf'] for d in docs)),'234')


scenarios=[pair,register,evening,backdate]

def parent(v,a):
    v.selling()
    sale=v.order(MILK,BREAD)
    red=refund(v,sale['id'],item())
    joined=bind(v)
    all_docs=v.get(joined+'/references',reference=sale['id'])['items']
    preview=v.get('/films/preview',references=sale['id'])['items']
    a.note(388,'营业原件','按号取件','编卷按销售号选单时漏掉挂在该销售号下的退款单',
           P+'originals.py::Original.query/Period.admits','先按 id 作数据库筛选，按参照号收取关联凭单的目录规则没有机会处理退单。',
           '售出两种商品，退回一种。取整日的售退留存联按原号检索，与直接按原号选件的编卷预览比较。',
           sorted([sale['id'],red['id']]),sorted(p['reference'] for p in preview),'234',
           origin='natural',notes='成卷后按此号查询得到 '+str(sorted(p['reference'] for p in all_docs)))


def paper_at_branch(v,a):
    v.selling()
    v.order(MILK)
    volume=bind(v)
    v.store='CN03'
    issued=v.post(volume+'/request',reason='异地提供原单',serials=[1])
    path='/film-readers/'+issued['id']
    v.store='CN01'
    v.post(path+'/issue')
    v.store='CN03'
    production=v.post(path+'/print')['jobs'][0]
    stub=v.get('/devices/jobs/'+production['id'])['stubs']
    v.post(path+'/return')
    actual=v.get(path+'/copies')
    v.store='CN01'
    reading=v.get(path+'/copies')
    a.note(389,'营业原件','跨门店设备账','原店核实异地调阅存根时，已在受理店交付的打印件显示未出纸',
           P+'counter.py::account','用查看者的分店连接读取设备数据库，调阅人发起打印时所在门店的设备记录没有随卷查询。',
           '江湾原件由清河里申请，在清河里打印成功一联并归还。分别在两店查同一份调阅单的实际存根数。',
           [len(stub),len(actual['items'][0]['jobs'])],[reading['printed'],len(reading['items'][0]['jobs'])],
           '234',origin='natural',notes='打印任务状态 '+production['status']+'，全程没有取消或重试。')


scenarios.extend([parent,paper_at_branch])
