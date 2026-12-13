import os
os.environ.setdefault('WORKSTATION','http://127.0.0.1:17615')
from journey import *
with visit('/#/warehouse/cycles') as p:
    control(p,'发起盘点').click()
    d=dlg(p).last
    control(d,'指定商品').click()
    for sku in ['P000006','P000007']:
        pick=d.get_by_placeholder("搜索货号、品名或扫描条码")
        pick.fill(sku)
        d.locator(".options button").filter(has_text=sku).first.click()
    with p.expect_response("**/api/cycles") as res: control(d,'建立底表').click()
    rec=res.value.json()["data"]
    print(rec["id"],rec["summary"])
    for r in rec['lines']:
        field(d,r["sku"]+"初盘").fill(str(r["book_milli"]//1000+1))
    with p.expect_response("**/count") as res:control(d,'保存登记').click()
    print(res.value.json()["data"]["summary"])
    control(d,"转复盘").click()
    with p.expect_response("**/review") as res:control(d,"开始复盘").click()
    print(res.value.json()["data"]["status"])
    field(d,"P000007复盘").fill("195.45")
    control(d,'保存登记').click()
    control(d,"差异过账").click()
    with p.expect_response("**/close") as res:control(d,"确认过账").click()
    print(res.value.json()["data"]["summary"])
    text(d,"已过账").wait_for()
    shot(p,"wms-cycle")
