import os
os.environ.setdefault('WORKSTATION','http://127.0.0.1:17615')
from journey import *

with visit('/#/pos/sync') as p:
 d=dlg(p).last
 control(p,'价格下发').click()
 control(row(p,'P000005'),'裁决').click()
 field(d,'重新定价').check()
 field(d,'新定价格（CNY）').fill('7.90')
 control(d,'确认裁决').click()
 text(d,'门店价格执行联').wait_for()
 print(d.inner_text(),body(p,'prices?sku=P000005')['items'][0])
 control(d,'关闭').last.click()
 control(p,'库存抄送').click()
 control(row(p,'P000002'),'总部修正').click()
 field(d,'实存数（袋）').fill('155')
 control(d,'保存总部数').click()
 text(p,'总部抄存数已调整').wait_for()
 control(p,'对比并合并').click()
 control(d,'开始合并').click()
 text(p,'库存对比完成').wait_for()
 print(body(p,'sync/stock'))
 shot(p,'sync-stock')
