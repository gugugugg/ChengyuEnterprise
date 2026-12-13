"""营业交接、分批到货、门店客户服务、发运与换算。"""
from __future__ import annotations

import csv
import io
import re
from decimal import Decimal

from playwright.sync_api import expect

from workstation import button, case, cents, field, quantity, row, text


@case(1,1,'柜台让利挂单','取单后的应收分值')
def discounted_hold(v):
    p = v.page
    v.open_shift()
    lines = [dict(sku='P000001',qty_milli=2000,discount_bp=1000)]
    expected = v.post('quote',lines=lines)['net']
    hold = v.post('holds',lines=lines,name='林姐取件')

    def contract(route):
        response = route.fetch()
        reply = response.json()
        # 只隔离上游 CORE-010。其余字段全部使用正式取单响应。
        if response.ok:
            reply['data']['lines'][0]['discount_bp'] = lines[0]['discount_bp']
        route.fulfill(response=response,json=reply)

    p.route('**/holds/'+hold['id']+'/take',contract)
    v.cashier()
    p.locator('#resume').click()
    with p.expect_response('**/api/quote') as quoted:
        button(row(v.d,'林姐取件'),'取单').click()
    payment = v.result(quoted.value)
    v.compare(expected,payment['net'],'通过实际取单回单补全 discount_bp=1000 后再次核价。')


@case(2,1,'交班零钱分面额复点','实有现金，以分计')
def drawer(v):
    v.open_shift()
    v.cashier()
    v.page.locator('#end').click()
    text(v.d,'按面额清点').click()
    v.d.locator('[data-face="0.5"]').fill('1')
    v.d.locator('[data-face="0.1"]').fill('5')
    amount = field(v.d,'实有现金').input_value()
    v.compare(100,cents(amount),'一枚五角、五枚一角')


@case(3,1,'称重商品取回后追加','能按克改量并重新核价')
def weighted_hold(v):
    p,d = v.page,v.d
    v.open_shift()
    hold = v.post('holds',name='苹果追加',lines=[dict(sku='P000003',qty_milli=1000)])
    v.cashier()
    p.locator('#resume').click()
    button(row(d,hold['name']),'取单').click()
    p.locator('#ribbon tbody button').first.click()
    units = field(d,'数量')
    units.fill('1.250')
    button(d,'应用').click()
    if d.is_visible():
        actual = '仍停留在改数窗口'
    else:
        expect(p.locator('#query')).to_be_visible()
        p.wait_for_load_state('networkidle')
        actual = quantity(p.locator('#ribbon tbody button').first.inner_text())
    v.compare(1250,actual,'初次取单为整数千克，追加至1.250千克')


@case(4,2,'跳过缺货行后的分批验收','第二行生产批号与效期')
def split_receipts(v):
    p,d=v.page,v.d
    rec=v.post('purchases',warehouse_id='WH01',supplier_id='S0001',operator='钱玥',
               lines=[dict(sku=sku,qty_milli=1000) for sku in ('P000001','P000003')])
    v.goto('legacy/warehouse.html')
    p.locator('#operator').fill('钱玥')
    row(p,'P000001').wait_for()
    button(p,'采购收货').click()
    button(row(p,rec['id']),'收货').click()
    field(d,'晨牧 鲜牛乳 实收').fill('0')
    field(d,'洛川红富士苹果 批次号').fill('CYB')
    field(d,'洛川红富士苹果 到期日').fill('2027-01-15')
    with p.expect_response('**/receive') as reply:
        button(d,'验收入库').click()
    r=reply.value.request.post_data_json['lines'][0]
    v.compare(('P000003','CYB','2027-01-15'),(r.get('sku'),r.get('batch'),r.get('expires')))


@case(5,2,'待检商品的单品盘点','默认实盘量，以千分单位计')
def default_count(v):
    item=dict(sku='P000001',qty_milli=2000)
    order=v.post('purchases',warehouse_id='WH01',supplier_id='S0001',operator='吴铭',lines=[item])
    v.post('purchases/'+order['id']+'/receive',lines=[{**item,'inspection':True,'batch':'B-184'}])
    stock=v.get('stock',warehouse_id='WH01',sku=item['sku'])['items'][0]
    v.goto('legacy/warehouse.html')
    v.page.locator('#operator').fill('吴铭')
    button(row(v.page,'P000001'),'盘点').click()
    shown = field(v.d,'实盘数量').input_value()
    v.compare(stock['on_hand_milli'],quantity(shown),'盘点中含两瓶待验入库')


@case(6,3,'营业内勤导出价目','商品编号可用于货号关联')
def price_list(v):
    p=v.page
    v.goto('legacy/central.html')
    button(p,'门店价目').click()
    p.locator('#ref').fill('P000001')
    p.locator('#ref').press('Enter')
    row(p,'P000001').wait_for()
    with p.expect_download() as downloaded:
        button(p,'导出本页').click()
    destination=v.path/'门店价目.csv'
    downloaded.value.save_as(destination)
    content=destination.read_text(encoding='utf-8-sig')
    rows=list(csv.reader(io.StringIO(content)))
    v.truth(any('P000001' in ''.join(cells) for cells in rows[1:]),'导出 P000001',rows[1])


