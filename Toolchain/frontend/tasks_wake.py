import os
os.environ.setdefault('WORKSTATION','http://127.0.0.1:17615')
from journey import *

with visit('/#/warehouse/tasks?tab=lanes') as p:
 d=dlg(p).last
 control(row(p,'运营报表'),'唤醒').click()
 control(d,'确认').click()
 text(p,'派工已提交').wait_for()
 control(p,'作业批次').click()
 control(row(p,'周末补货盘查'),'进度').click()
 text(row(d,'供应商待交清册'),'已完成').wait_for(timeout=10000)
 print(d.inner_text())
 control(d,'关闭').last.click()
 control(p,'新建任务').click()
 field(d,'任务名称').fill('夜班临时库存提醒')
 field(d,'派工通道').select_option('night')
 control(d,'提交任务').click()
 control(row(p,'夜班临时库存提醒'),'详情').click()
 control(d,'撤销任务').click()
 field(d,'事由').fill('交班安排更改')
 control(d,'撤销任务').click()
 control(d,'重试任务').click()
 field(d,'派工通道').select_option('depot')
 field(d,'事由').fill('交给日班')
 control(d,'重试任务').click()
 text(d,'已完成').first.wait_for(timeout=10000)
 print(d.inner_text())
