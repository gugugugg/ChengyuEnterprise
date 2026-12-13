import os
os.environ.setdefault('WORKSTATION','http://127.0.0.1:17615')
from journey import *
def open_shift(p):
 if not body(p,'status').get('shift'):
  control(p,'开班营业').click()
  control(dlg(p).last,'200').click()
  control(dlg(p).last,'确认开班').click()
  text(p,'收款').first.wait_for()
def scan(p,code):
 field(p,'扫码或搜索商品').fill(code)
 field(p,'扫码或搜索商品').press('Enter')
def amount(p):
 return p.locator('.total>span').inner_text()
with visit('/#/hq/campaigns') as p:
 d=dlg(p).last
 control(p,'新建活动').click()
 field(d,'活动名称').fill('冬日好食光')
 d.get_by_role('combobox',name='活动类型').select_option('coupon')
 field(d,'优惠券面额').fill('2.50')
 control(d,'发布活动').click()
 control(d,'发放优惠券').click()
 d.get_by_role('combobox').first.fill('M000001')
 d.get_by_role('option').filter(has_text='M000001').first.click()
 control(d,'发放一张').click()
 text(d,'持券人').wait_for()
 print(d.inner_text())
 p.goto(BASE+'/#/pos/products?id=P000002')
 d.get_by_role('link',name='加入销售单').click()
 expect(p.locator('.total>span')).to_have_text('16.50')
 p.goto(BASE+'/#/pos/members?id=M000001')
 d.get_by_role('link',name='用于本单').click()
 text(p,'周岚').first.wait_for()
 expect(p.locator('.total>span')).to_have_text('16.50')
 p.reload()
 text(p,'周岚').first.wait_for()
 expect(p.locator('.total>span')).to_have_text('16.50')
 p.keyboard.press('F7')
 d.locator('.coupons button').filter(has_text='冬日好食光').first.click()
 control(d,'核算优惠').click()
 control(d,'应用到本单').click()
 expect(p.locator('.total>span')).to_have_text('14.00')
 print('bill',p.locator('.order').inner_text())
 p.keyboard.press('F8')
 control(d,'会员储值').click()
 print('charge',d.inner_text())
 shot(p,'wallet-use')
 prior=body(p,'members/M000001')['balance']
 with p.expect_response('**/orders') as sale:p.keyboard.press('F8')
 receipt=sale.value.json()['data']
 following=body(p,'members/M000001')['balance']
 print('billed',receipt['id'],prior,following,prior-following,receipt['net'])
 text(d,'收款成功').wait_for()
 print('coupons',body(p,'members/M000001/coupons')[:1])
