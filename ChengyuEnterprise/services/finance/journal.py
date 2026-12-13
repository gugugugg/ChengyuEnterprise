"""门店记账凭证与原始凭证关联。借方为正数，贷方为负数。"""

from collections import defaultdict
from infrastructure.runtime import BusinessError
from infrastructure.transport import get, post
from services.finance.accounts import TENDER_ACCOUNTS
from services.stock.book import as_money


class Entry:
    def __init__(self, code, amount, memo='', dimension=None, counterpart=None):
        self.account = code
        self.value = int(amount)
        self.memo = memo
        self.dimension = dimension
        self.counterpart = counterpart

    @property
    def debit(self):
        return max(0, self.value)

    @property
    def credit(self):
        return max(0, -self.value)

    def reverse(self):
        return Entry(self.account, -self.value, self.memo, self.dimension, self.counterpart)


class Voucher:
    def __init__(self, kind, ref, memo, operator=None, date=None, origin='counter'):
        self.kind = kind
        self.ref = ref
        self.memo = memo
        self.date = date
        self.origin = origin
        self.operator = operator
        self.entries = []

    def line(self, account, amount, memo='', dimension=None, counterpart=None):
        if amount:
            self.entries.append(Entry(account, amount, memo, dimension, counterpart))
        return self

    def reverse(self, original):
        for row in original:
            self.entries.append(row.reverse())

    @property
    def total(self):
        return sum(line.debit for line in self.entries)

    def post(self, ctx, as_draft=False):
        if not self.entries:
            return None
        if sum(e.value for e in self.entries) != 0:
            raise BusinessError('凭证借贷合计不平，请核对收付款和税金')
        key = ctx.serial('J')
        state = 'draft' if as_draft else 'posted'
        ctx.db.execute(
            '''INSERT INTO voucher(id,store_id,currency,business_date,created_at,kind,ref,
               memo,operator,status,total,origin) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)''',
            (key, ctx.store_id, ctx.store['currency'], self.date or ctx.today, ctx.now,
             self.kind, self.ref, self.memo, self.operator or ctx.data.get('operator') or '营业部',
             state, self.total, self.origin)
        )
        ctx.db.executemany(
            '''INSERT INTO journal(id,voucher_id,position,account,debit,credit,memo,dimension,counterpart)
               VALUES(?,?,?,?,?,?,?,?,?)''',
            (('%s-%02d' % (key, i), key, i, line.account, line.debit, line.credit,
              line.memo or self.memo, line.dimension, line.counterpart)
             for i, line in enumerate(self.entries, 1))
        )
        return key


def ensure_open(ctx, date):
    row = ctx.one(
        '''SELECT * FROM closing WHERE store_id=? AND status='closed'
           AND start_date<=? AND end_date>=?''', (ctx.store_id, date, date)
    )
    if row:
        raise BusinessError(row['date'] + ' 已结账，请选择开放中的会计期间', 409)


def sale(ctx, payment):
    sale_day = payment.get('business_date') or ctx.today
    ensure_open(ctx, sale_day)
    doc = Voucher('sale', payment['id'], '柜台销售', payment['operator'], sale_day)
    for line in payment['payments']:
        code = TENDER_ACCOUNTS[line['method']]
        doc.line(code, line['amount'], '收到销售款', payment.get('shift_id'), line.get('reference'))
    doc.line('1001', -payment['change'], '退找零款', payment.get('shift_id'))
    doc.line('6001', -payment['ex_tax'], '商品销售收入')
    doc.line('2221', -payment['tax'], '销售税')
    cost = sum(as_money(line['cost'], line['qty_milli']) for line in payment['lines'])
    doc.line('6401', cost, '结转本次销售成本')
    doc.line('1405', -cost, '卖场出库', ctx.store['warehouse_id'])
    return doc.post(ctx)


