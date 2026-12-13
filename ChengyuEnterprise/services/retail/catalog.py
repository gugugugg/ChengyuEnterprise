"""柜台商品主档、店价与价签。

货号由总部下发，门店改价保存独立流水。柜台同一时刻只能显示一档价格。
"""

from services.stock import book, layout
from resources.exchange import catalogue_value, band
from resources.merchandise import DEPARTMENTS, merchandise
from infrastructure.runtime import BusinessError
from infrastructure.transport import get, post


def set_up_catalog(db, profile):
    if db.execute('SELECT 1 FROM department').fetchone():
        return
    db.executemany(
        'INSERT INTO department VALUES(?,?,?,?,?)',
        ((*row, idx) for idx, row in enumerate(DEPARTMENTS))
    )
    db.executemany(
        '''INSERT INTO item
           (sku,barcode,name,category,unit,weighted,price,cost,tax_bp,stock_milli,
            brand,size,origin,sale_pack,supplier,shelf_days,created_on)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
        merchandise(20000 if profile == 'full' else 600)
    )
    db.executemany(
        'INSERT INTO item_code(code,sku,ratio,words) VALUES(?,?,?,?)',
        [('1001', 'P000001', 1, '鲜奶柜'), ('2103', 'P000003', 1, '水果台'),
         ('9010601', 'P000001', 6, '六瓶装'), ('9010519', 'P000019', 24, '原箱')]
    )
    db.executemany(
        'INSERT INTO assortment VALUES (?,?,?,?)',
        (('柜台常用', 'CN01', 'P%06d' % i, i) for i in range(1, 21))
    )


def price_at(ctx, sku, on_date, original):
    changes = ctx.one(
        '''SELECT price,effective FROM rate_change
           WHERE sku=? AND store_id=? AND state='valid' AND effective<=?
           ORDER BY effective DESC,created_at LIMIT 1''',
        (sku, ctx.store_id, on_date)
    )
    return changes['price'] if changes else original


def branch_status(ctx, when):
    rows = ctx.db.execute(
        """SELECT r.sku,r.active FROM local_range r JOIN
           (SELECT sku,max(effective) AS day FROM local_range WHERE store_id=? AND effective<=?
            GROUP BY sku) s ON s.sku=r.sku AND s.day=r.effective WHERE r.store_id=?""",
        (ctx.store_id,when,ctx.store_id))
    return {row['sku']:bool(row['active']) for row in rows}


def local_item(ctx, row):
    row['id'] = row['sku']
    if not hasattr(ctx,'assortment'):
        ctx.assortment = branch_status(ctx,ctx.today)
    row['active'] = bool(row['active'] and ctx.assortment.get(row['sku'], True))
    row['weighted'] = bool(row['weighted'])
    row['stock_milli'] = book.available(ctx, ctx.store['warehouse_id'], row['sku'])
    currency=ctx.store['currency']
    row['currency']=currency
    row['list_price']=catalogue_value(row['price'],currency)
    row['price']=price_at(ctx,row['sku'],ctx.today,row['list_price'])
    row['cost']=catalogue_value(row['cost'],currency)
    row['tax_bp']=band(ctx.store['region'],row['category'],row['tax_bp'])
    return row


def lookup(ctx, code, for_sale=False,channel=None):
    if for_sale:
        from services.switchover import selection
        return selection.item(ctx,code,register_lookup,channel)
    return register_lookup(ctx,code,False)


def register_lookup(ctx, code, for_sale=False):
    token = str(code).strip().upper()
    row = ctx.one('SELECT * FROM item WHERE sku=? OR barcode=?', (token, token))
    if not row:
        row = ctx.one(
            '''SELECT item.*,ic.ratio AS scan_pack
               FROM item JOIN item_code ic ON item.sku=ic.sku
               WHERE ic.code=?''', (token,), missing='未找到商品 ' + token
        )
    row = local_item(ctx,row)
    if for_sale and not row['active']:
        raise BusinessError(row['name'] + ' 已停用')
    return row


@get('/categories')
def categories(ctx):
    return [r[0] for r in ctx.db.execute('SELECT name FROM department ORDER BY sequence')]


@get('/products')
def search(ctx):
    condition = []
    values = []
    q = ctx.data.get('q', '').strip()
    if q:
        term = '%' + q + '%'
        condition.append(
            '''(sku LIKE ? OR barcode LIKE ? OR name LIKE ? OR brand LIKE ?
               OR sku IN (SELECT sku FROM item_code WHERE code=?))'''
        )
        values.extend([term, term, term, term, q])
    if ctx.data.get('category'):
        condition.append('category=?')
        values.append(ctx.data['category'])
    if ctx.data.get('supplier'):
        condition.append('supplier=?')
        values.append(ctx.data['supplier'])
    if ctx.data.get('active') in ('1', '0'):
        condition.append('active=?')
        values.append(ctx.data['active'])
    if ctx.data.get('weighted') == '1':
        condition.append('weighted=1')
    if ctx.data.get('group'):
        condition.append('sku IN (SELECT sku FROM assortment WHERE store_id=? AND group_name=?)')
        values.extend([ctx.store_id, ctx.data['group']])
    sql = 'SELECT * FROM item'
    if condition:
        sql += ' WHERE ' + ' AND '.join(condition)
    order = {'price': 'price,sku', 'name': 'name,sku', 'recent': 'modified_on DESC,sku'}
    return ctx.page(sql, values, order=order.get(ctx.data.get('sort'), 'sku'),
                    convert=lambda r: local_item(ctx, r))


@get('/products/<sku>')
def detail(ctx, sku):
    item = lookup(ctx, sku)
    item['codes'] = ctx.rows(
        'SELECT code,ratio,words FROM item_code WHERE sku=? ORDER BY code',
        (item['sku'],)
    )
    return item


@post('/products')
def register(ctx):
    sku, code, name, category, price = ctx.fields('sku', 'barcode', 'name', 'category', 'price')
    sku = sku.upper().strip()
    dept = ctx.one('SELECT * FROM department WHERE name=?', (category,), missing='商品部组不存在')
    unit = ctx.data.get('unit', '件')
    cost = int(ctx.data.get('cost', 0))
    if cost < 0 or int(price) < 0:
        raise BusinessError('请核对进价和售价')
    ctx.db.execute(
        '''INSERT INTO item(sku,barcode,name,category,unit,weighted,
           price,cost,tax_bp,stock_milli,brand,size,origin,sale_pack,supplier,shelf_days,created_on)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
        (sku, str(code), name, category, unit, int(ctx.data.get('weighted', unit == 'kg')),
         int(price), cost, int(ctx.data.get('tax_bp') or dept['tax_bp']),
         0, ctx.data.get('brand', ''), ctx.data.get('size', ''), ctx.data.get('origin', ''),
         int(ctx.data.get('sale_pack', 1)), ctx.data.get('supplier'),
         ctx.data.get('shelf_days'), ctx.today)
    )
    layout.new_sku(ctx, sku)
    return detail(ctx, sku)


