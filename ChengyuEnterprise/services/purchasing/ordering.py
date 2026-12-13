"""采购单。数量为基本单位千分数，所有金额均以单据币种最小单位记账。"""

from datetime import date, timedelta
from infrastructure.runtime import BusinessError
from infrastructure.transport import get, post
from services.stock import book
from services.stock.layout import site_of
from services.purchasing import vendors


def header(ctx, key):
    return ctx.one('SELECT * FROM purchase WHERE id=?', (key,), missing='采购单不存在')


def line_items(ctx, key):
    return ctx.rows(
        '''SELECT l.*,i.name,i.barcode,i.unit,i.weighted,i.size,
                  l.qty_milli-l.received_milli AS outstanding_milli
           FROM purchase_line l JOIN item i USING(sku)
           WHERE purchase_id=? ORDER BY position''', (key,)
    )


def line_for(lines, sku, position=None):
    for row in lines:
        if row['sku'] == sku and (not position or row['position'] == int(position)):
            return row
    raise BusinessError('单据中没有指定行 ' + sku)


@get('/purchases')
def index(ctx):
    sql = 'SELECT * FROM purchase WHERE 1=1'
    args = []
    for key in ('supplier_id', 'warehouse_id', 'status', 'operator'):
        if ctx.data.get(key):
            sql += ' AND ' + key + '=?'
            args.append(ctx.data[key])
    if ctx.data.get('q'):
        needle = '%' + ctx.data['q'] + '%'
        sql += ' AND (id LIKE ? OR supplier_name LIKE ? OR ref LIKE ?)'
        args.extend([needle] * 3)
    if ctx.data.get('sku'):
        sql += ' AND id IN (SELECT purchase_id FROM purchase_line WHERE sku=?)'
        args.append(ctx.data['sku'])
    if ctx.data.get('before'):
        sql += ' AND expected<=?'
        args.append(ctx.data['before'])
    return ctx.page(sql, args, order='created_at DESC,id DESC')


@get('/purchases/<key>')
def detail(ctx, key):
    parent = header(ctx, key)
    parent['lines'] = line_items(ctx, key)
    parent['receipts'] = ctx.rows(
        'SELECT * FROM goods_note WHERE purchase_id=? ORDER BY created_at DESC', (key,))
    parent['claims'] = ctx.rows(
        'SELECT * FROM vendor_claim WHERE purchase_id=? ORDER BY created_at DESC', (key,))
    return parent


def cost_line(ctx, warehouse, supplier, line, position, expected):
    item = book.get_stock(ctx, warehouse, line['sku'])
    qty = book.quantity(item, line['qty_milli'])
    offer = vendors.lookup(ctx, supplier, line['sku'], qty, ctx.today)
    standard = offer['price'] if offer else ctx.value(
        'SELECT cost FROM item WHERE sku=?', (line['sku'],))
    cost = int(line.get('cost', standard))
    if cost < 0:
        raise BusinessError('请核对采购成本')
    agreement = offer['id'] if offer and offer['price'] == cost else None
    return {
        'position': position,
        'sku': item['sku'],
        'name': item['name'],
        'unit': item['unit'],
        'qty_milli': qty,
        'cost': cost,
        'total': book.as_money(cost, qty),
        'expected': line.get('expected', expected),
        'agreement': agreement,
    }


def compose(ctx):
    supplier_id, lines = ctx.fields('supplier_id', 'lines')
    contact = vendors.vendor(ctx, supplier_id)
    if contact['status'] != 'active':
        raise BusinessError('本供应商已暂停下单', 409)
    warehouse = site_of(ctx)
    due = date.fromisoformat(ctx.today) + timedelta(days=contact['lead_days'])
    expected = ctx.data.get('expected', due.isoformat())
    details = []
    for pos, source in enumerate(lines, 1):
        row = cost_line(ctx, warehouse, supplier_id, source, pos, expected)
        details.append(row)
    subtotal = sum(row['total'] for row in details)
    freight = int(ctx.data.get('freight', 0))
    discount = int(ctx.data.get('discount', 0))
    if discount < 0 or discount > subtotal or freight < 0:
        raise BusinessError('请检查整单折扣和运费')
    return {
        'warehouse_id': warehouse, 'supplier_id': supplier_id,
        'supplier_name': contact['name'], 'status': 'ordered',
        'created_at': ctx.now, 'expected': expected,
        'operator': ctx.data.get('operator', '采购部'),
        'subtotal': subtotal, 'freight': freight, 'discount': discount,
        'total': subtotal + freight - discount,
        'ref': ctx.data.get('ref'), 'notes': ctx.data.get('notes'),
        'currency': contact['currency'], 'terms': contact['terms'], 'lines': details
    }


