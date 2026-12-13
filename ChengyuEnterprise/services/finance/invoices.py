"""经营发票和退回红单。按小票明细归集销售项目及税额。"""

from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP

from infrastructure.runtime import BusinessError
from infrastructure.transport import get, post
from services.retail import trade
from services.orders import history


def amounts_for(ctx, key):
    values = ctx.rows(
        '''SELECT f.item_no,SUM(f.total) AS total,SUM(f.tax) AS tax,SUM(f.qty_milli) AS qty
           FROM fp_item f JOIN fp_document d ON f.document_id=d.id
           WHERE f.ticket_id=? AND d.status='issued' GROUP BY f.item_no''',
        (key,)
    )
    return {i['item_no']: i for i in values}


def outstanding(ctx, key):
    source = trade.get_ticket(ctx, key)
    amounts = amounts_for(ctx, key)
    segments = []
    for row in source['lines']:
        pos = row['position']
        prior = amounts.get(pos, {'total':0, 'tax':0, 'qty':0})
        remaining = row['net'] - row['returned_amount'] - prior['total']
        untaxed = row['net'] - row['returned_amount']
        if not remaining:
            continue
        tax = int((Decimal(untaxed) * row['tax_bp'] / (10000 + row['tax_bp'])).quantize(
            Decimal(1), rounding=ROUND_HALF_UP
        )) - prior['tax']
        segments.append({
            'ticket_id': key, 'item_no': pos, 'sku': row['sku'], 'name': row['name'],
            'tax_bp': row['tax_bp'], 'tax': tax, 'total': remaining,
            'qty_milli': row['qty_milli'] - row['returned_milli'] - prior['qty']
        })
    return source, segments


@get('/orders/<key>/invoiceable')
def invoiceable(ctx, key):
    order, items = outstanding(ctx, key)
    return {
        'order_id': key, 'currency':order['currency'], 'lines':items,
        'total':sum(i['total'] for i in items), 'tax': sum(i['tax'] for i in items)
    }


def issue(ctx, header, lines):
    total = sum(i['total'] for i in lines)
    tax = sum(i['tax'] for i in lines)
    key = ctx.serial('FP')
    ctx.db.execute(
        '''INSERT INTO fp_document(id,store_id,customer,title,tax_no,kind,currency,
           total,tax,amount,issued_at,status,original,reason,recipient)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,'issued',?,?,?)''',
        (key, ctx.store_id, header.get('customer'), header['title'], header.get('tax_no'),
         header.get('kind', 'personal'), ctx.store['currency'], total, tax, total-tax, ctx.now,
         header.get('original'), header.get('reason'), header.get('recipient'))
    )
    ctx.db.executemany(
        '''INSERT INTO fp_item(document_id,position,ticket_id,item_no,sku,name,qty_milli,total,tax,tax_bp)
           VALUES(?,?,?,?,?,?,?,?,?,?)''',
        ((key, index, row['ticket_id'], row['item_no'], row['sku'], row['name'],
          row['qty_milli'], row['total'], row['tax'], row['tax_bp'])
         for index, row in enumerate(lines, 1))
    )
    for ticket in {line['ticket_id'] for line in lines}:
        history.record(ctx, ticket, 'invoice', reference=key, value=total, description=header['title'])
    return detail(ctx, key)


@post('/finance/invoices')
def create(ctx):
    title, orders = ctx.fields('title', 'orders')
    if ctx.data.get('kind') == 'business' and not ctx.data.get('tax_no'):
        raise BusinessError('公司抬头请录入纳税识别号')
    lines = []
    for key in orders:
        order, available = outstanding(ctx, key)
        if order['currency'] != ctx.store['currency']:
            raise BusinessError('发票币种与销售币种不一致')
        if not available:
            raise BusinessError('小票 ' + key + ' 无可开票金额')
        if any(line['total'] < 0 for line in available):
            raise BusinessError('请先处理已开票的退回商品')
        lines.extend(available)
    return issue(ctx, ctx.data, lines)


@get('/finance/invoices')
def documents(ctx):
    query = 'SELECT * FROM fp_document WHERE store_id=?'
    values = [ctx.store_id]
    if ctx.data.get('q'):
        query += ' AND (id LIKE ? OR title LIKE ? OR tax_no LIKE ?)'
        values.extend(['%' + ctx.data['q'] + '%'] * 3)
    for key in ('kind', 'customer', 'status'):
        if ctx.data.get(key):
            query += ' AND ' + key + '=?'
            values.append(ctx.data[key])
    if ctx.data.get('ticket_id'):
        query += ' AND id IN (SELECT document_id FROM fp_item WHERE ticket_id=?)'
        values.append(ctx.data['ticket_id'])
    return ctx.page(query, values, order='issued_at DESC,id DESC')


@get('/finance/invoices/<key>')
def detail(ctx, key):
    form = ctx.one('SELECT * FROM fp_document WHERE id=?', (key,), missing='发票不存在')
    form['lines'] = ctx.rows('SELECT * FROM fp_item WHERE document_id=? ORDER BY position', (key,))
    form['credits'] = ctx.rows('SELECT id,total,tax,issued_at FROM fp_document WHERE original=?', (key,))
    return form


@post('/finance/invoices/<key>/reverse')
def reverse(ctx, key):
    reason, = ctx.fields('reason')
    doc = detail(ctx, key)
    if doc['original'] or doc['status'] != 'issued' or doc['credits']:
        raise BusinessError('该发票不能再次红冲')
    if ctx.data.get('orders'):
        accepted = ctx.data['orders']
        lines = [line for line in doc['lines'] if line['ticket_id'] in accepted]
    else:
        lines = doc['lines']
    if not lines:
        raise BusinessError('没有可冲减的商品')
    for line in lines:
        for field in ('qty_milli', 'tax', 'total'):
            line[field] = -line[field]
    return issue(ctx, {**doc, 'original':key, 'reason':reason, 'kind':'credit'}, lines)


@post('/finance/invoices/<key>/cancel')
def cancel(ctx, key):
    reason, = ctx.fields('reason')
    form = detail(ctx, key)
    if form['issued_at'][:7] != ctx.today[:7]:
        raise BusinessError('跨月发票请走红冲')
    if form['status'] != 'issued':
        raise BusinessError('发票已作废')
    ctx.db.execute("UPDATE fp_document SET status='void',reason=? WHERE id=?", (reason, key))
    return detail(ctx, key)


@get('/finance/invoice-summary')
def summary(ctx):
    start = ctx.data.get('from', ctx.today[:7] + '-01')
    end = ctx.data.get('to', ctx.today)
    rows = ctx.rows(
        '''SELECT d.kind,i.tax_bp,COUNT(DISTINCT i.document_id) AS documents,
           sum(i.total) AS total,sum(i.tax) AS tax FROM fp_item i
           JOIN fp_document d ON d.id=i.document_id WHERE d.store_id=?
           AND substr(d.issued_at,1,10) BETWEEN ? AND ? AND d.status='issued'
           GROUP BY d.kind,i.tax_bp ORDER BY i.tax_bp,d.kind''', (ctx.store_id, start, end)
    )
    total = defaultdict(int)
    for row in rows:
        row['ex_tax'] = row['total'] - row['tax']
        for field in ('documents', 'total', 'tax', 'ex_tax'):
            total[field] += row[field]
    return {'from': start, 'to': end, 'totals': total, 'rows': rows}
