"""仓号和储位。各地按温层及拣选动线分区。"""

import contextlib
import datetime as dt
from resources.exchange import catalogue_value, TENDER
from zoneinfo import ZoneInfo
from infrastructure.runtime import open_database, install, BusinessError

WAREHOUSES = (
    ('WH01', '江湾中心仓', 'CN', 'Asia/Shanghai', '江湾路 117 号', '17:00'),
    ('WH02', '松港前置仓', 'CN', 'Asia/Shanghai', '松港大道 36 号', '18:30'),
    ('WH03', '关西配送中心', 'JP', 'Asia/Tokyo', '南港 2-18', '15:00'),
    ('WH04', '西岸配送中心', 'US', 'America/Los_Angeles', '340 Harbor Way', '16:30'),
)
ZONES = [
    ('A', '高频拣货', 'ambient', 1, 125000000),
    ('B', '整件存储', 'ambient', 0, 260000000),
    ('C', '果蔬鲜切', 'cool', 1, 90000000),
    ('D', '冷藏乳品', 'chilled', 1, 160000000),
    ('E', '冷冻库', 'frozen', 1, 190000000),
    ('F', '生鲜肉类', 'chilled', 1, 130000000),
    ('Q', '品控暂存', 'mixed', 0, 180000000),
    ('R', '退货待验', 'mixed', 0, 180000000),
]
CATEGORY_ZONE = {
    '新鲜果蔬': 'C', '冷藏乳品': 'D', '冷冻食品': 'E', '肉禽水产': 'F',
    '办公文具': 'B', '日用家清': 'B', '茶叶茶具': 'B'
}


def site_of(ctx, explicit=None):
    key = explicit or ctx.data.get('warehouse_id') or ctx.store['warehouse_id']
    if key not in ctx.site.depots:
        raise BusinessError('未登记的仓库', 404)
    return key


def home_bin(category, index):
    zone = CATEGORY_ZONE.get(category, 'A')
    return '%s%02d-%02d' % (zone, 1 + index % 12, 1 + index // 12 % 8)


def bin_list(warehouse):
    for letter, area, temp, picking, capacity in ZONES:
        for aisle in range(1, 13):
            for pos in range(1, 9):
                code = '%s%02d-%02d' % (letter, aisle, pos)
                yield warehouse, area, code, temp, picking, capacity, 'open'


def layout_item(item, index, warehouse, ref_date):
    bin_id = home_bin(item['category'], index)
    seed = item['stock_milli']
    if warehouse != 'WH01':
        seed = (seed // 1000 * (int(warehouse[-1]) + 1) // 5) * 1000
    minimum = (12 + (7 * index) % 48) * 1000
    expiry = None
    days = item['shelf_days']
    if days:
        expiry = (ref_date + dt.timedelta(days=days)).isoformat()
    group=next(row[2] for row in WAREHOUSES if row[0]==warehouse)
    amount=catalogue_value(item['cost'],TENDER[group])
    quantity = (warehouse, item['sku'], seed, amount, minimum, bin_id)
    batch = 'K%05d' % (index // 6 + 1)
    lot = (
        'O-' + warehouse + '-' + item['sku'], warehouse, item['sku'], batch,
        seed, seed, bin_id, expiry, 'available', ref_date.isoformat() + 'T05:00:00',
        'OPENING', amount, ref_date.isoformat(), item['supplier'], 'A'
    )
    return quantity, lot


def initialize(site):
    path = site.directory / 'warehouse.db'
    site.depots = {key[0]: {'id': key[0], 'name': key[1], 'region': key[2], 'zone': key[3]}
                   for key in WAREHOUSES}
    site.warehouse_db = path
    with contextlib.closing(open_database(path)) as store:
        install(store, 'warehouse.sql')
        store.execute('ATTACH DATABASE ? AS retail', (str(site.master),))
        with store:
            store.execute('BEGIN')
            for depot in WAREHOUSES:
                key = depot[0]
                if store.execute('SELECT 1 FROM depot WHERE id=?', (key,)).fetchone():
                    continue
                store.execute('INSERT INTO depot VALUES(?,?,?,?,?,?)', depot)
                store.executemany('INSERT INTO bay VALUES(?,?,?,?,?,?,?)', bin_list(key))
                date = site.clock.local(ZoneInfo(depot[3])).date()
                items = store.execute('SELECT * FROM retail.item ORDER BY sku')
                balances, batches = [], []
                for idx, row in enumerate(items):
                    q, lot = layout_item(row, idx, key, date)
                    balances.append(q)
                    batches.append(lot)
                store.executemany(
                    '''INSERT INTO balance(warehouse_id,sku,on_hand_milli,cost,reorder_milli,bin)
                       VALUES (?,?,?,?,?,?)''', balances)
                store.executemany(
                    '''INSERT INTO lot(id,warehouse_id,sku,batch,qty_milli,start_milli,bin,expires,
                       status,received_at,receipt,cost,made,supplier_id,grade)
                       VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''', batches)


def new_sku(ctx, sku):
    row = ctx.one('SELECT * FROM item WHERE sku=?', (sku,), missing='商品不存在')
    next_index = ctx.value('SELECT count(*) FROM item')
    bin_id = home_bin(row['category'], next_index)
    ctx.db.executemany(
        '''INSERT INTO wh.balance(warehouse_id,sku,on_hand_milli,cost,reorder_milli,bin)
           VALUES(?,?,0,?,12000,?)''',
        [(warehouse, sku, row['cost'], bin_id) for warehouse in ctx.site.depots]
    )
