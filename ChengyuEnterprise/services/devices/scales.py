"""生鲜秤台。商品档案决定售价，秤台按下载的快捷键识别散称商品。"""

from datetime import date, timedelta
from foundation import bridge, measures
from infrastructure.runtime import BusinessError
from infrastructure.transport import get, post
from services.devices import registry
from services.retail.catalog import lookup


FORMATS = {
    'gross':measures.ScaleFormat.GROSS, 'net':measures.ScaleFormat.NET,
    'amount':measures.ScaleFormat.AMOUNT, 'count':measures.ScaleFormat.COUNT
}


def scale(ctx, ready=True):
    return registry.device(ctx,ctx.data.get('device_id','scale'),ready)


def default_plu(sku):
    if sku.startswith('P') and sku[1:].isdigit():
        return int(sku[1:])
    return None


def scale_key(ctx, machine, product):
    cached=ctx.one(
        'SELECT * FROM till.scale_key WHERE sku=? AND device_id=? ORDER BY changed_at DESC LIMIT 1',
        (product['sku'],machine['id']))
    if cached:
        return cached
    plu=default_plu(product['sku'])
    if not plu:
        raise BusinessError('请先为该货号登记快捷键')
    return {
        'device_id':machine['id'],'sku':product['sku'],'plu':plu,'name':product['name'],
        'tare_grams':machine['profile']['tare_grams'],'unit':product['unit'],'price':product['price'],
        'mode':machine['profile']['mode'],'pack_label':'散装','pack_until':product['shelf_days']
    }


def button(config, tare):
    unit=measures.Unit.KG if config['unit']=='kg' else measures.Unit.EACH
    return measures.ScaleButton(config['plu'],unit,int(config['price']),tare)


