"""电话代客建单、常购清单和到店自提共用的目录。"""

from __future__ import annotations

from contextlib import contextmanager
from infrastructure.runtime import BusinessError
from infrastructure.transport import get, post
from infrastructure.regional import office
from services.commerce import gateway, offers
from services.commerce.gateway import command
from services.membership import profiles
from services.retail import catalog
from services.stock import book, layout


@contextmanager
def application(ctx, form):
    request=ctx.data
    try:
        ctx.data=form
        yield
    finally:
        ctx.data=request


def identify(ctx, required=False):
    customer=ctx.data.get('member_id')
    if required and not customer:
        raise BusinessError('请先选取会员')
    if customer:
        return profiles.member(ctx,customer,active=True)


@get('/online/addresses')
def addresses(ctx):
    return command(ctx,'directory/list')


@post('/online/addresses')
def register(ctx):
    identify(ctx,True)
    return command(ctx,'directory/add')


@get('/online/local-address')
def address(ctx):
    return command(ctx,'directory/find')


@post('/online/addresses/<key>/edit')
def edit_address(ctx,key):
    return command(ctx,'directory/update',id=key)


@post('/online/addresses/<key>/prefer')
def prefer(ctx,key):
    return command(ctx,'directory/prefer',id=key)


@post('/online/addresses/<key>/retire')
def retire(ctx,key):
    return command(ctx,'directory/remove',id=key)


@get('/online/favourites')
def favourites(ctx):
    doc=command(ctx,'favourites/index')
    wh=layout.site_of(ctx)
    for row in doc['items']:
        item=catalog.lookup(ctx,row['sku'])
        live=book.get_stock(ctx,wh,item['sku'])
        row['current_price']=item['price']
        row['difference']=item['price']-row['price']
        row['available_milli']=live['available_milli']
        row['on_sale']=bool(item['active'])
        row['reached']=row.get('remind_below') is not None and item['price']<=row['remind_below']
        row['ready']=row['on_sale'] and live['available_milli']>=row['desired']
    return doc


@post('/online/favourites')
def watch(ctx):
    identify(ctx,True)
    sku,=ctx.fields('sku')
    item=catalog.lookup(ctx,sku)
    return command(ctx,'favourites/watch',sku=item['sku'],name=item['name'],price=item['price'])


@post('/online/favourites/<key>/edit')
def update_watch(ctx,key):
    return command(ctx,'favourites/update',id=key)


@post('/online/favourites/<key>/remove')
def remove_watch(ctx,key):
    return command(ctx,'favourites/delete',id=key)


@get('/online/folders')
def folders(ctx):
    return command(ctx,'favourites/folders')


@get('/online/carts')
def carts(ctx):
    return command(ctx,'carts/index')


@get('/online/cart-stats')
def stats(ctx):
    return command(ctx,'carts/stats')


@post('/online/carts')
def create(ctx):
    identify(ctx)
    return command(ctx,'carts/new')


@get('/online/carts/<key>')
def detail(ctx,key):
    return office(ctx,'carts/detail',id=key)


@get('/online/carts/<key>/availability')
def availability(ctx,key):
    cart=detail(ctx,key)
    available=0
    changed=0
    total=0
    for row in cart['lines']:
        sku=row['sku']
        product=catalog.lookup(ctx,sku)
        target=row['warehouse_id']
        balance=book.get_stock(ctx,target,sku)
        row['stock']=balance['available_milli']
        row['current_price']=product['price']
        row['price_updated']=product['price']!=row['unit_price']
        row['orderable']=bool(product['active']) and row['stock']>=row['qty_milli']
        row['current_amount']=(product['price']*row['qty_milli']+500)//1000
        row['remaining_milli']=row['stock']-row['qty_milli']
        if row['selected']:
            total+=row['current_amount']
            changed+=int(row['price_updated'])
            available+=int(row['orderable'])
    cart['matched_prices']=cart['selected']-changed
    cart['available']=available
    cart['estimated']=total
    return cart


def line(ctx, source):
    code=source.get('sku') or source.get('barcode')
    if not code:
        raise BusinessError('需要选择商品或扫描包装码')
    product=catalog.lookup(ctx,code,for_sale=True)
    warehouse=layout.site_of(ctx,source.get('warehouse_id'))
    quantity=int(source.get('qty_milli',1000))
    if quantity<=0:
        raise BusinessError('请填写订货数量')
    if not product['weighted'] and quantity%1000:
        raise BusinessError('整包装订货数量按件填写')
    return {
        'sku':product['sku'],'name':product['name'],'barcode':product['barcode'],
        'unit':product['unit'],'weighted':bool(product['weighted']),
        'unit_price':product['price'],'qty_milli':quantity,
        'currency':ctx.store['currency'],'warehouse_id':warehouse,
        'substitution':source.get('substitution','contact'),
        'special_request':source.get('special_request'),
        'source':source.get('source'),'selected':source.get('selected',True),
        'bundle':source.get('bundle')
    }


