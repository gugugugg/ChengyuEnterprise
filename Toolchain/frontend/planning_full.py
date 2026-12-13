import os
os.environ.setdefault('WORKSTATION','http://127.0.0.1:17616')
from journey import *
with visit('/#/hq/planning') as p:
 p.set_default_timeout(30000)
 d=dlg(p).last
 top=p.locator('tbody tr').first
 print('top',top.inner_text())
 shot(p,'hq-plan')
 control(p,'测算明细').first.click()
 control(d,'每日用量').click()
 text(d,'历史销量').first.wait_for() if False else d.locator('.bars').wait_for()
 print(d.inner_text()[:350])
 shot(p,'hq-tomorrow')
 p.keyboard.press('Escape')
 control(p,'按供应商').click()
 print('supplier',top.inner_text())
 control(top,'查看商品').click()
 print('selected',top.inner_text())
