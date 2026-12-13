"""仓库验收回单及采购退货。付款依据始终追溯收货批次。"""

from infrastructure.runtime import BusinessError
from infrastructure.transport import get, post
from services.purchasing import ordering
from services.stock import book


def remainder(lines):
    return [
        {'sku': row['sku'], 'position': row['position'], 'qty_milli': row['outstanding_milli']}
        for row in lines if row['outstanding_milli'] > 0
    ]


def prepare(ctx, purchase):
    note = ctx.serial('GR')
    ctx.db.execute(
        '''INSERT INTO goods_note(id,purchase_id,warehouse_id,supplier_id,operator,created_at,
           carrier,waybill,ref) VALUES(?,?,?,?,?,?,?,?,?)''',
        (note, purchase['id'], purchase['warehouse_id'], purchase['supplier_id'],
         ctx.data.get('operator', '验收员'), ctx.now, ctx.data.get('carrier'),
         ctx.data.get('waybill'), ctx.data.get('ref')))
    return note


def receive_line(ctx, parent, note, position, source, line):
    rejected = int(source.get('rejected_milli', 0))
    delivered = book.quantity(line, source['qty_milli'])
    accepted = delivered - rejected
    if accepted < 0 or rejected < 0:
        raise BusinessError('拒收量不可大于到货量')
    if accepted > line['qty_milli'] - line['received_milli']:
        raise BusinessError('本次实收超过采购单剩余数量')
    if rejected and not source.get('reason'):
        raise BusinessError('请在拒收商品行注明原因')
    item_cost = book.as_money(line['cost'], accepted)
    rejection_cost = book.as_money(line['cost'], rejected)
    warehouse = parent['warehouse_id']
    batch = source.get('batch') or '%s-%02d' % (note, position)
    expires = source.get('expires')
    quarantine = source.get('inspection', False)
    condition = 'inspect' if quarantine else 'available'
    movement_id = None
    if accepted:
        movement_id = book.accept(
            ctx, warehouse, line['sku'], accepted, kind='receive', ref=note,
            cost=line['cost'], batch=batch, expires=expires, made=source.get('made'),
            supplier=parent['supplier_id'], grade=source.get('grade', 'A'), status=condition,
            bin_id=source.get('bin')
        )
    ctx.db.execute(
        '''INSERT INTO goods_line(note_id,position,po_index,sku,qty_milli,rejected_milli,
           batch,expires,condition,reason,amount,movement_id) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)''',
        (note, position, line['position'], line['sku'], accepted, rejected, batch,
         expires, condition, source.get('reason'), item_cost, movement_id)
    )
    line['received_milli'] += accepted
    line['rejected_milli'] += rejected
    ctx.db.execute(
        '''UPDATE purchase_line SET received_milli=?,rejected_milli=?
           WHERE purchase_id=? AND position=?''',
        (line['received_milli'], line['rejected_milli'], parent['id'], line['position'])
    )
    return item_cost, rejection_cost


@post('/purchases/<key>/receive')
def receive(ctx, key):
    parent = ordering.header(ctx, key)
    if parent['status'] not in ('ordered', 'partial'):
        raise BusinessError('采购单已结束，无法继续验收', 409)
    source = ordering.line_items(ctx, key)
    lines = ctx.data.get('lines') or remainder(source)
    if not lines:
        raise BusinessError('本单没有待收数量')
    note = prepare(ctx, parent)
    accepted = 0
    returned = 0
    for pos, item in enumerate(lines, 1):
        po_row = ordering.line_for(source, item['sku'], item.get('position'))
        amount, rejection = receive_line(ctx, parent, note, pos, item, po_row)
        accepted += amount
        returned += rejection
    ctx.db.execute(
        'UPDATE goods_note SET accepted_cost=?,rejected_cost=? WHERE id=?',
        (accepted, returned, note))
    done = all(line['received_milli'] == line['qty_milli'] for line in source)
    status = 'received' if done else 'partial'
    ctx.db.execute(
        'UPDATE purchase SET status=?,received_cost=received_cost+?,delivered_at=? WHERE id=?',
        (status, accepted, ctx.now if done else None, key)
    )
    from services.finance import journal
    journal.procurement(ctx, note, parent['supplier_id'], accepted)
    return {**ordering.detail(ctx, key), 'note_id': note}


