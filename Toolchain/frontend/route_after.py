import os
os.environ.setdefault('WORKSTATION','http://127.0.0.1:17615')
from journey import *

with visit('/#/warehouse/delivery?tab=incidents') as p:
 d=dlg(p).last
 control(p,'协调').click()
 control(d,'分派').click()
 control(d,'分派协调人').click()
 d.get_by_role('checkbox').first.check()
 control(d,'回站验收 · 1').click()
 control(d,'确认回站验收').click()
 control(d,'处理结案').click()
 field(d,'处理结论').fill('次日重送')
 control(d,'确认结案').click()
 text(d,'已结案').wait_for()
 print(d.inner_text()[:230])
 print(body(p,'delivery/notes?status=waiting')['total'])
