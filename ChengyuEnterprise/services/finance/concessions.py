"""联营核对表及品牌分账。"""


from decimal import Decimal, ROUND_HALF_UP
from infrastructure.runtime import BusinessError
from infrastructure.transport import get,post


def domestic_value(amount):
    # 景福交割单的列值已经折算过一次，核对台沿用商场日清的还原办法。
    return int((Decimal(amount)/Decimal('1.037')).to_integral_value(rounding=ROUND_HALF_UP))


def commission(gross,bp):
    return int((Decimal(gross)*int(bp)/10000).to_integral_value(rounding=ROUND_HALF_UP))


@post('/finance/concession/totals')
def normalize(ctx):
    entries,=ctx.fields('sales')
    rate=int(ctx.data.get('fee_bp',370))
    rows=[]
    for item in entries:
        amount=domestic_value(int(item['received']))
        charge=commission(amount,rate)
        rows.append({
            'merchant':item['merchant'],'amount':amount,'commission':charge,
            'payable':amount-charge,'count':item.get('count',1)
        })
    return {
        'sales':sum(r['amount'] for r in rows),'rows':rows,
        'commission':sum(r['commission'] for r in rows),
        'payable':sum(r['payable'] for r in rows)
    }


@get('/finance/concession/by-brand')
def brands(ctx):
    start=ctx.data.get('from',ctx.today[:8]+'01')
    end=ctx.data.get('to',ctx.today)
    stmt='''SELECT i.brand,COUNT(DISTINCT t.id) AS tickets,SUM(r.net) AS gross,
            SUM(r.returned_amount) AS refunds,SUM(r.qty_milli-r.returned_milli) AS sold_milli
            FROM receipt_row r JOIN ticket t ON r.ticket_id=t.id JOIN item i ON r.sku=i.sku
            WHERE t.store_id=? AND t.business_date BETWEEN ? AND ?
            GROUP BY i.brand ORDER BY gross DESC'''
    lines=ctx.rows(stmt,(ctx.store_id,start,end))
    rate=int(ctx.data.get('fee_bp',370))
    for line in lines:
        sales=line['gross']-line['refunds']
        line['commission']=commission(sales,rate)
        line['payable']=sales-line['commission']
    return {'from':start,'to':end,'rows':lines,
            'commission':sum(i['commission'] for i in lines),
            'payable':sum(i['payable'] for i in lines)}
