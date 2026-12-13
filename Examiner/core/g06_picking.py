"""仓库手持机、复核台、线上备货和提货站的联合观察。"""

from g06_online import buy,act,day,MILK,RICE,FRUIT
from g02_supply import lots

requires_office=True
M='services/commerce/'


def wave(v,*orders):
    created=v.post('/picking/waves',orders=[r['id'] for r in orders])
    p='/picking/waves/'+created['id']
    doc=v.post(p+'/release')
    for task in doc['tasks']:
        v.post(p+'/assign',section=task['section'],picker='范明')
    return p,doc


def paid(v,*skus):
    return act(v,buy(v,*skus,delivery='pickup'),'pay')


def arrange(v,path,doc):
    order=doc['id']
    boxes=v.post(path+'/sort',order_id=order)['totes']
    for box in boxes:
        v.post('/picking/totes/'+box['id']+'/seal')
    ticket=path+'/orders/'+order
    v.post(ticket+'/check')
    return ticket,boxes


def radio(v,a):
    one=paid(v,MILK,RICE)
    p,data=wave(v,one)
    for i,pick in enumerate(data['lines']):
        v.post(p+'/receive',device='RG%02d'%i,
               records=[{'operation':'00001','line':pick['id'],'qty_milli':1000}])
    remain=v.get(p)['summary']['remaining']
    a.note(197,'仓储管理','离线补传','分区手持机首条行号相同，第二人的拣货未入账',
           M+'picking.py::transcribe','同波次按机内流水判重，未纳入设备编号',
           '日配和冷藏两人各上传手持机第一条记录，核对米与牛奶是否都已拣出。',0,remain,'134')
    order=paid(v,MILK)
    p,data=wave(v,order)
    line=data['lines'][0]
    v.post(p+'/scan',line=line['id'])
    v.post(p+'/finish-area',section=line['section'])
    reply=v.response(p+'/undo',line=line['id'],reason='发现瓶体漏液')
    resumed=v.get(p)['tasks'][0]
    a.note(198,'仓储管理','返工','库区结段后允许退回实物，但任务仍显示全部完成',
           M+'picking.py::undo','撤回拣选只冲回行数量，未重新开放分区指令',
           '冷藏区完成后复核发现漏液，退拣一瓶。核对手持机能否继续补拣或提示须先重开。',
           True,'error' in reply or resumed['status']!='finished','233')
    first=paid(v,RICE)
    second=paid(v,MILK)
    p,data=wave(v,first,second)
    v.post(p+'/drop',order_id=second['id'],reason='顾客改时间')
    summary=v.get(p)['summary']
    found=v.get('/picking/waves',q=data['id'])['items'][0]
    a.note(199,'仓储管理','波次排程','剔除临时改约订单后波次待拣列表仍计入撤单',
           M+'waves.py::index','汇总全部拣货行，没有与订单剔除标志连接',
           '两单下发后剔除一单，比较待拣列表与打印路线剩余量。',summary['remaining'],found['pending'],'322')


def check(v,a):
    doc=paid(v,MILK)
    p,rows=wave(v,doc)
    v.post(p+'/scan',line=rows['lines'][0]['id'])
    task,boxes=arrange(v,p,doc)
    opened=v.response('/picking/totes/'+boxes[0]['id']+'/reopen',reason='换保温材料')
    ship=v.response(task+'/send') if 'error' not in opened else {}
    a.note(200,'仓储管理','复核撤回','拆掉封签后旧复核结果仍可驱动出库',
           M+'sorting.py::reopen','箱子退回打开状态未撤掉整单复核，交接沿用已完成标识',
           '复核签字后要求更换保温材料，拆封未重新封箱便尝试发走。',
           False,ship.get('status')=='shipped','133')
    other=paid(v,MILK)
    p,rows=wave(v,other)
    line=rows['lines'][0]['id']
    short=v.post(p+'/short',line=line,reason='拣货架空')
    v.post(p+'/scan',line=line)
    box=v.post(p+'/sort',order_id=other['id'])['totes'][0]
    answer=v.response(p+'/cancel',reason='改交次日配送')
    state=v.get('/picking/totes/'+box['id'])['state']
    pending=v.get('/picking/shortages',wave=rows['id'],state='open')['total']
    a.note(201,'仓储管理','整批撤回','撤回整批后在用周转箱和待办缺货单游离',
           M+'waves.py::cancel','只撤销订单和库区任务，遗漏现场装箱和异常队列',
           '报告货架空，后续找到实物并暂存箱内，主管要求取消整批。查开箱与待办事项。',
           True,'error' in answer or (state!='open' and pending==0),'234')


