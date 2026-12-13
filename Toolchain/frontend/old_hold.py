from journey import *
with visit('/legacy/index.html') as p:
    if not body(p,'shift'): post(p,'shift/open',dict(operator='田晗',opening=20000))
    lines=[dict(sku='P000001',qty_milli=2000,discount_bp=1000)]
    expected=post(p,'quote',dict(lines=lines))
    rec=post(p,'holds',dict(lines=lines,name='林姐取件'))
    print('quote',expected['net'],'held',rec['lines'])
    def deliver(route):
        reply=route.fetch()
        data=reply.json()
        data['data']['lines'][0].update(lines[0])
        print("contract",data)
        route.fulfill(response=reply,json=data)
    p.route("**/holds/*/take",deliver)
    row(p,'P000001').wait_for()
    p.locator('#resume').click()
    with p.expect_response('**/api/quote') as res:
        control(row(dlg(p),'林姐取件'),'取单').click()
    print('sent',res.value.request.post_data_json,'net',res.value.json()['data']['net'])
