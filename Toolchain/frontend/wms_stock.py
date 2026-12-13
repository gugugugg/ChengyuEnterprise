import os
os.environ.setdefault('WORKSTATION','http://127.0.0.1:17615')
from journey import *
with visit('/#/warehouse/inventory') as p:
    sku="P000001"
    initial=body(p,"stock?sku="+sku)["items"][0]["on_hand_milli"]//1000
    control(row(p,sku),"详情").click()
    d=dlg(p)
    text(d,"建议补货").wait_for()
    shot(p,"wms-card")
    control(d,"完成").click()
    for kind,count,reason,suffix in [('盘点',initial+5,'日常抽盘','count'),('报损',3,'破损','loss'),('盘点',initial+4,'交接清点','count')]:
        control(row(p,sku),kind).click()
        d.locator("input[type=number]").fill(str(count))
        control(d,reason).click()
        with p.expect_response("**/stock/"+suffix) as res: control(d,'确认'+kind).click()
        print(res.value.json()["data"]["delta_milli"])
        d.wait_for(state="hidden")
    p.get_by_role("link",name="出入库流水").click()
    field(p,"业务类型").select_option("count")
    p.wait_for_load_state("networkidle")
    control(p,"收发汇总").click()
    print("summary",initial,row(d,sku).inner_text())
    shot(p,"wms-moves")
