"""逐位巡签单。巡签人可手抄牌面，也可以分排收取控制盒的近端实显。"""

from collections import Counter
import json

from infrastructure.runtime import BusinessError,Request,encode
from infrastructure.transport import get,post
from services.merchandise import floor
from services.merchandise.baskets import codes
from services.retail import catalog
from . import rack,rates,orders


def working(ctx,params):
    return Request(ctx.site,ctx.store_id,dict(params,operator=rack.clerk(ctx)),ctx.db)


def signs(ctx,panel,slot,day):
    printed=rack.glass(ctx,panel['code'],slot['address'])
    if not printed:
        return None,None
    reading=printed['image']
    offer=ctx.one(
        'SELECT desired FROM till.rail_letter WHERE booklet=? AND address=? ORDER BY position DESC LIMIT 1',
        (printed['packet'],slot['address']))
    return reading,json.loads(offer['desired']) if offer else None


def stand(ctx,box,slot,day):
    item,source=rates.current(ctx,box,slot,day)
    till=catalog.register_lookup(ctx,slot['sku'])
    if day!=ctx.today:
        till['price']=catalog.price_at(ctx,till['sku'],day,till['list_price'])
    glass,tag=signs(ctx,box,slot,day)
    given=rates.screen_value(item['price'],slot)
    expected={
        'sku':item['sku'],'title':slot['heading'] or item['name'],'price':given,
        'alternate':0,'unit':slot['unit'],'currency':ctx.store['currency'],
    }
    if tag and tag.get('sku')==slot['sku']:
        last=tag.get('last_day')
        first=tag.get('first_day')
        if (not last or last>=day) and (not first or first<=day):
            if tag.get('member'):
                expected['alternate']=rates.screen_value(tag['additional'],slot)
            elif tag.get('special'):
                expected['price']=rates.screen_value(tag['additional'],slot)
    cashier={
        'sku':till['sku'],'price':till['price'],'active':till['active'],'unit':till['unit'],
        'screen':rates.screen_value(till['price'],slot),'name':till['name'],
    }
    return {
        'address':slot['address'],'place':slot['place'],'sku':item['sku'],'barcode':item['barcode'],
        'expected':expected,'listed':cashier,'machine':glass,'source':source,
    }


def prepare(ctx,box,options):
    day=options.get('day') or ctx.today
    selection={int(a) for a in codes(options.get('addresses'))}
    panels=rack.sockets(ctx,box['code'])
    lines=[stand(ctx,box,p,day) for p in panels if not selection or p['address'] in selection]
    return day,lines


def read_back(row,reading):
    faults=[]
    if not reading or not reading.get('visible',True):
        faults.append('missing')
        return faults,None
    baseline=row['expected']
    for key in ('sku','price','alternate','unit','currency'):
        if key in reading and reading[key]!=baseline[key]:
            faults.append(key)
    if reading.get('title') and not baseline['title'].startswith(reading['title']):
        faults.append('title')
    if not row['listed']['active']:
        faults.append('inactive')
    observed=reading.get('price')
    return faults,observed-baseline['price'] if observed is not None else None


def inspect(row,scanned):
    actual={}
    if scanned.get('machine'):
        actual=row['machine']
    else:
        actual={k:scanned[k] for k in ('sku','price','title','alternate','unit','currency','visible') if k in scanned}
    issues,gap=read_back(row,actual)
    barcode=scanned.get('barcode')
    if barcode and barcode!=row.get('barcode'):
        issues.append('barcode')
    return dict(observed=actual,defects=issues,gap=gap,phase='open' if issues else 'agreed')


@post('/rail/surveys/preview')
def preview(ctx):
    code,=ctx.fields('panel')
    box=rack.panel(ctx,code)
    day,rows=prepare(ctx,box,ctx.data)
    for row in rows:
        row.update(inspect(row,{'machine':True}))
    faults=Counter(k for row in rows for k in row['defects'])
    return dict(day=day,items=rows,panel=code,total=len(rows),fixture=box['fixture'],
                matched=sum(r['phase']=='agreed' for r in rows),faults=dict(faults))


