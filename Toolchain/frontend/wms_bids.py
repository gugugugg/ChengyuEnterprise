import os
os.environ.setdefault('WORKSTATION','http://127.0.0.1:17615')
from journey import *
def choose(d,sku):
    area=d.get_by_placeholder("搜索货号、品名或扫描条码")
    area.fill(sku)
    d.locator(".options button").filter(has_text=sku).first.click()
with visit('/#/warehouse/purchases') as p:
    pending=[]
    def defer(r):
        res=r.fetch()
        n=r.request.post_data_json['lines'][0]['qty_milli']
        if n==1000 and not pending: pending.append((r,res))
        else: r.fulfill(response=res)
    p.route("**/sourcing/quote",defer)
    control(p,"新建采购单").click()
    d=dlg(p).last
    d.get_by_placeholder("供应商名称、编码、联系人或电话").fill("S0001")
    d.locator(".options button").filter(has_text="S0001").first.click()
    with p.expect_request("**/sourcing/quote"): choose(d,"P000001")
    field(d,"P000001订货量").fill("6")
    field(d,"P000001订货量").blur()
    expect(d.locator("footer .price-big")).to_contain_text("53.82")
    print("new", d.locator("footer").inner_text())
    with p.expect_response("**/sourcing/quote"):
        pending[0][0].fulfill(response=pending[0][1])
    p.wait_for_load_state("networkidle")
    print("delayed",d.locator("footer").inner_text())
    shot(p,'wms-bids')
    with p.expect_response("**/purchases") as res: control(d,"确认订货").click()
    print("result",res.value.json()["data"]["total"])
