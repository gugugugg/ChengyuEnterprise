"""库存账。除了首次开仓，实物变化都要写入流水和批次明细。

进货、卖场、逆向物流和调拨共享计量单位。分摊成本只到最小货币单位。
"""

import datetime as dt
from decimal import Decimal, ROUND_HALF_UP
from infrastructure.runtime import BusinessError
from services.stock.layout import site_of


class Insufficient(BusinessError):
    def __init__(self, item, requested, available):
        msg = '%s 库存不足，需 %g%s，可用 %g%s' % (
            item['name'], requested / 1000, item['unit'],
            available / 1000, item['unit']
        )
        super().__init__(msg, 409)


def as_money(price, qty_milli):
    return int((Decimal(price) * qty_milli / 1000).quantize(1, rounding=ROUND_HALF_UP))


def blend(original, on_hand, incoming, accepted):
    amount = on_hand + accepted
    if amount <= 0:
        return incoming
    return (original * on_hand + incoming * accepted + amount // 2) // amount


def get_stock(ctx, warehouse, sku):
    return ctx.one(
        '''SELECT b.*,i.name,i.unit,i.weighted,i.shelf_days,i.active,i.sale_pack,
                  i.category,b.on_hand_milli-b.reserved_milli-b.blocked_milli AS available_milli
           FROM wh.balance b JOIN item i USING(sku) WHERE b.warehouse_id=? AND b.sku=?''',
        (warehouse, sku), missing='该货号尚未开仓'
    )


def available(ctx, warehouse, sku):
    return ctx.value(
        '''SELECT on_hand_milli-reserved_milli-blocked_milli FROM wh.balance
           WHERE warehouse_id=? AND sku=?''', (warehouse, sku), 0
    )


def quantity(item, value, allow_zero=False):
    n = int(value)
    if n < 0 or (n == 0 and not allow_zero):
        raise BusinessError('请填写实际作业数量')
    if not item['weighted'] and n % 1000:
        raise BusinessError(item['name'] + ' 请按整件操作')
    return n


def ledger(ctx, warehouse, sku, kind, delta, balance, ref, parts, cost, reason, operator):
    key = ctx.serial('MW')
    labels = ','.join(dict.fromkeys(x['batch'] for x in parts if x['batch']))
    ctx.db.execute(
        '''INSERT INTO wh.movement(id,warehouse_id,sku,kind,delta_milli,balance_milli,
           cost,ref,batch,reason,operator,created_at)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?)''',
        (key, warehouse, sku, kind, delta, balance, cost, ref, labels,
         reason, operator or ctx.data.get('operator', '账务员'), ctx.now)
    )
    ctx.db.executemany(
        '''INSERT INTO wh.trace(movement_id,position,lot_id,batch,bin,cost,qty_milli,expires)
           VALUES(?,?,?,?,?,?,?,?)''',
        ((key, pos, part['id'], part['batch'], part['bin'], part['cost'], part['qty_milli'],
          part['expires']) for pos, part in enumerate(parts, 1))
    )
    return key


def create_lot(ctx, warehouse, sku, count, cost, ref, *, bin_id, batch=None,
               expires=None, status='available', supplier=None, made=None, grade='A'):
    key = ctx.serial('B')
    row = {
        'id': key,
        'warehouse_id': warehouse,
        'sku': sku,
        'batch': batch or key,
        'qty_milli': count,
        'start_milli': count,
        'bin': bin_id,
        'expires': expires,
        'status': status,
        'received_at': ctx.now,
        'receipt': ref,
        'cost': int(cost),
        'made': made,
        'supplier_id': supplier,
        'grade': grade,
    }
    ctx.db.execute(
        '''INSERT INTO wh.lot(id,warehouse_id,sku,batch,qty_milli,start_milli,
                               bin,expires,status,received_at,receipt,cost,made,supplier_id,grade)
           VALUES(:id,:warehouse_id,:sku,:batch,:qty_milli,:start_milli,
                  :bin,:expires,:status,:received_at,:receipt,:cost,:made,:supplier_id,:grade)''',
        row
    )
    return row


def accept(ctx, warehouse, sku, amount, *, kind, ref, cost=None, batch=None, expires=None,
           reason='', operator=None, supplier=None, made=None, grade='A', status='available',
           bin_id=None):
    item = get_stock(ctx, warehouse, sku)
    n = quantity(item, amount)
    current_cost = item['cost']
    net_cost = int(cost) if cost is not None else current_cost
    if not expires and item['shelf_days']:
        manufactured = dt.date.fromisoformat(made or ctx.today)
        expires = (manufactured + dt.timedelta(days=item['shelf_days'])).isoformat()
    where = bin_id or item['bin']
    if status != 'available' and not bin_id:
        where = 'R01-01' if kind == 'return' else 'Q01-01'
    row = create_lot(
        ctx, warehouse, sku, n, net_cost, ref, batch=batch,
        expires=expires, status=status, bin_id=where, made=made,
        supplier=supplier, grade=grade
    )
    value = blend(current_cost, item['on_hand_milli'], net_cost, n)
    blocked = 0 if status == 'available' else n
    new = item['on_hand_milli'] + n
    ctx.db.execute(
        '''UPDATE wh.balance SET on_hand_milli=?,blocked_milli=blocked_milli+?,
           cost=?,modified_at=? WHERE warehouse_id=? AND sku=?''',
        (new, blocked, value, ctx.now, warehouse, sku)
    )
    return ledger(ctx, warehouse, sku, kind, n, new, ref, [row], net_cost, reason, operator)


def choices(ctx, warehouse, sku, lot_id=None, batch=None):
    sql = '''SELECT id, batch, cost, bin, qty_milli, expires, received_at
             FROM wh.lot WHERE warehouse_id=? AND sku=? AND qty_milli>0 AND status='available' '''
    args = [warehouse, sku]
    if lot_id:
        sql += ' AND id=?'
        args.append(lot_id)
    if batch:
        sql += ' AND batch=?'
        args.append(batch)
    sql += ' ORDER BY expires,received_at,id'
    return ctx.rows(sql, args)


def pick_lots(ctx, warehouse, item, amount, lot_id=None, batch=None):
    remaining = amount
    selected = []
    for row in choices(ctx, warehouse, item['sku'], lot_id, batch):
        quantity_picked = min(remaining, row['qty_milli'])
        row['qty_milli'] = quantity_picked
        selected.append(row)
        remaining -= quantity_picked
        if not remaining:
            break
    if remaining:
        raise Insufficient(item, amount, amount - remaining)
    return selected


def dispatch(ctx, warehouse, sku, amount, *, kind, ref, reason='', operator=None,
             lot_id=None, batch=None, from_hold=0):
    item = get_stock(ctx, warehouse, sku)
    n = quantity(item, amount)
    free = item['available_milli'] + from_hold
    if free < n:
        raise Insufficient(item, n, free)
    parts = pick_lots(ctx, warehouse, item, n, lot_id, batch)
    new = item['on_hand_milli'] - n
    ctx.db.executemany(
        'UPDATE wh.lot SET qty_milli=qty_milli-? WHERE id=?',
        [(p['qty_milli'], p['id']) for p in parts]
    )
    ctx.db.execute(
        '''UPDATE wh.balance SET on_hand_milli=?,reserved_milli=reserved_milli-?,
           modified_at=? WHERE warehouse_id=? AND sku=?''',
        (new, from_hold, ctx.now, warehouse, sku)
    )
    return ledger(ctx, warehouse, sku, kind, -n, new, ref, parts, item['cost'], reason, operator)


def count(ctx, warehouse, sku, actual, reason, reference, operator=''):
    item = get_stock(ctx, warehouse, sku)
    n = quantity(item, actual, allow_zero=True)
    variance = n - item['on_hand_milli']
    if variance < 0:
        key = dispatch(ctx, warehouse, sku, -variance, kind='count', reason=reason,
                       ref=reference, operator=operator)
    elif variance:
        key = accept(ctx, warehouse, sku, variance, kind='count', reason=reason,
                     ref=reference, operator=operator)
    else:
        key = ledger(ctx, warehouse, sku, 'count', 0, n, reference, [],
                     item['cost'], reason, operator)
    ctx.db.execute(
        'UPDATE wh.balance SET last_counted=? WHERE warehouse_id=? AND sku=?',
        (ctx.now, warehouse, sku)
    )
    return key


def for_ticket(ctx, ticket):
    key = ticket['id']
    depot = ctx.store['warehouse_id']
    for row in ticket['lines']:
        dispatch(ctx, depot, row['sku'], row['qty_milli'], kind='sale', ref=key,
                 operator=ticket['operator'])


def movement(ctx, key):
    row = ctx.one(
        '''SELECT m.*,i.name,i.unit FROM wh.movement m JOIN item i USING(sku)
           WHERE m.id=?''', (key,), missing='库存流水号未找到')
    row['lots'] = ctx.rows('SELECT * FROM wh.trace WHERE movement_id=? ORDER BY position', (key,))
    return row


def changes(ctx, reference):
    return [movement(ctx, row[0]) for row in ctx.db.execute(
        'SELECT id FROM wh.movement WHERE ref=? ORDER BY created_at,id', (reference,))]