@get('/rail/surveys')
def catalogued(ctx):
    sql='SELECT * FROM till.rail_survey WHERE 1=1'
    params=[]
    for key in ('panel','fixture','status','operator','business_day','signer'):
        if ctx.data.get(key):
            sql+=' AND '+key+'=?'
            params.append(ctx.data[key])
    return ctx.page(sql,params,order='opened DESC,id DESC')


def book(ctx,key):
    return ctx.one('SELECT * FROM till.rail_survey WHERE id=?',(key,),missing='未登记巡签单')


def unpack(row):
    for field in ('observed','listed','expected','machine','defects'):
        if row[field]:
            row[field]=json.loads(row[field])
    return row


@get('/rail/surveys/<key>')
def sheet(ctx,key):
    doc=book(ctx,key)
    rows=ctx.rows('SELECT * FROM till.rail_reading WHERE survey=? ORDER BY address',(key,))
    doc['items']=[unpack(r) for r in rows]
    doc['faults']=dict(Counter(k for row in rows for k in row['defects']))
    doc['phases']=dict(Counter(r['phase'] for r in rows))
    doc['currency']=ctx.store['currency']
    return doc


def counts(ctx,key):
    today=ctx.one(
        """SELECT count(*) AS total,coalesce(sum(phase='agreed'),0) AS matched,
                  coalesce(sum(phase='pending'),0) AS skipped,
                  coalesce(sum(phase IN ('open','changed','referred')),0) AS differences
           FROM till.rail_reading WHERE survey=?""",(key,))
    inspected=today['total']-today['skipped']
    ctx.db.execute(
        'UPDATE till.rail_survey SET inspected=?,matched=?,differences=?,skipped=? WHERE id=?',
        (inspected,today['matched'],today['differences'],today['skipped'],key))


@post('/rail/surveys')
def start(ctx):
    code,=ctx.fields('panel')
    box=rack.panel(ctx,code)
    day,lines=prepare(ctx,box,ctx.data)
    key=ctx.serial('SVR')
    ctx.db.execute(
        """INSERT INTO till.rail_survey(id,opened,panel,fixture,operator,business_day,purpose,notes,status)
           VALUES(?,?,?,?,?,?,?,?,'open')""",
        (key,ctx.now,code,box['fixture'],rack.clerk(ctx),day,ctx.data.get('purpose','开门巡签'),ctx.data.get('notes')))
    ctx.db.executemany(
        """INSERT INTO till.rail_reading(survey,address,place,sku,barcode,listed,expected,machine,source,phase,defects)
           VALUES(?,?,?,?,?,?,?,?,?,'pending','[]')""",
        ((key,row['address'],row['place'],row['sku'],row['barcode'],encode(row['listed']),encode(row['expected']),
          encode(row['machine']),row['source']) for row in lines))
    rack.motion(ctx,code,'inspect',document=key,memo=ctx.data.get('purpose'))
    if ctx.data.get('machine') or ctx.data.get('items'):
        return register(ctx,key)
    counts(ctx,key)
    return sheet(ctx,key)


@post('/rail/surveys/<key>/check')
def register(ctx,key):
    doc=sheet(ctx,key)
    if doc['status']!='open':
        raise BusinessError('巡签单已结，请另开新单')
    entries={r['address']:r for r in doc['items']}
    observations=ctx.data.get('items') or []
    if not observations and ctx.data.get('machine'):
        observations=[{'address':n,'machine':True} for n,r in entries.items() if r['phase']=='pending']
    for visit in observations:
        row=entries.get(int(visit['address']))
        if not row:
            raise BusinessError('请核实所巡货架和签位')
        if visit.get('machine'):
            snapshot=rack.glass(ctx,doc['panel'],row['address'])
            row['machine']=snapshot['image'] if snapshot else None
        seen=inspect(row,visit)
        ctx.db.execute(
            '''UPDATE till.rail_reading SET machine=?,observed=?,defects=?,gap=?,phase=?,
               employee=?,inspected=?,memo=? WHERE id=?''',
            (encode(row['machine']),encode(seen['observed']),encode(seen['defects']),seen['gap'],seen['phase'],
             rack.clerk(ctx),ctx.now,visit.get('memo'),row['id']))
    counts(ctx,key)
    return sheet(ctx,key)


