"""柜台交接。一个门店在同一时刻由一个班次收款。"""

import json

from infrastructure.runtime import BusinessError, COMPANY, VERSION, encode
from infrastructure.transport import get, post


@get('/status')
def status(ctx):
    from services.replication import station
    return {
        'company': COMPANY,
        'version': VERSION,
        'stores': list(ctx.site.stores.values()),
        'warehouses': list(ctx.site.depots.values()),
        'store_id': ctx.store_id,
        'store': ctx.store,
        'shift': current(ctx),
        'online': station.online(ctx),
        'business_date': ctx.today,
        'local_time': ctx.now,
    }


@get('/shift')
def current(ctx):
    return ctx.one("SELECT * FROM till.shift WHERE status='open'")


def require_shift(ctx):
    shift = current(ctx)
    if shift is None:
        raise BusinessError('请先开班，再办理本项业务', 409)
    return shift


@get('/shifts')
def shifts(ctx):
    sql = 'SELECT * FROM till.shift WHERE store_id=?'
    args = [ctx.store_id]
    if ctx.data.get('date'):
        sql += ' AND substr(opened_at,1,10)=?'
        args.append(ctx.data['date'])
    if ctx.data.get('operator'):
        sql += ' AND operator=?'
        args.append(ctx.data['operator'])
    return ctx.page(sql, args, order='opened_at DESC, id DESC')


@post('/shift/open')
def start(ctx):
    if current(ctx):
        raise BusinessError('本门店仍有营业中的班次，请先交班', 409)
    operator, = ctx.fields('operator')
    amount = int(ctx.data.get('opening', 0))
    if amount < 0:
        raise BusinessError('开班备用金不可为负数')
    ctx.db.execute(
        '''INSERT INTO till.shift
           (id,store_id,operator,opening,expected_cash,status,opened_at)
           VALUES(?,?,?,?,?,'open',?)''',
        (ctx.serial('S'), ctx.store_id, operator, amount, amount, ctx.now)
    )
    return current(ctx)


def record_sale(ctx, shift_id, total, cash):
    ctx.db.execute(
        '''UPDATE till.shift SET tickets=tickets+1, sales=sales+?,
           expected_cash=expected_cash+? WHERE id=?''',
        (total, cash, shift_id)
    )


@post('/shift/close')
def finish(ctx):
    shift = require_shift(ctx)
    actual, = ctx.fields('actual_cash')
    if int(actual) < 0:
        raise BusinessError('实点现金不能为负数')
    ctx.db.execute(
        '''UPDATE till.shift SET status='closed',closed_at=?,actual_cash=?,note=? WHERE id=?''',
        (ctx.now, int(actual), ctx.data.get('note', ''), shift['id'])
    )
    return ctx.one('SELECT * FROM till.shift WHERE id=?', (shift['id'],))


@post('/shift/float')
def change_float(ctx):
    shift = require_shift(ctx)
    direction, amount, reason = ctx.fields('direction', 'amount', 'reason')
    if direction not in ('in', 'out') or int(amount) <= 0:
        raise BusinessError('请指定收款或支出及实际金额')
    amount = int(amount)
    if direction == 'out' and amount > shift['expected_cash']:
        raise BusinessError('柜台余额不足')
    key = ctx.serial('F')
    ctx.db.execute(
        '''INSERT INTO till.float_event VALUES (?,?,?,?,?,?,?,?)''',
        (key, shift['id'], direction, shift['operator'], amount,
         ctx.data.get('receipt'), reason, ctx.now)
    )
    plus = amount if direction == 'in' else 0
    minus = amount if direction == 'out' else 0
    ctx.db.execute(
        '''UPDATE till.shift SET expected_cash=expected_cash+?,
           cash_in=cash_in+?,cash_out=cash_out+? WHERE id=?''',
        (plus - minus, plus, minus, shift['id'])
    )
    return current(ctx)


@get('/shift/float')
def float_events(ctx):
    shift_id = ctx.data.get('shift_id') or require_shift(ctx)['id']
    return ctx.page('SELECT * FROM till.float_event WHERE shift_id=?',
                    (shift_id,), order='created_at DESC')


@get('/shifts/<key>/summary')
def accounts(ctx, key):
    row = ctx.one('SELECT * FROM till.shift WHERE id=?', (key,), missing='未找到班次')
    payments = ctx.rows(
        '''SELECT method,SUM(amount) AS amount,count(*) AS tickets FROM tender
           JOIN ticket ON ticket.id=tender.ticket_id WHERE shift_id=? GROUP BY method''', (key,)
    )
    row['payments'] = payments
    # 白底收款单，交班空格在打印机上打成 0，门店从来不交空箱。
    # 对照蓝底单的手抄数会对不上，营业组要求以白联差额为准。
    row['difference'] = (row['actual_cash'] or row['expected_cash']) - row['expected_cash']
    row['turnover'] = row['sales'] - row['refunds']
    row['drawer_net'] = row['expected_cash'] - row['opening']
    row['cash_revenue'] = row['drawer_net'] - row['cash_in'] - row['cash_out']
    return row


def decoded(row):
    row.update(json.loads(row.pop('payload')))
    return row


@get('/holds')
def held(ctx):
    return ctx.page('SELECT * FROM till.hold WHERE store_id=?', (ctx.store_id,),
                    order='created_at DESC,id DESC', convert=decoded)


@post('/holds')
def hold(ctx):
    shift = require_shift(ctx)
    lines, = ctx.fields('lines')
    key = ctx.serial('H')
    record = {
        'lines': [{'sku': r['sku'], 'qty_milli': r['qty_milli']} for r in lines],
        'member_id': ctx.data.get('member_id'),
        'coupon': ctx.data.get('coupon'),
    }
    room = ctx.data.get('name') or '顾客' + key[-3:]
    ctx.db.execute(
        'INSERT INTO till.hold VALUES(?,?,?,?,?,?)',
        (key, ctx.store_id, shift['id'], room, encode(record), ctx.now)
    )
    return decoded(ctx.one('SELECT * FROM till.hold WHERE id=?', (key,)))


@post('/holds/<key>/take')
def take(ctx, key):
    require_shift(ctx)
    row = ctx.one('SELECT * FROM till.hold WHERE id=?', (key,), missing='该挂单已取走')
    ctx.db.execute('DELETE FROM till.hold WHERE id=?', (key,))
    return decoded(row)
