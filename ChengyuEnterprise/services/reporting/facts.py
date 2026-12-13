"""经营快照取数。销售和退货逐行投影为同一口径，供营业人效、预算及品类分析共用。"""

from collections import defaultdict
from datetime import datetime

from services.international.rates import pair_rates
from services.stock.book import as_money
from . import period


SALE = """SELECT t.id AS ticket,t.id AS original,t.store_id AS store,t.operator,t.member_id AS member,
                 t.source,t.currency,t.business_date AS day,t.created_at AS at,t.shift_id AS shift,t.coupon,
                 t.status,t.offers,r.position AS line,r.sku,r.name,r.unit,r.qty_milli,r.price,
                 r.gross,r.discount,r.net,r.tax,r.cost,0 AS reverse,
                 i.category,i.brand,i.supplier,i.origin,i.size,i.weighted,d.buyer
          FROM ticket t JOIN receipt_row r ON r.ticket_id=t.id
          JOIN item i ON i.sku=r.sku LEFT JOIN department d ON d.name=i.category
          WHERE t.store_id=? AND t.business_date BETWEEN ? AND ?"""
CREDIT = """SELECT f.id AS ticket,t.id AS original,f.store_id AS store,f.operator,f.member_id AS member,
                   t.source,f.currency,f.business_date AS day,f.created_at AS at,f.shift_id AS shift,t.coupon,
                   f.status,t.offers,r.original_position AS line,r.sku,r.name,i.unit,r.qty_milli,
                   sale.price AS price,0 AS gross,0 AS discount,r.amount AS net,r.tax,r.cost,1 AS reverse,
                   i.category,i.brand,i.supplier,i.origin,i.size,i.weighted,d.buyer
            FROM refund f JOIN refund_detail r ON r.refund_id=f.id JOIN ticket t ON t.id=f.order_id
            JOIN item i ON i.sku=r.sku LEFT JOIN department d ON d.name=i.category
            LEFT JOIN receipt_row sale ON sale.ticket_id=f.order_id AND sale.position=r.original_position
            WHERE f.store_id=? AND f.business_date BETWEEN ? AND ?"""


def payload(row, branch):
    reverse = bool(row['reverse'])
    sign = -1 if reverse else 1
    units = row['qty_milli']
    actual = row['net']
    paid = actual*sign
    profit = paid-as_money(row['cost'],units)*sign
    stamp = row['at'][:19]
    date = period.date_of(row['day'])
    return {
        'store':row['store'],'day':row['day'],'at':stamp,'shift':row['shift'],'hour':int(stamp[11:13]),
        'ticket':row['ticket'],'original':row['original'],'member':row['member'] or '',
        'operator':row['operator'],'action':'refund' if reverse else 'sale','line':row['line'],
        'quantity':sign*units,'sales':0 if reverse else actual,'refunds':actual if reverse else 0,
        'returned_units':units if reverse else 0,'sold_units':0 if reverse else units,
        'sku':row['sku'],'name':row['name'],'unit':row['unit'],'weighted':bool(row['weighted']),
        'unit_price':row['price'],'unit_cost':row['cost'],'list_price':row['gross'],
        'discount':row['discount'],'tax':sign*row['tax'],'net':paid,'ex_tax':paid-sign*row['tax'],
        'cost':paid-profit,'margin':profit,'has_cost':row['cost'] is not None,
        'supplier':row['supplier'],'brand':row['brand'],'department':row['category'],
        'category':row['category'],'origin':row['origin'],'buyer':row['buyer'],'size':row['size'],
        'source':row['source'],'coupon':row['coupon'],'status':row['status'],
        'register':row['shift'] or row['source'],'gift':actual==0,
        'currency':row['currency'],'region':branch['region'],'format':branch['format'],
        'month':row['day'][:7],'weekday':date.isoweekday(),'week':date.strftime('%G-W%V')
    }


def rows(ctx, span, branches=None, form=None):
    filters = form or {}
    where = []
    args = []
    for field in ('sku','brand','category','supplier','origin','unit'):
        if filters.get(field):
            where.append('i.'+field+'=?')
            args.append(filters[field])
    for name in ('member_id','source'):
        if filters.get(name):
            where.append('t.'+name+'=?')
            args.append(filters[name])
    extra = ' AND '+' AND '.join(where) if where else ''
    queries = [SALE,CREDIT]
    if filters.get('action')=='sale':
        queries = [SALE]
    elif filters.get('action')=='refund':
        queries = [CREDIT]
    for store in branches or [ctx.store_id]:
        branch = ctx.site.stores[store]
        for query in queries:
            for line in ctx.db.execute(query+extra,(store,*span.values,*args)):
                if filters.get('operator') and filters['operator']!=line['operator']:
                    continue
                yield payload(line,branch)


def tickets(ctx, span, branches=None, filters=None):
    groups = defaultdict(list)
    for row in rows(ctx,span,branches,filters):
        groups[row['ticket']].append(row)
    return [sorted(items,key=lambda r:r['line']) for items in groups.values()]


def posted(ctx, first, last, store):
    current = period.Interval(first.date(),last.date())
    for row in rows(ctx,current,[store]):
        if first<=datetime.fromisoformat(row['at'])<last:
            yield row
