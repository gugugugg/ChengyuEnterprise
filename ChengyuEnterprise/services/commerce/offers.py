"""门店货品转线上目录。称重品按单次标示克数备货。"""

from datetime import datetime, timedelta
from decimal import Decimal
import re

from infrastructure.regional import office
from infrastructure.runtime import BusinessError
from infrastructure.transport import get, post
from services.retail import trade, catalog
from services.stock import book
from services.stock.layout import site_of

PACKAGES = {
    '提': 880, '包': 200, '枚': 75, '盒': 500, '袋': 480, '件': 250, '个': 135,
    '瓶': 520, '箱': 9000, '罐': 330, '杯': 240, '桶': 1100, '板': 340,
}

HANDLING = {
    '冷冻食品': 'F', '冷藏乳品': 'C', '肉禽水产': 'C', '厨房餐具': 'G',
    '现烤烘焙': 'N', '新鲜果蔬': 'C',
}


def weight_grams(product, quantity):
    if product['weighted']:
        return quantity
    size = (product['size'] or '').strip().lower()
    match = re.match(r'^(\d+(?:\.\d+)?)\s*(kg|g|ml|l|克|毫升|千克|公斤|升)',size)
    if match:
        value = Decimal(match.group(1))
        if match.group(2) in ('kg','l','千克','公斤','升'):
            value *= 1000
        weight = int(value)
    else:
        weight = PACKAGES.get(product['unit'],250)
    return (weight * quantity + 999) // 1000


def package(ctx, line, request, warehouse):
    item = catalog.lookup(ctx,line['sku'])
    target = site_of(ctx,request.get('warehouse_id') or warehouse)
    stock = book.get_stock(ctx,target,line['sku'])
    grams = weight_grams(item,line['qty_milli'])
    return {
        **line, 'category': item['category'], 'warehouse_id': target,
        'available_milli': stock['available_milli'], 'weight_grams': grams,
        'storage': request.get('storage') or HANDLING.get(item['category'],'N'),
        'substitute': request.get('substitute','contact'), 'notes': request.get('notes')
    }


def estimate(ctx):
    ctx.service_window='web'
    reference = trade.quote(ctx)
    warehouse = site_of(ctx)
    lines = [package(ctx, l, src, warehouse)
             for l, src in zip(reference['lines'],ctx.data['lines'])]
    reference['lines'] = lines
    reference['weight_grams'] = sum(row['weight_grams'] for row in lines)
    reference['available'] = all(r['qty_milli'] <= r['available_milli'] for r in lines)
    reference['warehouse_id'] = warehouse
    reference['shipping'] = 0
    reference['goods'] = reference['net']
    mode = ctx.data.get('delivery','pickup')
    service = ctx.data.get('service')
    if mode=='delivery' and service:
        tariff = office(ctx,'rate-cards/preflight',
                        service=service, day=ctx.data.get('delivery_day',ctx.today),
                        gross=reference['net'],lines=lines,remote=ctx.data.get('remote',False))
        reference['tariff'] = tariff
        reference['shipping'] = tariff['fee']
        reference['net'] += tariff['fee']
    return reference


@post('/web-orders/estimate')
def preview(ctx):
    return estimate(ctx)


def deadline(ctx):
    if ctx.data.get('deadline'):
        return ctx.data['deadline']
    stamp = datetime.fromisoformat(ctx.now)
    interval = int(ctx.data.get('pay_minutes',30))
    return (stamp+timedelta(minutes=interval)).isoformat(timespec='milliseconds')


@get('/online/items')
def products(ctx):
    result = catalog.search(ctx)
    wh = site_of(ctx)
    for item in result['items']:
        item['on_sale'] = bool(item['active'])
        available=book.get_stock(ctx,wh,item['sku'])['available_milli']
        item['available_milli'] = available
        item['unit_grams'] = weight_grams(item,1000)
        item['storage'] = HANDLING.get(item['category'],'N')
        item['deliverable'] = item['on_sale'] and available>0
    return result


@get('/online/inventory/<sku>')
def locate(ctx,sku):
    product = catalog.lookup(ctx,sku)
    rows = ctx.rows(
        '''SELECT b.warehouse_id, b.on_hand_milli, b.reserved_milli,
                  b.blocked_milli, b.on_hand_milli-b.blocked_milli-b.reserved_milli AS available_milli
             FROM wh.balance b WHERE b.sku=? ORDER BY b.warehouse_id''',(product['sku'],))
    for r in rows:
        depot = ctx.site.depots[r['warehouse_id']]
        r['name'] = depot['name']
        r['local'] = depot['id'] == ctx.store['warehouse_id']
        r['available_today'] = r['local'] and r['available_milli']>0
    return {
        'sku': product['sku'], 'name': product['name'], 'price':product['price'],
        'warehouses': rows, 'local': ctx.store['warehouse_id']
    }
