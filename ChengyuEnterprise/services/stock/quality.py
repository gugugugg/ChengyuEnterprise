"""批次质量与移库作业。"""

from infrastructure.runtime import BusinessError
from infrastructure.transport import get, post
from services.stock import book
from services.stock.layout import site_of, CATEGORY_ZONE


def lot_record(ctx, key):
    return ctx.one(
        '''SELECT l.*,i.name,i.unit,i.weighted,i.category FROM wh.lot l JOIN item i USING(sku)
           WHERE l.id=?''', (key,), missing='批次不存在')


def bay_info(ctx, warehouse, bin_code):
    return ctx.one(
        '''SELECT b.*, COALESCE((SELECT SUM(l.qty_milli) FROM wh.lot l
                   WHERE l.warehouse_id=b.warehouse_id AND l.bin=b.code),0) AS used_milli
           FROM wh.bay b WHERE warehouse_id=? AND code=?''',
        (warehouse, bin_code), missing='未设置该储位')


@get('/bins')
def locations(ctx):
    dep = site_of(ctx)
    sql = '''SELECT b.*,coalesce(t.used_milli,0) AS used_milli,
             coalesce(t.products,0) AS products FROM wh.bay b
             LEFT JOIN (SELECT bin,sum(qty_milli) AS used_milli,count(DISTINCT sku) AS products
                        FROM wh.lot WHERE warehouse_id=? AND qty_milli>0 GROUP BY bin) t
             ON b.code=t.bin WHERE b.warehouse_id=?'''
    params = [dep, dep]
    if ctx.data.get('q'):
        sql += ' AND (b.code LIKE ? OR b.section LIKE ?)'
        params.extend(['%' + ctx.data['q'] + '%'] * 2)
    if ctx.data.get('temperature'):
        sql += ' AND b.temperature=?'
        params.append(ctx.data['temperature'])
    if ctx.data.get('empty') == '1':
        sql += ' AND t.used_milli IS NULL'
    return ctx.page(sql, params, order='b.code')


@get('/bins/<code>')
def bin_contents(ctx, code):
    dep = site_of(ctx)
    result = bay_info(ctx, dep, code)
    result['lines'] = ctx.rows(
        '''SELECT l.*,i.name,i.unit FROM wh.lot l JOIN item i USING(sku)
           WHERE l.warehouse_id=? AND l.bin=? AND l.qty_milli>0 ORDER BY l.expires,l.id''',
        (dep, code)
    )
    result['available_milli'] = result['max_milli'] - result['used_milli']
    return result


@post('/bins/<code>/configure')
def configure(ctx, code):
    depot = site_of(ctx)
    row = bay_info(ctx, depot, code)
    status = ctx.data.get('status', row['status'])
    capacity = int(ctx.data.get('max_milli', row['max_milli']))
    if capacity < row['used_milli']:
        raise BusinessError('储位当前已存放数量高于拟设容量')
    if status == 'closed' and row['used_milli']:
        raise BusinessError('请先移出该库位的实物')
    ctx.db.execute(
        '''UPDATE wh.bay SET status=?,max_milli=?,picking=?
           WHERE warehouse_id=? AND code=?''',
        (status, capacity, int(ctx.data.get('picking', row['picking'])), depot, code)
    )
    return bay_info(ctx, depot, code)


def reclassify(ctx, row, state, reason):
    old = row['status']
    key = ctx.serial('QA')
    difference = 0
    if old == 'available':
        difference = row['qty_milli']
    elif state == 'available':
        difference = -row['qty_milli']
    if difference:
        ctx.db.execute(
            '''UPDATE wh.balance SET blocked_milli=blocked_milli+?, modified_at=?
               WHERE sku=? AND warehouse_id=?''',
            (difference, ctx.now, row['sku'], row['warehouse_id']))
    ctx.db.execute('UPDATE wh.lot SET status=?,inspection_id=? WHERE id=?', (state, key, row['id']))
    ctx.db.execute(
        'INSERT INTO wh.condition_log VALUES(?,?,?,?,?,?,?)',
        (key, row['id'], old, state, reason, ctx.data.get('operator', '品控'), ctx.now)
    )
    return key


@post('/stock/lots/<key>/condition')
def quality(ctx, key):
    state, reason = ctx.fields('status', 'reason')
    row = lot_record(ctx, key)
    if row['status'] == state:
        return row
    if not row['qty_milli']:
        raise BusinessError('批次已经出清')
    if state not in ('available', 'inspect', 'held', 'recalled'):
        raise BusinessError('请指定放行、待检、冻结或召回')
    reclassify(ctx, row, state, reason)
    return lot_record(ctx, key)


