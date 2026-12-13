"""门店经营视图字段。"""

from dataclasses import dataclass
from infrastructure.runtime import BusinessError
from services.retail.trade import ACCEPTED
from .period import WEEK_NAMES


@dataclass(frozen=True)
class Dimension:
    label: str
    sale: str
    credit: str | None = None
    caption: str | None = None
    ordered: bool = False

    def key(self, is_refund=False):
        return self.credit if is_refund and self.credit is not None else self.sale


BILLING = {
    'day':Dimension('营业日','t.business_date','r.business_date',ordered=True),
    'month':Dimension('月份','substr(t.business_date,1,7)','substr(r.business_date,1,7)',ordered=True),
    'week':Dimension('周次',"strftime('%Y-W%W',t.business_date)",
                     "strftime('%Y-W%W',r.business_date)",ordered=True),
    'weekday':Dimension('星期',"strftime('%w',t.business_date)","strftime('%w',r.business_date)",ordered=True),
    'year':Dimension('年度','substr(t.business_date,1,4)','substr(r.business_date,1,4)',ordered=True),
    'hour':Dimension('整点时段',"strftime('%H',t.created_at)","strftime('%H',r.created_at)",ordered=True),
    'operator':Dimension('营业员',"coalesce(t.operator,'服务台')"),
    'source':Dimension('销售来源',"coalesce(t.source,'pos')"),
    'member':Dimension('会员',"coalesce(t.member_id,'*')",caption='c.name'),
    'tier':Dimension('会员等级',"coalesce(c.tier,'散客')"),
    'shift':Dimension('班次',"coalesce(t.shift_id,'-')","coalesce(r.shift_id,'-')"),
    'method':Dimension('收款方式','p.method'),
    'store':Dimension('网点','t.store_id','r.store_id'),
    'all':Dimension('合计',"'ALL'")
}

GOODS = {
    'category':Dimension('部门',"coalesce(i.category,'服务')"),
    'brand':Dimension('品牌',"coalesce(i.brand,'自营')"),
    'supplier':Dimension('供应商',"coalesce(i.supplier,'*')",caption='v.name'),
    'sku':Dimension('货号','d.sku',caption='d.name'),
    'unit':Dimension('计量单位',"coalesce(i.unit,'项')"),
    'origin':Dimension('产地',"coalesce(i.origin,'其他')"),
    'tax':Dimension('销项税档',"coalesce(d.tax_bp,0)","coalesce(o.tax_bp,0)"),
    'price':Dimension('单价区间',
                      "CASE WHEN d.price<1000 THEN 'S' WHEN d.price<5000 THEN 'M' "
                      "WHEN d.price<20000 THEN 'L' ELSE 'XL' END",
                      "CASE WHEN o.price<1000 THEN 'S' WHEN o.price<5000 THEN 'M' "
                      "WHEN o.price<20000 THEN 'L' ELSE 'XL' END")
}

DIMENSIONS = {**BILLING,**GOODS}
PRICE_BANDS = {'S':'不足 10','M':'10 至 50','L':'50 至 200','XL':'200 及以上'}
SOURCES = {'pos':'门店收银','online':'线上商城','kiosk':'自助收银','service':'客服柜台','mobile':'移动收银'}
PAYMENTS = {**ACCEPTED,'platform':'线上代收','voucher':'商场券','account':'挂账'}


def descriptor(name):
    if name not in DIMENSIONS:
        raise BusinessError('请选择已发布的分析维度')
    return DIMENSIONS[name]


def caption(ctx, name, key, raw):
    if name=='hour':
        number = int(key)
        return '%02d:00–%02d:00' % (number,number+1)
    if name=='method':
        return PAYMENTS.get(key,key)
    if name=='source':
        return SOURCES.get(key,key)
    if name=='weekday':
        return WEEK_NAMES[int(key)]
    if name=='store':
        return ctx.site.stores[key]['name']
    if name=='price':
        return PRICE_BANDS[key]
    if name=='tax':
        return '%g%%' % (int(key)/100)
    if key=='*' and name in ('member','supplier'):
        return {'member':'散客','supplier':'未分配'}[name]
    if name=='all':
        return '全部业务'
    return raw or str(key)


def money_group(code):
    return code=='method'


def filters(form, refund=False):
    office = 'r' if refund else 't'
    clauses = []
    values = []
    for field,column in (
        ('sku','d.sku'),('category','i.category'),('supplier','i.supplier'),
        ('brand','i.brand'),('member_id','t.member_id'),('tier','c.tier'),
        ('shift_id',office+'.shift_id'),('operator',office+'.operator'),('source','t.source'),
        ('origin','i.origin'),('unit','i.unit')
    ):
        if form.get(field):
            clauses.append(column+'=?')
            values.append(form[field])
    if form.get('customer_type')=='member':
        clauses.append('t.member_id IS NOT NULL')
    if form.get('customer_type')=='guest':
        clauses.append('t.member_id IS NULL')
    if form.get('product_type')=='goods':
        clauses.append("d.sku<>'SRV-FREIGHT'")
    if form.get('product_type')=='service':
        clauses.append("d.sku='SRV-FREIGHT'")
    if form.get('method'):
        check = ('refund_channel a WHERE a.refund_id=r.id' if refund else
                 'tender a WHERE a.ticket_id=t.id')
        clauses.append('EXISTS(SELECT 1 FROM '+check+' AND a.method=?)')
        values.append(form['method'])
    if form.get('campaign'):
        clauses.append('t.offers LIKE ?')
        values.append('%'+form['campaign']+'%')
    return clauses,values
