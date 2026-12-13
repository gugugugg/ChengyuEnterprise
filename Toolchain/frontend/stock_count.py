from journey import *

with visit("/legacy/warehouse.html") as p:
    item={"sku":"P000001","qty_milli":2000}
    order=post(p,"purchases",{"warehouse_id":"WH01","supplier_id":"S0001","operator":"检验组","lines":[item]})
    note=post(p,"purchases/"+order["id"]+"/receive",{"lines":[{**item,"inspection":True,"batch":"B-184"}]})
    p.reload()
    p.locator("#operator").fill("吴铭")
    control(row(p,"P000001"),"盘点").click()
    d=dlg(p)
    print(d.inner_text())
    print("default",d.get_by_label("实盘数量").input_value())
    shot(p,"old-count")
    p.goto(BASE+"/legacy/central.html")
    control(p,"门店价目").click()
    p.locator("#ref").fill("P000001")
    p.locator("#ref").press("Enter")
    row(p,"P000001").wait_for()
    with p.expect_download() as captured:
        control(p,"导出本页").click()
    print(captured.value.path().read_text(encoding="utf-8-sig")[:180])
