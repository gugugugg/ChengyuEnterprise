import os
os.environ.setdefault('WORKSTATION','http://127.0.0.1:17615')
from journey import *

with visit('/#/pos/pickup') as p:
 d=dlg(p).last
 control(p,'代客下单').click()
 for sku in ('P000002','P000001'):
  d.get_by_placeholder('搜索货号、品名或扫描条码').fill(sku)
  d.locator('.options button').filter(has_text=sku).first.click()
 field(d,'提货人').fill('王畅')
 field(d,'联系电话').fill('18000000043')
 field(d,'自提点').fill('生鲜柜')
 control(d,'核价与查库存').click()
 control(d,'提交并预留库存').wait_for()
 shot(p,'online-create')
 with p.expect_response(lambda r:r.url.endswith('/api/web-orders') and r.request.method=='POST') as response:
  control(d,'提交并预留库存').click()
 order=response.value.json()['data']
 print(order['id'])
 control(d,'确认收款').click()
 control(d,'确认办理').click()
 control(d,'拣货装箱').click()
 control(d,'确认装箱').click()
 control(d,'转到自提点').click()
 field(d,'自提货位').fill('二层')
 control(d,'确认办理').click()
 control(d,'移动自提货位').click()
 field(d,'自提点').fill('南门冷柜')
 field(d,'自提货位').fill('B35')
 control(d,'确认办理').click()
 control(d,'移动自提货位').wait_for()
 print(d.inner_text()[:360])
 control(d,'装箱单').click()
 shot(p,'online-parcels')
 control(d,'全部箱签').click()
 print('frames',len(p.frames),p.frames[-1].locator('body').inner_text()[:250])
 control(d,'办理自提').click()
 field(d,'交付凭据').fill('现场取货')
 control(d,'确认办理').click()
 control(d,'查看销售小票').wait_for()
 print(d.inner_text()[-150:])
