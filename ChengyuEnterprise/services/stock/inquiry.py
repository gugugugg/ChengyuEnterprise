"""库存查询、批次追踪与在途量。"""

from datetime import date, timedelta
from infrastructure.transport import get, post
from infrastructure.runtime import BusinessError
from services.stock.layout import site_of
from services.stock import book


@get('/warehouses')
def depots(ctx):
    return ctx.rows('SELECT * FROM wh.depot ORDER BY id')


@get('/stock')
def inventory(ctx):
    warehouse = site_of(ctx)
    sql = '''SELECT b.*,i.name,i.barcode,i.category,i.unit,i.weighted,i.sale_pack,i.size,i.active,
             b.on_hand_milli-b.blocked_milli-b.reserved_milli AS available_milli
             FROM wh.balance b JOIN item i USING(sku) WHERE warehouse_id=?'''
    values = [warehouse]
    term = ctx.data.get('q', '').strip()
    if term:
        sql += ' AND (b.sku LIKE ? OR name LIKE ? OR barcode LIKE ?)'
        values.extend(['%' + term + '%'] * 3)
    for key in ('category', 'sku', 'bin'):
        if ctx.data.get(key):
            sql += ' AND %s=?' % ('b.sku' if key == 'sku' else key)
            values.append(ctx.data[key])
    if ctx.data.get('low') == '1':
        sql += ' AND on_hand_milli<=reorder_milli'
    if ctx.data.get('blocked') == '1':
        sql += ' AND blocked_milli>0'
    if ctx.data.get('reserved') == '1':
        sql += ' AND reserved_milli>0'
    if ctx.data.get('active') == '1':
        sql += ' AND i.active=1'
    order = {
        'low': 'available_milli-reorder_milli,b.sku',
        'location': 'bin,b.sku',
        'value': 'b.cost*on_hand_milli DESC',
        'updated': 'modified_at DESC,b.sku'
    }
    return ctx.page(sql, values, order=order.get(ctx.data.get('sort'), 'b.sku'))


@get('/stock/overview')
def overview(ctx):
    warehouse = site_of(ctx)
    row = ctx.one(
        '''SELECT COUNT(*) AS products,SUM(on_hand_milli) AS on_hand_milli,
                  SUM(blocked_milli) AS blocked_milli,SUM(reserved_milli) AS reserved_milli,
                  SUM(on_hand_milli*cost)/1000 AS value,
                  SUM(on_hand_milli-reserved_milli-blocked_milli<=reorder_milli) AS low
           FROM wh.balance WHERE warehouse_id=?''', (warehouse,)
    )
    row['warehouse_id'] = warehouse
    row['by_category'] = ctx.rows(
        '''SELECT category, count(*) AS products,SUM(on_hand_milli) AS qty_milli,
                  SUM(on_hand_milli*b.cost)/1000 AS value FROM wh.balance b JOIN item i USING(sku)
           WHERE warehouse_id=? GROUP BY i.category ORDER BY value DESC''', (warehouse,)
    )
    row['in_transit'] = ctx.value(
        '''SELECT SUM(l.qty_milli-l.received_milli) FROM wh.transfer t
           JOIN wh.transfer_item l ON l.transfer_id=t.id
           WHERE t.to_warehouse_id=? AND status='transit' ''', (warehouse,), 0)
    row['open_orders'] = ctx.value(
        "SELECT count(*) FROM purchase WHERE warehouse_id=? AND status IN ('ordered','partial')",
        (warehouse,))
    return row


@get('/stock/movements')
def movements(ctx):
    sql = '''SELECT m.*,i.name,i.unit FROM wh.movement m JOIN item i USING(sku)
             WHERE warehouse_id=?'''
    args = [site_of(ctx)]
    for key in ('sku', 'kind', 'ref', 'operator'):
        if ctx.data.get(key):
            sql += ' AND m.' + key + '=?'
            args.append(ctx.data[key])
    if ctx.data.get('q'):
        sql += ' AND (name LIKE ? OR m.sku LIKE ? OR ref LIKE ? OR m.id LIKE ?)'
        args.extend(['%' + ctx.data['q'] + '%'] * 4)
    if ctx.data.get('date'):
        sql += ' AND created_at LIKE ?'
        args.append(ctx.data['date'] + '%')
    return ctx.page(sql, args, order='m.created_at DESC, m.id DESC')


@get('/stock/movements/<key>')
def detail(ctx, key):
    return book.movement(ctx, key)


@post('/stock/count')
def cycle(ctx):
    sku, count_milli, reason = ctx.fields('sku', 'count_milli', 'reason')
    key = book.count(ctx, site_of(ctx), sku, count_milli, reason, ctx.serial('C'))
    from services.finance import journal
    flow = book.movement(ctx, key)
    journal.adjustment(ctx, flow)
    return flow


@post('/stock/loss')
def write_off(ctx):
    sku, qty, reason = ctx.fields('sku', 'qty_milli', 'reason')
    key = book.dispatch(ctx, site_of(ctx), sku, qty, kind='loss',
                        reason=reason, ref=ctx.serial('DM'), lot_id=ctx.data.get('lot_id'))
    from services.finance import journal
    flow = book.movement(ctx, key)
    journal.adjustment(ctx, flow)
    return flow


