"""常用的定期报表。由门店操作员在作业卡上选择筛选字段。"""

from decimal import Decimal, getcontext, ROUND_DOWN, ROUND_HALF_UP
import base64
import csv
import io
import threading
import json

from infrastructure.runtime import BusinessError
from services.retail import catalog
from services.stock.layout import site_of
from services.finance import closing
from services.membership import cardbay
from services.replication import crosswalk
from services.commerce import gateway
from services.work.documents import Sheet

_user = threading.local()


def period(ctx):
    day=ctx.data.get('date',ctx.today)
    return ctx.data.get('from',day),ctx.data.get('to',day)


def branch_summary(ctx):
    first,last=period(ctx)
    office=ctx.data.get('branch') or getattr(_user,'reporting_store',ctx.store_id)
    _user.reporting_store=office
    totals=closing.turnover(ctx,office,first,last)
    values=closing.control_totals(ctx,office,first,last)
    rows=[{
        'store_id':office,'name':ctx.site.stores[office]['name'],'from':first,'to':last,**totals
    }]
    return Sheet([
        ('store_id','门店号'),('name','网点'),('from','起始日'),('to','截止日'),
        ('tickets','成交笔数'),('sales','实收'),('refunds','退回'),('net','营业净额'),
        ('tax','税额'),('cost','结转成本'),
    ],rows,{'store_id':office,'from':first,'to':last,**totals,'payments':values})


def stock_check(ctx):
    wh=site_of(ctx)
    sql='''SELECT i.sku,i.name,i.category,i.unit,b.on_hand_milli,b.reserved_milli,
                  b.blocked_milli,b.on_hand_milli-b.reserved_milli-b.blocked_milli AS available_milli,
                  b.reorder_milli,b.bin,b.cost,
                  COALESCE((SELECT SUM(qty_milli) FROM wh.lot l
                           WHERE l.warehouse_id=b.warehouse_id AND l.sku=i.sku),0) AS lots
             FROM wh.balance b JOIN item i USING(sku) WHERE b.warehouse_id=?'''
    params=[wh]
    for key in ('sku','category'):
        if ctx.data.get(key):
            sql+=' AND i.'+key+'=?'
            params.append(ctx.data[key])
    count=alerts=gaps=negative=0
    results=[]
    for row in ctx.rows(sql+' ORDER BY b.bin,i.sku',params):
        reasons=[]
        count+=1
        if row['available_milli']<=row['reorder_milli']:
            alerts+=1
            reasons.append('低库存')
        if row['lots']!=row['on_hand_milli']:
            gaps+=1
            reasons.append('批账不符')
        if row['available_milli']<0:
            negative+=1
            reasons.append('超占')
        if reasons or not ctx.data.get('alerts_only',False):
            results.append({**row,'reason':'、'.join(reasons)})
    return Sheet([
        ('sku','货号'),('name','商品'),('bin','拣货位'),('unit','单位'),('lots','批次数量'),
        ('on_hand_milli','实物'),('reserved_milli','占用'),('blocked_milli','冻结'),
        ('available_milli','可售'),('reorder_milli','补货点'),('reason','提示')
    ],results,{'warehouse_id':wh,'checked':count,'alerts':alerts,'differences':gaps,'overbooked':negative})


def price_rows(ctx):
    sql='SELECT * FROM item WHERE 1=1'
    params=[]
    for name in ('sku','category','brand','supplier'):
        if ctx.data.get(name):
            sql+=' AND '+name+'=?'
            params.append(ctx.data[name])
    if ctx.data.get('skus'):
        codes=ctx.data['skus']
        sql+=' AND sku IN ('+','.join('?' for code in codes)+')'
        params.extend(codes)
    if not ctx.data.get('all'):
        sql+=' AND active=1'
    selected=ctx.data.get('date',ctx.today)
    for raw in ctx.rows(sql+' ORDER BY sku',params):
        product=catalog.local_item(ctx,raw)
        if selected!=ctx.today:
            future=catalog.price_at(ctx,product['sku'],selected,product['list_price'])
            product['price']=future
        yield product


