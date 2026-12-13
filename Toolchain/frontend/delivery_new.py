import os
os.environ.setdefault('WORKSTATION','http://127.0.0.1:17615')
from journey import *

with visit('/#/warehouse/waves') as p:
 d=dlg(p).last
 for j,name in enumerate(('童云','邹阿姨')):
  req=dict(recipient=name,phone='1390000001'+str(j),address='东岭大学城 创意学院' if j==0 else '松桥社区',delivery='delivery',service='standard',lines=[dict(sku='P000002',qty_milli=2000)])
  ticket=post(p,'web-orders',req)
  pre='web-orders/'+ticket['id']
  post(p,pre+'/pay',dict(method='wallet'))
  if j==0:
   control(p,'编排波次').click()
   row(d,ticket['id']).click()
   control(d,'合批建议').click()
   control(d,'计算建议').click()
   control(d,'仅选本批').click()
   control(d,'预览拣货路线').click()
   control(d,'生成波次').click()
   control(d,'下发波次').wait_for()
   print(d.inner_text()[:155])
   control(d,'撤销波次').click()
   d.locator('textarea').fill('改为单独发运')
   control(d,'撤销波次').click()
   text(d,'已撤销').wait_for()
   control(d,'关闭').first.click()
  post(p,pre+'/pick',{})
  post(p,pre+'/ship',{})
 p.goto(BASE+'/#/warehouse/delivery')
 field(p,'全选本页待配车').check()
 p.get_by_role('button',name='编排路线').click()
 control(d,'计算路线').click()
 control(d,'生成车班').wait_for()
 print(d.inner_text()[-240:])
 shot(p,'route-preview')
 control(d,'生成车班').click()
 control(d,'整车装载').wait_for()
 print(d.inner_text()[:170])
