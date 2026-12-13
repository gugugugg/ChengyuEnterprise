"""收单终端、电子秤、打印机与运营日志。"""

MILK = 'P000001'
APPLE = 'P000003'


def card(v,amount,reply='direct'):
    return v.post('/devices/terminal/collect',method='card',amount=amount,receipt=reply)


def gateway_slow(v,a):
    entry=card(v,2370,'later')
    path='/devices/payments/'+entry['id']
    v.response(path+'/retry')
    v.response(path+'/check')
    account=v.get('/devices/terminal/control')
    a.note(111,'门店设备','迟到回执','终端超时后按重试出现两份成功的签购回单',
           'services/devices/terminal.py::retry','等待状态与拒绝状态共用重新提交路径，未查询上次已到的结果',
           '一笔23.70元收款延后回执，店员在原待办重试，按终端日结查询签购总额。',2370,
           account['acquirer']['net'],'144')


def pending_cancel(v,a):
    entry=card(v,6500)
    path='/devices/payments/'+entry['id']
    reverse=v.post(path+'/cancel',receipt='later')
    v.post('/devices/payments/'+reverse['id']+'/check')
    first=v.get(path)
    a.note(112,'门店设备','异步状态','撤销结果经查询确认后原签购仍是成功',
           'services/devices/terminal.py::refresh','同步撤销在调用方回写原单，查询回执只确认撤销单本身',
           '签购当日撤销，待回条送达后从待确认列表查单，再查看原支付。','voided',first['local_state'],'134')


def two_adjustments(v,a):
    entry=card(v,9200)
    path='/devices/payments/'+entry['id']+'/refund'
    adj=v.post(path,amount=5600,receipt='later')
    v.response(path,amount=4000)
    v.post('/devices/payments/'+adj['id']+'/check')
    balance=v.get('/devices/terminal/control')['acquirer']['net']
    a.note(113,'门店设备','待结算金额','分柜受理两份退款时未预留待签收金额',
           'services/devices/terminal.py::pay_back','计算可退时只看已确认的退款，不扣尚待取回执的一笔',
           '原签购92.00元，先办理56.00元退款待回执，另一柜再受理40.00元，确认后汇总。',True,balance>=0,'144')


def attestation(v,a):
    v.selling()
    due=v.get('/products/'+MILK)['price']
    entry=card(v,due)
    path='/devices/payments/'+entry['id']
    tender={'method':'card','amount':due,'reference':entry['authorisation']}
    first=v.order(MILK,payments=[tender])
    v.response('/orders',lines=[{'sku':MILK,'qty_milli':1000}],payments=[tender])
    linked=v.get(path)['order_id']==first['id']
    a.note(114,'门店设备','单据关联','连续两单引用同一张终端回单后首单失去反查关联',
           'services/devices/terminal.py::assign_payment','录入参考号核对金额后覆盖当前已绑定的零售单号',
           '连续售出两份相同商品，柜员再次递交上一张签购联，复核终端相应单据。',True,linked,'143',[56])
    card2=card(v,due)
    result=v.response('/orders',lines=[{'sku':MILK,'qty_milli':1000}],
                      payments=[{'method':'wallet','amount':due,'reference':card2['authorisation']}])
    a.note(115,'门店设备','支付渠道','刷卡回执可被记为扫码钱包收款',
           'services/devices/terminal.py::assign_payment','使用相同金额结算时未核验原渠道与售票支付渠道',
           '先独立收取银行卡，再将回单录入同金额钱包栏，复核是否被拒绝或改入银行卡。',
           False, bool(result.get('payments')) and result['payments'][0]['method']=='wallet','123')


def cancel_fee(v,a):
    entry=card(v,9500)
    v.post('/devices/payments/'+entry['id']+'/cancel')
    batch=v.post('/devices/terminal/settle',commission_bp=60)
    a.note(116,'门店设备','通道清分','撤销的同日签购仍产生手续费',
           'services/devices/terminal.py::batch','按全部正向金额计提，不剔除同批撤销单',
           '当日签购95.00元，撤销后只结算本次收单和撤销。',0,batch['commission'],'233')


