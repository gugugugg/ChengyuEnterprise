"""门店经营分析和账单导出。"""
import csv
from decimal import Decimal
from workstation import case, button, field, row, text, cents


@case(29,8,'按收款方式交叉分析客单价后导出','同一营业员的客单价行合计（分）')
def matrix_sum(v):
    v.open_shift()
    unit=v.get('products/P000001')
    amounts=[]
    for method in ('cash','card'):
        lines=[dict(sku=unit['sku'],qty_milli=1000)]
        quoted=v.post('quote',lines=lines)
        sale=v.post('orders',lines=lines,payments=[dict(method=method,amount=quoted['net'])],
                    operator='江宁',store_id='CN01')
        amounts.append(sale['net'])
    v.goto('#/hq/sales?view=matrix&operator=江宁')
    field(v.page,'统计维度').select_option('operator')
    field(v.page,'列维度').select_option('method')
    field(v.page,'汇总项').select_option('average')
    text(v.page,'营业员 / 客单价').wait_for()
    data=row(v.page,'江宁')
    shown=data.locator('td').last.inner_text()
    with v.page.expect_download() as download:
        button(v.page,'导出交叉表').click()
    source=download.value.path()
    with source.open(encoding='utf-8-sig',newline='') as stream:
        values=list(csv.reader(stream))
    actual=next(r[-1] for r in values[1:] if r[1]=='江宁')
    v.compare(int(Decimal(sum(amounts))/len(amounts)),cents(actual),'使用指定营业员筛选，界面合计 '+shown+'，文件行合计 '+actual)
