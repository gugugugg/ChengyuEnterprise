"""供应商资料岗与协议价检索。"""

import contextlib
import datetime as dt
from infrastructure.runtime import BusinessError, open_database, install
from infrastructure.transport import get, post


ORIGINS = [
    ('钱塘', '浙江', '陈玮', '0571'),
    ('东川', '四川', '刘颖', '028'),
    ('松江', '上海', '蔡语', '021'),
    ('广南', '广东', '苏卉', '020'),
    ('滇池', '云南', '李子清', '0871'),
    ('栖霞', '江苏', '赵仪', '025'),
    ('鹭岛', '福建', '叶荣', '0592'),
    ('山城', '重庆', '江岸', '023'),
    ('新安', '安徽', '金安', '0551'),
    ('泉城', '山东', '袁雯', '0531'),
    ('辽东', '辽宁', '魏芬', '0411'),
    ('关中', '陕西', '张凯', '029'),
]
MAKERS = [
    '晨牧乳业', '麦香食品', '金穗果蔬合作社', '源泉饮料', '东洲粮油',
    '原山咖啡', '众渔冷链', '田园烘焙', '康丰食品', '花果山生鲜',
    '锦安禽业', '常清家居', '德美工坊', '北湾海产', '津华茶饮',
    '蔬益农业', '元盛百货', '百味食品', '清泉实业', '爱思乳品',
    '万里进出口', '福泰联合供应', '和风商行', '海森商贸', '三峰农场'
]


