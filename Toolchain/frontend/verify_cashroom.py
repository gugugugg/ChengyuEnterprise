import os
os.environ.setdefault('WORKSTATION','http://127.0.0.1:17615')
from journey import *
def receipt(p,q,channel='cash',ref=None):
    active=body(p,'shift')
    if not active: post(p,"shift/open",{"operator":"蒋唯","opening":20000})
    lines=[dict(sku='P000002',qty_milli=q*1000)]
    offer=post(p,'quote',{"lines":lines})
    return post(p,'orders',dict(lines=lines,payments=[dict(method=channel,amount=offer['net'],reference=ref)]))

with visit('/#/hq/shifts') as p:
 print(receipt(p,1)['id'])
 print(body(p,'work/cash-reconciliation'))
 post(p,'shift/close',dict(actual_cash=21650))
 p.reload()
 text(p,'暂无营业中的班次').wait_for()
 shot(p,"shift-hq")
