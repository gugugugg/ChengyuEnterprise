"""各店按原单、卡号、凭证或货号向区域柜面请求服务。"""

from infrastructure.runtime import BusinessError
from infrastructure.transport import get,post
from services.finance import journal
from services.membership import profiles
from services.retail import trade
from services.stock import book as stock
from . import links


FIELDS={
    'sales': [
        ('business_date','销售日'),('net','实收'),('discount','折扣'),('tax','销售税'),
        ('refunded','累计已退'),('remaining','剩余可退'),('member_id','会员号')
    ],
    'club':[
        ('name','姓名'),('tier','级别'),('status','会籍'),('balance','余额'),('points','积分'),
        ('lifetime_visits','购买次数'),('lifetime_spend','累计消费')
    ],
    'inventory':[
        ('bin','货位'),('on_hand_milli','实存'),('reserved_milli','已占'),('blocked_milli','暂缓'),
        ('available_milli','可售'),('cost','成本')
    ],
    'ledger':[
        ('kind','类别'),('ref','原单'),('memo','摘要'),('status','入账进度'),
        ('debit','借方'),('credit','贷方')
    ]
}


def home(ctx,book,key):
    if ctx.data.get('home'):
        return ctx.data['home']
    if book in ('sales','ledger'):
        table='ticket' if book=='sales' else 'voucher'
        return ctx.value('SELECT store_id FROM '+table+' WHERE id=?',(key,),ctx.store_id)
    return ctx.store_id


def local(ctx,owner,book,key):
    if book=='sales':
        data=trade.get_ticket(ctx,key)
        data['remaining']=data['net']-data['refunded']
        for row in data['lines']:
            row['available_milli']=row['qty_milli']-row['returned_milli']
            row['available']=row['net']-row['returned_amount']
    elif book=='club':
        data=profiles.member(ctx,key)
    elif book=='inventory':
        depot=ctx.site.stores[owner]['warehouse_id']
        data=stock.get_stock(ctx,depot,key)
        data.update(id=key)
    elif book=='ledger':
        data=journal.detail(ctx,key)
        data['debit']=sum(r['debit'] for r in data['lines'])
        data['credit']=sum(r['credit'] for r in data['lines'])
    else:
        raise BusinessError('请从主办通知中选业务册')
    return data


def differences(book,branch,region):
    if not branch or not region:
        return []
    comparison=[]
    for field,label in FIELDS[book]:
        before,after=branch.get(field),region.get(field)
        gap=None
        if isinstance(before,int) and isinstance(after,int):
            gap=after-before
        comparison.append(dict(field=field,title=label,branch=before,region=after,
                               gap=gap,equal=before==after))
    return comparison


def result(ctx,book,key):
    owner=home(ctx,book,key)
    if links.available(ctx):
        answer=links.call(ctx,'enquiry',book=book,home=owner,reference=key)
        seat=answer['seat']
        center=answer['result']
    else:
        seat=dict(home=owner,book=book,route='branch',basis='查阅门店原件')
        center=None
    try:
        record=local(ctx,owner,book,key)
    except BusinessError:
        if not center:
            raise
        record=None
    comparison=differences(book,record,center)
    effective=seat['route']=='central' and center is not None
    outcome=center if effective else record
    return dict(book=book,id=key,home=owner,seat=seat,branch=record,region=center,
                source='central' if effective else 'branch',data=outcome,comparison=comparison,
                pending=seat['route']=='central' and center is None,
                discrepancies=sum(not r['equal'] for r in comparison))


@get('/agency/lookup/<book>/<key>')
def lookup(ctx,book,key):
    return result(ctx,book,key)


@post('/agency/lookup/<book>/<key>/note')
def enquire(ctx,book,key):
    form=result(ctx,book,key)
    body=dict(issuer=form['seat'].get('mandate'),flow=form['source'],unreceived=form['pending'],
              differences=[r for r in form['comparison'] if not r['equal']])
    links.action(ctx,'lookup',form['home'],key if book=='sales' else None,ref=key,source=book,
                 note=ctx.data.get('note'),result=body)
    return form


@get('/agency/search')
def search(ctx):
    return links.call(ctx,'search')


@get('/agency/supply')
def supply(ctx):
    reply=links.call(ctx,'supply')
    for line in reply['offers']:
        pos=line['position']
        record=stock.get_stock(ctx,line['warehouse'],reply['sku'])
        line['name']=record['name']
        line['unit']=record['unit']
        line['primary_bin']=pos['location']
        line['book_stock']=record['available_milli']
        line['movement']=record['available_milli']-line['available']
    return reply


@get('/agency/accounts')
def accounts(ctx):
    return links.call(ctx,'accounts')


@get('/agency/origins/<key>')
def origin(ctx,key):
    query=result(ctx,'sales',key)
    receipt=query['branch'] or query['region']
    site=ctx.site.stores[receipt['store_id']]
    record=dict(ticket=key,sale=receipt['store_id'],outlet=ctx.store_id,
                state=receipt.get('status'),source=query['source'],outlet_name=ctx.store['name'],
                sale_name=site['name'],currency=site['currency'],amount=receipt['net'],
                assigned=query['seat'].get('clerk'),center=query['seat'].get('office'))
    record['same_currency']=receipt['currency']==ctx.store['currency']
    record['same_warehouse']=site['warehouse_id']==ctx.store['warehouse_id']
    record['same_store']=record['sale']==ctx.store_id
    record['in_service']=bool(query['source']=='central' and query['seat'].get('available'))
    record['receipt']=query['data']
    record['preliminary']=query['pending']
    record['customer']=None
    if receipt.get('member_id'):
        member=profiles.member(ctx,receipt['member_id'])
        record['customer']={k:member[k] for k in ('id','name','tier','status','store_id')}
    record['cases']=ctx.rows(
        '''SELECT id,store_id,kind,status,assigned,reason,created_at,refund_id
           FROM service_case WHERE order_id=? ORDER BY created_at DESC''',(key,))
    record['refunds']=ctx.rows(
        '''SELECT id,store_id,status,amount,reason,created_at FROM refund WHERE order_id=?
           ORDER BY created_at DESC''',(key,))
    record['pending']=ctx.rows(
        """SELECT id,store_id,operator,created_at,status,amount FROM agency_copy
           WHERE ticket=? AND status NOT IN ('expired','cancelled','declined','paid')""",(key,))
    return record
