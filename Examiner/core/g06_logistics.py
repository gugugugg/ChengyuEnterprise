"""从调度排班、配载发车到交接凭证和承运结算。"""

from datetime import date,timedelta
from g06_online import buy,act,day

requires_office=True
VAN='CN01-V1'
OP='CN01-DRV1'


def send(v,*rows,area='CN01-A',**options):
    doc=act(v,buy(v,*rows,location_code=area,**options),'pay pick ship')
    return v.get('/delivery/notes',order_id=doc['id'])['items'][0]


def trip(v,*docs,**values):
    return v.post('/delivery/rounds',notes=[doc['id'] for doc in docs],**values)


def run(v,route,what,**data):
    return v.post('/delivery/rounds/'+route['id']+'/'+what,**data)


def read(v,route,resource=''):
    return v.get('/delivery/rounds/'+route['id']+resource)


def go(v,doc):
    run(v,doc,'load')
    return run(v,doc,'depart')


def hand(v,route,number=0,**reply):
    key=route['stops'][number]['id']
    return v.post('/delivery/stops/'+key+'/sign',**reply)


def finish(v,route,**fields):
    go(v,route)
    for i in range(len(route['stops'])):
        hand(v,route,i)
    return run(v,route,'finish',**fields)


def midnight(v,a):
    v.post('/delivery/roster',driver=OP,day=day(v,0),starts='22:00',ends='03:00')
    answer=v.response('/delivery/roster',driver=OP,day=day(v),starts='02:30',ends='08:00')
    a.note(169,'城市配送','跨日排班','凌晨班次与上一日夜班重叠却仍可派同一人车',
           'services/delivery/fleet.py::clashes','只拉取同一登记日的排班，漏检昨日结束于今天的夜班',
           '先排夜间22时至次日3时，再安排同一驾驶员次日2时30分上岗。',False,
           'id' in answer,'233')


def roster_cancel(v,a):
    driver=v.post('/delivery/roster',driver=OP,day=day(v,0))
    doc=trip(v,send(v),roster=driver['id'])
    rev=v.response('/delivery/roster/'+driver['id']+'/cancel',reason='临时换班')
    if 'error' not in rev:
        run(v,doc,'load')
        answer=v.response('/delivery/rounds/'+doc['id']+'/depart')
    else:
        answer=rev
    a.note(170,'城市配送','排班作废','已撤回驾驶员排班仍能驱动原车班发车',
           'services/delivery/rounds.py::depart','只复核驾驶员与车况，未验证车次挂接的排班仍然有效',
           '排好车班但未发车，主管撤销对应排班，再按旧派车单装车发运。',False,
           answer.get('state')=='transit','134')


def reach(v,a):
    van=v.post('/delivery/vans',carrier_id='CN-OWN',plate='CY-东仓临调',kind='短程',capacity_grams=50000,
               boxes=9,distance_km=12)
    doc=send(v,'P000005',area='CN01-H')
    proposal=v.post('/delivery/plan',driver=OP,van=van['id'],notes=[doc['id']])
    terms=[x['field'] for x in proposal['conflicts']]
    a.note(171,'城市配送','回场里程','近十公里单程被装入总续航十二公里车辆',
           'services/delivery/routing.py::RoadTime.evaluate','里程约束只加停靠段，路线显示的总米数还包括返场',
           '大学城单点派单，车辆可行12km，往返接近20km，查配载的续航提示。',
           True,'distance' in terms,'233')
    preview=v.post('/delivery/plan',driver=OP,starts='05:10',notes=[doc['id']])
    a.note(172,'城市配送','作业窗口','手调出发时间绕过到岗时刻',
           'services/delivery/routing.py::RoadTime.evaluate','排班起点存入 earliest，约束只计算晚于下班的部分',
           '驾驶员7时45分上班，调度把出发时刻提前至5时10分，检查是否要求改班。',
           True,preview['start_at'][11:16]>='07:45' or bool(preview['conflicts']),'233')


