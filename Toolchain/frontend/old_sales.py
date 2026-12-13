from journey import *

with visit("/legacy/central.html") as p:
    if not body(p,"shift"):
        post(p,"shift/open",dict(operator="沈拓",opening=25000))
    lines=[dict(sku="P000001",qty_milli=3000,discount_bp=300)]
    q=post(p,"quote",dict(lines=lines))
    print("quoted", q["net"])
    order=post(p,"orders",dict(lines=lines,payments=[dict(method="cash",amount=q["net"])]))
    orig=order["id"]
    p.reload()
    p.locator("#ref").fill(orig)
    p.locator("#ref").press("Enter")
    for i in range(2):
        control(row(p,orig),"明细").click()
        control(dlg(p),"办理退货").click()
        dlg(p).locator(".col-qty").fill("1")
        print("estimate",dlg(p).locator("strong").first.inner_text())
        with p.expect_response("**/refund") as res:
            control(dlg(p),"确认退货").click()
        print("refund",res.value.json()["data"]["amount"])
        text(dlg(p),"售后退货凭证").first.wait_for()
        p.keyboard.press("Escape")
        p.wait_for_load_state("networkidle")
    current=body(p,"orders/"+orig)
    print("order",orig,current["status"],current["refunded"])
    control(p,"账务分录").click()
    row(p,orig).wait_for()
    print("ledger",p.locator("#sum").inner_text())
    shot(p,"old-hq")
    balance=body(p,"shift")["expected_cash"]
    post(p,"shift/close",dict(actual_cash=balance))
    control(p,"日结").click()
    with p.expect_response("**/finance/close") as response:
        control(dlg(p),"结账").click()
    print("closing",str(response.value.json())[:450])