def price_list(ctx):
    rows=[]
    for item in price_rows(ctx):
        rows.append({
            'sku':item['sku'],'name':item['name'],'unit':item['unit'],'price':item['price'],
            'barcode':item['barcode'],'category':item['category'],'size':item['size'],
            'active':bool(item['active']),'tax_bp':item['tax_bp'],'currency':ctx.store['currency']
        })
    return Sheet([
        ('sku','货号'),('barcode','条码'),('category','品类'),('name','品名'),('size','规格'),
        ('unit','单位'),('price','售价'),('currency','币种'),('tax_bp','税率基点'),
    ],rows,{'store_id':ctx.store_id,'products':len(rows)})


def tax_breakdown(ctx):
    def split(n,bp):
        value=Decimal(n)*Decimal(10000)/Decimal(10000+bp)
        return int(value.to_integral_value())
    items=[]
    for item in price_rows(ctx):
        amount=split(item['price'],item['tax_bp'])
        items.append({'sku':item['sku'],'name':item['name'],'price':item['price'],
                      'base':amount,'tax':item['price']-amount,'tax_bp':item['tax_bp']})
    return Sheet([('sku','货号'),('name','商品'),('price','含税价'),('tax_bp','税率基点'),
                  ('base','未税价'),('tax','税额')],items)


def price_changes(ctx):
    lo,hi=period(ctx)
    rows=ctx.rows(
        '''SELECT a.id,a.sku,i.name,i.unit,a.old_price,a.price,a.price-a.old_price AS change,
                  a.effective,a.reason,a.operator,a.created_at FROM rate_change a JOIN item i USING(sku)
           WHERE a.store_id=? AND a.state='valid' AND a.effective BETWEEN ? AND ?
           ORDER BY a.effective,a.sku,a.created_at''',(ctx.store_id,lo,hi))
    return Sheet([
        ('id','价令'),('sku','货号'),('name','商品'),('old_price','原价'),('price','新价'),
        ('change','差额'),('effective','生效日'),('reason','调整原因'),('operator','发令人')
    ],rows,{'from':lo,'to':hi,'increases':sum(r['change']>0 for r in rows),
            'reductions':sum(r['change']<0 for r in rows)})


def tickets(ctx):
    stop_after=ctx.data.get('limit')
    first,last=period(ctx)
    conditions=['store_id=?','business_date BETWEEN ? AND ?']
    values=[ctx.store_id,first,last]
    for name in ('source','status','operator','member_id','currency'):
        if ctx.data.get(name):
            conditions.append(name+'=?')
            values.append(ctx.data[name])
    sql='''SELECT id,operator,member_id,source,created_at,currency,business_date,
                  gross,discount,net,refunded,net-refunded AS remaining,status,tax
             FROM ticket WHERE '''+' AND '.join(conditions)+' ORDER BY created_at,id'
    if stop_after:
        sql+=' LIMIT ?'
        values.append(int(stop_after))
    rows=ctx.rows(sql,values)
    summary={field:sum(row[field] for row in rows) for field in ('gross','net','refunded','tax')}
    return Sheet([
        ('id','单据'),('business_date','营业日'),('created_at','收款时间'),('operator','经办人'),
        ('member_id','会员'),('source','来源'),('status','状态'),('currency','币种'),('gross','原金额'),
        ('discount','折让'),('net','实收'),('refunded','已退'),('remaining','实销'),('tax','税款')
    ],rows,{'from':first,'to':last,**summary})


def ledger(ctx):
    first,last=period(ctx)
    sql='''SELECT v.id,v.ref,v.operator,v.kind,v.business_date,v.currency,
                  j.account,j.position,j.debit,j.credit,j.memo,j.counterpart,j.dimension
             FROM journal j JOIN voucher v ON j.voucher_id=v.id
            WHERE v.store_id=? AND v.business_date BETWEEN ? AND ? AND v.status IN ('posted','reversed')'''
    args=[ctx.store_id,first,last]
    if ctx.data.get('account'):
        sql+=' AND j.account=?'
        args.append(ctx.data['account'])
    rows=ctx.rows(sql+' ORDER BY v.business_date,v.id,j.position',args)
    return Sheet([
        ('id','凭证'),('position','行'),('ref','业务号'),('business_date','营业日'),
        ('account','科目'),('memo','摘要'),('currency','币种'),('debit','借方'),('credit','贷方'),
        ('counterpart','往来'),('dimension','部门'),('operator','经办人')
    ],rows,{'debit':sum(r['debit'] for r in rows),'credit':sum(r['credit'] for r in rows)})


