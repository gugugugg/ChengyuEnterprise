"""新柜机收银、商品拆行和随货凭条。"""
import re
from decimal import Decimal
from playwright.sync_api import expect
from workstation import case, button, field, text, quantity


@case(30,9,'单瓶与六瓶装连续扫码后撤销最后一个包装','撤销后鲜牛乳数量（千分瓶）')
def undo_pack(v):
    v.open_shift()
    v.goto('#/pos')
    p=v.page
    button(p,'加入晨牧 鲜牛乳').click()
    barcode=field(p,'扫码或搜索商品')
    barcode.fill('9010601')
    with p.expect_response('**/devices/scan') as scan:
        barcode.press('Enter')
    pack=v.result(scan.value)
    key=button(p,'第1行数量')
    expect(key).to_have_text('7')
    with p.expect_response('**/quote') as quote:
        button(p,'撤销上次操作').click()
    amount=v.result(quote.value)['net']
    v.compare(1000,quantity(key.inner_text()),f'扫码行数量 {pack["qty_milli"]}，撤销后报价 {amount} 分。')


@case(31,9,'同款牛乳中拆一瓶九折，打印整单礼品换货联','礼品联牛乳总数量（千分瓶）')
def gift_list(v):
    v.open_shift()
    p=v.page
    p.add_init_script("window.addEventListener('beforeprint',()=>console.info('GIFT',document.body.innerText))")
    v.goto('#/pos')
    for _ in range(3):
        button(p,'加入晨牧 鲜牛乳').click()
    button(p,'第1行数量').click()
    button(v.d,'拆出部分商品').click()
    field(v.d,'销售数量').fill('1')
    field(v.d,'柜台折让').fill('10')
    button(v.d,'拆分明细').click()
    expect(button(p,'第2行数量')).to_have_text('1')
    button(p,'收款').click()
    with p.expect_response('**/orders') as sold:
        button(v.d,'确认收款').click()
    receipt=v.result(sold.value)
    text(v.d,'收款成功').wait_for()
    with p.expect_console_message(predicate=lambda msg:msg.text.startswith('GIFT')) as paper:
        button(v.d,'礼品换货联').click()
    printed=paper.value.text
    numbers=re.findall(r'([0-9.]+)\s*瓶',printed)
    actual=sum(int(Decimal(n)*1000) for n in numbers)
    expected=sum(line['qty_milli'] for line in receipt['lines'] if line['sku']=='P000001')
    v.compare(expected,actual,'交易号 '+receipt['id']+'，礼品联 '+' '.join(printed.split()))