@post('/sourcing/quote')
def advance(ctx):
    return compose(ctx)


@post('/purchases')
def order(ctx):
    form = compose(ctx)
    form['id'] = ctx.serial('PO')
    ctx.db.execute(
        '''INSERT INTO purchase(id,warehouse_id,supplier_id,supplier_name,status,created_at,
           expected,operator,total,freight,discount,ref,notes,currency,terms)
           VALUES(:id,:warehouse_id,:supplier_id,:supplier_name,:status,:created_at,
           :expected,:operator,:total,:freight,:discount,:ref,:notes,:currency,:terms)''',
        form)
    ctx.db.executemany(
        '''INSERT INTO purchase_line(purchase_id,position,sku,qty_milli,cost,total,expected,agreement)
           VALUES(:purchase_id,:position,:sku,:qty_milli,:cost,:total,:expected,:agreement)''',
        ({'purchase_id': form['id'], **item} for item in form['lines'])
    )
    return detail(ctx, form['id'])


@post('/purchases/<key>/cancel')
def cancel(ctx, key):
    row = header(ctx, key)
    if row['status'] != 'ordered':
        raise BusinessError('采购单已有到货或已作废', 409)
    reason, = ctx.fields('reason')
    ctx.db.execute("UPDATE purchase SET status='cancelled',reason=? WHERE id=?", (reason, key))
    return detail(ctx, key)


@post('/purchases/<key>/short-close')
def short_close(ctx, key):
    row = header(ctx, key)
    if row['status'] != 'partial':
        raise BusinessError('请选取部分到货的采购单')
    reason, = ctx.fields('reason')
    ctx.db.execute(
        "UPDATE purchase SET status='closed',delivered_at=?,reason=? WHERE id=?",
        (ctx.now, reason, key)
    )
    return detail(ctx, key)


@post('/purchases/<key>/revise')
def revision(ctx, key):
    current = header(ctx, key)
    if current['status'] not in ('ordered', 'partial'):
        raise BusinessError('采购单不可修改', 409)
    records = line_items(ctx, key)
    for edit in ctx.data.get('lines', []):
        row = line_for(records, edit['sku'], edit.get('position'))
        qty = book.quantity(row, edit.get('qty_milli', row['qty_milli']))
        cost = int(edit.get('cost', row['cost']))
        if row['received_milli'] > qty:
            raise BusinessError('修改后采购量少于已收数量')
        if row['received_milli'] and cost != row['cost']:
            raise BusinessError('已收货商品不能直接调整结算单价')
        ctx.db.execute(
            '''UPDATE purchase_line SET qty_milli=?,cost=?,total=?,expected=?
               WHERE purchase_id=? AND position=?''',
            (qty, cost, book.as_money(cost, qty), edit.get('expected', row['expected']),
             key, row['position']))
    total = ctx.value('SELECT SUM(total) FROM purchase_line WHERE purchase_id=?', (key,))
    ctx.db.execute(
        '''UPDATE purchase SET total=?,expected=?,notes=? WHERE id=?''',
        (total + current['freight'], ctx.data.get('expected', current['expected']),
         ctx.data.get('notes', current['notes']), key))
    return detail(ctx, key)


@get('/sourcing/outstanding')
def awaiting(ctx):
    sql = '''SELECT p.id,p.supplier_name,p.warehouse_id,l.position,l.sku,i.name,i.unit,
             l.qty_milli-l.received_milli AS due_milli,l.expected,l.cost
             FROM purchase_line l JOIN purchase p ON p.id=l.purchase_id JOIN item i USING(sku)
             WHERE p.status IN ('ordered','partial') AND l.qty_milli>l.received_milli'''
    args = []
    if ctx.data.get('warehouse_id'):
        sql += ' AND p.warehouse_id=?'
        args.append(ctx.data['warehouse_id'])
    if ctx.data.get('overdue') == '1':
        sql += ' AND l.expected<?'
        args.append(ctx.today)
    if ctx.data.get('supplier_id'):
        sql += ' AND p.supplier_id=?'
        args.append(ctx.data['supplier_id'])
    return ctx.page(sql, args, order='l.expected,p.id,l.position')
