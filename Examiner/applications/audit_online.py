"""自提货位与箱签。"""
from workstation import case, button, field


@case(25,8,'线上自提货位变更后补签','出纸前的提货点')
def relocated(v):
    p = v.page
    order=v.post('web-orders',store_id='CN01',delivery='pickup',recipient='王畅',phone='18000000043',
                 location_code='生鲜柜',lines=[dict(sku='P000001',qty_milli=1000)])
    key=order['id']
    url='web-orders/'+key+'/'
    v.post(url+'pay',method='wallet')
    v.post(url+'pick')
    v.post(url+'ship',point='生鲜柜',shelf='二层')
    p.add_init_script("window.addEventListener('beforeprint',()=>console.info('LABEL',document.body.innerText))")
    v.goto('#/pos/pickup?id='+key)
    button(v.d,'移动自提货位').click()
    field(v.d,'自提点').fill('南门冷柜')
    field(v.d,'自提货位').fill('B35')
    button(v.d,'确认办理').click()
    v.d.get_by_text('南门冷柜').first.wait_for()
    button(v.d,'装箱单').click()
    with p.expect_console_message(predicate=lambda message:message.text.startswith('LABEL')) as label:
        button(v.d,'打印箱签').click()
    value=label.value.text
    v.truth('南门冷柜' in value and '生鲜柜' not in value,'南门冷柜',value.replace('\n',' ').strip(),
            '单号 '+key+'，货位 B35，通过浏览器 beforeprint 采集。')
