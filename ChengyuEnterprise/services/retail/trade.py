"""柜台结算和小票存根。"""

from collections import defaultdict
from decimal import Decimal
import json

from foundation import bridge, drawer
from infrastructure.runtime import BusinessError, encode
from infrastructure.transport import get, post
from services.retail import catalog, counter
from services.stock import book


ACCEPTED = {
    'cash': '现金',
    'card': '银行卡',
    'wallet': '移动支付',
    'gift': '购物卡',
    'balance': '储值余额',
}


def normalize_lines(ctx, lines):
    items = []
    for original in lines:
        scan = original.get('sku') or original.get('barcode')
        item = catalog.lookup(ctx, scan, for_sale=True)
        amount = int(original.get('qty_milli', 1000))
        if amount <= 0:
            raise BusinessError('销售数量须大于零')
        if not item['weighted'] and amount % 1000:
            raise BusinessError(item['name'] + ' 须按整件销售')
        discount = int(original.get('discount_bp', 0))
        if not 0 <= discount <= 10000:
            raise BusinessError('请核对柜台折让率')
        items.append({
            'sku': item['sku'],
            'barcode': item['barcode'],
            'name': item['name'],
            'unit': item['unit'],
            'price': item['price'],
            'cost': item['cost'],
            'tax_bp': item['tax_bp'],
            'qty_milli': amount,
            'discount_bp': discount,
        })
    return items


def calculate(items):
    rows = []
    for item in items:
        rows.append({
            'unit_price': item['price'],
            'qty_milli': item['qty_milli'],
            'discount_bp': item['discount_bp'],
            'tax_bp': item['tax_bp']
        })
    try:
        totals = bridge.basket(rows)
    except bridge.RegisterError as cause:
        raise BusinessError('请核对金额、折扣或计量精度') from cause
    for i, line in enumerate(totals['lines']):
        line.update(items[i])
        line['position'] = i + 1
    return totals


@post('/quote')
def quote(ctx):
    lines, = ctx.fields('lines')
    items = normalize_lines(ctx, lines)
    calculation = calculate(items)
    calculation.update(offers=[], points_used=0, currency=ctx.store['currency'])
    from services.marketing import pricing
    return pricing.apply(ctx, calculation)


def cash_received(tenders, change):
    return sum(row['amount'] for row in tenders if row['method'] == 'cash') - change


def tender(ctx, due):
    payments = []
    for pay in ctx.data.get('payments', []):
        if pay['method'] not in ACCEPTED:
            raise BusinessError('请选用柜台支持的结算方式')
        amount = int(pay['amount'])
        if amount < 0:
            raise BusinessError('支付金额为负数')
        if amount:
            payments.append({
                'method': pay['method'],
                'amount': amount,
                'reference': pay.get('reference')
            })
    if not payments and due == 0:
        return [], 0
    try:
        external = [dict(p, method='gift') if p['method']=='balance' else p for p in payments]
        allocation = drawer.tender(due, external)
    except bridge.RegisterError as exc:
        raise BusinessError('请核对收款明细，非现金支付不能找零') from exc
    if not allocation['complete']:
        raise BusinessError('仍有未支付的金额')
    return payments, allocation['change']


def write_receipt(ctx, record):
    head = {**record, 'offers': encode(record['offers'])}
    ctx.db.execute(
        '''INSERT INTO ticket
           (id,store_id,shift_id,operator,member_id,status,currency,gross,
            discount,net,tax,ex_tax,change,points_used,offers,coupon,created_at,business_date)
           VALUES (:id,:store_id,:shift_id,:operator,:member_id,:status,:currency,
            :gross,:discount,:net,:tax,:ex_tax,:change,:points_used,:offers,:coupon,:created_at,
            :business_date)''', head)
    for line in record['lines']:
        ctx.db.execute(
            '''INSERT INTO receipt_row
               (ticket_id,position,sku,barcode,name,unit,qty_milli,price,cost,tax_bp,
                discount_bp,gross,discount,net,tax,ex_tax)
               VALUES (:ticket_id,:position,:sku,:barcode,:name,:unit,:qty_milli,
                :price,:cost,:tax_bp,:discount_bp,:gross,:discount,:net,:tax,:ex_tax)''',
            {**line, 'ticket_id': record['id']}
        )
    ctx.db.executemany(
        'INSERT INTO tender(ticket_id,position,method,amount,reference) VALUES(?,?,?,?,?)',
        ((record['id'], pos, t['method'], t['amount'], t['reference'])
         for pos, t in enumerate(record['payments'], 1))
    )
    from services.concessions import posting as joint
    joint.register(ctx, record)
    from services.switchover import selection
    selection.attach(ctx, record['id'])


def update_stock(ctx, record):
    # 柜台原先直接减主档数量。仓储调拨上线后，以出库流水作为可用数依据。
    # for item in record['lines']:
    #     item.stock_milli -= item.qty_milli
    book.for_ticket(ctx, record)