def handoff(v,a):
    note=send(v)
    route=trip(v,note)
    shifted=run(v,route,'amend',driver='CN01-DRV2',van='CN01-V2')
    info=next(row for row in v.get('/delivery/drivers')['items'] if row['id']=='CN01-DRV2')
    a.note(173,'城市配送','承运账户','改派外包驾驶员和车辆后仍由自营车队结算',
           'services/delivery/rounds.py::revise','修改车班重算路径和人车信息，未同步承运商字段',
           '自营鲜奶班次在装车前改派双榕同城的司机和车辆，核对承运人归属。',
           info['carrier_id'],shifted['carrier_id'],'134')
    new=v.post('/delivery/notes/'+note['id']+'/locate',area='CN01-C')
    current=read(v,route)
    a.note(174,'城市配送','行程版本','编班后复核片区坐标没有进入最新行车单',
           'services/delivery/waybills.py::revise','允许在排车后更正目的地，独立改写配送单未通知车班重算',
           '把已排配送单从中街商圈更正到西园社区，核对行车单和收件坐标。',[new['east'],new['north']],
           [current['stops'][0]['east'],current['stops'][0]['north']],'233')
    run(v,route,'load')
    result=v.response('/delivery/rounds/'+route['id']+'/cancel',reason='临时撤班')
    available=v.get('/delivery/notes/'+note['id'])['status']
    a.note(175,'城市配送','装载回退','已装车后撤班将原单释放却未退回周转箱',
           'services/delivery/rounds.py::cancel','撤销仅归还运单、更新停靠点，未处理已装的实箱',
           '已装车未发车，主管撤班，确认配送单能否在箱子仍装在旧车上时被再次调度。',
           False,available=='ready' and bool(result.get('loaded')),'134')


def handsets(v,a):
    first=send(v)
    second=send(v,area='CN01-B')
    route=go(v,trip(v,first,second))
    for n,stop in enumerate(route['stops']):
        run(v,route,'receive',terminal='手持机-'+str(n+1),events=[{
            'action':'arrive','stop':stop['id'],'external_id':'D0101',
            'happened':'2026-12-12T10:15:00+08:00'}])
    current=read(v,route)
    a.note(176,'城市配送','离线流水','两台手持终端独立起号时第二台到站记录被误去重',
           'services/delivery/driver.py::resend_event','同一车班按流水号查收件，不区分终端号或站点',
           '司机和随车交接员各补交一条首号到站记录，分别来自两台设备与不同停靠点。',2,
           sum(bool(row['visited_at']) for row in current['stops']),'134')


def odometer(v,a):
    ship=send(v,area='CN01-H')
    route=go(v,trip(v,ship))
    hand(v,route,recipient='申沁',relation='代收')
    done=run(v,route,'finish')
    a.note(177,'城市配送','默认费用里程','回场未手填里程时默认只算去程',
           'services/delivery/driver.py::done','未输入实际公里数但站点保留默认预估段，非零段长使含回程的计划值失效',
           '往返大学城按默认站点里程签收，回场不另填里程，比较结费里程与计划里程。',
           route['planned_meters'],done['actual_meters'],'233',[171])
    posted=v.get('/web-orders/'+ship['order_id'])
    recipient=posted['events'][-1]['metadata']['recipient']
    a.note(178,'城市配送','代收凭证','配送员登记的实际签收人没有传给商城交接凭据',
           'services/delivery/driver.py::sign','签收台提供 recipient，商城从 collector 字段读交付人，退回原下单人',
           '本人不在场，由申沁代收，查看配送签收单和商城交付记录。','申沁',recipient,'233')


