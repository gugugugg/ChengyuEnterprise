"""订单工作台。各门店按订单编号合看交易、客户联系记录及履约凭据。"""

from infrastructure.runtime import BusinessError
from infrastructure.transport import get, post
from services.retail import trade


def record(ctx, ticket, action, *, reference=None, value=0, tag=None, description=None, operator=None):
    ctx.db.execute(
        '''INSERT INTO transaction_event(ticket_id,action,store_id,operator,tag,happened,
           value,related_id,description) VALUES(?,?,?,?,?,?,?,?,?)''',
        (ticket, action, ctx.store_id, operator or ctx.data.get('operator', '营业台'),
         tag, ctx.now, value, reference, description)
    )


@get('/orders/<key>/timeline')
def timeline(ctx, key):
    order = trade.get_ticket(ctx, key)
    logs = ctx.rows('SELECT * FROM transaction_event WHERE ticket_id=? ORDER BY seq', (key,))
    if not logs or logs[0]['action'] != 'payment':
        logs.insert(0, {
            'seq': 0, 'ticket_id': key, 'action': 'payment', 'value': order['net'],
            'store_id': order['store_id'], 'operator': order['operator'],
            'happened': order['created_at'], 'description': '收款登记'
        })
    return logs


@get('/orders/<key>/links')
def references(ctx, key):
    ticket = trade.get_ticket(ctx, key)
    refunds = ctx.rows('SELECT * FROM refund WHERE order_id=? ORDER BY created_at', (key,))
    moves = ctx.rows(
        '''SELECT m.* FROM wh.movement m WHERE ref=?
           OR ref IN (SELECT id FROM refund WHERE order_id=?) ORDER BY created_at,id''',
        (key, key)
    )
    journals = ctx.rows(
        '''SELECT * FROM voucher WHERE ref=? OR ref IN (SELECT id FROM refund WHERE order_id=?)
           ORDER BY created_at,id''', (key, key)
    )
    invoices = ctx.rows(
        '''SELECT DISTINCT d.* FROM fp_document d JOIN fp_item i ON i.document_id=d.id
           WHERE i.ticket_id=? ORDER BY d.issued_at''', (key,)
    )
    cases = ctx.rows('SELECT * FROM service_case WHERE order_id=? ORDER BY created_at', (key,))
    changes = ctx.rows('SELECT * FROM receipt_update WHERE ticket_id=? ORDER BY created_at', (key,))
    return {
        'id': ticket['id'], 'refunds': refunds, 'stock': moves, 'vouchers': journals,
        'invoices': invoices, 'cases': cases, 'changes': changes
    }


@post('/orders/<key>/remark')
def remark(ctx, key):
    message, = ctx.fields('message')
    trade.get_ticket(ctx, key)
    record(ctx, key, 'remark', tag=ctx.data.get('tag'), description=message)
    return timeline(ctx, key)


def amendment(ctx, ticket, kind, old, new):
    reason, = ctx.fields('reason')
    doc = ctx.serial('OU')
    ctx.db.execute(
        '''INSERT INTO receipt_update(id,ticket_id,kind,old_value,new_value,reason,operator,created_at)
           VALUES(?,?,?,?,?,?,?,?)''',
        (doc, ticket, kind, old, new, reason, ctx.data.get('operator', '服务台'), ctx.now)
    )
    record(ctx, ticket, 'amendment', reference=doc, tag=kind, description=reason)
    return doc


@post('/orders/<key>/correct-payment')
def correct(ctx, key):
    from services.finance.journal import ensure_open, Voucher, TENDER_ACCOUNTS
    ticket = trade.get_ticket(ctx, key)
    ensure_open(ctx, ticket['business_date'])
    pos, method = ctx.fields('position', 'method')
    pos = int(pos)
    if pos not in range(1, len(ticket['payments']) + 1):
        raise BusinessError('收款序号不在这张小票中')
    if method not in ('cash', 'wallet', 'card'):
        raise BusinessError('请登记现金、银行卡或扫码支付')
    if ticket['refunded'] or ticket['change']:
        raise BusinessError('含找零或已经退货的小票请在交班时单独说明')
    old = ticket['payments'][pos - 1]
    old_method = old['method']
    if old_method not in ('cash', 'wallet', 'card') or method == old_method:
        raise BusinessError('请核对原支付方式')
    form = amendment(ctx, key, 'payment', old_method, method)
    ctx.db.execute(
        'UPDATE tender SET method=?,reference=? WHERE ticket_id=? AND position=?',
        (method, ctx.data.get('reference'), key, pos)
    )
    entry = Voucher('payment-correction', form, '更正收款方式', origin='customer-service')
    entry.line(TENDER_ACCOUNTS[old_method], -old['amount'])
    entry.line(TENDER_ACCOUNTS[method], old['amount'])
    entry.post(ctx)
    return trade.get_ticket(ctx, key)


@get('/orders/<key>/available')
def returnable(ctx, key):
    ticket = trade.get_ticket(ctx, key)
    available = []
    for row in ticket['lines']:
        count = row['qty_milli'] - row['returned_milli']
        paid = row['net'] - row['returned_amount']
        if not count:
            continue
        available.append({
            'position': row['position'], 'sku': row['sku'], 'name': row['name'],
            'unit': row['unit'], 'qty_milli': count, 'net': paid
        })
    return {
        'order_id': key, 'lines': available, 'amount': ticket['net'] - ticket['refunded'],
        'currency': ticket['currency']
    }


@get('/orders/<key>/breakdown')
def breakdown(ctx, key):
    ticket = trade.get_ticket(ctx, key)
    rates = {}
    for item in ticket['lines']:
        bp = item['tax_bp']
        row = rates.setdefault(bp, {'tax_bp': bp, 'net': 0, 'tax': 0, 'ex_tax': 0, 'discount': 0})
        row['net'] += item['net']
        row['tax'] += item['tax']
        row['ex_tax'] += item['ex_tax']
        row['discount'] += item['discount']
    return {
        'order_id': key, 'currency': ticket['currency'],
        'rates': sorted(rates.values(), key=lambda row: row['tax_bp']),
        'total': ticket['net'], 'tax': ticket['tax'], 'discount': ticket['discount']
    }