def chosen(doc,params):
    addresses={int(k) for k in codes(params.get('addresses'))}
    return [r for r in doc['items'] if r['phase'] in ('open','referred','changed')
            and (not addresses or r['address'] in addresses)]


@post('/rail/surveys/<key>/refer')
def transfer(ctx,key):
    doc=sheet(ctx,key)
    if not doc['fixture']:
        raise BusinessError('控制盒未登记对应楼面，不能送巡架台')
    forwarded=[]
    for row in chosen(doc,ctx.data):
        if row['reassigned']:
            continue
        setups=floor.positions(ctx,doc['business_day'],code=doc['fixture'],sku=row['sku'])
        observed=row['observed'] or {}
        visit={
            'fixture':doc['fixture'],'sku':row['sku'],'issue':'核对价签','label':observed.get('price'),
            'units':sum(placement['units'] for placement in setups),
        }
        hand=floor.inspect(ctx,visit,key)
        ctx.db.execute(
            "UPDATE till.rail_reading SET phase='referred',reassigned=? WHERE id=?",(hand['id'],row['id']))
        forwarded.append(hand)
    rack.motion(ctx,doc['panel'],'refer',document=key,new=[t['id'] for t in forwarded])
    return dict(items=forwarded,survey=sheet(ctx,key))


@post('/rail/surveys/<key>/change')
def correction(ctx,key):
    doc=sheet(ctx,key)
    options={
        'addresses':[row['address'] for row in chosen(doc,ctx.data)],'panel':doc['panel'],
        'title':doc['purpose']+' 换签','original':key,'memo':ctx.data.get('memo'),
        'day':ctx.data.get('day') or ctx.today,
    }
    if not options['addresses']:
        raise BusinessError('未选中需要换签的记录')
    order=orders.compose(ctx,rates.render(ctx,options),options,'walk')
    ctx.db.executemany(
        "UPDATE till.rail_reading SET phase='changed',remedy=? WHERE survey=? AND address=?",
        ((order['id'],key,address) for address in options['addresses']))
    return order


@post('/rail/surveys/<key>/resolve')
def accept(ctx,key):
    doc=sheet(ctx,key)
    signed=ctx.data.get('memo')
    for row in chosen(doc,ctx.data):
        if row['remedy']:
            placed=ctx.one('SELECT outcome FROM till.rail_letter WHERE booklet=? AND address=?',
                           (row['remedy'],row['address']))
            if placed['outcome']!='written':
                continue
        if row['reassigned']:
            previous=floor.recorded(ctx,row['reassigned'])
            if previous['state']=='open':
                result=working(ctx,{'action':'accept','note':signed or '巡签核实'})
                floor.confirm(result,previous['id'])
        ctx.db.execute(
            "UPDATE till.rail_reading SET phase='resolved',resolved=?,memo=? WHERE id=?",
            (ctx.now,signed,row['id']))
    counts(ctx,key)
    return sheet(ctx,key)


@post('/rail/surveys/<key>/close')
def close(ctx,key):
    doc=book(ctx,key)
    if doc['skipped'] or doc['differences']:
        raise BusinessError('请先核实未巡签位和在办差异')
    ctx.db.execute(
        "UPDATE till.rail_survey SET status='closed',signer=?,closed=? WHERE id=?",
        (rack.clerk(ctx),ctx.now,key))
    rack.motion(ctx,doc['panel'],'close',document=key,memo=ctx.data.get('memo'))
    return sheet(ctx,key)
