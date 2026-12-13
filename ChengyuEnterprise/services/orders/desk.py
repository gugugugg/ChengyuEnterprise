"""顾客服务台。受理、复核、履约和回访分别留存经办人。"""

from datetime import datetime, timedelta
from infrastructure.runtime import BusinessError
from infrastructure.transport import get, post
from services.orders import history, returns
from services.retail import counter, trade

CLASS = {
    'return': ('退货', 24),
    'exchange': ('换货', 24),
    'missing': ('短少', 8),
    'quality': ('质量', 12),
    'price': ('价签', 4),
    'delivery': ('配送', 8),
    'complaint': ('意见', 48),
}


def event(ctx, key, state, action, message):
    operator = ctx.data.get('operator', '服务台')
    ctx.db.execute(
        '''INSERT INTO case_event(id,case_id,status,action,operator,message,created_at)
           VALUES(?,?,?,?,?,?,?)''',
        (ctx.serial('CSL'), key, state, action, operator, message, ctx.now)
    )
    ctx.db.execute('UPDATE service_case SET status=?,updated_at=? WHERE id=?',
                   (state, ctx.now, key))


def case(ctx, key, allowed=()):
    form = ctx.one('SELECT * FROM service_case WHERE id=?', (key,), missing='服务单不存在')
    if allowed and form['status'] not in allowed:
        raise BusinessError('当前处理状态不支持此操作', 409)
    return form


@get('/cases')
def list_cases(ctx):
    sql = 'SELECT * FROM service_case WHERE 1=1'
    params = []
    for field in ('store_id', 'status', 'kind', 'assigned', 'order_id', 'source'):
        if ctx.data.get(field):
            sql += ' AND ' + field + '=?'
            params.append(ctx.data[field])
    if ctx.data.get('overdue') == '1':
        sql += " AND due_at<? AND status!='closed'"
        params.append(ctx.now)
    if ctx.data.get('q'):
        sql += ' AND (id LIKE ? OR customer LIKE ? OR contact LIKE ? OR order_id LIKE ?)'
        params.extend(['%' + ctx.data['q'] + '%'] * 4)
    return ctx.page(sql, params, order='updated_at DESC,id DESC')


@get('/cases/<key>')
def detail(ctx, key):
    row = case(ctx, key)
    row['lines'] = ctx.rows(
        '''SELECT s.*,i.name,i.unit FROM service_line s JOIN item i USING(sku)
           WHERE case_id=? ORDER BY position''', (key,))
    row['events'] = ctx.rows('SELECT * FROM case_event WHERE case_id=? ORDER BY created_at,id', (key,))
    row['overdue'] = row['status'] != 'closed' and row['due_at'] < ctx.now
    row['category'] = CLASS[row['kind']][0]
    return row


@post('/cases')
def register(ctx):
    kind, reason = ctx.fields('kind', 'reason')
    if kind not in CLASS:
        raise BusinessError('请选择服务类型')
    key = ctx.serial('CS')
    ticket = ctx.data.get('order_id')
    source = ctx.data.get('source', 'counter')
    if ticket:
        trade.get_ticket(ctx, ticket)
    elif kind in ('return', 'exchange'):
        raise BusinessError('退换货工单需要关联原销售单号')
    customer = ctx.data.get('customer', '到店顾客')
    due = datetime.fromisoformat(ctx.now) + timedelta(hours=CLASS[kind][1])
    ctx.db.execute(
        '''INSERT INTO service_case(id,store_id,order_id,customer,contact,kind,
           reason,status,assigned,created_at,updated_at,due_at,source)
           VALUES(?,?,?,?,?,?,?,'open',?,?,?,?,?)''',
        (key, ctx.store_id, ticket, customer, ctx.data.get('contact'), kind, reason,
         ctx.data.get('assigned'), ctx.now, ctx.now, due.isoformat(timespec='seconds'), source)
    )
    rows = ctx.data.get('lines', [])
    if ticket and rows:
        projected = returns.prepare(ctx, ticket, {'lines': rows})
        for index, line in enumerate(projected['lines'], 1):
            ctx.db.execute(
                '''INSERT INTO service_line(case_id,position,sku,original_position,
                   qty_milli,condition,requested) VALUES(?,?,?,?,?,?,?)''',
                (key, index, line['sku'], line['original_position'], line['qty_milli'],
                 line['kind'], line['amount'])
            )
    event(ctx, key, 'open', 'register', reason)
    if ticket:
        history.record(ctx, ticket, 'service', reference=key, tag=kind, description=reason)
    return detail(ctx, key)


@post('/cases/<key>/assign')
def assign(ctx, key):
    case(ctx, key, ('open', 'assigned', 'waiting'))
    employee, = ctx.fields('assigned')
    ctx.db.execute('UPDATE service_case SET assigned=? WHERE id=?', (employee, key))
    event(ctx, key, 'assigned', 'assign', '移交 ' + employee)
    return detail(ctx, key)


@post('/cases/<key>/contact')
def reply(ctx, key):
    row = case(ctx, key, ('open', 'assigned', 'waiting', 'resolved'))
    message, = ctx.fields('message')
    wait = bool(ctx.data.get('wait_for_customer', False))
    state = 'waiting' if wait else row['status']
    event(ctx, key, state, 'contact', message)
    return detail(ctx, key)