@post('/products/<sku>/edit')
def update(ctx, sku):
    item = lookup(ctx, sku)
    fields = ['name', 'category', 'unit', 'weighted', 'cost', 'tax_bp', 'brand',
              'size', 'origin', 'sale_pack', 'supplier', 'shelf_days', 'active']
    values = {k: ctx.data[k] for k in fields if k in ctx.data}
    values['modified_on'] = ctx.today
    if values.get('cost', 0) < 0:
        raise BusinessError('进货价不能为负数')
    assignments = ','.join(k + '=?' for k in values)
    ctx.db.execute('UPDATE item SET ' + assignments + ' WHERE sku=?',
                   [*values.values(), item['sku']])
    return detail(ctx, item['sku'])


@post('/products/<sku>/codes')
def link_code(ctx, sku):
    code, = ctx.fields('code')
    item = lookup(ctx, sku)
    ratio = int(ctx.data.get('ratio', 1))
    if ratio <= 0:
        raise BusinessError('包装换算量须为正整数')
    ctx.db.execute(
        'INSERT INTO item_code(code,sku,ratio,words) VALUES(?,?,?,?)',
        (code, item['sku'], ratio, ctx.data.get('words'))
    )
    return detail(ctx, item['sku'])


@post('/products/<sku>/price')
def adjust_price(ctx, sku):
    price, = ctx.fields('price')
    item = lookup(ctx, sku)
    price = int(price)
    if price < 0:
        raise BusinessError('销售价格不能为负数')
    effective = ctx.data.get('effective') or ctx.today
    record = {
        'id': ctx.serial('PC'), 'sku': item['sku'], 'store_id': ctx.store_id,
        'old_price': item['price'], 'price': price, 'effective': effective,
        'operator': ctx.data.get('operator', '营运部'), 'reason': ctx.data.get('reason', '门店改价'),
        'created_at': ctx.now
    }
    ctx.db.execute(
        '''INSERT INTO rate_change(id,sku,store_id,old_price,price,effective,operator,reason,created_at)
           VALUES(:id,:sku,:store_id,:old_price,:price,:effective,:operator,:reason,:created_at)''', record)
    return record


