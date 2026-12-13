import os
os.environ.setdefault('WORKSTATION','http://127.0.0.1:17615')
from journey import *
def choose(d,sku):
    area=d.get_by_placeholder("搜索货号、品名或扫描条码")
    area.fill(sku)
    d.locator(".options button").filter(has_text=sku).first.click()
with visit('/#/warehouse/purchases') as p:
    control(p,'新建采购单').click()
    d=dlg(p).last
    d.get_by_placeholder("供应商名称、编码、联系人或电话").fill("S0001")
    d.locator(".options button").filter(has_text="S0001").first.click()
    for sku in ['P000001','P000002']:
        choose(d,sku)
        field(d,sku+'订货量').fill("10")
        field(d,sku+'订货量').blur()
    with p.expect_response("**/purchases") as res: control(d,'确认订货').click()
    rec=res.value.json()['data']
    print(rec['id'],rec['total'])
    control(d,"登记收货").click()
    field(d,"P000002到货量").fill("3")
    field(d,"P000001批号").fill("MC1124")
    field(d,"P000002批号").fill("B1212")
    field(d,"P000002拒收量").fill("1")
    d.get_by_placeholder("填写原因").fill("破损")
    with p.expect_response("**/receive") as res: control(d,'确认入库').click()
    print('receipt',res.value.json()['data']['status'])
    text(d,"采购入库单").wait_for()
    print(d.inner_text())
    control(d,"完成").click()
    control(d,"退供").click()
    d.locator("input[type=number]").fill("1")
    d.get_by_placeholder("商品瑕疵、交付不符等").fill("破损")
    with p.expect_response("**/return") as res:control(d,"确认退供").click()
    print(res.value.json())
    control(d,"短收结案").click()
    d.locator("textarea").fill("余量取消")
    with p.expect_response("**/short-close") as res:control(d,"确认结案").click()
    print(res.value.json()['data']['status'])