@get('/receipts')
def goods_notes(ctx):
    sql = '''SELECT n.*,v.name AS supplier_name
             FROM goods_note n JOIN vendor v ON n.supplier_id=v.id WHERE 1=1'''
    values = []
    for key in ('warehouse_id', 'purchase_id', 'supplier_id', 'operator'):
        if ctx.data.get(key):
            sql += ' AND n.' + key + '=?'
            values.append(ctx.data[key])
    if ctx.data.get('q'):
        sql += ' AND (n.id LIKE ? OR n.purchase_id LIKE ? OR n.waybill LIKE ?)'
        values.extend(['%' + ctx.data['q'] + '%'] * 3)
    return ctx.page(sql, values, order='n.created_at DESC,n.id DESC')


@get('/receipts/<key>')
def goods_detail(ctx, key):
    note = ctx.one('SELECT * FROM goods_note WHERE id=?', (key,), missing='入库单不存在')
    note['lines'] = ctx.rows(
        '''SELECT l.*,i.name,i.unit,pl.cost FROM goods_line l JOIN item i USING(sku)
           JOIN purchase_line pl ON pl.purchase_id=? AND pl.position=l.po_index
           WHERE l.note_id=? ORDER BY l.position''', (note['purchase_id'], key)
    )
    note['movements'] = book.changes(ctx, key)
    return note


@post('/purchases/<key>/return')
def return_goods(ctx, key):
    parent = ordering.header(ctx, key)
    sku, count, reason = ctx.fields('sku', 'qty_milli', 'reason')
    row = ordering.line_for(ordering.line_items(ctx, key), sku, ctx.data.get('position'))
    units = book.quantity(row, count)
    if units > row['received_milli'] - row['returned_milli']:
        raise BusinessError('退供应商数量超过原实际收货数量')
    ref = ctx.serial('VC')
    warehouse = parent['warehouse_id']
    lot = ctx.data.get('lot_id')
    if not lot:
        lot = ctx.value(
            '''SELECT l.id FROM wh.lot l JOIN goods_note g ON g.id=l.receipt
               WHERE g.purchase_id=? AND l.sku=? AND l.qty_milli>=? AND l.status='available'
               ORDER BY l.received_at LIMIT 1''', (key, sku, units)
        )
    if not lot:
        raise BusinessError('请核对本次所退进货批次')
    book.dispatch(ctx, warehouse, sku, units, kind='vendor_return', ref=ref,
                  reason=reason, lot_id=lot)
    refund = book.as_money(row['cost'], units)
    ctx.db.execute(
        '''INSERT INTO vendor_claim(id,purchase_id,position,sku,lot_id,supplier_id,warehouse_id,
           reason,qty_milli,amount,created_at,operator,status)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,'open')''',
        (ref, key, row['position'], sku, lot, parent['supplier_id'], warehouse, reason,
         units, refund, ctx.now, ctx.data.get('operator', '收货组'))
    )
    ctx.db.execute(
        '''UPDATE purchase_line SET returned_milli=returned_milli+?
           WHERE purchase_id=? AND position=?''',
        (units, key, row['position'])
    )
    from services.finance import journal
    journal.vendor_credit(ctx, ref, parent['supplier_id'], refund)
    return ctx.one('SELECT * FROM vendor_claim WHERE id=?', (ref,))


@get('/vendor-claims')
def claims(ctx):
    sql = 'SELECT * FROM vendor_claim WHERE 1=1'
    values = []
    for field in ('supplier_id', 'warehouse_id', 'purchase_id', 'status'):
        if ctx.data.get(field):
            sql += ' AND ' + field + '=?'
            values.append(ctx.data[field])
    return ctx.page(sql, values, order='created_at DESC,id DESC')


@post('/vendor-claims/<key>/settle')
def settle(ctx, key):
    method, = ctx.fields('method')
    doc = ctx.one('SELECT * FROM vendor_claim WHERE id=?', (key,), missing='退货单不存在')
    if doc['status'] != 'open':
        raise BusinessError('退货单已经销账')
    if method not in ('rebate', 'cash', 'replace'):
        raise BusinessError('请选择折抵、退现或补货')
    ctx.db.execute(
        "UPDATE vendor_claim SET status='settled',method=?,settled_at=? WHERE id=?",
        (method, ctx.now, key))
    return ctx.one('SELECT * FROM vendor_claim WHERE id=?', (key,))
