import os
os.environ.setdefault('WORKSTATION','http://127.0.0.1:17615')
from journey import *
def receipt(p,q,channel='cash',ref=None):
    active=body(p,'shift')
    if not active: post(p,"shift/open",{"operator":"蒋唯","opening":20000})
    lines=[dict(sku='P000002',qty_milli=q*1000)]
    offer=post(p,'quote',{"lines":lines})
    return post(p,'orders',dict(lines=lines,payments=[dict(method=channel,amount=offer['net'],reference=ref)]))
with visit('/#/hq/invoices') as p:
    d=dlg(p).last
    a,b=receipt(p,1),receipt(p,2)
    print("sales",a["net"],b["net"])
    control(p,"小票开票").click()
    for r in [a,b]:
        d.get_by_placeholder("输入小票号，回车加入").fill(r["id"])
        control(d,"加入小票").click()
        text(d,r["id"]).wait_for()
    field(d,"发票抬头").fill("刘晓")
    control(d,"确认开具").click()
    control(d,"开具红字发票").click()
    field(d,"冲减"+b["id"]).uncheck()
    print(d.inner_text())
    shot(p,"invoice-red")
    d.locator("textarea").fill("第一单发票抬头需调整")
    with p.expect_response("**/reverse") as result:control(d,"确认红冲").click()
    print(result.value.json())
