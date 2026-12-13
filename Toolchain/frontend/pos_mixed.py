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
with visit('/#/pos') as p:
 p.set_default_timeout(7500)
 d=dlg(p).last
 open_shift(p)
 control(p,'加入蓝莓希腊酸奶').click()
 scan(p,'9010601')
 expect(p.locator('.total>span')).to_have_text('86.30')
 p.keyboard.press('F4')
 d.locator('textarea').fill('商场前门 018')
 control(d,'确认挂单').click()
 text(p,'等待添加商品').wait_for()
 p.keyboard.press('F5')
 d.get_by_role('button',name='商场前门 018').first.click()
 print('saved',d.inner_text())
 control(d,'确认取单').click()
 expect(p.locator('.total>span')).to_have_text('86.30')
 p.keyboard.press('F8')
 control(d,'组合支付').click()
 field(d,'第1笔实收').fill('26.30')
 control(d,'补足').last.click()
 print('split',d.inner_text()[-325:])
 d.get_by_role('button',name='终端收取移动支付').click()
 field(d,'稍后取回回执').check()
 control(d,'发送到终端').click()
 with p.expect_response('**/check') as checked:control(d,'取回回执').click()
 rec=checked.value.json()['data']
 print('terminal',rec)
 text(d,'撤销终端收款').wait_for()
 shot(p,'pos-terminal')
 with p.expect_response('**/orders') as sold:control(d,'确认收款').click()
 receipt=sold.value.json()['data']
 print('sale',receipt['payments'])
 print('attached',body(p,'devices/payments/'+rec['id'])['order_id'])
 control(d,'打印小票').click()
 control(d,'发送到打印机').click()
 text(d,'打印回单').wait_for()
 print('paper',d.inner_text()[:335])
 shot(p,'pos-stub')
