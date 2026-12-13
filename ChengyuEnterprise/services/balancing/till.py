"""销售、售后和收款核对。"""

from services.stock.book import as_money
from .working import Table,key,source,text,amount,number,units


def tickets(scope):
    left=scope.local(
        '''SELECT id,business_date,member_id,operator,source,shift_id,gross,discount,net,tax,
                  ex_tax,refunded,currency,created_at FROM ticket
           WHERE store_id=? AND business_date BETWEEN ? AND ? ORDER BY business_date,id''')
    right=scope.pages('sales')
    return Table(
        '按原票号核收款、税额和已退额',[key('ticket','小票号',branch='id')],[
            text('day','营业日期',branch='business_date',region='business_day'),
            text('shift','班号',branch='shift_id',region='shift_no'),
            text('member_id','会籍号'),text('operator','收款人'),text('source','来源'),
            text('currency','币别'),amount('gross','原价'),amount('discount','折让'),
            amount('net','实收'),amount('tax','税额'),amount('ex_tax','未税收入'),
            amount('refunded','已退')
        ],source('门店小票',left,stamp='created_at'),source('中心销售',right,'ticket','paid_at'))


def returns(scope):
    left=scope.local(
        '''SELECT id,order_id,sale_store,shift_id,business_date,member_id,amount,tax,method,
                  disposition,created_at FROM refund
           WHERE store_id=? AND business_date BETWEEN ? AND ? ORDER BY business_date,id''')
    return Table(
        '按原退货号核对跨店受理和退款金额',[key('refund_no','退款号',branch='id')],[
            text('ticket','原小票',branch='order_id'),text('sale_store','销售店'),
            text('day','办理日',branch='business_date',region='business_day'),
            text('shift','班次',branch='shift_id',region='shift_no'),
            text('member_id','会员'),text('method','退款方式'),text('disposition','品相'),
            amount('amount','退款额'),amount('tax','冲回税金')
        ],source('退货存根',left,stamp='created_at'),source('地区售后簿',scope.pages('returns'),'refund_no','issued'))


def revenue(scope):
    rows=scope.local(
        '''SELECT t.id,t.business_date AS day,t.net AS sales,t.tax AS tax,0 AS refunds,0 AS return_tax,
                  t.discount AS discount,1 AS tickets,0 AS credits
           FROM ticket t WHERE t.store_id=? AND t.business_date BETWEEN ? AND ?
           UNION ALL
           SELECT r.id,r.business_date,0,0,r.amount,r.tax,0,0,1
           FROM refund r WHERE r.store_id=? AND r.business_date BETWEEN ? AND ?
           ORDER BY day,id''',scope.date_args*2)
    for row in rows:
        row['net']=row['sales']-row['refunds']
        row['ex_tax']=row['net']-row['tax']+row['return_tax']
    daily=scope.ask('daily')['items']
    return Table(
        '按营业日汇总本店销售与实际售后',[key('day','营业日','business')],[
            number('tickets','销售笔数'),number('credits','售后笔数'),amount('sales','销售额'),
            amount('refunds','实际退款'),amount('net','净收入'),amount('tax','销售税额'),
            amount('return_tax','冲回税额'),amount('ex_tax','未税额'),amount('discount','折让')
        ],source('营业原单',rows),source('中心日报',daily,'day'),'sum')


def goods(scope):
    rows=scope.local(
        '''SELECT t.id,r.sku,r.qty_milli AS units_milli,r.net AS sales,0 AS refunds,r.net,
                  r.tax,r.cost AS rate FROM ticket t JOIN receipt_row r ON r.ticket_id=t.id
           WHERE t.store_id=? AND t.business_date BETWEEN ? AND ?
           UNION ALL
           SELECT x.id,d.sku,-d.qty_milli,0,d.amount,-d.amount,-d.tax,d.cost
           FROM refund x JOIN refund_detail d ON x.id=d.refund_id
           WHERE x.store_id=? AND x.business_date BETWEEN ? AND ?''',scope.date_args*2)
    for row in rows:
        row['cost']=as_money(row.pop('rate'),row['units_milli'])
    return Table(
        '按商品合并退售数量和结转成本',[key('sku','货号')],[
            units('units_milli','销售净量'),amount('sales','营业额'),amount('refunds','退款'),
            amount('net','净收入'),amount('cost','销售成本'),amount('tax','净税额')
        ],source('门店明细',rows),source('地区商品汇总',scope.pages('turnover'),'sku'),'sum')


def payments(scope):
    records=scope.local(
        '''SELECT t.id AS document,t.business_date AS day,t.change,t.shift_id AS shift_no,
                  p.position AS position_no,p.method,p.reference,p.amount
           FROM ticket t JOIN tender p ON p.ticket_id=t.id
           WHERE t.store_id=? AND t.business_date BETWEEN ? AND ?
           UNION ALL
           SELECT r.id,r.business_date,0,r.shift_id,c.position,c.method,c.reference,-c.amount
           FROM refund r JOIN refund_channel c ON r.id=c.refund_id
           WHERE r.store_id=? AND r.business_date BETWEEN ? AND ?
           ORDER BY document,position_no''',scope.date_args*2)
    accounted=set()
    for row in records:
        row['net']=row['amount']
        if row['method']=='cash' and row['document'] not in accounted:
            row['net']-=row['change']
            accounted.add(row['document'])
        yield row


def channels(scope):
    return Table(
        '按营业日及收款渠道汇总，现金扣一次找零',[
            key('day','营业日','business',region='business_day'),key('method','渠道','payment')
        ],[amount('amount','收退原额'),amount('net','扣找零净额')],
        source('原单付款记录',payments(scope),'document'),source('中心渠道汇总',scope.pages('tenders'),'document'),
        'sum')


def references(scope):
    return Table(
        '逐条核对收款与退款路径',[
            key('document','单号'),key('position_no','次序','number')
        ],[text('method','方式'),text('reference','外部流水'),amount('amount','原额')],
        source('本店渠道回执',payments(scope),'document'),source('地区入账路径',scope.pages('tenders'),'document'))


def paid(scope):
    left=scope.ask('daily')['items']
    return Table(
        '中心逐日收入和分录收款核销',[key('day','日期','business',region='business_day')],
        [amount('net','净收款')],source('地区收入日报',left,'day'),
        source('地区付款明细',scope.pages('tenders'),'document'),'sum')


def visit(scope):
    rows=scope.local(
        '''SELECT id,member_id,net AS sales,refunded AS refunds,net-refunded AS retained,
                  discount,tax,1 AS tickets FROM ticket
           WHERE store_id=? AND business_date BETWEEN ? AND ?''')
    return Table(
        '按原销售单所属会员汇总贡献',[key('member','会员号',branch='member_id',region='code')],[
            number('tickets','消费次数'),amount('sales','收款'),amount('refunds','已退'),
            amount('retained','留存额'),amount('discount','折扣'),amount('tax','销售税')
        ],source('门店销售票',rows),source('地区顾客贡献',scope.pages('visits',group='member'),'code'),'sum')
