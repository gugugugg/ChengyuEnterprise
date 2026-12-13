"""营业期汇总、试算与结账。"""

from calendar import monthrange
import datetime as dt
from infrastructure.runtime import BusinessError
from infrastructure.transport import get, post


def bounds(raw, period):
    if period == 'day':
        day = dt.date.fromisoformat(raw)
        return day.isoformat(), day.isoformat(), day.isoformat()
    if period != 'month':
        raise BusinessError('仅支持日结和月结')
    first = dt.date.fromisoformat(raw[:7] + '-01')
    last = first.replace(day=monthrange(first.year, first.month)[1])
    return first.isoformat()[:7], first.isoformat(), last.isoformat()


def turnover(ctx, store, start, end):
    args = (store, start, end)
    pay = ctx.one(
        '''SELECT COUNT(*) AS tickets,coalesce(SUM(net),0) AS sales,
                  coalesce(SUM(tax),0) AS tax,coalesce(SUM(discount),0) AS discount
           FROM ticket WHERE store_id=? AND business_date BETWEEN ? AND ?''', args)
    back = ctx.one(
        '''SELECT COUNT(*) AS refund_count,coalesce(SUM(amount),0) AS refunds,
                  coalesce(SUM(tax),0) AS refund_tax
           FROM refund WHERE store_id=? AND business_date BETWEEN ? AND ?''', args)
    cost = ctx.value(
        '''SELECT sum(j.debit-j.credit) FROM journal j JOIN voucher v ON j.voucher_id=v.id
           WHERE v.store_id=? AND v.business_date BETWEEN ? AND ? AND j.account='6401'
           AND v.status IN ('posted','reversed')''', args, 0)
    return {
        'tickets': pay['tickets'],
        'refund_count': back['refund_count'],
        'sales': pay['sales'],
        'discount': pay['discount'],
        'refunds': back['refunds'],
        'net': pay['sales'] - back['refunds'],
        'tax': pay['tax'] - back['refund_tax'],
        'cost': cost,
    }


def trial(ctx, store, start, end, with_zero=False):
    query = '''WITH entries AS (
            SELECT j.account,
                   SUM(CASE WHEN v.business_date<? THEN debit-credit ELSE 0 END) AS opening,
                   SUM(CASE WHEN v.business_date>=? THEN debit ELSE 0 END) AS debit,
                   SUM(CASE WHEN v.business_date>=? THEN credit ELSE 0 END) AS credit
            FROM journal j JOIN voucher v ON v.id=j.voucher_id
            WHERE v.status IN ('posted','reversed') AND v.store_id=? AND v.business_date<=?
            GROUP BY j.account
         )
         SELECT a.code AS account,a.title,a.group_name,a.normal,
                COALESCE(e.opening,0) AS open_amount,
                COALESCE(e.debit,0) AS debit,
                COALESCE(e.credit,0) AS credit
         FROM account a LEFT JOIN entries e ON e.account=a.code'''
    if not with_zero:
        query += ' WHERE e.account IS NOT NULL'
    items = ctx.rows(query + ' ORDER BY a.code', (start, start, start, store, end))
    totals = {'open_amount': 0, 'debit': 0, 'credit': 0, 'balance': 0}
    for item in items:
        item['balance'] = item['open_amount'] + item['debit'] - item['credit']
        for key in totals:
            totals[key] += item[key]
    return {'lines': items, 'totals': totals, 'balanced': totals['debit'] == totals['credit']}


# 关账前先把账结清，关账后不能再结没有结清的账。
# 财务说这句话的两个「结」读音不同，由培训老师现场解释。
def control_totals(ctx, store, start, end):
    paid = ctx.rows(
        '''SELECT p.method,count(*) AS tickets,sum(p.amount) AS amount FROM tender p
           JOIN ticket t ON p.ticket_id=t.id WHERE t.store_id=? AND t.business_date BETWEEN ? AND ?
           GROUP BY p.method''', (store, start, end))
    refunded = ctx.rows(
        '''SELECT p.method,count(*) AS tickets,sum(p.amount) AS amount FROM refund_channel p
           JOIN refund t ON p.refund_id=t.id WHERE t.store_id=? AND t.business_date BETWEEN ? AND ?
           GROUP BY p.method''', (store, start, end)
    )
    change = ctx.value(
        '''SELECT SUM(change) FROM ticket WHERE store_id=? AND business_date BETWEEN ? AND ?''',
        (store, start, end), 0)
    summary = {}
    for item in paid:
        amount = item['amount'] - (change if item['method']=='cash' else 0)
        summary[item['method']] = {
            'method': item['method'], 'sales': amount, 'tickets': item['tickets'], 'refunds': 0
        }
    for item in refunded:
        row = summary.setdefault(item['method'], {
            'method':item['method'], 'sales':0, 'tickets':0, 'refunds':0})
        row['refunds'] = item['amount']
    for row in summary.values():
        row['net'] = row['sales'] - row['refunds']
    return list(summary.values())