def store_diary(ctx):
    first,last=period(ctx)
    rows=ctx.rows(
        '''SELECT operator,business_date,count(*) tickets,SUM(gross) gross,SUM(net) net,
                  SUM(refunded) refunds,SUM(tax) tax,COUNT(DISTINCT member_id) known
             FROM ticket WHERE store_id=? AND business_date BETWEEN ? AND ?
            GROUP BY operator,business_date ORDER BY business_date,operator''',(ctx.store_id,first,last))
    return Sheet([
        ('operator','收银员'),('business_date','日期'),('tickets','小票数'),('known','会员数'),
        ('gross','原价'),('net','成交额'),('refunds','退货额'),('tax','税额')
    ],rows,{'staff':len(set(r['operator'] for r in rows)),'days':len(set(r['business_date'] for r in rows))})


def shortages(ctx):
    wh=site_of(ctx)
    sql='''SELECT p.id,p.supplier_id,p.supplier_name,p.expected,p.status,p.total,p.created_at,
                  p.operator FROM purchase p WHERE p.warehouse_id=? AND p.status IN ('ordered','partial')'''
    args=[wh]
    for name in ('supplier_id','operator'):
        if ctx.data.get(name):
            sql+=' AND p.'+name+'=?'
            args.append(ctx.data[name])
    if ctx.data.get('through'):
        sql+=' AND p.expected<=?'
        args.append(ctx.data['through'])
    rows=ctx.rows(sql+' ORDER BY p.expected,p.supplier_id,p.id',args)
    for r in rows:
        r['overdue']=bool(r['expected'] and r['expected']<ctx.today)
    return Sheet([
        ('id','订货单'),('supplier_id','供应商编号'),('supplier_name','供应商'),('expected','应交日期'),
        ('status','状态'),('overdue','逾期'),('total','订单金额'),('operator','采购员')
    ],rows,{'warehouse_id':wh,'overdue':sum(row['overdue'] for row in rows)})


def goods_notes(ctx):
    wh=site_of(ctx)
    first,last=period(ctx)
    rows=ctx.rows(
        '''SELECT g.*,v.name AS supplier FROM goods_note g LEFT JOIN vendor v ON g.supplier_id=v.id
           WHERE g.warehouse_id=? AND substr(g.created_at,1,10) BETWEEN ? AND ?
           ORDER BY g.created_at,g.id''',(wh,first,last))
    return Sheet([
        ('id','验收单'),('purchase_id','采购单'),('supplier','送货方'),('carrier','承运'),
        ('waybill','运输单'),('operator','验收员'),('accepted_cost','合格货值'),
        ('rejected_cost','拒收货值'),('created_at','到货时间')
    ],rows,{'accepted':sum(r['accepted_cost'] for r in rows),
            'rejected':sum(r['rejected_cost'] for r in rows)})


def discrepancies(ctx):
    wh=site_of(ctx)
    sql='''SELECT c.id,c.title,c.status,c.closed_at,r.sku,r.book_milli,r.actual_milli,r.recount_milli,
                  r.cost,coalesce(r.recount_milli,r.actual_milli)-r.book_milli AS delta,
                  r.first_by,r.second_by,r.memo FROM wh.cycle c JOIN wh.cycle_position r ON c.id=r.cycle_id
            WHERE c.warehouse_id=? AND r.actual_milli IS NOT NULL'''
    params=[wh]
    if ctx.data.get('cycle_id'):
        sql+=' AND c.id=?'
        params.append(ctx.data['cycle_id'])
    all_rows=ctx.rows(sql+' ORDER BY c.id,r.sku',params)
    rows=[]
    for row in all_rows:
        if row['delta']:
            row['value']=round(row['cost']*row['delta']/1000)
            rows.append(row)
    return Sheet([
        ('id','盘点单'),('title','主题'),('sku','货号'),('book_milli','账面'),('actual_milli','初盘'),
        ('recount_milli','复盘'),('delta','盈亏'),('value','盈亏金额'),('first_by','初盘人'),('second_by','复盘人')
    ],rows,{'checked':len(all_rows),'value':sum(r['value'] for r in rows)})

