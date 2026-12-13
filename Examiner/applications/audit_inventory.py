"""仓库、采购与质检工作流。"""
from __future__ import annotations

from playwright.sync_api import expect

from workstation import button,case,cents,choose_vendor,field,quantity,row,select_stock


@case(13,8,'收发汇总跨过报损','第一笔盘点前库存，以千分单位计')
def opening_balance(v):
    sku='P000001'
    stock=v.get('stock',warehouse_id='WH01',sku=sku)['items'][0]
    initial=stock['on_hand_milli']
    args=dict(warehouse_id='WH01',sku=sku,operator='钱玥')
    v.post('stock/count',**args,count_milli=initial+5000,reason='日常抽盘')
    v.post('stock/loss',**args,qty_milli=3000,reason='破损')
    v.post('stock/count',**args,count_milli=initial+4000,reason='交接清点')
    v.goto('#/warehouse/movements')
    p,d=v.page,v.d
    field(p,'业务类型').select_option('count')
    p.wait_for_load_state('networkidle')
    button(p,'收发汇总').click()
    result=row(d,sku).locator('td').nth(2).inner_text()
    v.compare(initial,quantity(result),'入5，报损3，再入2。筛选盘点调整。')


@case(14,8,'同一批商品拆分储位后召回','江湾中心仓拟召回全量，以千分单位计')
def recall_split(v):
    sku='P000003'
    original=v.get('stock/lots/O-WH01-'+sku)
    choices=v.get('stock/lots/'+original['id']+'/options')
    v.post('stock/lots/'+original['id']+'/relocate',bin=choices[0]['code'],qty_milli=7000,operator='钱玥')
    v.goto('#/warehouse/lots?id='+original['id'])
    d=v.d
    button(d,'同批次跨仓追溯').click()
    button(d,'办理跨仓召回').click()
    number=d.locator('.row-between').filter(has_text='江湾中心仓').locator('b').inner_text()
    v.compare(original['qty_milli'],quantity(number),'全部原始批次中拆出7 kg，核对召回范围，不办理实际召回。')


@case(15,8,'询价回单交错到达','采购单最后核价金额，以分计')
def quoting(v):
    p,d=v.page,v.d
    held=[]

    def delay(route):
        count=route.request.post_data_json['lines'][0]['qty_milli']
        if count==1000 and not held:
            held.append((route,route.fetch()))
        else:
            route.continue_()

    v.goto('#/warehouse/purchases')
    p.route('**/sourcing/quote',delay)
    button(p,'新建采购单').click()
    choose_vendor(d,'S0001')
    with p.expect_request('**/sourcing/quote'):
        select_stock(d,'P000001')
    field(d,'P000001订货量').fill('6')
    field(d,'P000001订货量').blur()
    price=d.locator('footer .price-big')
    expect(price).to_contain_text('53.82')
    held[0][0].fulfill(response=held[0][1])
    p.wait_for_load_state('networkidle')
    final=cents(price.inner_text())
    v.compare(5382,final,'真实单瓶询价回单晚于六瓶报价抵达。')
@case(16,8,'给已跨页分组追加商品','门店分组保存后成员数量')
def append_members(v):
    name='周末推荐'
    values=[f'P{i:06}' for i in range(1,56)]
    v.post('assortments',store_id='CN01',name=name,skus=values)
    v.goto('#/hq/products')
    p,d=v.page,v.d
    field(p,'货号、品名、条码或品牌').fill('P000056')
    field(p,'选择P000056').check()
    button(p,'加入分组').click()
    d.get_by_placeholder('输入新名称，或选择已有分组').fill(name)
    field(d,'追加到原有 55 个商品').check()
    with p.expect_response('**/assortments') as response:
        button(d,'保存分组').click()
    saved=next(item for item in v.result(response.value) if item['name']==name)
    v.compare(56,saved['items'],'在本店原有55个商品后追加1个商品')
