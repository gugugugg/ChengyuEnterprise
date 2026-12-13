"""大宗订单、团购和配送共用的备货登记簿。"""

from datetime import datetime, timedelta

from infrastructure.runtime import BusinessError
from infrastructure.transport import get, post
from services.stock import book
from services.stock.layout import site_of


def active(ctx, key):
    row = ctx.one('SELECT * FROM wh.hold WHERE id=?', (key,), missing='没有这笔预留')
    if row['status'] != 'held':
        raise BusinessError('预留已结束', 409)
    return row


def remaining(row):
    return row['qty_milli'] - row['used_milli'] - row['released_milli']


def create(ctx, warehouse, sku, count, channel, ref, expires=None):
    line = book.get_stock(ctx, warehouse, sku)
    units = book.quantity(line, count)
    if units > line['available_milli']:
        raise book.Insufficient(line, units, line['available_milli'])
    key = ctx.serial('RS')
    ctx.db.execute(
        '''INSERT INTO wh.hold(id,warehouse_id,sku,qty_milli,channel,ref,status,
           created_at,expires_at,updated_at) VALUES(?,?,?,?,?,?,'held',?,?,?)''',
        (key, warehouse, sku, units, channel, ref, ctx.now, expires, ctx.now)
    )
    ctx.db.execute(
        '''UPDATE wh.balance SET reserved_milli=reserved_milli+?, modified_at=?
           WHERE warehouse_id=? AND sku=?''', (units, ctx.now, warehouse, sku))
    return active(ctx, key)


def release(ctx, key, count=None, completion='released'):
    row = active(ctx, key)
    rest = remaining(row)
    units = int(count) if count is not None else rest
    if units <= 0 or units > rest:
        raise BusinessError('请核对释放数量')
    new_status = completion if units == rest else 'held'
    ctx.db.execute(
        '''UPDATE wh.hold SET released_milli=released_milli+?,status=?,updated_at=?
           WHERE id=?''', (units, new_status, ctx.now, key)
    )
    ctx.db.execute(
        '''UPDATE wh.balance SET reserved_milli=reserved_milli-?,modified_at=?
           WHERE warehouse_id=? AND sku=?''',
        (units, ctx.now, row['warehouse_id'], row['sku']))
    return ctx.one('SELECT * FROM wh.hold WHERE id=?', (key,))


def draw(ctx, key, count=None, kind='pick', reference=None, lot_id=None):
    row = active(ctx, key)
    rest = remaining(row)
    units = rest if count is None else int(count)
    if units > rest:
        raise BusinessError('发货数量大于预留结余')
    state = 'picked' if units == rest else 'held'
    posting = book.dispatch(
        ctx, row['warehouse_id'], row['sku'], units, kind=kind, ref=reference or row['ref'],
        from_hold=units, lot_id=lot_id
    )
    ctx.db.execute(
        '''UPDATE wh.hold SET used_milli=used_milli+?,status=?,updated_at=?
           WHERE id=?''', (units, state, ctx.now, key))
    changed = ctx.one('SELECT * FROM wh.hold WHERE id=?', (key,))
    changed['movement_id'] = posting
    return changed


def release_for(ctx, reference):
    keys = ctx.rows("SELECT id FROM wh.hold WHERE ref=? AND status='held'", (reference,))
    return [release(ctx, r['id']) for r in keys]


@get('/stock/reservations')
def list_items(ctx):
    sql = '''SELECT r.*,i.name,i.unit,r.qty_milli-r.used_milli AS pending_milli
             FROM wh.hold r JOIN item i USING(sku) WHERE r.warehouse_id=?'''
    values = [site_of(ctx)]
    for k in ('ref', 'channel', 'sku', 'status'):
        if ctx.data.get(k):
            sql += ' AND r.' + k + '=?'
            values.append(ctx.data[k])
    return ctx.page(sql, values, order='r.created_at DESC,r.id DESC')


@post('/stock/reservations')
def reserve(ctx):
    ref, lines = ctx.fields('ref', 'lines')
    wh = site_of(ctx)
    channel = ctx.data.get('channel', 'group')
    expires = ctx.data.get('expires_at')
    if not expires and ctx.data.get('valid_hours'):
        deadline = datetime.fromisoformat(ctx.now) + timedelta(hours=int(ctx.data['valid_hours']))
        expires = deadline.isoformat(timespec='seconds')
    return [create(ctx, wh, i['sku'], i['qty_milli'], channel, ref, expires) for i in lines]


@post('/stock/reservations/<key>/release')
def cancel(ctx, key):
    return release(ctx, key, ctx.data.get('qty_milli'))


@post('/stock/reservations/<key>/pick')
def fulfill(ctx, key):
    return draw(ctx, key, ctx.data.get('qty_milli'), lot_id=ctx.data.get('lot_id'))


@post('/stock/reservations/expire')
def expire(ctx):
    when = ctx.data.get('until', ctx.now)
    held = ctx.rows(
        '''SELECT * FROM wh.hold WHERE warehouse_id=? AND status='held'
           AND expires_at IS NOT NULL AND expires_at<=?''', (site_of(ctx), when))
    return [release(ctx, row['id'], completion='expired') for row in held]


@get('/stock/pick-list')
def instructions(ctx):
    ref, = ctx.fields('ref')
    found = ctx.rows(
        '''SELECT h.id,h.sku,i.name,i.unit,h.qty_milli-h.used_milli-h.released_milli AS units
           FROM wh.hold h JOIN item i USING(sku) WHERE h.ref=? AND h.warehouse_id=?
           AND h.status='held' ORDER BY h.id''',
        (ref, site_of(ctx))
    )
    picks = []
    for line in found:
        options = book.pick_lots(ctx, site_of(ctx), line, line['units'])
        for choice in options:
            picks.append({
                'hold': line['id'], 'sku': line['sku'], 'name': line['name'],
                'unit': line['unit'], 'bin': choice['bin'], 'batch': choice['batch'],
                'expires': choice['expires'], 'lot': choice['id'], 'qty_milli': choice['qty_milli']
            })
    return {'ref': ref, 'warehouse_id': site_of(ctx),
            'picks': sorted(picks, key=lambda p: (p['bin'], p['sku']))}
