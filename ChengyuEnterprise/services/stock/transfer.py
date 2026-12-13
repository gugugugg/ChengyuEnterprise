"""跨仓调拨。发出后进入在途，收货方确认后归入目的仓。"""

from infrastructure.runtime import BusinessError
from infrastructure.transport import get, post
from services.stock import book
from services.stock.layout import site_of


def header(ctx, key):
    return ctx.one('SELECT * FROM wh.transfer WHERE id=?', (key,), missing='调拨单号不存在')


def lines(ctx, key):
    return ctx.rows(
        '''SELECT p.*,i.name,i.unit,i.weighted FROM wh.transfer_item p JOIN item i USING(sku)
           WHERE p.transfer_id=? ORDER BY p.position''', (key,))


@get('/transfers')
def search(ctx):
    query = 'SELECT * FROM wh.transfer WHERE 1=1'
    params = []
    if ctx.data.get('warehouse_id'):
        warehouse = ctx.data['warehouse_id']
        if ctx.data.get('direction') == 'in':
            query += ' AND to_warehouse_id=?'
        elif ctx.data.get('direction') == 'out':
            query += ' AND warehouse_id=?'
        else:
            query += ' AND (warehouse_id=? OR to_warehouse_id=?)'
            params.append(warehouse)
        params.append(warehouse)
    if ctx.data.get('q'):
        query += ' AND (id LIKE ? OR reference LIKE ? OR operator LIKE ?)'
        params.extend(['%' + ctx.data['q'] + '%'] * 3)
    if ctx.data.get('status'):
        query += ' AND status=?'
        params.append(ctx.data['status'])
    return ctx.page(query, params, order='created_at DESC,id DESC')


@get('/transfers/<key>')
def detail(ctx, key):
    form = header(ctx, key)
    form['lines'] = lines(ctx, key)
    form['in_transit_milli'] = sum(
        row['qty_milli'] - row['received_milli'] - row['rejected_milli'] for row in form['lines']
    )
    return form


@post('/stock/transfer')
def dispatch(ctx):
    dest, rows = ctx.fields('to_warehouse_id', 'lines')
    warehouse = site_of(ctx)
    dest = site_of(ctx, dest)
    if warehouse == dest:
        raise BusinessError('调入仓与调出仓不能相同')
    key = ctx.serial('TR')
    ctx.db.execute(
        '''INSERT INTO wh.transfer(id,warehouse_id,to_warehouse_id,operator,status,
           created_at,reference,courier,notes) VALUES(?,?,?,?,'transit',?,?,?,?)''',
        (key, warehouse, dest, ctx.data.get('operator', '发货员'), ctx.now,
         ctx.data.get('reference'), ctx.data.get('courier'), ctx.data.get('notes'))
    )
    for pos, item in enumerate(rows, 1):
        sku = item['sku']
        amount = int(item['qty_milli'])
        outgoing = book.dispatch(ctx, warehouse, sku, amount, kind='transfer_out', ref=key,
                                 lot_id=item.get('lot_id'), batch=item.get('batch'))
        line = book.movement(ctx, outgoing)
        ctx.db.execute(
            '''INSERT INTO wh.transfer_item(transfer_id,position,sku,qty_milli,sender_movement,cost)
               VALUES (?,?,?,?,?,?)''',
            (key, pos, sku, amount, outgoing, line['cost'])
        )
    return detail(ctx, key)


def admit(ctx, form, row, received, returned):
    out = book.movement(ctx, row['sender_movement'])
    first = out['lots'][0]
    incoming = None
    if received:
        incoming = book.accept(ctx, form['to_warehouse_id'], row['sku'], received, kind='transfer_in',
                               ref=form['id'], cost=row['cost'], batch=first['batch'],
                               expires=first['expires'])
    if returned:
        book.accept(ctx, form['warehouse_id'], row['sku'], returned, kind='transfer_back',
                    ref=form['id'], batch=first['batch'], expires=first['expires'])
    ctx.db.execute(
        '''UPDATE wh.transfer_item SET received_milli=received_milli+?,
           rejected_milli=rejected_milli+?,receiver_movement=?
           WHERE transfer_id=? AND position=?''',
        (received, returned, incoming, form['id'], row['position'])
    )


@post('/transfers/<key>/receive')
def receive(ctx, key):
    form = detail(ctx, key)
    if form['status'] != 'transit':
        raise BusinessError('调拨单已经结清', 409)
    proposed = ctx.data.get('lines') or []
    outstanding = 0
    for row in form['lines']:
        rest = row['qty_milli'] - row['received_milli'] - row['rejected_milli']
        if not rest:
            continue
        if proposed:
            entry = next((p for p in proposed if p['sku'] == row['sku']
                          and int(p.get('position', row['position'])) == row['position']), None)
            if not entry:
                outstanding += rest
                continue
            received = book.quantity(row, entry.get('qty_milli', 0), allow_zero=True)
            returned = book.quantity(row, entry.get('rejected_milli', 0), allow_zero=True)
            if received + returned > rest:
                raise BusinessError('验收量超过在途总数')
        else:
            received = rest
            returned = 0
        admit(ctx, form, row, received, returned)
        outstanding += rest - received - returned
    if outstanding == 0:
        ctx.db.execute(
            "UPDATE wh.transfer SET status='received',received_at=?,received_by=? WHERE id=?",
            (ctx.now, ctx.data.get('operator', '验收员'), key)
        )
    return detail(ctx, key)


@post('/transfers/<key>/cancel')
def cancel(ctx, key):
    reason, = ctx.fields('reason')
    form = detail(ctx, key)
    if form['status'] != 'transit':
        raise BusinessError('调拨单已经结束')
    for row in form['lines']:
        balance = row['qty_milli'] - row['received_milli'] - row['rejected_milli']
        if balance:
            admit(ctx, form, row, 0, balance)
    ctx.db.execute("UPDATE wh.transfer SET status='cancelled',reason=? WHERE id=?", (reason, key))
    return detail(ctx, key)


@get('/transit/overview')
def transit(ctx):
    warehouse = site_of(ctx)
    groups = ctx.rows(
        '''SELECT t.warehouse_id,t.to_warehouse_id,COUNT(DISTINCT id) AS loads,
                  SUM(l.qty_milli-l.received_milli-l.rejected_milli) AS remaining_milli,
                  SUM(l.cost*(l.qty_milli-l.received_milli-l.rejected_milli))/1000 AS book_value
           FROM wh.transfer t JOIN wh.transfer_item l ON t.id=l.transfer_id
           WHERE status='transit' AND (t.warehouse_id=? OR t.to_warehouse_id=?)
           GROUP BY t.warehouse_id,t.to_warehouse_id''', (warehouse, warehouse)
    )
    return {'warehouse_id': warehouse, 'routes': groups}
