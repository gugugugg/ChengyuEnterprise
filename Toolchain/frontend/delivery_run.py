import os
os.environ.setdefault('WORKSTATION','http://127.0.0.1:17615')
from journey import *

with visit('/#/warehouse/delivery?id=TRIPCN0126121200001') as p:
 d=dlg(p).last
 control(d,'整车装载').click()
 control(d,'确认整车装载').click()
 control(d,'发车').click()
 control(d,'确认发车').click()
 control(d,'登记到达').click()
 text(d,'已到达').wait_for()
 control(d,'签收').click()
 control(d,'确认签收').click()
 control(d,'登记归队').click()
 field(d,'实际里程（km）').fill('22.1')
 control(d,'确认归队').click()
 text(d,'已归队').wait_for()
 print(d.inner_text()[:280])
 shot(p,'delivery-signed')
