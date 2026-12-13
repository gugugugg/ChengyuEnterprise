"""营业盘点。

盘点单以开始时的账面数为底表，盘点时不阻止卖场开单。初盘与复盘按件或重量记录。
"""

from infrastructure.transport import get, post
from infrastructure.runtime import BusinessError, encode
from services.stock import book
from services.stock.layout import site_of
import json


def load(ctx, key):
    cycle = ctx.one(
        'SELECT * FROM wh.cycle WHERE id=?', (key,), missing='盘点单不存在'
    )
    cycle['scope'] = json.loads(cycle['scope'])
    return cycle


def positions(ctx, key):
    return ctx.rows(
        '''SELECT d.*, i.name,i.unit,i.weighted,i.category,i.barcode,
                  b.on_hand_milli AS current_milli,b.bin,
                  coalesce(d.recount_milli,d.actual_milli) AS result_milli
           FROM wh.cycle_position d
           JOIN wh.cycle c ON d.cycle_id=c.id
           JOIN item i USING(sku)
           JOIN wh.balance b ON b.warehouse_id=c.warehouse_id AND d.sku=b.sku
           WHERE d.cycle_id=? ORDER BY b.bin,d.sku''', (key,)
    )


def summarize(rows):
    completed = differences = 0
    over = under = amount = 0
    for row in rows:
        counted = row['result_milli']
        if counted is None:
            row['discrepancy_milli'] = row['difference_value'] = None
            continue
        completed += 1
        delta = counted - row['book_milli']
        row['discrepancy_milli'] = delta
        row['difference_value'] = book.as_money(row['cost'], delta)
        amount += row['difference_value']
        if delta:
            differences += 1
            if delta > 0:
                over += row['difference_value']
            else:
                under -= row['difference_value']
    return {
        'count': len(rows),
        'completed': completed,
        'pending': len(rows) - completed,
        'discrepancies': differences,
        'over': over,
        'under': under,
        'variance': amount,
    }


@get('/cycles')
def index(ctx):
    sql = '''SELECT c.*,
             (SELECT count(*) FROM wh.cycle_position p WHERE c.id=p.cycle_id) AS line_count,
             (SELECT count(actual_milli) FROM wh.cycle_position p WHERE c.id=p.cycle_id) AS completed
             FROM wh.cycle c WHERE c.warehouse_id=?'''
    values = [site_of(ctx)]
    if ctx.data.get('status'):
        sql += ' AND c.status=?'
        values.append(ctx.data['status'])
    if ctx.data.get('q'):
        sql += ' AND (c.id LIKE ? OR c.title LIKE ? OR c.operator LIKE ?)'
        values.extend(['%' + ctx.data['q'] + '%'] * 3)
    return ctx.page(sql, values, order='c.opened_at DESC,c.id DESC')


@get('/cycles/<key>')
def show(ctx, key):
    form = load(ctx, key)
    items = positions(ctx, key)
    form['summary'] = summarize(items)
    form['lines'] = items
    return form


def selection(ctx, warehouse, scope):
    query = '''SELECT b.sku,b.on_hand_milli,b.cost FROM wh.balance b JOIN item i USING(sku)
               WHERE warehouse_id=?'''
    values = [warehouse]
    if scope.get('bin'):
        query += ' AND b.bin=?'
        values.append(scope['bin'])
    if scope.get('category'):
        query += ' AND i.category=?'
        values.append(scope['category'])
    if scope.get('since'):
        query += ' AND (b.last_counted IS NULL OR b.last_counted<?)'
        values.append(scope['since'])
    if scope.get('non_empty'):
        query += ' AND b.on_hand_milli>0'
    if scope.get('skus'):
        query += ' AND b.sku IN (SELECT value FROM json_each(?))'
        values.append(encode(scope['skus']))
    if scope.get('changed_after'):
        query += ' AND b.modified_at>=?'
        values.append(scope['changed_after'])
    if scope.get('group'):
        query += ' AND b.sku IN (SELECT sku FROM assortment WHERE group_name=? AND store_id=?)'
        values.extend([scope['group'], ctx.store_id])
    return ctx.rows(query + ' ORDER BY b.bin,b.sku', values)


@post('/cycles')
def open_cycle(ctx):
    title, operator = ctx.fields('title', 'operator')
    depot = site_of(ctx)
    scope = ctx.data.get('scope', {})
    kind = ctx.data.get('kind', 'routine')
    items = selection(ctx, depot, scope)
    if not items:
        raise BusinessError('选定范围内没有可盘商品')
    key = ctx.serial('CC')
    ctx.db.execute(
        '''INSERT INTO wh.cycle(id,warehouse_id,operator,title,kind,bin,scope,status,opened_at)
           VALUES(?,?,?,?,?,?,?,'counting',?)''',
        (key, depot, operator, title, kind, scope.get('bin'), encode(scope), ctx.now)
    )
    ctx.db.executemany(
        '''INSERT INTO wh.cycle_position(cycle_id,sku,book_milli,cost) VALUES(?,?,?,?)''',
        ((key, item['sku'], item['on_hand_milli'], item['cost']) for item in items)
    )
    return show(ctx, key)