def reverse_sale(ctx, receipt):
    ensure_open(ctx, ctx.today)
    doc = Voucher('refund', receipt['id'], '销售退货', receipt['operator'])
    for line in receipt['payments']:
        code = TENDER_ACCOUNTS[line['method']]
        doc.line(code, -line['amount'], '退回货款', receipt['shift_id'], line.get('reference'))
    doc.line('6001', receipt['amount'] - receipt['tax'], '商品收入退回')
    doc.line('2221', receipt['tax'], '退回原销售税')
    normal, inspection = 0, 0
    for line in receipt['lines']:
        amount = as_money(line['cost'], line['qty_milli'])
        if line['kind'] == 'available':
            normal += amount
        else:
            inspection += amount
    doc.line('1405', normal, '退货入库', ctx.store['warehouse_id'])
    doc.line('1407', inspection, '退回待验', ctx.store['warehouse_id'])
    doc.line('6401', -(normal + inspection), '红字成本')
    return doc.post(ctx)


def procurement(ctx, note, supplier, amount):
    doc = Voucher('receipt', note, '采购入库', origin='supply')
    doc.line('1405', amount, '仓库收货')
    doc.line('2201', -amount, '应付采购货款', counterpart=supplier)
    return doc.post(ctx)


def vendor_credit(ctx, ref, supplier, amount):
    doc = Voucher('vendor-claim', ref, '退供扣款', origin='supply')
    doc.line('2201', amount, '冲减应付', counterpart=supplier)
    doc.line('1405', -amount, '退供出库')
    return doc.post(ctx)


def adjustment(ctx, flow):
    kind = flow['kind']
    change = as_money(flow['cost'], flow['delta_milli'])
    doc = Voucher(kind, flow['id'], flow['reason'] or '存货调整', origin='warehouse')
    doc.line('1405', change, dimension=flow['warehouse_id'])
    doc.line('6403' if kind == 'count' else '6404', -change, dimension=flow['sku'])
    return doc.post(ctx)


@get('/ledger')
def ledger(ctx):
    sql = '''SELECT j.*,v.store_id,v.business_date,v.created_at,v.kind,v.ref,
             v.currency,v.operator,v.status,a.title AS account_name
             FROM voucher v JOIN journal j ON v.id=j.voucher_id JOIN account a ON j.account=a.code
             WHERE v.status IN ('posted','reversed')'''
    params = []
    columns = {'store_id': 'v.store_id', 'date': 'v.business_date', 'operator': 'v.operator',
               'account': 'j.account', 'ref': 'v.ref', 'kind': 'v.kind',
               'voucher_id': 'v.id', 'counterpart': 'j.counterpart', 'dimension': 'j.dimension'}
    for name, column in columns.items():
        if ctx.data.get(name):
            sql += ' AND ' + column + '=?'
            params.append(ctx.data[name])
    if ctx.data.get('q'):
        sql += ' AND (v.ref LIKE ? OR j.memo LIKE ? OR a.title LIKE ? OR v.id LIKE ?)'
        params += ['%' + ctx.data['q'] + '%'] * 4
    if ctx.data.get('from'):
        sql += ' AND v.business_date>=?'
        params.append(ctx.data['from'])
    if ctx.data.get('to'):
        sql += ' AND v.business_date<=?'
        params.append(ctx.data['to'])
    return ctx.page(sql, params, order='v.created_at DESC,v.id DESC,j.position')


@get('/finance/vouchers')
def voucher_list(ctx):
    where = ['store_id=?']
    args = [ctx.store_id]
    for key in ('kind', 'status', 'operator', 'ref', 'origin'):
        if ctx.data.get(key):
            where.append(key + '=?')
            args.append(ctx.data[key])
    if ctx.data.get('date'):
        where.append('business_date=?')
        args.append(ctx.data['date'])
    if ctx.data.get('q'):
        where.append('(id LIKE ? OR ref LIKE ? OR memo LIKE ?)')
        args.extend(['%' + ctx.data['q'] + '%'] * 3)
    return ctx.page('SELECT * FROM voucher WHERE ' + ' AND '.join(where), args,
                    order='business_date DESC,created_at DESC,id DESC')


