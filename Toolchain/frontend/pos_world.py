from journey import *
for store,operator in [('JP01','林澪'),('US01','小田')]:
 with visit('/') as p:
  d=dlg(p).last
  field(p,'营业门店').select_option(store)
  field(p,'当班人').fill(operator)
  control(p,'进入门店收银').click()
  control(p,'加入麦香屋 全麦吐司').click()
  p.locator('.total>span').filter(has_text='3').wait_for() if store=='JP01' else control(p,'开班并收款').wait_for()
  print(store,p.locator('.order').inner_text()[-170:])
  p.keyboard.press('F8')
  if not body(p,'shift?store_id='+store):
   d.locator('input[type=number]').fill('20000' if store=='JP01' else '200')
   control(d,'确认开班').click()
  field(d,'现金实收').wait_for()
  control(d,'1000' if store=='JP01' else '20').click()
  print(d.inner_text()[-230:])
  with p.expect_response('**/orders') as sale:control(d,'确认收款').click()
  rec=sale.value.json()['data']
  print('receipt',rec['currency'],rec['net'],rec['change'])
  text(d,'收款成功').wait_for()
  shot(p,'pos-'+store)
