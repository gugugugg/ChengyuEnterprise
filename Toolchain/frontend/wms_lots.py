import os
os.environ.setdefault('WORKSTATION','http://127.0.0.1:17615')
from journey import *
with visit('/#/warehouse/bins') as p:
    field(p,'货位编码或库区').fill("C03-01")
    p.get_by_role("button").filter(has_text="C03-01").click()
    d=dlg(p).last
    control(row(d,"P000003"),"移库").click()
    d.locator("input[type=number]").fill("7")
    d.locator(".choices button").first.click()
    with p.expect_response('**/relocate') as response: control(d,'拆分并移库').click()
    print('split',response.value.json())
    row(d,"P000003").get_by_role("link").click()
    control(d,"质检处理").click()
    d.locator("textarea").fill("抽检包装")
    with p.expect_response('**/condition') as reply: control(d,'登记结果').click()
    print('inspect',reply.value.json()['data']['status'])
    control(d,'同批次跨仓追溯').click()
    control(d,'办理跨仓召回').click()
    print('current',d.inner_text())
    shot(p,"wms-trace")
    d.locator("textarea").fill("生产方通知整体召回")
    with p.expect_response("**/stock/recall") as res: control(d,"确认召回").click()
    print('actual',res.value.json())
