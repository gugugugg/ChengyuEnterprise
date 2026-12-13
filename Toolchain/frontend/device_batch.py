import os
os.environ.setdefault('WORKSTATION','http://127.0.0.1:17615')
from journey import *

with visit('/#/pos/equipment') as p:
 if not body(p,'status')['shift']:
  post(p,'shift/open',dict(operator='林舒',opening=13000))
 d=dlg(p).last
 control(p,'扫描器').click()
 p.get_by_placeholder('扫码查询商品或秤签').fill('9010601')
 control(p,'读码').click()
 text(p,'包装条码').wait_for()
 control(p,'新建连续扫描').click()
 for i,sku in enumerate(['9010601','P000002','P000003']):
  d.get_by_placeholder('扫描下一件商品').fill(sku)
  control(d,'追加').click()
  row(d,sku).wait_for()
 control(row(d,'P000002'),'撤行').click()
 text(d,'已撤').wait_for()
 print(d.inner_text())
 control(d,'转收银挂单').click()
 text(d,'前往收银台').wait_for()
 print(d.inner_text())