def equipment(v,a):
    v.selling()
    order=v.order(MILK)
    v.post('/settings',footer='旧柜台  一楼南门')
    original=v.post('/devices/print',order_id=order['id'])
    path='/devices/jobs/'+original['id']
    v.post('/settings',footer='新柜台  二楼北门')
    copy=v.post(path+'/retry',reason='顾客遗失购物凭证')
    a.note(117,'门店设备','凭证重打','补打旧票改用迁柜后的新门店信息',
           'services/devices/printer.py::retry','已完成任务重新调用模板渲染，未读取存档文本',
           '售票当天迁柜，修改票尾服务台地址后给上一柜次订单补打。',True,
           '一楼南门' in copy['text'],'233')
    stub=v.get('/devices/jobs/'+copy['id'])['stubs'][0]
    a.note(118,'门店设备','存根','打印纸注明补打但存根记录为首联',
           'services/devices/printer.py::machine_copy','存根仅看同一任务的发送次数，忽略独立补打任务来源',
           '按已完成任务再次出纸，在存根表筛查补打记录。',True,bool(stub['reprint']),'222')


def post_print(v,a):
    v.selling()
    order=v.order(MILK)
    job=v.post('/devices/print',order_id=order['id'],ack='later')
    path='/devices/jobs/'+job['id']
    v.response(path+'/cancel')
    row=v.get(path)
    a.note(119,'门店设备','取消竞态','已实际出纸但回执未取的任务可无作废记录直接取消',
           'services/devices/printer.py::cancel','以队列状态决定可取消，设备已有存根尚未进入判断',
           '纸票出机后延后回执，队列取消该单，核查是否留下未作废的已打印联。',
           False,row['status']=='cancelled' and any(x['state']=='printed' for x in row['stubs']),'134')


def old_buttons(v,a):
    v.post('/devices/scale/settings', sku=APPLE,plu=810)
    v.post('/products/'+APPLE+'/edit',name='红富士 · 西区')
    v.post('/devices/scale/refresh')
    info=v.get('/devices/scale/keys')['items'][0]
    a.note(120,'门店设备','主数据同步','商品仅更名时秤台快捷键下载后仍显示旧品名',
           'services/devices/scales.py::update_prices','更新开关只比较价格，同时要下发的名称没有独立判断',
           '为苹果设置PLU，再更正产区名，商品部下载最新档案。','红富士 · 西区',info['name'],'222')
    v.post('/devices/scale/settings',sku=APPLE,plu=811)
    catalog=v.get('/devices/scale/keys')['items']
    a.note(121,'门店设备','快捷键迁移','重新指定商品秤键后旧PLU继续占用',
           'services/devices/scales.py::assign','设备与PLU唯一，没有处理同一货号原来的有效映射',
           '把苹果从810移到811键，查看生效中的货号映射。',[811],[r['plu'] for r in catalog if r['sku']==APPLE],'233')


def markdown(v,a):
    v.selling()
    slip=v.post('/devices/weigh',sku=APPLE,gross_grams=1045,tare_grams=45)
    scan=v.post('/devices/scan',barcode=slip['barcode'],count=2)
    a.note(122,'门店设备','计量单位','秤签按相同包装倍数补扫时只记一份',
           'services/devices/reader.py::lookup_code','称重分支直接返回标签数量，忽略键盘录入的包装份数',
           '两份相同的标准果盘，扫描一张并输入两份。',2000,scan['qty_milli'],'222')
    v.post('/products/'+APPLE+'/price',price=1980,reason='夜班调价')
    batch=v.post('/devices/scans')
    path='/devices/scans/'+batch['id']
    v.post(path+'/append',barcode=slip['barcode'])
    result=v.response(path+'/finish',payments=[{'method':'cash','amount':5000}])
    if 'ref' in result:
        paid=v.get('/orders/'+result['ref'])['net']
    else:
        paid=slip['amount']
    a.note(123,'门店设备','标签价承诺','已贴价的鲜果过收银台后按改价后的高价结账',
           'services/devices/reader.py::finish','扫描批保存秤签金额，但提交给普通收银时重新按现价定价',
           '生鲜台在升价前打印价签，在当日升价后扫描原签收款。',slip['amount'],paid,'134')


def shift_operator(v,a):
    v.selling(operator='顾琼')
    batch=v.post('/devices/scans',operator='杨露')
    path='/devices/scans/'+batch['id']
    sku=v.get('/products/'+MILK)
    v.post(path+'/append',barcode=sku['barcode'])
    audit=v.get('/devices/log',operation='sequence',request_ref=batch['id'])
    a.note(124,'门店设备','请求上下文','手持机连续扫描日志丢掉登录的操作员',
           'services/devices/reader.py::append','后续扫描事件只读取本次请求入口中附带的人名，不从扫描批继承',
           '营业员杨露登记手持扫描批，补扫时沿用当前人，按流水号核对设备操作记录。',
           '杨露',audit['items'][0]['operator'],'232')


scenarios=[gateway_slow,pending_cancel,two_adjustments,attestation,cancel_fee,equipment,
           post_print,old_buttons,markdown,shift_operator]
