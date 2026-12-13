import os
os.environ.setdefault('WORKSTATION','http://127.0.0.1:17616')
from journey import *

with visit('/#/hq/sales',(1520,1050)) as p:
 d=dlg(p).last
 text(p,'客单价取销售收款额除以交易笔数。毛利按含税净销售额减成本计算。').wait_for()
 shot(p,'hq-sales')
 control(p,'2026-12-01').click()
 row(d,'P001341').wait_for()
 print(d.inner_text()[:285])
 control(d,'退货行').click()
 control(d,'关闭').click()
 control(p,'同期比较').click()
 field(p,'比较指标').select_option('quantity')
 text(p,'茶叶茶具').first.wait_for()
 print(row(p,'茶叶茶具').inner_text())
 control(p,'贡献排名').click()
 text(p,'冰鲜三文鱼柳').first.wait_for()
 print(row(p,'冰鲜三文鱼柳').inner_text())
 control(p,'交叉分析').click()
 field(p,'汇总项').select_option('average')
 text(p,'部门 / 客单价').wait_for()
 print(row(p,'茶叶茶具').inner_text())
 shot(p,'hq-matrix')
 control(p,'销售汇总').click()
 field(p,'统计维度').select_option('category')
 control(p,'茶叶茶具').first.wait_for()
 shot(p,'hq-sales-category')