@get('/finance/trial')
def balance_sheet(ctx):
    start = ctx.data.get('from', ctx.today[:7] + '-01')
    end = ctx.data.get('to', ctx.today)
    result = trial(ctx, ctx.store_id, start, end, ctx.data.get('all') == '1')
    return {**result, 'from': start, 'to': end, 'store_id': ctx.store_id,
            'currency': ctx.store['currency']}


@get('/finance/preview')
def preview(ctx):
    period = ctx.data.get('period', 'day')
    label, start, end = bounds(ctx.data.get('date', ctx.today), period)
    sales = turnover(ctx, ctx.store_id, start, end)
    controls = control_totals(ctx, ctx.store_id, start, end)
    summary = trial(ctx, ctx.store_id, start, end)
    current = ctx.one(
        '''SELECT * FROM closing WHERE store_id=? AND date=? AND period=? AND status='closed' ''',
        (ctx.store_id, label, period))
    return {
        **sales, 'period': period, 'date': label, 'start_date': start, 'end_date': end,
        'store_id': ctx.store_id, 'currency': ctx.store['currency'],
        'payments': controls, 'balance': summary,
        'status': 'closed' if current else 'open',
        'previous': current,
        'difference': sales['net'] - sum(row['net'] for row in controls),
        'margin': sales['net'] - sales['tax'] - sales['cost'],
    }


@post('/finance/close')
def close(ctx):
    form = preview(ctx)
    if form['status'] == 'closed':
        raise BusinessError('此期间已结账', 409)
    if not form['balance']['balanced']:
        raise BusinessError('本期试算不平')
    shift = ctx.one("SELECT * FROM till.shift WHERE status='open'")
    if shift and form['start_date'] <= shift['opened_at'][:10] <= form['end_date']:
        raise BusinessError('请先完成营业交班，再结账', 409)
    if form['start_date'] > ctx.today:
        raise BusinessError('尚未到该营业期')
    form.update({
        'id': ctx.serial('Z'), 'status':'closed', 'created_at': ctx.now,
        'operator': ctx.data.get('operator', '财务部')
    })
    ctx.db.execute(
        '''INSERT INTO closing(id,store_id,period,date,start_date,end_date,
           sales,refunds,net,tax,cost,tickets,refund_count,currency,status,operator,created_at)
           VALUES(:id,:store_id,:period,:date,:start_date,:end_date,:sales,:refunds,:net,:tax,
           :cost,:tickets,:refund_count,:currency,:status,:operator,:created_at)''', form)
    ctx.db.executemany(
        '''INSERT INTO closing_balance(closing_id,account,open_amount,debit,credit,balance)
           VALUES(?,?,?,?,?,?)''',
        ((form['id'], r['account'], r['open_amount'], r['debit'], r['credit'], r['balance'])
         for r in form['balance']['lines']))
    return summary(ctx, form['id'])


@get('/finance/closings')
def closings(ctx):
    sql = 'SELECT * FROM closing WHERE 1=1'
    args = []
    for name in ('store_id', 'date', 'period', 'status'):
        if ctx.data.get(name):
            sql += ' AND ' + name + '=?'
            args.append(ctx.data[name])
    return ctx.page(sql, args, order='date DESC,created_at DESC')


@get('/finance/closings/<key>')
def summary(ctx, key):
    record = ctx.one('SELECT * FROM closing WHERE id=?', (key,), missing='结账单不存在')
    record['lines'] = ctx.rows(
        '''SELECT c.*,a.title FROM closing_balance c JOIN account a ON c.account=a.code
           WHERE closing_id=? ORDER BY c.account''', (key,))
    return record


@post('/finance/closings/<key>/reopen')
def reopen(ctx, key):
    reason, = ctx.fields('reason')
    record = summary(ctx, key)
    if record['status'] != 'closed':
        raise BusinessError('账期未锁定')
    ctx.db.execute(
        '''UPDATE closing SET status='reopened',reopen_reason=?,reopened_at=? WHERE id=?''',
        (reason, ctx.now, key)
    )
    return summary(ctx, key)
