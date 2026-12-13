import os
os.environ.setdefault('WORKSTATION','http://127.0.0.1:17615')
from journey import *

with visit('/#/pos/pickup?id=WOCN0126121200002') as p:
 p.on('console',lambda x:print(x.text[:210]) if x.text.startswith("LABEL") else None)
 p.add_init_script("window.addEventListener('beforeprint',()=>console.info('LABEL',document.body.innerText))")
 p.reload()
 d=dlg(p).last
 control(d,'装箱单').click()
 control(d,'全部箱签').click()
 control(d,'门店核对').click()
 text(d,'与门店一致').wait_for()
 print(d.inner_text()[-120:])
