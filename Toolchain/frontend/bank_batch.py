import os
os.environ.setdefault('WORKSTATION','http://127.0.0.1:17615')
from journey import *
def receipt(p,q,channel='cash',ref=None):
    active=body(p,'shift')
    if not active: post(p,"shift/open",{"operator":"蒋唯","opening":20000})
    lines=[dict(sku='P000002',qty_milli=q*1000)]
    offer=post(p,'quote',{"lines":lines})
    return post(p,'orders',dict(lines=lines,payments=[dict(method=channel,amount=offer['net'],reference=ref)]))
with visit('/#/hq/bank') as p:
    d=dlg(p).last
    a=receipt(p,1,'card','BC17364')
    control(p,"装入渠道回单").click()
    field(d,"渠道批次号").fill("L"+a["id"])
    control(d,"从表格导入").click()
    d.locator("textarea").fill("渠道流水号,销售小票号,交易金额,手续费,清算日期\nAG4746,,20.00,(0.25),2026-12-12")
    control(d,"解析回单").click()
    print(field(d,"手续费").input_value(),d.inner_text())
    shot(p,"channel-input")
    control(d,"从表格导入").click()
    d.locator("textarea").fill(f"渠道流水号,销售小票号,交易金额,手续费,清算日期\nBC17364,{a['id']},{a['net']/100:.2f},0.25,2026-12-12")
    control(d,"解析回单").click()
    control(d,"生成对账单").click()
    control(d,"自动匹配").click()
    control(d,"登记到账").click()
    control(d,"确认到账").click()
    text(d,"已结清").wait_for()
    print(d.inner_text())
    shot(p,"channel-settled")
