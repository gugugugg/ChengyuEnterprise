import os
os.environ.setdefault('WORKSTATION','http://127.0.0.1:17615')
from journey import *

with visit('/#/warehouse/delivery?id=TRIPCN0126121200002') as p:
 d=dlg(p).last
 control(d,'整车装载').click()
 control(d,'确认整车装载').click()
 control(d,'发车').click()
 control(d,'确认发车').click()
 control(d,'报异常').first.click()
 d.locator('textarea').fill('客户临时改约')
 control(d,'登记配送异常').click()
 text(d,'已报异常').wait_for()
 control(d,'签收').click()
 control(d,'确认签收').click()
 control(d,'登记归队').click()
 control(d,'确认归队').click()
 text(d,'已归队').wait_for()
 incident=body(p,'delivery/incidents')['items'][0]
 print(incident)
 print(body(p,'delivery/incidents/'+incident['id']).keys())
