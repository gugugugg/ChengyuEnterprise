import os
os.environ.setdefault('WORKSTATION','http://127.0.0.1:17615')
from journey import *

with visit('/#/hq/shifts') as p:
 control(p,'现金室核对').click()
 d=dlg(p).last
 text(d,'会计凭证清册').wait_for()
 print(d.inner_text()[:150])
 shot(p,"hq-cash")
 print(post(p,'settlements/preview',dict(month="2026-12")))
 print(post(p,'fx/convert',dict(source='USD',amount=12345,target='JPY',fee_bp=50)))
 print([s['id'] for s in body(p,'status')['stores']])