def thermograph(v,a):
    route=trip(v,send(v))
    imported=run(v,route,'temperature/import',text=
        '时间,探头,温区,读数,单位\n2026-12-12T09:05:00+08:00,1,C,5,C\n2026-12-12T09:05:00+08:00,1,F,-21,C\n')
    a.note(179,'城市配送','设备复合编号','双温区各自一号探头同一时刻采样丢了一条',
           'services/delivery/readings.py::import_log','记录仪在每个温区独立编号，导入排重不含温区',
           '同一趟返回双温区CSV，每区一号探头同时采样。',2,imported['received'],'233')
    for stamp,temp in [('09:15',9),('09:17',6)]:
        run(v,route,'temperature',sensor='1',compartment='C',degrees=temp,
            captured_at='2026-12-12T'+stamp+':00+08:00')
    curve=next(r for r in read(v,route,'/temperature')['curves'] if r['compartment']=='C')
    a.note(180,'城市配送','曲线区间','两次测量间按末次记录回填，温区超限时长错位',
           'services/delivery/readings.py::histogram','设备时间戳标记状态开始，计算时却将当前状态套到前一段',
           '09:05正常，09:15转异常，09:17恢复。以信号变化时间计算异常持续分钟数。',2,
           curve['above_minutes'],'233')


def floor(v,a):
    carrier='CN-OWN'
    v.post('/freight/rates',carrier_id=carrier,starts=day(v,0),minimum=2000,trip_fee=2000,
           stop_fee=0,late_credit=300)
    route=trip(v,send(v))
    go(v,route)
    hand(v,route,happened=day(v,0)+'T20:12:00+08:00')
    run(v,route,'finish')
    charge=run(v,route,'price')
    a.note(181,'城市配送','扣费顺序','履约超时扣费被保底补差全额抵消',
           'services/delivery/settlement.py::components','先减超时扣款再计算起步补差，服务扣款重新抬回保底',
           '保底20元，基础班费20元，单站迟到扣3元，核对承运人实得。',1700,charge['net'],'134')
    bill=v.post('/freight/statements',carrier_id='CN-OWN')
    endpoint='/freight/statements/'+bill['id']
    v.post(endpoint+'/confirm',approved=0,note='承运商本趟全部免收')
    result=v.post(endpoint+'/post')
    a.note(182,'城市配送','零值语义','承运商同意全额免单仍入应付原金额',
           'services/delivery/settlement.py::payable','确认额为零时回退为原账单净额',
           '主管在应付单确认本趟为0并填写免单原因，再登记应付凭证。',None,
           result['voucher'],'133')


def invoice(v,a):
    route1=trip(v,send(v))
    finish(v,route1)
    fee1=run(v,route1,'price')
    route2=trip(v,send(v))
    finish(v,route2)
    fee2=run(v,route2,'price')
    bill=v.post('/freight/statements',carrier_id='CN-OWN')
    new=v.post('/freight/statements/'+bill['id']+'/remove',round_id=route1['id'],reason='本次待核')
    a.note(183,'城市配送','对账单头','从草稿移出一趟后原价和扣款仍包括被移出的费用',
           'services/delivery/settlement.py::omit','只重算净额和明细条数，没有更新总费用与扣除项',
           '两趟合并成承运人月账，拿掉待复核的第一趟，核对头部合计和第二趟明细。',fee2['gross'],
           new['gross'],'233')


def redelivery(v,a):
    order=send(v)
    original=trip(v,order)
    run(v,original,'cancel',reason='车辆调休')
    current=trip(v,order)
    finish(v,current)
    price=run(v,current,'price')
    fee=next(row for row in price['rows'] if row['reference']==order['id'])
    a.note(184,'城市配送','配送次数','尚未出发前撤销的车班被当作首次投递',
           'services/delivery/settlement.py::components','用同单停靠行数识别二次投递，未排除作废车单',
           '车班未装货前撤销，改派新车单正常送达，费用项目按首次配送核实。','站点交付',
           fee['item'],'233')


scenarios=[midnight,roster_cancel,reach,handoff,handsets,odometer,thermograph,floor,invoice,redelivery]