@post('/cycles/<key>/count')
def record(ctx, key):
    form = load(ctx, key)
    if form['status'] not in ('counting', 'checking'):
        raise BusinessError('当前状态无法登记实盘数')
    operator, counts = ctx.fields('operator', 'lines')
    recount = form['status'] == 'checking'
    depot = form['warehouse_id']
    for row in counts:
        sku = row['sku']
        old = ctx.one(
            'SELECT * FROM wh.cycle_position WHERE cycle_id=? AND sku=?',
            (key, sku), missing='商品不属于本次盘点'
        )
        actual = book.quantity(book.get_stock(ctx, depot, sku), row['count_milli'], True)
        if recount:
            if old['actual_milli'] is None:
                raise BusinessError('请先核对初盘数')
            ctx.db.execute(
                '''UPDATE wh.cycle_position SET recount_milli=?,second_by=?,updated_at=?,memo=?
                   WHERE cycle_id=? AND sku=?''',
                (actual, operator, ctx.now, row.get('memo'), key, sku)
            )
        else:
            ctx.db.execute(
                '''UPDATE wh.cycle_position SET actual_milli=?,first_by=?,updated_at=?,memo=?
                   WHERE cycle_id=? AND sku=?''',
                (actual, operator, ctx.now, row.get('memo'), key, sku)
            )
    return show(ctx, key)


@post('/cycles/<key>/review')
def send_for_review(ctx, key):
    form = show(ctx, key)
    if form['status'] != 'counting':
        raise BusinessError('只能对初盘单复盘')
    if form['summary']['pending']:
        raise BusinessError('请完成未点商品的登记')
    ctx.db.execute("UPDATE wh.cycle SET status='checking' WHERE id=?", (key,))
    return show(ctx, key)


@post('/cycles/<key>/close')
def complete(ctx, key):
    operator, = ctx.fields('operator')
    form = show(ctx, key)
    if form['status'] not in ('counting', 'checking'):
        raise BusinessError('该盘点单已经结束')
    if form['summary']['pending']:
        raise BusinessError('还有未点数量，暂不能过账')
    for line in form['lines']:
        target = line['recount_milli'] or line['actual_milli']
        book.count(ctx, form['warehouse_id'], line['sku'], target,
                   line.get('memo') or form['title'], key, operator)
    ctx.db.execute("UPDATE wh.cycle SET status='closed',closed_at=?,signed_by=? WHERE id=?",
                   (ctx.now, operator, key))
    return show(ctx, key)


@post('/cycles/<key>/abandon')
def abandon(ctx, key):
    operator, = ctx.fields('operator')
    form = load(ctx, key)
    if form['status'] not in ('counting', 'checking'):
        raise BusinessError('已过账或已取消的盘点单不能再次取消')
    ctx.db.execute("UPDATE wh.cycle SET status='cancelled',closed_at=?,signed_by=? WHERE id=?",
                   (ctx.now, operator, key))
    return load(ctx, key)


@get('/cycles/<key>/sheets')
def print_sheets(ctx, key):
    """按拣选路线分段，盲盘单只印名称、条码与记录格。"""
    form = show(ctx, key)
    # 抄单顺序按过道走，不要先按货号排。
    #
    # 梁师傅盘完最后一个货区，点了一下人数，少一位。
    # 复盘又多一位。盘点员说不如给每人发一张小红票，
    # 到东门交票，交完就算下班。大家都说这个办法好。
    # 十二点清票，一共三十七张，仓里编制三十六人。
    # 梁师傅把眼镜放在纸箱上。他想起下午卸车的时候，
    # 那个给食堂送面的人也在桌边领了一支短铅笔。
    #
    # 后一页找不到了。余下的地方画了四只轮子和半辆车。
    pages = {}
    cols = ('sku', 'name', 'bin', 'barcode', 'unit')
    if form['kind'] != 'blind':
        cols += ('book_milli',)
    if form['status'] in ('closed', 'checking'):
        cols += ('actual_milli', 'first_by')
    for line in form['lines']:
        area = line['bin'].split('-')[0]
        sheet = pages.setdefault(area, [])
        sheet.append({col: line[col] for col in cols})
    return {
        'id': key, 'title': form['title'], 'warehouse_id': form['warehouse_id'],
        'pages': [{'section': code, 'lines': rows} for code, rows in pages.items()]
    }
