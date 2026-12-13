import os
os.environ.setdefault('WORKSTATION','http://127.0.0.1:17616')
from journey import *

with visit('/#/hq',(1480,1010)) as p:
 p.get_by_text('西谷店',exact=False).first.wait_for()
 p.locator('.heat .cell').first.wait_for()
 shot(p,'hq-live')
 d=dlg(p).last
 p.locator('.rank').first.click()
 text(d,'营业日销售趋势（人民币）').wait_for()
 text(d,'查看每日折算（逐日汇率）').click()
 print(d.inner_text()[:320])
 control(d,'关闭').last.click()
 p.get_by_role('button',name='全部 12 家').click()
 control(d,'增长贡献').click()
 d.get_by_text('净销售额变动',exact=False).wait_for()
 print(d.inner_text()[:260])
 control(d,'关闭').last.click()
 p.set_viewport_size({'width':390,'height':844})
 shot(p,'hq-mobile')
 p.set_viewport_size({'width':1160,'height':848})
 shot(p,'hq-tablet')
