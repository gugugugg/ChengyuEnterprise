"""支付机构对账单和到款登记。以渠道、门店和结算批次作为核对范围。"""

from infrastructure.runtime import BusinessError
from infrastructure.transport import get, post
from services.finance import journal
from services.finance.accounts import TENDER_ACCOUNTS


@get('/finance/statements')
def index(ctx):
    sql = 'SELECT * FROM bank_statement WHERE store_id=?'
    args = [ctx.store_id]
    for field in ('method', 'status', 'batch'):
        if ctx.data.get(field):
            sql += ' AND ' + field + '=?'
            args.append(ctx.data[field])
    return ctx.page(sql, args, order='created_at DESC,id DESC')


def header(ctx, key):
    return ctx.one('SELECT * FROM bank_statement WHERE id=?', (key,), missing='渠道对账单号不存在')


def payment_candidates(ctx, method, start, end):
    return ctx.rows(
        '''SELECT t.id AS order_id,t.created_at,t.currency,p.amount,p.reference,t.business_date
           FROM ticket t JOIN tender p ON p.ticket_id=t.id WHERE t.store_id=? AND
           p.method=? AND t.business_date BETWEEN ? AND ? ORDER BY t.created_at,t.id''',
        (ctx.store_id, method, start, end)
    )


@get('/finance/channel')
def receipts(ctx):
    method = ctx.data.get('method', 'card')
    start = ctx.data.get('from', ctx.today)
    end = ctx.data.get('to', ctx.today)
    payments = payment_candidates(ctx, method, start, end)
    refunds = ctx.rows(
        '''SELECT r.id AS refund_id,r.order_id,r.created_at,r.currency,p.amount,p.reference
           FROM refund r JOIN refund_channel p ON p.refund_id=r.id WHERE r.store_id=?
           AND p.method=? AND r.business_date BETWEEN ? AND ? ORDER BY r.created_at,r.id''',
        (ctx.store_id, method, start, end))
    return {
        'method': method, 'from': start, 'to': end,
        'payments': payments, 'refunds': refunds,
        'net': sum(p['amount'] for p in payments) - sum(r['amount'] for r in refunds)
    }


@post('/finance/statements')
def load(ctx):
    channel, rows, batch = ctx.fields('method', 'lines', 'batch')
    if channel not in ('card', 'wallet', 'platform'):
        raise BusinessError('请指定需要清算的银行卡、扫码或平台渠道')
    start = ctx.data.get('from', ctx.today)
    until = ctx.data.get('to', start)
    duplicate = ctx.one(
        '''SELECT id FROM bank_statement WHERE method=? AND store_id=? AND batch=?
           AND status!='void' ''', (channel, ctx.store_id, batch)
    )
    if duplicate:
        raise BusinessError('该渠道批次已装入 ' + duplicate['id'], 409)
    key = ctx.serial('RC')
    ctx.db.execute(
        '''INSERT INTO bank_statement(id,store_id,method,currency,start_date,end_date,
           batch,source,status,created_at,operator) VALUES(?,?,?,?,?,?,?,?,'loaded',?,?)''',
        (key, ctx.store_id, channel, ctx.store['currency'], start, until,
         batch, ctx.data.get('source', '银行回单'), ctx.now, ctx.data.get('operator', '结算员'))
    )
    for i, source in enumerate(rows, 1):
        ctx.db.execute(
            '''INSERT INTO bank_line(statement_id,position,reference,order_id,amount,fee,
               settled_at,match_type) VALUES(?,?,?,?,?,?,?,'unmatched')''',
            (key, i, source.get('reference'), source.get('order_id'), int(source['amount']),
             int(source.get('fee', 0)), source.get('settled_at', until))
        )
    return detail(ctx, key)


@get('/finance/statements/<key>')
def detail(ctx, key):
    row = header(ctx, key)
    lines = ctx.rows('SELECT * FROM bank_line WHERE statement_id=? ORDER BY position', (key,))
    row['lines'] = lines
    row['amount'] = sum(line['amount'] for line in lines)
    row['fees'] = sum(line['fee'] for line in lines)
    row['received'] = row['amount'] - row['fees']
    row['pending'] = sum(
        line['match_type'] not in ('matched', 'accepted') for line in lines
    )
    row['variance'] = sum(line['variance'] or 0 for line in lines)
    return row


def assign(row, by_number, by_ref):
    if row['order_id']:
        return by_number.get(row['order_id'])
    if row['reference']:
        return by_ref.get(row['reference'])
    return None


@post('/finance/statements/<key>/match')
def match(ctx, key):
    account = detail(ctx, key)
    if account['status'] not in ('loaded', 'review'):
        raise BusinessError('对账批次已经结束')
    candidates = payment_candidates(
        ctx, account['method'], account['start_date'], account['end_date']
    )
    by_number = {r['order_id']: r for r in candidates}
    by_ref = {r['reference']: r for r in candidates if r['reference']}
    for row in account['lines']:
        record = assign(row, by_number, by_ref)
        if not record:
            ctx.db.execute(
                '''UPDATE bank_line SET match_type='unmatched' WHERE statement_id=? AND position=?''',
                (key, row['position'])
            )
            continue
        gap = row['amount'] - record['amount']
        ctx.db.execute(
            '''UPDATE bank_line SET matched_ticket=?,expected=?,variance=?,match_type=?
               WHERE statement_id=? AND position=?''',
            (record['order_id'], record['amount'], gap, 'difference' if gap else 'matched',
             key, row['position'])
        )
    ctx.db.execute("UPDATE bank_statement SET status='review' WHERE id=?", (key,))
    return detail(ctx, key)


@post('/finance/statements/<key>/resolve')
def resolve(ctx, key):
    pos, reason = ctx.fields('position', 'reason')
    current = header(ctx, key)
    if current['status'] != 'review':
        raise BusinessError('请先完成自动匹配')
    ctx.db.execute(
        '''UPDATE bank_line SET match_type='accepted',reason=? WHERE statement_id=? AND position=?''',
        (reason, key, pos))
    return detail(ctx, key)


@post('/finance/statements/<key>/confirm')
def settle(ctx, key):
    document = detail(ctx, key)
    if document['status'] != 'review' or document['pending']:
        raise BusinessError('请处理未确认的对账差异')
    journal.ensure_open(ctx, ctx.today)
    receipt = journal.Voucher('bank', key, '渠道清算到账', origin='settlement')
    receipt.line('1002', document['received'], '实际到账')
    receipt.line('6603', document['fees'], '手续费')
    receipt.line(TENDER_ACCOUNTS[document['method']], -document['amount'], '在途款结清')
    voucher = receipt.post(ctx)
    ctx.db.execute("UPDATE bank_statement SET status='settled' WHERE id=?", (key,))
    return {**detail(ctx, key), 'voucher': voucher}


@post('/finance/statements/<key>/cancel')
def cancel(ctx, key):
    account = header(ctx, key)
    if account['status'] == 'settled':
        raise BusinessError('该批次已经结清')
    ctx.db.execute("UPDATE bank_statement SET status='void' WHERE id=?", (key,))
    return detail(ctx, key)