def replace_lot(v,a):
    doc=paid(v,MILK)
    first=lots(v,MILK)[0]
    v.post('/stock/lots/'+first['id']+'/relocate',bin='D04-01',qty_milli=2000)
    p,rows=wave(v,doc)
    line=rows['lines'][0]
    report=v.post(p+'/short',line=line['id'],reason='整架待复点')
    alt=report['alternatives'][0]
    v.post('/picking/shortages/'+report['id']+'/resolve',action='alternate',lot=alt['id'],note='改拣另一排')
    v.post(p+'/assign',section='D',picker='范明')
    v.post(p+'/scan',line=line['id'])
    task,boxes=arrange(v,p,doc)
    v.post(task+'/send')
    movement=v.get('/online/register/'+doc['id'])['lines'][0]['movement']
    posted=v.get('/stock/movements/'+movement)['lots']
    a.note(202,'仓储管理','批次追溯','主管核准换架并照新格实拣，出库记录仍然扣原批次货位',
           M+'postings.py::send','从预留取货时没有向扣库传递波次拣选记录，重新按账簿排序',
           '将部分牛奶移到另一货架，原货位报缺后批准替补，按新位置拣货移交。核对扣货库存批次。',
           [alt['id']],[r['lot_id'] for r in posted],'144')


def store(v,*items,**kw):
    doc=act(v,paid(v,*items),'pick ship')
    data=v.post('/pickups/jobs',order_id=doc['id'],**kw)
    return '/pickups/jobs/'+data['id'],data


def reservations(v,a):
    p,job=store(v,RICE)
    initial=job['due']
    end=day(v,4)+'T19:30:00+08:00'
    v.post(p+'/extend',until=end,reason='顾客将延迟两天到店')
    sweep=v.post('/pickups/overdue',through=day(v,3)+'T10:00:00+08:00')
    a.note(203,'电商履约','延期','服务台批准延迟取件，巡查仍按旧时间清出逾期件',
           M+'pickup.py::extend','顾客联更新 due，巡检读取的 expiry 没有随批准日期更新',
           '两日自提延长至第四天，做第三天的逾期预排。',False,job['id'] in sweep['jobs'],'233')
    p,job=store(v,MILK)
    first=v.post(p+'/queue')
    point=v.post('/pickups/stations',name='地下取货点',location='负一层电梯口',cooling=True,
                 cells=[{'storage':'C','capacity':20000,'count':3}])
    changed=v.response(p+'/move',station=point['id'],reason='客户带车至地下')
    old=v.get('/pickups/queue',station=job['station'])
    a.note(204,'电商履约','转点叫号','客户转点后原服务台还能叫到已移走的寄存单',
           M+'pickup.py::move','移交了格口和寄存主单，未转移或取消已登记的队列票',
           '顾客先在一楼取号，再改到地下领取，查看原点可叫号名单。',
           True,'error' in changed or all(row['id']!=first['id'] for row in old['waiting']),'233')


def boxes(v,a):
    p,job=store(v,RICE,MILK)
    one=job['pieces'][0]
    v.post(p+'/collect',boxes=[one['box']])
    v.post(p+'/return',reason='第二件转客服寄存')
    reply=v.response('/pickups/jobs',order_id=job['order_id'])
    actual=[r['box'] for r in reply.get('pieces',[])]
    a.note(205,'电商履约','分次取货','部分取出后将余货转回再寄存，已领取的箱子也重新占格',
           M+'pickup.py::register','重新接收读取中心全部箱件，未扣历史寄存已领的箱号',
           '米与牛奶分温两箱，先领取一件，剩余商品退回客服后重新寄存。确认不再生成前一箱。',
           False,one['box'] in actual,'134')
    p,job=store(v,RICE)
    visit=v.post(p+'/queue')
    v.post(p+'/collect',collector='王师傅',note='柜员直接交付')
    remaining=v.get('/pickups/queue')['waiting']
    a.note(206,'电商履约','直接交付','已领走的商品仍排在叫号队首，影响后续接待',
           M+'callboard.py::handoff','直交只收尾已叫号的接待单，忽略已排队但未叫号的票',
           '顾客取号后由柜员直接交付，检查等待区是否还留着此号。',False,
           visit['id'] in [r['id'] for r in remaining],'233')


scenarios=[radio,check,replace_lot,reservations,boxes]
