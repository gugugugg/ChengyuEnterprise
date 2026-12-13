from journey import *
for size in [(393,852),(768,1024),(1024,768),(1280,720),(1680,1050)]:
 with visit('/#/pos',size=size) as p:
  control(p,'加入麦香屋 全麦吐司').click()
  control(p,'加入生鲜鸡蛋').click()
  text(p,'本单 2 件').wait_for() if size[0]<840 else p.locator('.total>span').wait_for()
  if size[0]<840:
   p.locator('.products').evaluate("e=>e.scrollTop=0")
   shot(p,'pos-shelf-'+str(size[0]))
   p.locator('.mobile-pay').click()
  expect(p.locator('.total>span')).to_have_text('40.00')
  print(size,p.evaluate("()=>({vw:innerWidth,vh:innerHeight,bw:document.documentElement.scrollWidth,bh:document.documentElement.scrollHeight})"))
  shot(p,'pos-basket-'+str(size[0]))
  if size[0]==393:
   control(p,'收款').click()
   control(dlg(p).last,'100').click()
   shot(p,'pos-cash-393')