@post('/stock/threshold')
def minimum(ctx):
    sku, limit = ctx.fields('sku', 'reorder_milli')
    warehouse = site_of(ctx)
    item = book.get_stock(ctx, warehouse, sku)
    quantity = book.quantity(item, limit, allow_zero=True)
    ctx.db.execute(
        'UPDATE wh.balance SET reorder_milli=?, modified_at=? WHERE warehouse_id=? AND sku=?',
        (quantity, ctx.now, warehouse, sku)
    )
    return book.get_stock(ctx, warehouse, sku)


@get('/stock/lots')
def lots(ctx):
    sql = '''SELECT l.*,i.name,i.unit FROM wh.lot l JOIN item i USING(sku)
             WHERE warehouse_id=?'''
    values = [site_of(ctx)]
    for key in ('sku', 'status', 'bin', 'batch', 'receipt', 'supplier_id'):
        if ctx.data.get(key):
            sql += ' AND l.' + key + '=?'
            values.append(ctx.data[key])
    if ctx.data.get('empty') != '1':
        sql += ' AND l.qty_milli>0'
    if ctx.data.get('q'):
        sql += ' AND (i.name LIKE ? OR l.batch LIKE ? OR i.sku LIKE ? OR l.id LIKE ?)'
        values.extend(['%' + ctx.data['q'] + '%'] * 4)
    if ctx.data.get('days') is not None:
        before = date.fromisoformat(ctx.today) + timedelta(days=int(ctx.data['days']))
        sql += ' AND l.expires<?'
        values.append(before.isoformat())
    return ctx.page(sql, values, order='l.received_at DESC,l.id DESC')


@get('/stock/lots/<lot_id>')
def trace_lot(ctx, lot_id):
    row = ctx.one(
        '''SELECT l.*,i.name,i.unit FROM wh.lot l JOIN item i USING(sku) WHERE l.id=?''',
        (lot_id,), missing='没有这个批次')
    row['conditions'] = ctx.rows('SELECT * FROM wh.condition_log WHERE lot_id=? ORDER BY id', (lot_id,))
    row['movements'] = ctx.rows(
        '''SELECT m.id,m.created_at,m.kind,m.ref,m.operator,t.qty_milli
           FROM wh.trace t JOIN wh.movement m ON t.movement_id=m.id
           WHERE t.lot_id=? ORDER BY m.created_at,m.id''', (lot_id,))
    row['relocation'] = ctx.rows(
        'SELECT * FROM wh.putaway WHERE lot_id=? OR target_lot=? ORDER BY created_at',
        (lot_id, lot_id))
    return row


@get('/stock/trace')
def trace_batch(ctx):
    batch, = ctx.fields('batch')
    query = '''SELECT l.id,l.warehouse_id,l.batch,l.sku,i.name,l.receipt,l.status,l.supplier_id,
                      l.qty_milli,l.bin,l.expires
               FROM wh.lot l JOIN item i USING(sku) WHERE l.batch=?'''
    args = [batch]
    if ctx.data.get('sku'):
        query += ' AND l.sku=?'
        args.append(ctx.data['sku'])
    entries = ctx.rows(query, args)
    tickets = ctx.rows(
        '''SELECT m.ref,m.sku,m.created_at,t.qty_milli,t.lot_id
           FROM wh.trace t JOIN wh.movement m ON t.movement_id=m.id
           WHERE t.batch=? AND m.kind='sale' ORDER BY m.created_at''', (batch,))
    return {
        'batch': batch, 'lots': entries, 'sold': tickets,
        'remaining_milli': sum(entry['qty_milli'] for entry in entries),
        'sold_milli': sum(row['qty_milli'] for row in tickets),
    }


@get('/stock/replenish')
def replenish(ctx):
    from foundation.bridge import replenishment
    sku, = ctx.fields('sku')
    wh = site_of(ctx)
    stock = book.get_stock(ctx, wh, sku)
    horizon = int(ctx.data.get('history', 14))
    lead = int(ctx.data.get('lead_days', 3))
    review = int(ctx.data.get('review_days', 7))
    today = date.fromisoformat(ctx.today)
    dates = [(today - timedelta(days=d)).isoformat() for d in range(horizon - 1, -1, -1)]
    flows = ctx.rows(
        '''SELECT substr(created_at,1,10) AS day,-sum(delta_milli) AS units
           FROM wh.movement WHERE warehouse_id=? AND sku=? AND kind='sale'
           AND created_at>=? GROUP BY day''', (wh, sku, dates[0]))
    daily = {r['day']: r['units'] for r in flows}
    sales = [daily.get(d, 0) for d in dates]
    incoming = ctx.value(
        '''SELECT SUM(l.qty_milli) FROM purchase_line l JOIN purchase p ON l.purchase_id=p.id
           WHERE p.warehouse_id=? AND l.sku=? AND p.status IN ('ordered','partial')''',
        (wh, sku), 0)
    pack = stock['sale_pack'] * 1000
    required = replenishment(sales, lead, review, stock['available_milli'], incoming, pack)
    return {
        'sku': sku, 'warehouse_id': wh, 'sales': sales, 'dates': dates,
        'lead_days': lead, 'review_days': review, 'incoming_milli': incoming,
        'on_hand_milli': stock['on_hand_milli'], 'pack_size': stock['sale_pack'],
        'suggestion_milli': required
    }
