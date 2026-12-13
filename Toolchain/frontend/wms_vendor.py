import os
os.environ.setdefault('WORKSTATION','http://127.0.0.1:17615')
from journey import *
def choose(d,sku):
    area=d.get_by_placeholder("搜索货号、品名或扫描条码")
    area.fill(sku)
    d.locator(".options button").filter(has_text=sku).first.click()
with visit('/#/hq/suppliers') as p:
    d=dlg(p).last
    control(row(p,"S0001"),'档案').click()
    control(d,'新增协议').click()
    choose(d,'P000009')
    d.locator("input[type=number]").first.fill("8.50")
    with p.expect_response("**/agreements") as res:control(d,'保存协议').click()
    print(res.value.json())
    control(d,"关闭").last.click()
    p.get_by_role("link",name="采购中心").click()
    control(p,'供应商比价').click()
    choose(d,'P000009')
    print("offers",row(d,"钱塘晨牧").inner_text())
    shot(p,"wms-compare")
    control(d,"关闭").last.click()
    p.get_by_role("link",name="退供与结算").click()
    control(row(p,"P000001"),"销账").click()
    d.locator('select').select_option("rebate")
    with p.expect_response("**/settle") as res:control(d,"确认销账").click()
    print(res.value.json())