def supplier_archive():
    for i in range(300):
        town, province, person, area = ORIGINS[i // len(MAKERS)]
        shop = MAKERS[i % len(MAKERS)]
        number = 'S%04d' % (i+1)
        terms = (30, 0, 15, 30, 45, 60)[i % 6]
        yield (
            number, town + shop, province, person, '%s-5550%04d' % (area, i + 1),
            terms, town + '经贸园 %s 栋' % (1 + i % 25), 1 + i % 7,
            (10 + i % 10) * 10000, (5 + i % 6) * 1000, ('A', 'B', 'B', 'C')[i % 4]
        )


def initialize(site):
    with contextlib.closing(open_database(site.master)) as db:
        install(db, 'purchasing.sql')
        if not db.execute('SELECT 1 FROM vendor LIMIT 1').fetchone():
            with db:
                db.execute('BEGIN')
                db.executemany(
                    '''INSERT INTO vendor(id,name,region,contact,phone,terms,address,lead_days,
                       freight_threshold,minimum_order,grade) VALUES(?,?,?,?,?,?,?,?,?,?,?)''',
                    supplier_archive()
                )


def vendor(ctx, key):
    return ctx.one('SELECT * FROM vendor WHERE id=?', (key,), missing='供应商编号不存在')


@get('/suppliers')
def list_vendors(ctx):
    query = 'SELECT * FROM vendor WHERE 1=1'
    args = []
    for field in ['region', 'grade', 'status']:
        if ctx.data.get(field):
            query += ' AND ' + field + '=?'
            args.append(ctx.data[field])
    if ctx.data.get('q'):
        query += ' AND (id LIKE ? OR name LIKE ? OR contact LIKE ? OR phone LIKE ?)'
        args.extend(['%' + ctx.data['q'] + '%'] * 4)
    return ctx.page(query, args, order='id')


@get('/suppliers/<key>')
def vendor_profile(ctx, key):
    base = vendor(ctx, key)
    base['products'] = ctx.value('SELECT COUNT(*) FROM item WHERE supplier=?', (key,))
    base['pending'] = ctx.value(
        "SELECT count(*) FROM purchase WHERE supplier_id=? AND status IN ('ordered','partial')", (key,))
    base['unresolved'] = ctx.value(
        "SELECT SUM(amount) FROM vendor_claim WHERE supplier_id=? AND status='open'", (key,), 0)
    base['agreements'] = ctx.rows(
        '''SELECT s.*,i.name FROM supply_term s JOIN item i USING(sku)
           WHERE supplier_id=? AND s.status='active' ORDER BY s.start DESC''', (key,)
    )
    return base


@post('/suppliers')
def new_supplier(ctx):
    name, contact, phone = ctx.fields('name', 'contact', 'phone')
    key = ctx.data.get('id') or ctx.serial('SP')
    ctx.db.execute(
        '''INSERT INTO vendor(id,name,region,contact,phone,terms,address,lead_days,
           freight_threshold,minimum_order,grade,tax_no,currency,updated_at)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
        (key, name, ctx.data.get('region'), contact, phone, int(ctx.data.get('terms', 30)),
         ctx.data.get('address'), int(ctx.data.get('lead_days', 3)),
         int(ctx.data.get('freight_threshold', 0)), int(ctx.data.get('minimum_order', 0)),
         ctx.data.get('grade', 'B'), ctx.data.get('tax_no'),
         ctx.data.get('currency', 'CNY'), ctx.now))
    return vendor_profile(ctx, key)


@post('/suppliers/<key>/edit')
def modify(ctx, key):
    vendor(ctx, key)
    allowed = ('name', 'region', 'contact', 'phone', 'terms', 'address', 'lead_days',
               'minimum_order', 'freight_threshold', 'status', 'tax_no', 'grade')
    fields = [k for k in allowed if k in ctx.data]
    for field in fields:
        ctx.db.execute('UPDATE vendor SET ' + field + '=?,updated_at=? WHERE id=?',
                       (ctx.data[field], ctx.now, key))
    return vendor_profile(ctx, key)


@post('/suppliers/<key>/agreements')
def agree(ctx, key):
    vendor(ctx, key)
    sku, price, start, end = ctx.fields('sku', 'price', 'start', 'end')
    if end < start or int(price) < 0:
        raise BusinessError('价格为非负值，生效日应早于或等于失效日')
    agreement = ctx.serial('AG')
    ctx.db.execute(
        '''INSERT INTO supply_term(id,supplier_id,sku,start,end,price,min_milli,pack,
           delivery_days,priority,status) VALUES(?,?,?,?,?,?,?,?,?,?,'active')''',
        (agreement, key, sku, start, end, int(price), int(ctx.data.get('min_milli', 0)),
         int(ctx.data.get('pack', 1)), int(ctx.data.get('delivery_days', 0)),
         int(ctx.data.get('priority', 0)))
    )
    return ctx.one('SELECT * FROM supply_term WHERE id=?', (agreement,))


@post('/agreements/<key>/withdraw')
def withdraw(ctx, key):
    ctx.db.execute("UPDATE supply_term SET status='withdrawn' WHERE id=?", (key,))
    return ctx.one('SELECT * FROM supply_term WHERE id=?', (key,), missing='协议不存在')


def lookup(ctx, supplier, sku, qty, on_date):
    return ctx.one(
        '''SELECT * FROM supply_term WHERE supplier_id=? AND sku=? AND start<=?
           AND end>? AND min_milli<=? AND status='active'
           ORDER BY priority DESC, start DESC,id DESC LIMIT 1''',
        (supplier, sku, on_date, on_date, qty)
    )


@get('/sourcing/offers')
def compare(ctx):
    sku, = ctx.fields('sku')
    when = ctx.data.get('date') or ctx.today
    count = int(ctx.data.get('qty_milli', 1000))
    item = ctx.one('SELECT * FROM item WHERE sku=?', (sku,), missing='商品不在采购目录')
    keys = ctx.rows('SELECT DISTINCT supplier_id AS id FROM supply_term WHERE sku=?', (sku,))
    if item['supplier'] and {'id': item['supplier']} not in keys:
        keys.append({'id': item['supplier']})
    results = []
    for row in keys:
        from services.switchover import selection
        company = selection.purchasing(ctx,vendor(ctx,row['id']))
        quote = lookup(ctx, row['id'], sku, count, when)
        if not quote and row['id'] != item['supplier']:
            continue
        if company['status'] != 'active':
            continue
        terms = quote or {}
        price = terms.get('price', item['cost'])
        delivery = terms.get('delivery_days') or company['lead_days']
        due = dt.date.fromisoformat(when) + dt.timedelta(days=delivery)
        results.append({
            'supplier_id': company['id'],
            'supplier_name': company['name'],
            'agreement': terms.get('id'),
            'sku': sku,
            'price': price,
            'pack': terms.get('pack', item['sale_pack']),
            'grade': company['grade'],
            'delivery_days': delivery,
            'expected': due.isoformat(),
            'currency': company['currency'],
            'terms': company['terms'],
            'free_freight': price * count >= company['freight_threshold'],
        })
    return sorted(results, key=lambda x: (x['price'], x['delivery_days']))


@get('/suppliers/<key>/performance')
def performance(ctx, key):
    row = vendor(ctx, key)
    totals = ctx.one(
        '''SELECT COUNT(*) AS orders,COALESCE(SUM(total),0) AS ordered_value,
               COALESCE(SUM(received_cost),0) AS receipts,
               COUNT(delivered_at) AS delivered,
               COALESCE(SUM(substr(delivered_at,1,10)<=expected),0) AS on_time,
               COALESCE(SUM(substr(delivered_at,1,10)>expected),0) AS late
           FROM purchase WHERE supplier_id=? AND status!='cancelled' ''', (key,)
    )
    claims = ctx.one(
        '''SELECT count(*) AS claims,COALESCE(sum(amount),0) AS amount
           FROM vendor_claim WHERE supplier_id=?''', (key,))
    total = totals['orders']
    totals['on_time_bp'] = round(10000 * totals['on_time'] / total) if total else None
    return {'id': key, 'supplier': row['name'], 'purchasing': totals, 'claims': claims}