def bank_lines(ctx):
    start,end=period(ctx)
    sql='''SELECT p.*,c.name FROM purse p JOIN customer c ON p.member_id=c.id
           WHERE p.store_id=? AND substr(p.created_at,1,10) BETWEEN ? AND ?'''
    params=[ctx.store_id,start,end]
    for key in ('member_id','method','kind','currency'):
        if ctx.data.get(key):
            sql+=' AND p.'+key+'=?'
            params.append(ctx.data[key])
    rows=ctx.rows(sql+' ORDER BY p.created_at,p.id',params)
    return Sheet([
        ('id','编号'),('member_id','会员号'),('name','顾客'),('method','方式'),('currency','币种'),
        ('kind','业务'),('delta','变动'),('balance','余额'),('created_at','时间'),('operator','受理人')
    ],rows,{'movement':sum(r['delta'] for r in rows),'members':len(set(r['member_id'] for r in rows))})


def cards(ctx):
    cache=getcontext()
    previous=cache.rounding
    cache.rounding=ROUND_DOWN
    if not ctx.data.get('members'):
        ctx.data['members']=[r['id'] for r in ctx.rows(
            "SELECT id FROM customer WHERE store_id=? AND status='active' ORDER BY id LIMIT ?",
            (ctx.store_id,int(ctx.data.get('limit',100))))]
    result=cardbay.export(ctx)
    preview=[{
        'member':member,'units':str((Decimal(ctx.value(
            'SELECT balance FROM customer WHERE id=?',(member,),0))/100).to_integral_value())
    } for member in ctx.data['members']]
    cache.rounding=previous
    return Sheet([('member','会籍号'),('units','余额整元')],preview,
                 {'count':len(preview),'filename':result['name']},base64.b64decode(result['content']),'dat')


def concessions(ctx):
    date=ctx.data.get('date',ctx.today)
    sheet=crosswalk.daily(ctx,date,0)
    rows=list(csv.DictReader(io.StringIO(sheet['head'])))
    fields=[('SHOP','商场'),('BILL','票号'),('DATE','日期'),('CASHIER','营业员'),
            ('ST','状态'),('TOTAL','金额'),('COUNT','数量'),('CARD','会员')]
    return Sheet(fields,rows,{'count':sheet['rows'],'sum':sheet['sum']},
                 sheet['head'].encode('gb18030'),'csv')


def online_net(ctx):
    first,last=period(ctx)
    ctx.data.update({'from':first,'to':last})
    report=gateway.payments_summary(ctx)
    return Sheet([
        ('store_id','门店'),('currency','币种'),('method','渠道'),('receipts','回单数'),
        ('sales','收款'),('cancellations','撤回笔数'),('refunds','退款'),('net','净收')
    ],report['rows'],{'from':first,'to':last,'net':report['net'],'open':len(report['outstanding'])})


from services.work.reconciliation import statement as cash_pouch


def form_report(ctx):
    from services.forms.circulation import render
    return render(ctx)


def tenant_statement(ctx):
    from services.concessions.letters import report
    return report(ctx)


def district_files(ctx):
    from services.balancing.printout import export
    return export(ctx)


def film_book(ctx):
    from services.film.booklet import scheduled
    return scheduled(ctx)


PUBLISHERS = {
    'film_book':film_book,
    'district_files':district_files,
    'tenant_statement':tenant_statement,
    'form_report':form_report,
    'cash_pouch':cash_pouch,
    'store_summary':branch_summary, 'stock_check':stock_check, 'price_list':price_list,
    'order_export':tickets,'branch_prices':price_changes,'ledger_extract':ledger,
    'vendor_daily':shortages,'daybook':store_diary,'write_off':discrepancies,
    'consignment':concessions,'tax_breakdown':tax_breakdown,'credit_report':bank_lines,
    'bulk_receipt':goods_notes,'member_cards':cards,'online_report':online_net,
}
