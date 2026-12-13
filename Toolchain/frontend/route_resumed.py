import os
os.environ.setdefault('WORKSTATION','http://127.0.0.1:17615')
from journey import *

with visit('/#/warehouse/delivery') as p:
 d=dlg(p).last
 field(p,'全选本页待配车').check()
 p.get_by_role('button',name='编排路线').click()
 text(d,'核定载重 275 kg　·　冷藏 125 kg　·　冷冻 0 kg　·　36 箱').wait_for()
 control(d,'计算路线').click()
 control(d,'生成车班').wait_for()
 print(d.inner_text()[-270:])
 shot(p,'route-preview')
 control(d,'生成车班').click()
 control(d,'整车装载').wait_for()
 print(d.inner_text()[:180])