@post('/online/carts/<key>/add')
def add(ctx,key):
    lines=[line(ctx,raw) for raw in ctx.data.get('lines') or [ctx.data]]
    return command(ctx,'carts/append',id=key,lines=lines)


@post('/online/carts/<key>/edit')
def update(ctx,key):
    identify(ctx)
    return command(ctx,'carts/edit',id=key)


@post('/online/carts/<key>/adjust')
def adjust(ctx,key):
    if ctx.data.get('warehouse_id'):
        layout.site_of(ctx)
    return command(ctx,'carts/adjust',id=key)


@post('/online/carts/<key>/remove')
def remove(ctx,key):
    return command(ctx,'carts/remove',id=key)


@post('/online/carts/<key>/select')
def select(ctx,key):
    return command(ctx,'carts/pick',id=key)


@post('/online/carts/<key>/merge')
def merge(ctx,key):
    return command(ctx,'carts/merge',id=key)


@post('/online/carts/<key>/transfer')
def transfer(ctx,key):
    return command(ctx,'carts/transfer',id=key)


@post('/online/carts/<key>/close')
def close(ctx,key):
    return command(ctx,'carts/close',id=key)


@post('/online/carts/<key>/from-folder')
def from_folder(ctx,key):
    cart=detail(ctx,key)
    member=cart.get('member_id')
    folder=ctx.data.get('folder','常购')
    if not member:
        raise BusinessError('未登记会员，无法调取常购清单')
    page=1
    rows=[]
    while True:
        doc=office(ctx,'favourites/index',member_id=member,folder=folder,page=page,page_size=80)
        for row in doc['items']:
            rows.append(line(ctx,{'sku':row['sku'],'qty_milli':row['desired'],'source':'favourite'}))
        if len(rows)>=doc['total'] or not doc['items']:
            break
        page+=1
    if not rows:
        raise BusinessError('本店常购清单中没有记录')
    return command(ctx,'carts/append',id=key,lines=rows)


@post('/online/carts/<key>/repeat')
def repeat(ctx,key):
    ref,=ctx.fields('order_id')
    order=gateway.detail(ctx,ref)
    rows=[]
    for item in order['lines']:
        rows.append(line(ctx,{
            'sku':item['sku'],'qty_milli':item['qty_milli'],'source':'reorder',
            'substitution':item.get('substitute'),'special_request':item.get('notes')
        }))
    return command(ctx,'carts/append',id=key,lines=rows)


def checkout_form(ctx,cart):
    if cart['state']!='open':
        raise BusinessError('已归档的清单不能继续结算',409)
    if cart['store_id']!=ctx.store_id:
        raise BusinessError('请向接单门店提交',409)
    lines=[]
    for r in cart['lines']:
        if r['selected']:
            lines.append({'sku':r['sku'],'qty_milli':r['qty_milli'],'warehouse_id':r['warehouse_id'],
                          'substitute':r['substitution'],'notes':r.get('special_request')})
    if not lines:
        raise BusinessError('请选择本次结算的商品')
    member=cart.get('member_id')
    buyer=profiles.member(ctx,member,active=True) if member else {}
    address=cart.get('address') or {}
    form={
        'member_id':member,'coupon':cart.get('offer_code'),'points':cart['points'],
        'delivery':'delivery' if address else 'pickup',
        'recipient':address.get('recipient') or buyer.get('name'),
        'phone':address.get('phone') or buyer.get('phone'),
        'address':address.get('address'),'notes':cart.get('saved_note'),
        'channel':cart['channel'],**ctx.data,'lines':lines
    }
    return {key:value for key,value in form.items() if value is not None}


@post('/online/carts/<key>/quote')
def quote(ctx,key):
    cart=detail(ctx,key)
    with application(ctx,checkout_form(ctx,cart)):
        result=offers.estimate(ctx)
        result.update(cart=key,version=cart['version'],original=cart['amount'])
        return result


@post('/online/carts/<key>/checkout')
def checkout(ctx,key):
    cart=detail(ctx,key)
    form=checkout_form(ctx,cart)
    with application(ctx,form):
        result=gateway.submit(ctx)
    command(ctx,'carts/submit',id=key,order=result['id'])
    return result