@post('/orders')
def sell(ctx):
    shift = counter.require_shift(ctx)
    receipt = quote(ctx)
    payments, change = tender(ctx, receipt['net'])
    receipt.update(
        id=ctx.serial('T'),
        store_id=ctx.store_id,
        shift_id=shift['id'],
        operator=ctx.data.get('operator') or shift['operator'],
        member_id=ctx.data.get('member_id') or None,
        status='paid',
        coupon=ctx.data.get('coupon') or None,
        change=change,
        payments=payments,
        refunded=0,
        created_at=ctx.now,
        business_date=ctx.today
    )
    write_receipt(ctx, receipt)
    counter.record_sale(ctx, shift['id'], receipt['net'], cash_received(payments, change))
    update_stock(ctx, receipt)
    from services.finance import journal
    from services.orders import history
    journal.sale(ctx, receipt)
    from services.marketing import posting
    posting.post(ctx, receipt)
    from services.replication import station
    station.publish(ctx,'sale',receipt['id'],receipt)
    history.record(ctx, receipt['id'], 'payment', value=receipt['net'],
                   description='收款登记', operator=receipt['operator'])
    from services.devices import printer, terminal
    terminal.assign_payment(ctx,receipt)
    printer.automatic(ctx,receipt)
    return receipt


def decode_head(row):
    row['offers'] = json.loads(row.get('offers') or '[]')
    return row


@get('/orders')
def list_tickets(ctx):
    query = 'SELECT * FROM ticket WHERE 1=1'
    args = []
    filters = {
        'store_id': 'store_id',
        'status': 'status',
        'shift_id': 'shift_id',
        'member_id': 'member_id',
        'date': 'business_date',
        'operator': 'operator',
        'source': 'source'
    }
    for key, column in filters.items():
        if ctx.data.get(key):
            query += ' AND ' + column + '=?'
            args.append(ctx.data[key])
    if ctx.data.get('from'):
        query += ' AND business_date>=?'
        args.append(ctx.data['from'])
    if ctx.data.get('to'):
        query += ' AND business_date<=?'
        args.append(ctx.data['to'])
    if ctx.data.get('q'):
        term = '%' + ctx.data['q'].strip() + '%'
        query += ' AND (id LIKE ? OR member_id LIKE ? OR operator LIKE ?)'
        args.extend([term, term, term])
    if ctx.data.get('sku'):
        query += ' AND id IN (SELECT ticket_id FROM receipt_row WHERE sku=?)'
        args.append(ctx.data['sku'])
    return ctx.page(query, args, order='created_at DESC, id DESC', convert=decode_head)


@get('/orders/<key>')
def get_ticket(ctx, key):
    ticket = decode_head(ctx.one('SELECT * FROM ticket WHERE id=?', (key,), missing='小票未找到'))
    ticket['lines'] = ctx.rows(
        'SELECT * FROM receipt_row WHERE ticket_id=? ORDER BY position', (key,)
    )
    ticket['payments'] = ctx.rows(
        'SELECT method,amount,reference FROM tender WHERE ticket_id=? ORDER BY position',
        (key,)
    )
    return ticket


@get('/orders/<key>/receipt')
def receipt_text(ctx, key):
    ticket = get_ticket(ctx, key)
    store = ctx.site.stores[ticket['store_id']]
    title = store['name']
    unit = Decimal(100)
    def money(n):
        return '%0.2f' % (n / unit)

    rows = [title, ticket['id'], ticket['created_at'], '-' * 32]
    for row in ticket['lines']:
        size = '%g' % (row['qty_milli'] / 1000)
        rows.append(row['name'])
        rows.append('%s x %s%s     %s' % (money(row['price']), size, row['unit'], money(row['net'])))
    rows.append('-' * 32)
    rows.append('合计 %s' % money(ticket['net']))
    if ticket['discount']:
        rows.append('已优惠 %s' % money(ticket['discount']))
    for pay in ticket['payments']:
        rows.append('%s %s' % (ACCEPTED.get(pay['method'], '其他'), money(pay['amount'])))
    if ticket['change']:
        rows.append('找零 %s' % money(ticket['change']))
    rows.append('收银员 ' + ticket['operator'])
    return {'id': ticket['id'], 'text': '\n'.join(rows), 'width': 32}


@get('/shifts/<key>/by-department')
def department_sales(ctx, key):
    return ctx.rows(
        '''SELECT i.category, SUM(l.qty_milli) AS units_milli, SUM(l.net) AS net,
                  SUM(l.discount) AS discount, count(*) AS tickets
           FROM receipt_row l JOIN ticket t ON l.ticket_id=t.id
           JOIN item i ON i.sku=l.sku WHERE t.shift_id=?
           GROUP BY i.category ORDER BY net DESC''', (key,)
    )


@get('/shifts/<key>/by-hour')
def hourly(ctx, key):
    counts = defaultdict(lambda: {'tickets': 0, 'sales': 0, 'discount': 0})
    for row in ctx.db.execute('SELECT created_at,net,discount FROM ticket WHERE shift_id=?', (key,)):
        hour = row['created_at'][11:13]
        item = counts[hour]
        item['tickets'] += 1
        item['sales'] += row['net']
        item['discount'] += row['discount']
    return [{'hour': k, **v} for k, v in sorted(counts.items())]
