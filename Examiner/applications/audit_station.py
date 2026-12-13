"""设备、收发与调度。"""
from workstation import case, button, field, row, text


@case(26,8,'称重标签出纸后作废首联','同一设备整日耗材用量（毫米）')
def paper(v):
    p = v.page
    weight=v.post('devices/weigh',sku='P000003',gross_grams=1045,tare_grams=45)
    job=v.post('devices/print',order_id=weight['id'],template='scale',copies=2)
    serial=v.get('devices/jobs/'+job['id'])['stubs'][0]['serial']
    v.goto('#/pos/equipment')
    button(row(p,job['id']),'查看').click()
    button(v.d,'作废存根').first.click()
    v.d.locator('textarea').fill('包装贴偏，重新留联')
    button(v.d,'确认作废').click()
    text(v.d,'已作废').wait_for()
    button(v.d,'关闭').last.click()
    button(p,'耗材交接').click()
    used=int(row(v.d,serial).locator('td').last.inner_text().replace(',',''))
    stubs=v.get('devices/stubs',serial=serial,limit=300)['items']
    length=sum(s['length_mm'] for s in stubs)
    v.compare(length,used,job['id']+' · '+serial+' · 实体出纸 '+str(len(stubs))+' 联')

@case(27,8,'总部与门店同日调价冲突后改定第三个价格','执行联采用裁决价（分）')
def execution_price(v):
    from workstation import cents
    p = v.page
    sku='P000005'
    day=v.get('status')['business_date']
    v.post('sync/announce',sku=sku,price=7300,destination='CN01',reason='统一采购价调整',effective=day)
    v.post('products/'+sku+'/price',price=8500,operator='施晓',effective=day,reason='堆头价调整')
    v.post('sync/run',direction='down')
    v.goto('#/pos/sync?tab=inbox')
    button(row(p,sku),'裁决').click()
    field(v.d,'重新定价').check()
    field(v.d,'新定价格（CNY）').fill('79.00')
    button(v.d,'确认裁决').click()
    text(v.d,'门店价格执行联').wait_for()
    button(v.d,'关闭').last.click()
    button(row(p,sku),'执行联').click()
    actual=cents(v.d.locator('.price-big').inner_text())
    current=v.get('sync/inbox',sku=sku)['items'][0]
    applied=next(r for r in v.get('prices',sku=sku)['items'] if r['id']==current['price_id'])
    v.compare(7900,actual,'已生效改价单 '+applied['id']+' 金额 '+str(applied['price'])+'，下发 7300，门店 8500')

@case(28,8,'两次编制同名商品价目表后从旧通知查附件','首份任务通知报告中首行货号')
def original_notice(v):
    import time
    def issue(sku):
        task=v.post('tasks',kind='price_list',title='价目复核 '+sku,callback='鲜品部',
                    params={'sku':sku},output_name='门店价目表')
        for _ in range(100):
            current=v.get('tasks/'+task['id'])
            if current['status']=='done':
                return current
            if current['status'] in ('cancelled','failed'):
                raise RuntimeError(current['error'] or current['status'])
            time.sleep(.15)
        raise RuntimeError('价目表尚未生成')
    first=issue('P000001')
    second=issue('P000002')
    v.goto('#/hq/tasks?tab=inbox')
    button(v.page,'完成通知').click()
    button(row(v.page,first['id']),'查看附件').click()
    actual=v.d.locator('tbody tr').first.locator('td').first.inner_text()
    v.compare('P000001',actual,'任务 '+first['id']+' 对应 '+first['result']['document_id']+
              '；下一任务对应 '+second['result']['document_id'])