def calc_display(profile, gross):
    precision=int(profile['rounding'])
    grams=int(gross)+int(profile['offset'])
    if grams < 0 or grams>int(profile['capacity']):
        raise BusinessError('重量超出该台秤的量程')
    return ((grams+precision//2)//precision)*precision


@post('/devices/weigh')
def weigh(ctx):
    sku,gross=ctx.fields('sku','gross_grams')
    machine=scale(ctx)
    product=lookup(ctx,sku,for_sale=True)
    if not product['weighted']:
        raise BusinessError('该货品按件零售，请直接扫描条码')
    config=scale_key(ctx,machine,product)
    grams=calc_display(machine['profile'],gross)
    tare=int(ctx.data.get('tare_grams',config['tare_grams']))
    if tare<0 or grams<=tare:
        raise BusinessError('请检查托盘皮重和商品毛重')
    mode=ctx.data.get('mode') or config['mode']
    key=button(config,tare)
    try:
        label=key.weigh(grams,FORMATS[mode])
        reading=key.scan(label)
    except bridge.RegisterError as exc:
        raise BusinessError('秤签无法表示该重量，请核对打印制式和商品单位') from exc
    expiry=None
    if config['pack_until']:
        tomorrow=date.fromisoformat(ctx.today)+timedelta(days=int(config['pack_until']))
        expiry=tomorrow.isoformat()
    record={
        'id':ctx.serial('W'), 'device_id':machine['id'], 'sku':product['sku'],
        'plu':config['plu'],'name':product['name'],'unit':product['unit'],
        'tare_grams':tare,'gross_grams':grams,'qty_milli':reading['quantity'],
        'price':config['price'],'amount':reading['amount'],'barcode':label,
        'mode':mode,'created_at':ctx.now,'best_before':expiry,
    }
    ctx.db.execute(
        '''INSERT INTO till.weight_slip(id,device_id,sku,plu,name,tare_grams,gross_grams,
           qty_milli,price,amount,barcode,mode,created_at,best_before)
           VALUES(:id,:device_id,:sku,:plu,:name,:tare_grams,:gross_grams,:qty_milli,
           :price,:amount,:barcode,:mode,:created_at,:best_before)''',record)
    registry.event(ctx,machine,'weigh','ok',record['id'],{'net':record['qty_milli']})
    return record


@post('/devices/scale/settings')
def assign(ctx):
    sku,=ctx.fields('sku')
    machine=scale(ctx,False)
    item=lookup(ctx,sku)
    plu=ctx.data.get('plu') or default_plu(item['sku'])
    if not plu:
        raise BusinessError('请指定 PLU')
    row={
        'device_id':machine['id'],'plu':int(plu),'sku':item['sku'],'name':item['name'],
        'tare_grams':int(ctx.data.get('tare_grams',0)),'unit':item['unit'],'price':item['price'],
        'mode':ctx.data.get('mode','gross'),'pack_label':ctx.data.get('pack_label','散称'),
        'pack_until':int(ctx.data.get('pack_until') or item['shelf_days'] or 0),
        'changed_at':ctx.now,
    }
    ctx.db.execute(
        '''INSERT OR REPLACE INTO till.scale_key(device_id,plu,sku,name,tare_grams,unit,
           price,mode,pack_label,pack_until,changed_at)
           VALUES(:device_id,:plu,:sku,:name,:tare_grams,:unit,:price,:mode,
           :pack_label,:pack_until,:changed_at)''',row)
    registry.event(ctx,machine,'set-plu','ok',sku,{'plu':row['plu']})
    return row


@get('/devices/scale/keys')
def key_list(ctx):
    device=scale(ctx,False)
    return ctx.page('SELECT * FROM till.scale_key WHERE device_id=?',(device['id'],),order='plu')


@post('/devices/scale/refresh')
def update_prices(ctx):
    device=scale(ctx)
    keys=ctx.rows('SELECT * FROM till.scale_key WHERE device_id=?',(device['id'],))
    changed=0
    for entry in keys:
        item=lookup(ctx,entry['sku'])
        if item['price']!=entry['price']:
            ctx.db.execute(
                '''UPDATE till.scale_key SET price=?,name=?,changed_at=?
                   WHERE device_id=? AND plu=?''',
                (item['price'],item['name'],ctx.now,device['id'],entry['plu']))
            changed+=1
    registry.event(ctx,device,'download','ok',detail={'count':changed})
    return {'device_id':device['id'],'published':changed,'total':len(keys)}


@post('/devices/scale/inspect')
def inspect(ctx):
    device=scale(ctx)
    weight,reported=ctx.fields('expected_grams','indicated_grams')
    weight,reported=int(weight),int(reported)
    tolerance=int(ctx.data.get('tolerance',device['profile']['rounding']))
    actual=calc_display(device['profile'],reported)
    ok=abs(actual-weight)<=tolerance
    key=ctx.serial('QA')
    ctx.db.execute(
        'INSERT INTO till.scale_audit VALUES(?,?,?,?,?,?,?,?,?)',
        (key,device['id'],weight,reported,actual,tolerance,int(ok),
         ctx.data.get('operator','生鲜主管'),ctx.now))
    registry.event(ctx,device,'verify','ok' if ok else 'drift',key)
    return ctx.one('SELECT * FROM till.scale_audit WHERE id=?',(key,))


@get('/devices/scale/inspections')
def inspections(ctx):
    return ctx.page('SELECT * FROM till.scale_audit WHERE device_id=?',
                    (scale(ctx,False)['id'],),order='created_at DESC,id DESC')


@get('/devices/scale/slips')
def slips(ctx):
    sql='SELECT * FROM till.weight_slip WHERE 1=1'
    args=[]
    for key in ('sku','barcode','device_id','mode','ticket'):
        if ctx.data.get(key):
            sql+=' AND '+key+'=?'
            args.append(ctx.data[key])
    if ctx.data.get('date'):
        sql+=' AND created_at LIKE ?'
        args.append(ctx.data['date']+'%')
    return ctx.page(sql,args,order='created_at DESC,id DESC')


def parse(ctx,label):
    try:
        decoded=measures.parse_label(label)
    except bridge.RegisterError as err:
        raise BusinessError('称重标签无法识别') from err
    cached=ctx.one('SELECT * FROM till.weight_slip WHERE barcode=? ORDER BY created_at DESC LIMIT 1',
                   (label,))
    if cached:
        cached['label_id']=cached['id']
        cached['unit']='kg'
        return cached
    record=ctx.one('SELECT * FROM till.scale_key WHERE plu=?',(decoded['plu'],))
    machine=registry.device(ctx,'scale')
    if not record:
        sku='P%06d'%decoded['plu']
        record=scale_key(ctx,machine,lookup(ctx,sku))
    read=button(record,record['tare_grams']).scan(label)
    return {
        'sku':record['sku'],'plu':decoded['plu'],'name':record['name'],'label_id':None,
        'price':record['price'],'qty_milli':read['quantity'],'unit':record['unit'],
        'amount':read['amount'],'barcode':label
    }