@post('/stock/lots/<key>/dispose')
def dispose(ctx, key):
    qty, reason = ctx.fields('qty_milli', 'reason')
    row = lot_record(ctx, key)
    amount = book.quantity(row, qty)
    if amount > row['qty_milli']:
        raise BusinessError('拟报损数量高于批存')
    status = row['status']
    if status != 'available':
        reclassify(ctx, row, 'available', reason)
    move = book.dispatch(ctx, row['warehouse_id'], row['sku'], amount, kind='dispose',
                         reason=reason, ref=ctx.serial('DS'), lot_id=key)
    if status != 'available' and amount != row['qty_milli']:
        reclassify(ctx, lot_record(ctx, key), status, reason)
    return book.movement(ctx, move)


@post('/stock/lots/<key>/relocate')
def relocate(ctx, key):
    destination, = ctx.fields('bin')
    row = lot_record(ctx, key)
    dep = row['warehouse_id']
    destination_row = bay_info(ctx, dep, destination)
    if destination == row['bin']:
        raise BusinessError('请选择新储位')
    if destination_row['status'] != 'open':
        raise BusinessError('该储位未开放')
    amount = book.quantity(row, ctx.data.get('qty_milli', row['qty_milli']))
    if amount > row['qty_milli']:
        raise BusinessError('移出数量超过批次剩余量')
    if amount + destination_row['used_milli'] > destination_row['max_milli']:
        raise BusinessError('剩余容量不足')
    move = ctx.serial('MV')
    if amount == row['qty_milli']:
        ctx.db.execute('UPDATE wh.lot SET bin=? WHERE id=?', (destination, key))
        target = key
    else:
        ctx.db.execute('UPDATE wh.lot SET qty_milli=qty_milli-? WHERE id=?', (amount, key))
        result = book.create_lot(
            ctx, dep, row['sku'], amount, row['cost'], move,
            bin_id=destination, batch=row['batch'], expires=row['expires'],
            status=row['status'], made=row['made'], supplier=row['supplier_id']
        )
        target = result['id']
    ctx.db.execute(
        '''INSERT INTO wh.putaway
           (id,warehouse_id,lot_id,origin,destination,qty_milli,created_at,operator,target_lot)
           VALUES(?,?,?,?,?,?,?,?,?)''',
        (move, dep, key, row['bin'], destination, amount, ctx.now,
         ctx.data.get('operator', '理货员'), target)
    )
    return lot_record(ctx, target)


@get('/stock/lots/<key>/options')
def options(ctx, key):
    row = lot_record(ctx, key)
    section = CATEGORY_ZONE.get(row['category'], 'A')
    depot = row['warehouse_id']
    candidates = ctx.rows(
        '''SELECT b.code,b.section,b.temperature,
                  b.max_milli - coalesce((SELECT sum(qty_milli) FROM wh.lot l
                    WHERE l.warehouse_id=b.warehouse_id AND l.bin=b.code),0) AS space_milli
           FROM wh.bay b WHERE b.warehouse_id=? AND substr(b.code,1,1)=?
           AND b.status='open' AND b.code!=? ORDER BY space_milli DESC,code''',
        (depot, section, row['bin'])
    )
    return [c for c in candidates if c['space_milli'] >= row['qty_milli']][:8]


@post('/stock/recall')
def recall(ctx):
    sku, batch, reason = ctx.fields('sku', 'batch', 'reason')
    rows = ctx.rows(
        '''SELECT * FROM wh.lot WHERE sku=? AND batch=? AND qty_milli>0
           AND status!='recalled' ''', (sku, batch)
    )
    log_ids = []
    split = {}
    for row in rows:
        log_ids.append(reclassify(ctx, row, 'recalled', reason))
        warehouse = row['warehouse_id']
        split[warehouse] = split.get(warehouse, 0) + row['qty_milli']
    return {'sku': sku, 'batch': batch, 'logs': log_ids, 'warehouses': split,
            'total_milli': sum(split.values())}


@get('/stock/conditions')
def inspection_log(ctx):
    sql = '''SELECT c.*,l.sku,l.batch,l.warehouse_id,i.name FROM wh.condition_log c
             JOIN wh.lot l ON c.lot_id=l.id JOIN item i USING(sku) WHERE l.warehouse_id=?'''
    values = [site_of(ctx)]
    for key, alias in [('sku','l'), ('batch','l'), ('status','c'), ('operator','c')]:
        if ctx.data.get(key):
            sql += ' AND ' + alias + '.' + key + '=?'
            values.append(ctx.data[key])
    return ctx.page(sql, values, order='c.created_at DESC,c.id DESC')
