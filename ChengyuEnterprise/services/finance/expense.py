"""部门费用报支。提单人登记明细，部门确认后由财务支付。"""

from infrastructure.runtime import BusinessError
from infrastructure.transport import get, post
from services.finance import journal

COSTS = {
    'transport': ('市内交通', '6607'),
    'paper': ('票纸耗材', '6605'),
    'supply': ('办公用品', '6605'),
    'repair': ('设备修理', '6608'),
    'delivery': ('临时配送', '6402'),
    'warehouse': ('库区费用', '6606'),
    'marketing': ('陈列推广', '6602'),
    'utility': ('公用事业', '6609'),
    'management': ('行政事务', '6604'),
    'shop': ('门店杂支', '6601'),
}


@get('/finance/expense-types')
def types(ctx):
    return [{'code': k, 'name': v[0], 'account': v[1]} for k, v in COSTS.items()]


def check_lines(items):
    total = 0
    for item in items:
        if item['type'] not in COSTS:
            raise BusinessError('费用类型不在门店可用范围')
        amount = int(item['amount'])
        if amount <= 0:
            raise BusinessError('请填写正数报销金额')
        total += amount
    return total


@get('/finance/expenses')
def index(ctx):
    query = 'SELECT * FROM expense WHERE store_id=?'
    args = [ctx.store_id]
    if ctx.data.get('q'):
        query += ' AND (purpose LIKE ? OR id LIKE ? OR payee LIKE ?)'
        args.extend(['%' + ctx.data['q'] + '%'] * 3)
    for key in ('kind', 'status', 'dept', 'applicant'):
        if ctx.data.get(key):
            query += ' AND ' + key + '=?'
            args.append(ctx.data[key])
    return ctx.page(query, args, order='submitted_at DESC,id DESC')


@get('/finance/expenses/<key>')
def show(ctx, key):
    item = ctx.one('SELECT * FROM expense WHERE id=?', (key,), missing='未找到报支单')
    item['lines'] = ctx.rows('SELECT * FROM expense_row WHERE expense_id=? ORDER BY position', (key,))
    return item


def write_lines(ctx, key, items):
    ctx.db.executemany(
        'INSERT INTO expense_row(expense_id,position,type,ref,detail,amount) VALUES(?,?,?,?,?,?)',
        ((key, i, line['type'], line.get('ref'), line.get('detail', ''), int(line['amount']))
         for i, line in enumerate(items, 1))
    )


@post('/finance/expenses')
def submit(ctx):
    applicant, dept, purpose, items = ctx.fields('applicant', 'dept', 'purpose', 'lines')
    total = check_lines(items)
    key = ctx.serial('BX')
    ctx.db.execute(
        '''INSERT INTO expense(id,store_id,kind,incurred,applicant,dept,payee,purpose,currency,
           amount,status,submitted_at) VALUES(?,?,?,?,?,?,?,?,?,?,'pending',?)''',
        (key, ctx.store_id, ctx.data.get('kind','employee'), ctx.data.get('incurred', ctx.today),
         applicant, dept, ctx.data.get('payee', applicant), purpose, ctx.store['currency'], total, ctx.now)
    )
    write_lines(ctx, key, items)
    return show(ctx, key)


@post('/finance/expenses/<key>/reject')
def refuse(ctx, key):
    message, = ctx.fields('reason')
    form = show(ctx, key)
    if form['status'] != 'pending':
        raise BusinessError('只有待确认的报支单可以退回')
    ctx.db.execute("UPDATE expense SET status='returned',rejection=? WHERE id=?", (message, key))
    return show(ctx, key)


@post('/finance/expenses/<key>/amend')
def amend(ctx, key):
    source = show(ctx, key)
    if source['status'] != 'returned':
        raise BusinessError('只能修改已退回的费用单')
    if ctx.data.get('lines'):
        lines = ctx.data['lines']
        check_lines(lines)
        ctx.db.execute('DELETE FROM expense_row WHERE expense_id=?', (key,))
        write_lines(ctx, key, lines)
    ctx.db.execute(
        '''UPDATE expense SET status='pending',purpose=?,rejection=NULL,submitted_at=?
           WHERE id=?''', (ctx.data.get('purpose', source['purpose']), ctx.now, key)
    )
    return show(ctx, key)


@post('/finance/expenses/<key>/approve')
def approve(ctx, key):
    approver, = ctx.fields('operator')
    form = show(ctx, key)
    if form['status'] != 'pending':
        raise BusinessError('报支申请不在待确认状态')
    journal.ensure_open(ctx, form['incurred'])
    entry = journal.Voucher('expense', key, form['purpose'], approver, form['incurred'], 'payable')
    for item in form['lines']:
        title, account = COSTS[item['type']]
        entry.line(account, item['amount'], item['detail'] or title, form['dept'], item['ref'])
    entry.line('2204', -form['amount'], '应付报销款', form['dept'], form['payee'])
    doc = entry.post(ctx)
    ctx.db.execute(
        '''UPDATE expense SET status='approved',confirmed_at=?,buyer=?,voucher_id=? WHERE id=?''',
        (ctx.now, approver, doc, key))
    return show(ctx, key)


@post('/finance/expenses/<key>/pay')
def pay(ctx, key):
    form = show(ctx, key)
    if form['status'] != 'approved':
        raise BusinessError('仅支持支付已确认的申请')
    journal.ensure_open(ctx, ctx.today)
    transfer = ctx.data.get('method', 'bank')
    payment = journal.Voucher('expense-payment', key, '报销付款', origin='payable')
    payment.line('2204', form['amount'], form['purpose'], form['dept'], form['payee'])
    payment.line('1002' if transfer == 'bank' else '1001', -form['amount'], form['payee'])
    doc = payment.post(ctx)
    ctx.db.execute("UPDATE expense SET status='paid',paid_at=? WHERE id=?", (ctx.now, key))
    return {**show(ctx, key), 'payment': doc}


@get('/finance/expense-chart')
def spend(ctx):
    start = ctx.data.get('from', ctx.today[:7] + '-01')
    end = ctx.data.get('to', ctx.today)
    query = '''SELECT e.dept,l.type,SUM(l.amount) AS amount,count(DISTINCT e.id) AS documents
               FROM expense e JOIN expense_row l ON e.id=l.expense_id
               WHERE e.store_id=? AND e.status IN ('approved','paid')
                 AND e.incurred BETWEEN ? AND ?'''
    args = [ctx.store_id, start, end]
    if ctx.data.get('dept'):
        query += ' AND e.dept=?'
        args.append(ctx.data['dept'])
    lines = ctx.rows(query + ' GROUP BY e.dept,l.type ORDER BY amount DESC', args)
    for line in lines:
        line['name'] = COSTS[line['type']][0]
    return {'total':sum(r['amount'] for r in lines), 'lines': lines, 'from':start, 'to':end}