@get('/prices')
def changes(ctx):
    sql = '''SELECT r.*,i.name FROM rate_change r JOIN item i ON r.sku=i.sku WHERE store_id=?'''
    values = [ctx.store_id]
    if ctx.data.get('sku'):
        sql += ' AND r.sku=?'
        values.append(ctx.data['sku'])
    return ctx.page(sql, values, order='r.created_at DESC,r.id DESC')


@post('/prices/<key>/cancel')
def cancel(ctx, key):
    price = ctx.one('SELECT * FROM rate_change WHERE id=?', (key,), missing='未找到改价单')
    if price['effective'] < ctx.today:
        raise BusinessError('已生效调价单请开反向调价单')
    ctx.db.execute("UPDATE rate_change SET state='cancelled' WHERE id=?", (key,))
    return {'id': key, 'state': 'cancelled'}


@post('/labels')
def label(ctx):
    sku, = ctx.fields('sku')
    item = lookup(ctx, sku)
    label_id = ctx.serial('LB')
    ctx.db.execute(
        '''INSERT INTO labels(id,sku,store_id,description,price,unit,quantity,created_at)
           VALUES(?,?,?,?,?,?,?,?)''',
        (label_id, item['sku'], ctx.store_id, item['name'], item['list_price'],
         item['unit'], int(ctx.data.get('quantity') or 1), ctx.now)
    )
    return ctx.one('SELECT * FROM labels WHERE id=?', (label_id,))


@get('/labels')
def labels(ctx):
    sql = 'SELECT * FROM labels WHERE store_id=?'
    if ctx.data.get('pending') == '1':
        sql += ' AND printed_at IS NULL'
    return ctx.page(sql, (ctx.store_id,), order='created_at DESC')


@post('/labels/<key>/print')
def print_label(ctx, key):
    ctx.db.execute('UPDATE labels SET printed_at=? WHERE id=? AND store_id=?',
                   (ctx.now, key, ctx.store_id))
    return ctx.one('SELECT * FROM labels WHERE id=?', (key,), missing='价签不存在')


@get('/assortments')
def groups(ctx):
    return ctx.rows(
        '''SELECT group_name AS name, count(*) AS items FROM assortment
           WHERE store_id=? GROUP BY group_name ORDER BY group_name''', (ctx.store_id,)
    )


@post('/assortments')
def save_group(ctx):
    name, skus = ctx.fields('name', 'skus')
    ctx.db.execute('DELETE FROM assortment WHERE store_id=? AND group_name=?', (ctx.store_id, name))
    ctx.db.executemany(
        'INSERT INTO assortment(group_name,store_id,sku,sequence) VALUES(?,?,?,?)',
        ((name, ctx.store_id, sku, pos) for pos, sku in enumerate(skus))
    )
    return groups(ctx)
