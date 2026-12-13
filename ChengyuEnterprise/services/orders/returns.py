"""凭原小票销售退回。票面分摊金额不受新价、现行会员等级影响。"""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from foundation import bridge
from infrastructure.runtime import BusinessError
from infrastructure.transport import get, post
from services.retail import counter, trade
from services.stock import book
from services.finance import journal
from services.orders import history


def split_rounded(cents, sold, already, quantity):
    return bridge.refund_amount(cents, sold, already, quantity)


def source_lines(ticket, line):
    matches = []
    for row in ticket['lines']:
        if line['sku'] != row['sku']:
            continue
        if line.get('position') and row['position'] != int(line['position']):
            continue
        if row['qty_milli'] <= row['returned_milli']:
            continue
        matches.append(row)
    if not matches:
        raise BusinessError('原单中无该项可退商品', 409)
    return matches


def trace_batch(ctx, ticket, sku):
    return ctx.value(
        '''SELECT batch FROM wh.movement WHERE ref=? AND sku=? AND kind='sale'
           ORDER BY created_at LIMIT 1''', (ticket['id'], sku)
    )


def allocate(ctx, ticket, requested, disposition):
    result = []
    for source in requested:
        remaining = int(source['qty_milli'])
        if remaining <= 0:
            raise BusinessError('请核对退货数量')
        for row in source_lines(ticket, source):
            if not remaining:
                break
            already = row['returned_milli']
            amount = min(remaining, row['qty_milli'] - already)
            money = split_rounded(row['net'], row['qty_milli'], already, amount)
            tax = int((Decimal(row['tax']) * amount / row['qty_milli']).quantize(1, rounding=ROUND_HALF_UP))
            state = source.get('kind', disposition)
            if state not in ('available', 'inspect', 'damaged'):
                raise BusinessError('退回商品应登记为可售、待验或破损')
            result.append({
                'position': len(result) + 1,
                'original_position': row['position'],
                'sku': row['sku'], 'name': row['name'], 'unit': row['unit'],
                'qty_milli': amount, 'amount': money, 'tax': tax,
                'cost': row['cost'], 'kind': state,
                'batch': trace_batch(ctx, ticket, row['sku']),
            })
            row['returned_milli'] += amount
            row['returned_amount'] += money
            remaining -= amount
        if remaining > 0:
            raise BusinessError('退货量超过原单剩余可退数量', 409)
    return result