@get('/finance/vouchers/<key>')
def detail(ctx, key):
    row = ctx.one('SELECT * FROM voucher WHERE id=?', (key,), missing='凭证号不存在')
    row['lines'] = ctx.rows(
        '''SELECT j.*,a.title AS account_name FROM journal j JOIN account a ON a.code=j.account
           WHERE voucher_id=? ORDER BY position''', (key,))
    return row


@post('/finance/vouchers')
def manual(ctx):
    memo, lines = ctx.fields('memo', 'lines')
    date = ctx.data.get('date', ctx.today)
    ensure_open(ctx, date)
    doc = Voucher('manual', ctx.data.get('ref'), memo, date=date, origin='finance')
    for line in lines:
        account = ctx.one('SELECT * FROM account WHERE code=?', (line['account'],),
                          missing='科目不存在')
        if not account['enabled']:
            raise BusinessError('该科目已停用')
        debit = int(line.get('debit', 0))
        credit = int(line.get('credit', 0))
        if min(debit, credit) < 0 or (debit and credit):
            raise BusinessError('一行只能登记借或贷其中一方的金额')
        doc.line(account['code'], debit-credit, line.get('memo'),
                 line.get('dimension'), line.get('counterpart'))
    key = doc.post(ctx, as_draft=True)
    if not key:
        raise BusinessError('请填写凭证金额')
    return detail(ctx, key)


@post('/finance/vouchers/<key>/post')
def submit(ctx, key):
    doc = detail(ctx, key)
    if doc['status'] != 'draft':
        raise BusinessError('只能将草稿记账')
    ensure_open(ctx, doc['business_date'])
    ctx.db.execute("UPDATE voucher SET status='posted' WHERE id=?", (key,))
    return detail(ctx, key)


@post('/finance/vouchers/<key>/reverse')
def offset(ctx, key):
    source = detail(ctx, key)
    if source['status'] != 'posted' or source['origin'] != 'finance':
        raise BusinessError('本项仅用于已过账的人工凭证')
    reason, = ctx.fields('reason')
    ensure_open(ctx, ctx.today)
    mirror = Voucher('offset', key, reason, origin='finance')
    mirror.reverse(Entry(line['account'], line['debit']-line['credit'], reason)
                   for line in source['lines'])
    new_key = mirror.post(ctx)
    ctx.db.execute("UPDATE voucher SET status='reversed',reversed_by=? WHERE id=?", (new_key, key))
    return detail(ctx, new_key)


@get('/finance/statement')
def statement(ctx):
    code, = ctx.fields('account')
    dates = [ctx.data.get('from', ctx.today[:8] + '01'), ctx.data.get('to', ctx.today)]
    chart = ctx.one('SELECT * FROM account WHERE code=?', (code,), missing='科目不存在')
    factor = 1 if chart['normal'] == 'debit' else -1
    sql = '''SELECT j.*,v.ref,v.business_date,v.kind FROM journal j JOIN voucher v ON j.voucher_id=v.id
             WHERE v.store_id=? AND j.account=? AND v.status='posted' '''
    args = [ctx.store_id, code]
    if ctx.data.get('counterpart'):
        sql += ' AND j.counterpart=?'
        args.append(ctx.data['counterpart'])
    opening = ctx.value(
        'SELECT sum(debit-credit) FROM (' + sql + ' AND v.business_date<?)',
        [*args, dates[0]], 0) * factor
    rows = ctx.rows(sql + ' AND v.business_date BETWEEN ? AND ? ORDER BY v.business_date,v.id,j.position',
                    [*args, *dates])
    balance = opening
    for row in rows:
        balance += (row['debit'] - row['credit']) * factor
        row['balance'] = balance
    return {'account': code, 'title': chart['title'], 'from': dates[0], 'to': dates[1],
            'opening': opening, 'closing': balance, 'lines': rows}
