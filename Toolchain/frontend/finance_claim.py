import os
os.environ.setdefault('WORKSTATION','http://127.0.0.1:17615')
from journey import *
with visit('/#/hq/expenses') as p:
    d=dlg(p).last
    control(p,"新建报支单").click()
    field(d,"部门").fill("仓储运营")
    field(d,"费用用途").fill("夜间补货交通")
    field(d,"金额").first.fill("85")
    control(d,"增加明细").click()
    field(d,"费用项目").last.select_option("paper")
    field(d,"金额").last.fill("12.4")
    control(d,"提交申请").click()
    control(d,"确认报支").click()
    control(d,"确认").click()
    control(d,"登记付款").click()
    control(d,"确认").click()
    text(d,"已支付").wait_for()
    print(d.inner_text())
    p.keyboard.press("Escape")
    control(p,"部门费用").click()
    text(d,"票纸耗材").wait_for()
    print(d.inner_text())