@post('/cases/<key>/resolve')
def resolve(ctx, key):
    case(ctx, key, ('open', 'assigned', 'waiting'))
    outcome, = ctx.fields('resolution')
    ctx.db.execute('UPDATE service_case SET resolution=? WHERE id=?', (outcome, key))
    event(ctx, key, 'resolved', 'resolve', outcome)
    return detail(ctx, key)


@post('/cases/<key>/close')
def close(ctx, key):
    case(ctx, key, ('resolved',))
    event(ctx, key, 'closed', 'close', ctx.data.get('feedback', '已回访'))
    return detail(ctx, key)


@post('/cases/<key>/reopen')
def reopen(ctx, key):
    case(ctx, key, ('resolved', 'closed'))
    reason, = ctx.fields('reason')
    event(ctx, key, 'open', 'reopen', reason)
    return detail(ctx, key)


@post('/cases/<key>/refund')
def refund_case(ctx, key):
    row = case(ctx, key, ('open', 'assigned', 'waiting'))
    if row['refund_id']:
        raise BusinessError('本服务单已有退款凭据', 409)
    lines = ctx.rows(
        '''SELECT sku,original_position AS position,qty_milli FROM service_line
           WHERE case_id=? ORDER BY position''', (key,)
    )
    if not row['order_id'] or not lines:
        raise BusinessError('请关联商品和原单')
    result = returns.process(ctx, row['order_id'], {
        'lines': lines, 'reason': row['reason'], 'service_id': key,
        'method': ctx.data.get('method'), 'operator': ctx.data.get('operator', row['assigned']),
    })
    message = '已退货 ' + result['id']
    ctx.db.execute(
        'UPDATE service_case SET refund_id=?,resolution=? WHERE id=?',
        (result['id'], message, key))
    event(ctx, key, 'resolved', 'refund', message)
    return detail(ctx, key)


@get('/service/aging')
def aging(ctx):
    groups = ctx.rows(
        '''SELECT kind,assigned,COUNT(*) AS total,
           SUM(CASE WHEN due_at<? THEN 1 ELSE 0 END) AS over,
           SUM(CASE WHEN status='waiting' THEN 1 ELSE 0 END) AS waiting
           FROM service_case WHERE store_id=? AND status NOT IN ('resolved','closed')
           GROUP BY kind,assigned ORDER BY over DESC,total DESC''',
        (ctx.now, ctx.store_id))
    return {
        'store_id': ctx.store_id,
        'workload': groups,
        'total': sum(i['total'] for i in groups),
        'overdue': sum(i['over'] for i in groups),
    }


def exchange_quote(ctx, key, source):
    back, new = ctx.fields('lines', 'replacement')
    old = returns.prepare(ctx, key, source)
    prior = ctx.data
    try:
        ctx.data = {'lines': new, 'store_id': ctx.store_id, 'member_id': old['member_id']}
        fresh = trade.quote(ctx)
    finally:
        ctx.data = prior
    return {
        'refund': old, 'replacement': fresh, 'returned': old['amount'],
        'charged': fresh['net'], 'difference': fresh['net'] - old['amount'],
        'currency': old['currency']
    }


@post('/orders/<key>/exchange-quote')
def quote(ctx, key):
    return exchange_quote(ctx, key, ctx.data)


@post('/orders/<key>/exchange')
def exchange(ctx, key):
    counter.require_shift(ctx)
    args = ctx.data
    terms = exchange_quote(ctx, key, args)
    channel = args.get('method', 'cash')
    refund = returns.process(ctx, key, {**args, 'method': channel})
    try:
        ctx.data = {
            'lines': args['replacement'], 'store_id': ctx.store_id,
            'member_id': refund['member_id'], 'operator': refund['operator'],
            'payments': [{'method': channel, 'amount': terms['charged']}]
        }
        fresh = trade.sell(ctx)
    finally:
        ctx.data = args
    doc = ctx.serial('EX')
    ctx.db.execute(
        '''INSERT INTO exchange_order(id,store_id,original_id,refund_id,replacement_id,
           returned,charged,difference,method,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)''',
        (doc, ctx.store_id, key, refund['id'], fresh['id'], refund['amount'], fresh['net'],
         fresh['net'] - refund['amount'], channel, ctx.now))
    history.record(ctx, key, 'exchange', reference=fresh['id'], value=terms['difference'])
    if args.get('service_id'):
        ctx.db.execute(
            '''UPDATE service_case SET refund_id=?,replacement_id=?,resolution=?
               WHERE id=?''', (refund['id'], fresh['id'], '完成换货', args['service_id']))
        event(ctx, args['service_id'], 'resolved', 'exchange', doc)
    return ctx.one('SELECT * FROM exchange_order WHERE id=?', (doc,))


@get('/exchanges')
def exchange_list(ctx):
    sql = 'SELECT * FROM exchange_order WHERE store_id=?'
    params = [ctx.store_id]
    if ctx.data.get('order_id'):
        sql += ' AND (original_id=? OR replacement_id=?)'
        params += [ctx.data['order_id'], ctx.data['order_id']]
    return ctx.page(sql, params, order='created_at DESC,id DESC')
