"""门店交易、交班、账务。"""
from workstation import case, field, button, row, text, cents


def sale(v, lines, *, member=None, tenders=None):
    v.open_shift()
    args = {'store_id':'CN01','lines':lines}
    if member:
        args['member_id'] = member
    charge = v.post('quote',**args)
    total = charge['net']
    if tenders:
        methods = tenders(total)
    else:
        methods = [dict(method='cash',amount=total)]
    return v.post('orders',**args,payments=methods)


@case(20,8,'礼卡参与的组合收款更正','实际被更正的收款明细')
def mixed_payment(v):
    def tender(total):
        return [dict(method='gift',amount=100),dict(method='cash',amount=200),
                dict(method='wallet',amount=total-300)]
    receipt = sale(v,[dict(sku='P000002',qty_milli=3000)],tenders=tender)
    expected = [('gift',100),('cash',200),('card',receipt['net']-300)]
    v.goto('#/hq/orders?id='+receipt['id'])
    button(v.d,'更正收款方式').click()
    v.d.get_by_role('radio',name='移动支付').check()
    v.d.locator('select').select_option('card')
    v.d.locator('textarea').fill('银行卡回单')
    with v.page.expect_response('**/correct-payment') as response:
        button(v.d,'确认更正').click()
    result = v.result(response.value)
    actual = [(item['method'],item['amount']) for item in result['payments']]
    v.compare(expected,actual,'原单 '+receipt['id']+'。选中移动支付，目标银行卡。')


@case(21,8,'交班草稿跨班恢复','新班实点数量')
def handoff(v):
    original = v.open_shift()
    v.goto('#/pos/shift')
    button(v.page,'办理交班').click()
    button(v.d,'按面额清点').click()
    field(v.d,'100.00面额数量').fill('3')
    button(v.d,'取消').click()
    v.post('shift/close',store_id='CN01',actual_cash=original['expected_cash'])
    fresh = v.post('shift/open',store_id='CN01',operator='唐果',opening=10000)
    v.page.reload()
    text(v.page,'唐果').first.wait_for()
    button(v.page,'办理交班').click()
    button(v.d,'按面额清点').click()
    quantity = field(v.d,'100.00面额数量').input_value()
    v.truth(quantity in ('','0'),'空白或 0 张',quantity+' 张',original['id']+' → '+fresh['id'])


@case(22,8,'合并开票后按小票红冲','仅冲减第一张小票的预计金额')
def credit_memo(v):
    a = sale(v,[dict(sku='P000002',qty_milli=1000)])
    b = sale(v,[dict(sku='P000002',qty_milli=2000)])
    invoice = v.post('finance/invoices',title='刘晓',kind='personal',orders=[a['id'],b['id']])
    v.goto('#/hq/invoices?id='+invoice['id'])
    button(v.d,'开具红字发票').click()
    field(v.d,'冲减'+b['id']).uncheck()
    shown = text(v.d,'预计冲减金额').locator('..').locator('strong').inner_text()
    v.compare(a['net'],cents(shown),invoice['id']+' 仅保留 '+a['id']+'，单位分')


@case(23,8,'渠道手续费返还','以会计括号标记负数的净到账')
def negative_fee(v):
    v.goto('#/hq/bank')
    button(v.page,'装入渠道回单').click()
    field(v.d,'渠道批次号').fill('20261212-江湾-2')
    button(v.d,'从表格导入').click()
    body = '渠道流水号,销售小票号,交易金额,手续费,清算日期\nAG4746,,20.00,(0.25),2026-12-12'
    v.d.locator('textarea').fill(body)
    button(v.d,'解析回单').click()
    with v.page.expect_response(lambda r:'/api/finance/statements' in r.url and r.request.method=='POST') as response:
        button(v.d,'生成对账单').click()
    details = v.result(response.value)
    button(v.d,'自动匹配').wait_for()
    v.compare(2025,details['received'],'手续费 '+str(details['fees'])+'，单位分')

@case(24,8,'日元换人民币的封顶手续费','手续费实际金额（分）')
def remittance(v):
    v.goto('#/hq/settlement')
    button(v.page,'汇兑试算').click()
    field(v.d,'原币种1').select_option('JPY')
    field(v.d,'原币金额1').fill('10000')
    v.d.locator('summary').click()
    field(v.d,'手续费率（%）').fill('1')
    field(v.d,'封顶手续费').fill('2')
    button(v.d,'试算').click()
    value=text(v.d,'手续费合计').locator('..').locator('dd').inner_text()
    v.compare(200,cents(value),'日元 10000，人民币 470，1% 费率，2 元封顶。')
