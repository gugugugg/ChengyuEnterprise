"""商品部的签面工作样。起讫日期按柜上营业日。"""

from decimal import Decimal, ROUND_HALF_UP

from foundation import rail_port as driver
from infrastructure.runtime import BusinessError
from infrastructure.transport import get,post
from services.merchandise.baskets import codes
from services.retail import catalog
from services.switchover import reading
from . import rack


BASIS={'kg':1000,'jin':500,'100g':100,'piece':1000}
UNITS={'kg':'千克','jin':'500克','100g':'100克','piece':'件','pack':'包'}


def price(amount,grams):
    return int((Decimal(amount)*grams/1000).quantize(Decimal(1),rounding=ROUND_HALF_UP))


def screen_value(value,slot):
    if value is None:
        return None
    grams=BASIS.get(slot['unit'],slot['package_milli'])
    return price(value,grams)


def current(ctx,panel,slot,day):
    if slot['edition']=='desk':
        name=panel['desk']
        if not name:
            raise BusinessError('该批价签尚未指定领册柜组')
        copy=reading.publication(ctx,name,'item',slot['stock'],day)
        if copy:
            info=reading.as_item(ctx,copy)
            return info,copy['pack']
        raise BusinessError('%s 未在 %s 的在用商品册中'%(slot['stock'],name))
    item=catalog.register_lookup(ctx,slot['sku'])
    if day!=ctx.today:
        item['price']=catalog.price_at(ctx,item['sku'],day,item['list_price'])
    if slot['edition']=='scale':
        key=ctx.one('SELECT * FROM till.scale_key WHERE device_id=? AND sku=?',
                    (panel['printer'],slot['sku']),missing='指定秤台还未下载这个货号')
        item['price']=key['price']
        item['name']=key['name']
        return item,'秤台 '+str(key['plu'])
    change=ctx.one(
        """SELECT id,effective FROM rate_change
           WHERE sku=? AND store_id=? AND state='valid' AND effective<=?
           ORDER BY effective DESC,created_at LIMIT 1""",(slot['sku'],ctx.store_id,day))
    return item,change['id'] if change else '价目表'


def label_value(raw,slot):
    if slot['face']=='paper' and slot['unit']=='jin':
        return price(raw,500)
    return raw


def item_number(sku):
    return int(sku[1:]) if sku.startswith('P') and sku[1:].isdigit() else 0


def draft(ctx,box,slot,day,generation,data):
    item,source=current(ctx,box,slot,day)
    mode=data.get('offer','standard')
    date1=data.get('first_day')
    date2=data.get('last_day')
    advertised=item['price']
    if mode in ('special','member'):
        amount=data.get('additional')
        if amount is None:
            rate=data.get('discount_bp')
            if rate is None:
                raise BusinessError('请登记促销价或折让幅度')
            amount=price(advertised,Decimal(10000-int(rate))/10)
    else:
        amount=0
    # 门前橙色套筒写两面，底色由牌架配色决定。
    mark=bool(item['list_price'] and item['list_price']!=advertised)
    model={
        'address':slot['address'],'printing':generation,'item_number':item_number(item['sku']),
        'sku':item['sku'],'currency':ctx.store['currency'],'title':data.get('title') or slot['heading'] or item['name'],
        'unit':slot['unit'],'face':slot['face'],'package_milli':slot['package_milli'],
        'tail':data.get('tail') or slot['tail'] or item['origin'],'tint':data.get('tint',0),
        'first_day':date1,'last_day':date2,'price':label_value(advertised,slot),
        'additional':label_value(int(amount),slot),'reference':label_value(item['list_price'],slot),
        'right':bool(data.get('right')),'special':mode=='special','member':mode=='member','prior':mark,
        'clear':mode=='clear','paused':mode=='pause' or not item['active'],
    }
    return {
        'source':source,'article':item['name'],'binding':slot['binding'],'supply':slot['edition'],
        'listed':advertised,'method':mode,'form':model,'barcode':item['barcode'],
        'reduced':int(amount),'expected':screen_value(advertised,slot),
    }


def comparison(before,image):
    if not before:
        return ['missing']
    old=before['image']
    return [name for name in ('sku','price','alternate','crossed','unit','title','tail','visible','ink')
            if old.get(name)!=image.get(name)]


def proof(ctx,panel,row,day):
    form=row['form']
    old=rack.glass(ctx,panel,form['address'])
    image=driver.proof(form,day)
    changed=comparison(old,image)
    return {
        **row,'address':form['address'],'sku':form['sku'],'price':form['price'],'image':image,
        'changed':changed,'previous':old['image'] if old else None,
        'price_change':bool(not old or old['amount']!=image['price']),
    }


def compiled(ctx,box,data,seq):
    group=box['code']
    day=data.get('day') or ctx.today
    addresses={int(a) for a in codes(data.get('addresses'))}
    only=set(codes(data.get('skus')))
    amendments={int(item['address']):item for item in data.get('overrides',[])}
    missing=set(addresses)
    selected=[]
    for slot in rack.sockets(ctx,group):
        key=slot['address']
        if addresses and key not in addresses or only and slot['sku'] not in only:
            continue
        if data.get('face') and slot['face']!=data.get('face'):
            continue
        print_spec={**data.get('tag',{}),**amendments.get(key,{})}
        line=draft(ctx,box,slot,day,seq,print_spec)
        sample=proof(ctx,group,line,day)
        missing.discard(key)
        if not data.get('changed_only') or sample['changed']:
            selected.append(sample)
    return selected,sorted(missing)


def preview(ctx,box,rows,missing,day,seq):
    return {
        'panel':box['code'],'network':box['network'],'store_id':ctx.store_id,'currency':ctx.store['currency'],
        'day':day,'generation':seq,'pieces':len(rows),'missing':missing,
        'changed':sum(bool(r['changed']) for r in rows),'price_changes':sum(r['price_change'] for r in rows),
        'sockets':len({r['address'] for r in rows}),'articles':len({r['sku'] for r in rows}),'items':rows,
        'low':[s['address'] for s in rack.sockets(ctx,box['code']) if s['voltage']<box['battery']],
    }


def render(ctx,options):
    box=rack.panel(ctx,options['panel'])
    revision=box['generation']+1
    day=options.get('day') or ctx.today
    selected,missing=compiled(ctx,box,options,revision)
    return preview(ctx,box,selected,missing,day,revision)


@post('/rail/orders/preview')
def page(ctx):
    ctx.fields('panel')
    return render(ctx,ctx.data)


@get('/rail/panels/<code>/changes')
def changes(ctx,code):
    return render(ctx,dict(ctx.data,panel=code,changed_only=True))


@get('/rail/panels/<code>/register')
def catalogued(ctx,code):
    estimate=render(ctx,dict(ctx.data,panel=code))
    rows=(r['form'] for r in estimate['items'])
    return dict(day=estimate['day'],rows=driver.locations(rows,estimate['day']),panel=code)