def return_methods(ctx, ticket, amount, method=None):
    if not amount:
        return []
    if method and method != 'original':
        if method not in trade.ACCEPTED:
            raise BusinessError('不支持此退款方式')
        return [{'method': method, 'amount': amount, 'reference': None}]
    result = []
    remaining = amount
    available = ticket['payments']
    pro_rata = ticket['net']
    for index, original in enumerate(available, 1):
        method = original['method']
        net = original['amount']
        if method == 'cash':
            net -= ticket['change']
        if index == len(available):
            refund = remaining
        else:
            refund = min(remaining, max(0, (amount * net + pro_rata // 2) // pro_rata))
        remaining -= refund
        if refund:
            result.append({'method': method, 'amount': refund, 'reference': original.get('reference')})
    return result


def prepare(ctx, key, data):
    ticket = trade.get_ticket(ctx, key)
    if ticket['status'] not in ('paid', 'partial'):
        raise BusinessError('该小票已无可退商品', 409)
    if ticket['currency'] != ctx.store['currency']:
        raise BusinessError('不同币种退货请交原营业地处理')
    requested = data.get('lines')
    if not requested:
        raise BusinessError('需选取原小票上要退回的商品')
    disposition = data.get('disposition', 'available')
    rows = allocate(ctx, ticket, requested, disposition)
    amount = sum(item['amount'] for item in rows)
    payments = return_methods(ctx, ticket, amount, data.get('method'))
    methods = set(p['method'] for p in payments)
    selected = next(iter(methods)) if len(methods) == 1 else 'mixed'
    return {
        'order_id': key, 'store_id': ctx.store_id, 'sale_store': ticket['store_id'],
        'member_id': ticket['member_id'], 'currency': ticket['currency'],
        'reason': data.get('reason', ''), 'amount': amount, 'tax': sum(item['tax'] for item in rows),
        'method': selected, 'disposition': disposition, 'lines': rows, 'payments': payments,
        'remaining': ticket['net'] - ticket['refunded'] - amount
    }


@post('/orders/<key>/refund-quote')
def estimate(ctx, key):
    return prepare(ctx, key, ctx.data)


def restore(ctx, result):
    warehouse = ctx.store['warehouse_id']
    for row in result['lines']:
        disposition = row['kind']
        condition = {'available':'available', 'inspect':'inspect', 'damaged':'held'}[disposition]
        flow = book.accept(
            ctx, warehouse, row['sku'], row['qty_milli'], kind='return', ref=result['id'],
            cost=row['cost'], batch=row.get('batch') or None,
            status=condition, reason=result['reason'], operator=result['operator']
        )
        row['movement'] = flow


def persist(ctx, result):
    ctx.db.execute(
        '''INSERT INTO refund(id,order_id,store_id,sale_store,shift_id,operator,member_id,
           method,amount,tax,currency,reason,status,created_at,business_date,disposition,service_id)
           VALUES(:id,:order_id,:store_id,:sale_store,:shift_id,:operator,:member_id,:method,:amount,
           :tax,:currency,:reason,:status,:created_at,:business_date,:disposition,:service_id)''',
        result
    )
    ctx.db.executemany(
        '''INSERT INTO refund_detail(refund_id,position,original_position,sku,name,
           qty_milli,amount,tax,cost,batch,kind,movement) VALUES(:refund_id,:position,:original_position,
           :sku,:name,:qty_milli,:amount,:tax,:cost,:batch,:kind,:movement)''',
        ({**line, 'refund_id': result['id']} for line in result['lines'])
    )
    ctx.db.executemany(
        'INSERT INTO refund_channel(refund_id,position,method,amount,reference) VALUES(?,?,?,?,?)',
        ((result['id'], pos, line['method'], line['amount'], line['reference'])
         for pos, line in enumerate(result['payments'], 1))
    )
    for item in result['lines']:
        ctx.db.execute(
            '''UPDATE receipt_row SET returned_milli=returned_milli+?,returned_amount=returned_amount+?
               WHERE ticket_id=? AND position=?''',
            (item['qty_milli'], item['amount'], result['order_id'], item['original_position'])
        )
    ctx.db.execute(
        'UPDATE ticket SET refunded=refunded+?,status=? WHERE id=?',
        (result['amount'], 'partial' if result['remaining'] else 'refunded', result['order_id'])
    )
    cash = sum(pay['amount'] for pay in result['payments'] if pay['method']=='cash')
    ctx.db.execute(
        '''UPDATE till.shift SET refunds=refunds+?,expected_cash=expected_cash-? WHERE id=?''',
        (result['amount'], cash, result['shift_id'])
    )


def process(ctx, key, data):
    if not data.get('reason'):
        raise BusinessError('请登记退货原因')
    shift = counter.require_shift(ctx)
    refund = prepare(ctx, key, data)
    refund.update(
        id=ctx.serial('R'), shift_id=shift['id'], created_at=ctx.now,
        operator=data.get('operator', shift['operator']), business_date=ctx.today,
        status='paid', service_id=data.get('service_id'),
    )
    restore(ctx, refund)
    persist(ctx, refund)
    journal.reverse_sale(ctx, refund)
    from services.marketing import posting
    posting.unwind(ctx, refund)
    from services.replication import station
    station.publish(ctx,'refund',refund['id'],refund)
    history.record(ctx, key, 'return', reference=refund['id'], value=-refund['amount'],
                   description=refund['reason'], operator=refund['operator'])
    return refund


@post('/orders/<key>/refund')
def issue(ctx, key):
    return process(ctx, key, ctx.data)


@get('/refunds')
def index(ctx):
    sql = 'SELECT * FROM refund WHERE 1=1'
    args = []
    for field in ('store_id', 'status', 'operator', 'order_id', 'shift_id', 'sale_store',
                  'member_id', 'method', 'disposition'):
        if ctx.data.get(field):
            sql += ' AND ' + field + '=?'
            args.append(ctx.data[field])
    if ctx.data.get('date'):
        sql += ' AND business_date=?'
        args.append(ctx.data['date'])
    if ctx.data.get('q'):
        sql += ' AND (id LIKE ? OR order_id LIKE ? OR reason LIKE ?)'
        args.extend(['%' + ctx.data['q'] + '%'] * 3)
    return ctx.page(sql, args, order='created_at DESC,id DESC')


@get('/refunds/<key>')
def show(ctx, key):
    doc = ctx.one('SELECT * FROM refund WHERE id=?', (key,), missing='找不到退款单')
    doc['lines'] = ctx.rows('SELECT * FROM refund_detail WHERE refund_id=? ORDER BY position', (key,))
    doc['payments'] = ctx.rows(
        'SELECT * FROM refund_channel WHERE refund_id=? ORDER BY position', (key,)
    )
    return doc


@get('/refunds/<key>/slip')
def slip(ctx, key):
    doc = show(ctx, key)
    width = 1 if doc['currency'] == 'JPY' else 100
    lines = [
        ctx.site.stores[doc['store_id']]['name'],
        '退货凭证  ' + key, '原单  ' + doc['order_id'], doc['created_at'], doc['reason']
    ]
    for row in doc['lines']:
        lines.append('%s × %g  %0.2f' % (row['name'], row['qty_milli']/1000, row['amount']/width))
    for payment in doc['payments']:
        lines.append(trade.ACCEPTED[payment['method']] + '   %.2f' % (payment['amount']/width))
    lines.append('退款合计 %.2f %s' % (doc['amount']/width, doc['currency']))
    return {'id': key, 'text': '\n'.join(lines)}
