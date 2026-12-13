import os
os.environ.setdefault('WORKSTATION','http://127.0.0.1:17615')
from journey import *
with visit('/#/hq/products') as p:
    d=dlg(p).last
    seed=post(p,'assortments',dict(store_id='CN01',name="周末推荐",skus=["P%06d"%i for i in range(1,56)]))
    print("seed",seed)
    field(p,"货号、品名、条码或品牌").fill("P000056")
    field(p,"选择P000056").check()
    control(p,"加入分组").click()
    d.get_by_placeholder("输入新名称，或选择已有分组").fill("周末推荐")
    print(d.inner_text())
    with p.expect_response("**/assortments") as res:control(d,"保存分组").click()
    print("groups",res.value.json())
    control(row(p,"P000001"),"详情").click()
    control(d,"门店调价").click()
    d.locator('input[type=number]').fill('14.50')
    d.locator("textarea").fill("乳品夏季上调")
    with p.expect_response("**/price") as res:control(d,"确认调价").click()
    print("price",res.value.json())
    control(d,"制作价签").click()
    control(d,"生成并预览").click()
    text(d,"价签预览").wait_for()
    print("label",d.inner_text())