@case(7,3,'有折扣小票分次退货','第二次退货时的预计金额，以分计')
def refund_quote(v):
    p,d=v.page,v.d
    v.open_shift()
    lines=[dict(sku='P000001',qty_milli=3000,discount_bp=300)]
    quote=v.post('quote',lines=lines)
    order=v.post('orders',lines=lines,payments=[dict(method='cash',amount=quote['net'])])
    v.goto('legacy/central.html')
    p.locator('#ref').fill(order['id'])
    p.locator('#ref').press('Enter')
    for stage in range(2):
        button(row(p,order['id']),'明细').click()
        button(d,'办理退货').click()
        d.locator('.col-qty').fill('1')
        p.wait_for_load_state('networkidle')
        shown=d.locator('strong').first.inner_text()
        amount=cents(re.search(r'[0-9]+(?:[.][0-9]+)?',shown)[0])
        with p.expect_response('**/refund') as reply:
            button(d,'确认退货').click()
        actual=v.result(reply.value)
        text(d,'售后退货凭证').first.wait_for()
        if stage:
            v.compare(actual['amount'],amount,'按原单实收3754分，分两次各退一件')
        p.keyboard.press('Escape')
        p.wait_for_load_state('networkidle')


@case(8,4,'领券当日最后一天使用','领券区可以选择当日到期的券')
def last_day(v):
    day=v.get('status')['business_date']
    promo=v.post('promotions',name='本日门店券',kind='coupon',starts=day,ends=day,amount=100,
                 threshold=1000,store_id='CN01',stackable=False)
    issue=v.post('promotions/'+promo['id']+'/issue',member_id='M000001',store_id='CN01')
    v.cashier()
    p,d=v.page,v.d
    p.locator('#member').click()
    search=d.get_by_placeholder('会员编号 / 手机号 / 姓名')
    search.fill('M000001')
    search.press('Enter')
    button(row(d,'M000001'),'使用').click()
    p.locator('#benefit').click()
    choices=d.locator('select').inner_text()
    codes=[x.get_attribute('value') for x in d.locator('select option').all()]
    v.truth(issue['code'] in codes or issue['name'] in choices,issue['code'],choices)


@case(9,4,'会员按等级翻页','铂金会员总数')
def member_page(v):
    v.goto('legacy/central.html')
    text(v.page,'会籍服务').click()
    v.page.wait_for_selector('.dialog .frame tbody tr')
    v.d.locator('select').select_option('铂金')
    v.page.wait_for_load_state('networkidle')
    header=v.d.locator('.page-controls').inner_text()
    expected=v.get('members',tier='铂金',limit=1)['total']
    v.compare(expected,int(re.search(r'共\s*(\d+)',header)[1]),header)


@case(10,5,'切换门店后首次称重','新秤净克数')
def tare(v):
    p,d=v.page,v.d
    v.cashier()
    button(row(p,'P000003'),'入单').click()
    text(d,'电子秤录入').click()
    inputs=d.locator('input[type=number]')
    inputs.nth(1).fill('1045')
    inputs.nth(2).fill('45')
    with p.expect_response('**/devices/weigh') as response:
        button(d,'读取秤重').click()
    first=v.result(response.value)
    p.keyboard.press('Escape')
    with p.expect_response('**/api/products?*'):
        p.locator('#store').select_option('CN02')
    button(row(p,'P000003'),'入单').click()
    text(d,'电子秤录入').click()
    inputs.nth(1).fill('1000')
    with p.expect_response('**/devices/weigh') as response:
        button(d,'读取秤重').click()
    second=v.result(response.value)
    v.compare(1000,second['qty_milli'],first['device_id']+' → '+second['device_id'])


@case(11,6,'线上订单合并拣货','称重出库总克数')
def bundle(v):
    ids=[]
    for units in (1600,650):
        ticket=v.post('web-orders',store_id='CN01',recipient='柯先生',phone='13900001352',delivery='pickup',
                      lines=[dict(sku='P000003',qty_milli=units)])
        v.post('web-orders/'+ticket['id']+'/pay',method='wallet',operator='田晗')
        ids.append(ticket['id'])
    p,d=v.page,v.d
    v.goto('legacy/dispatch.html')
    p.locator('#staff').fill('钱玥')
    p.wait_for_load_state('networkidle')
    p.locator('#bundle').click()
    for box in d.locator('input[type=checkbox]').all():
        box.set_checked(box.input_value() in ids)
    button(d,'生成清单').click()
    value=row(d,'P000003').locator('td').nth(2).inner_text()
    v.compare(2250,quantity(value),'两张已付款订单分别1.6千克与0.65千克')


@case(12,7,'美元牌价过滤后改用日元','不可沿用美元牌价')
def exchange(v):
    p,d=v.page,v.d
    v.goto('legacy/clearing.html')
    rates=v.get('fx/rates',currency='JPY',limit=1)['items']
    if not rates:
        date=v.get('status')['business_date']
        v.post('fx/rates',currency='JPY',date=date,rate='0.047200',source='区域财务')
    p.wait_for_load_state('networkidle')
    with p.expect_response('**/fx/rates?*'):
        p.locator('#currency').select_option('USD')
    button(row(p,'USD'),'换算').click()
    before=field(d,'汇率').input_value()
    d.get_by_role('combobox').select_option('JPY')
    field(d,'原币金额').fill('100')
    p.wait_for_load_state('networkidle')
    rate=field(d,'汇率').input_value()
    v.truth(not rate or Decimal(rate)!=Decimal(before),'清空或取日元汇率',rate,'原美元汇率 '+before)
