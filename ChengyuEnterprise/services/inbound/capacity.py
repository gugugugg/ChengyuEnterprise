"""按实物箱规、库位可用高度和温层做收货分配。"""

from collections import Counter, defaultdict
from math import ceil
import json

from foundation import slotting
from infrastructure.runtime import BusinessError, encode
from infrastructure.transport import get, post
from services.stock.layout import site_of, CATEGORY_ZONE, ZONES
from . import office


# 常温干货、乳品、果蔬、冻品的外箱基本档。仓库测量后记入各自的货号档案。
SHAPES = {
    'ambient':(400,300,240,6500,5),
    'cool':(500,370,180,10500,4),
    'chilled':(325,235,255,6100,4),
    'frozen':(460,380,220,8200,4),
    'mixed':(400,300,260,6000,5)
}
COLD = {'ambient':(12,28),'cool':(5,12),'chilled':(1,5),'frozen':(-22,-18),'mixed':(0,26)}
TEMPS = {row[0]:row[2] for row in ZONES}
TEMPLATE = ('gross','length','width','height','per_case','max_stack','above_max',
            'upright','rotate','dedicated','pick_face','temp_low','temp_high')
MEASURES = ('depth','width','height','max_load','route','block_mixing','low','high')


def typical(row):
    area = TEMPS[CATEGORY_ZONE.get(row['category'],'A')]
    length,width,height,gross,stack = SHAPES[area]
    low,high = COLD[area]
    return {
        'sku':row['sku'],'name':row['name'],'gross':gross,'length':length,'width':width,
        'height':height,'per_case':(10 if row['weighted'] else max(1,row['sale_pack']))*1000,
        'max_stack':stack,'above_max':0,'upright':1,'rotate':1,'family':row['category'],
        'dedicated':0,'pick_face':1,'area':area,'temp_low':low,'temp_high':high,
        'updated':None,'operator':None
    }


def shape(row):
    return {
        'sku':row['sku'],'gross':row['gross'],'family':row['family'],
        'shape':{k:row[k] for k in ('length','width','height')},
        **{k:row[k] for k in ('max_stack','above_max','upright','rotate',
                              'dedicated','pick_face','temp_low','temp_high')}
    }


def cases(quantity, item):
    pieces = item['per_case']
    return (quantity+pieces-1)//pieces


def cube(record):
    return record['length']*record['width']*record['height']


@get('/inbound/cartons/<sku>')
def package(ctx, sku):
    standard = ctx.one('SELECT * FROM carton_profile WHERE sku=?',(sku,))
    if standard:
        return standard
    return typical(ctx.one('SELECT * FROM item WHERE sku=?',(sku,),missing='没有这个商品'))


@post('/inbound/cartons/<sku>')
def measure(ctx, sku):
    data = package(ctx,sku)
    for key in TEMPLATE:
        if key in ctx.data:
            data[key] = int(ctx.data[key])
    for key in ('name','area','family'):
        if ctx.data.get(key):
            data[key] = ctx.data[key]
    if min(data[k] for k in ('per_case','gross','length','width','height'))<=0:
        raise BusinessError('箱规需要完整的毛重、尺寸和包装量')
    data.update(updated=ctx.now,operator=office.operator(ctx))
    ctx.db.execute(
        'INSERT OR REPLACE INTO carton_profile('+','.join(data)+') VALUES ('+','.join(':'+k for k in data)+')',
        data)
    return package(ctx,sku)


def board(ctx, line, data):
    item = package(ctx,line['sku'])
    amount = cases(line['quantity'],item)
    platform = data.get('platform') or {'length':1200,'width':1000,'height':1550}
    result = slotting.plan_pallet(
        shape(item),platform,amount,int(data.get('gross_limit',850000)),
        int(data.get('board_height',140)),int(data.get('board_weight',20000)),int(data.get('clearance',20)))
    return {
        'sku':item['sku'],'name':item['name'],'cartons':amount,'last_milli':line['quantity']%item['per_case'],
        'area':item['area'],'volume':amount*cube(item),'per_case':item['per_case'],**result
    }


@post('/inbound/pallets')
def preview(ctx):
    sku,units = ctx.fields('sku','qty_milli')
    return board(ctx,{'sku':sku,'quantity':int(units)},ctx.data)


@post('/inbound/visits/<key>/pallets')
def packing(ctx, key):
    visit = office.header(ctx,key)
    rows = []
    totals = Counter()
    per_area = defaultdict(Counter)
    for load in office.loads(ctx,key):
        result = board(ctx,load,ctx.data)
        rows.append({'line':load['sequence'],'batch':load['batch'],**result})
        for summary in (totals,per_area[result['area']]):
            summary.update(
                volume=result['volume'],cartons=result['cartons'],boards=result.get('pallets',0),
                gross=result.get('freight_weight',0),unplanned=result.get('remaining',0))
    return {
        'visit':key,'sender':visit['sender'],'plate':visit['plate'],'rows':rows,
        'totals':dict(totals),'temperatures':dict(per_area)
    }


def settings(row, route=0):
    low,high = COLD[row['temperature']]
    default = {
        'code':row['code'],'warehouse_id':row['warehouse_id'],'depth':1300,'width':1100,
        'height':1900 if not row['picking'] else 1400,'max_load':900000,
        'route':route,'fixed':'','allowed':'[]','low':low,'high':high,'block_mixing':0
    }
    over = {k:row[k] for k in default if row.get(k) is not None}
    return {**default,**over}


def specification(ctx, warehouse, code):
    row = ctx.one(
        'SELECT * FROM wh.bay WHERE warehouse_id=? AND code=?',(warehouse,code),missing='未登记此货位')
    policy = ctx.one('SELECT * FROM storage_policy WHERE warehouse_id=? AND code=?',(warehouse,code))
    result = settings({**row,**(policy or {})})
    result['allowed'] = json.loads(result['allowed'])
    return result


@get('/inbound/bins/<code>')
def query(ctx, code):
    return specification(ctx,site_of(ctx),code)


@post('/inbound/bins/<code>')
def assign(ctx, code):
    values = specification(ctx,site_of(ctx),code)
    for key in MEASURES:
        if key in ctx.data:
            values[key] = int(ctx.data[key])
    values.update(
        allowed=encode(ctx.data.get('allowed',values['allowed'])),updated=ctx.now,
        fixed=ctx.data.get('fixed',values['fixed']))
    ctx.db.execute(
        'INSERT OR REPLACE INTO storage_policy('+','.join(values)+') VALUES ('+','.join(':'+k for k in values)+')',
        values)
    return query(ctx,code)


class SpaceBook:
    def __init__(self, ctx, warehouse, exclude=None):
        self.ctx = ctx
        self.warehouse = warehouse
        self.exclude = exclude
        self.position = {}
        self.sizes = dict((row['sku'],dict(row)) for row in ctx.db.execute('SELECT * FROM carton_profile'))
        self.blocks()
        self.counts()
        self.proposals()

    def blocks(self):
        locations = self.ctx.rows(
            """SELECT b.*,m.depth,m.width,m.height,m.max_load,m.route,m.fixed,m.allowed,m.low,m.high,m.block_mixing
               FROM wh.bay b LEFT JOIN storage_policy m ON m.code=b.code AND m.warehouse_id=b.warehouse_id
               WHERE b.warehouse_id=? ORDER BY b.code""",(self.warehouse,))
        for index,place in enumerate(locations,1):
            data = settings(place,index)
            code = data['code']
            self.position[code] = {
                'code':code,'area':place['temperature'],'load':data['max_load'],'route':data['route'],
                'shape':{'length':data['depth'],'width':data['width'],'height':data['height']},
                'pick':bool(place['picking']),'status':place['status'],'fixed':data['fixed'],
                'allowed':json.loads(data['allowed']),'low':data['low'],'high':data['high'],
                'block_mixing':bool(data['block_mixing']),'occupancy':Counter(),'batches':Counter(),
                'used_mm3':0,'used_weight':0,'scheduled_weight':0,'scheduled_mm3':0
            }

    def counts(self):
        occupied = self.ctx.db.execute(
            """SELECT l.bin,l.sku,l.batch,l.qty_milli,i.unit,i.weighted,i.name,i.sale_pack,i.category
               FROM wh.lot l JOIN item i ON i.sku=l.sku
               WHERE l.warehouse_id=? AND l.qty_milli>0""",(self.warehouse,))
        for row in occupied:
            if row['bin'] not in self.position:
                continue
            item = self.sizes.get(row['sku']) or typical(row)
            count = cases(row['qty_milli'],item)
            area = self.position[row['bin']]
            area['used_weight'] += count*item['gross']
            area['used_mm3'] += count*cube(item)
            area['occupancy'][row['sku']] += count
            if row['batch']:
                area['batches'][row['batch']] += count

    def proposals(self):
        proposals = self.ctx.rows(
            """SELECT bay,SUM(weight) AS weight,SUM(volume) AS volume FROM inbound_putaway
               WHERE warehouse_id=? AND status='held' AND visit!=? GROUP BY bay""",
            (self.warehouse,self.exclude or ''))
        for row in proposals:
            position = self.position.get(row['bay'])
            if position:
                position['scheduled_weight'] = row['weight']
                position['scheduled_mm3'] = row['volume']

    def keep(self, options):
        for code,slot in self.position.items():
            if options.get('section') and not code.startswith(options['section']):
                continue
            if options.get('area') and options['area']!=slot['area']:
                continue
            if options.get('bins') and code not in options['bins']:
                continue
            yield slot

    def survey(self, options):
        sections = defaultdict(Counter)
        rows = []
        for slot in self.keep(options):
            native = slotting.Bin.parse(slot)
            capacity = native.shape.volume
            weight = native.load
            remaining = native.weight_left()
            usable = native.volume_left()
            record = {
                'area':slot['area'],'code':slot['code'],'route':slot['route'],'status':slot['status'],
                'load':weight,'weight_left':remaining,'volume':capacity,'space_left':usable,
                'used_bp':round((capacity-usable)*10000/capacity),'items':len(slot['occupancy']),
                'batches':len(slot['batches']),'committed':slot['scheduled_mm3'],'fixed':slot['fixed']
            }
            sections[slot['area']].update(
                bins=1,open=int(native.status=='open'),capacity=capacity,space_left=usable,
                weight_left=remaining,committed=slot['scheduled_mm3'],occupied=slot['used_mm3'])
            if options.get('sku') and options['sku'] not in slot['occupancy']:
                continue
            rows.append(record)
        return rows,[{'area':k,**values} for k,values in sections.items()]


@get('/inbound/capacity')
def balance(ctx):
    warehouse = site_of(ctx)
    model = SpaceBook(ctx,warehouse)
    rows,parts = model.survey(ctx.data)
    at = int(ctx.data.get('page',1))
    limit = int(ctx.data.get('limit',40))
    if ctx.data.get('sort')=='full':
        rows.sort(key=lambda r:-r['used_bp'])
    return {
        'warehouse_id':warehouse,'areas':parts,'items':rows[(at-1)*limit:at*limit],
        'page':at,'limit':limit,'total':len(rows)
    }
def placement(ctx, key):
    visit = office.header(ctx,key,*office.SCHEDULED)
    warehouse = visit['warehouse_id']
    available = SpaceBook(ctx,warehouse,key)
    items = {}
    pending = []
    lines = office.loads(ctx,key)
    for display in lines:
        label = display['sku']
        packing = available.sizes.get(label) or typical(display)
        items[label] = packing
        pending.append({
            'sku':label,'quantity':cases(display['quantity'],packing),'ticket':str(display['sequence']),
            'batch':display['batch'] or key+'-'+str(display['sequence']),
            'area':packing['area'],'one_bin':bool(ctx.data.get('one_bin'))
        })
    plan = slotting.put_away(
        [shape(r) for r in items.values()],list(available.keep(ctx.data)),pending)
    moves = []
    rejected = []
    for source,choice in zip(lines,plan['arrivals']):
        item = items[source['sku']]
        remaining = source['quantity']
        for index,deposit in enumerate(choice['moves'],1):
            count = deposit['cartons']
            qty = min(remaining,count*item['per_case'])
            remaining -= qty
            moves.append({
                'visit':key,'line':source['sequence'],'piece':index,'warehouse_id':warehouse,
                'sku':source['sku'],'batch':deposit['batch'],'bay':deposit['bin'],'cartons':count,
                'qty_milli':qty,'weight':deposit['weight'],'route':deposit['route'],'volume':cube(item)*count
            })
        if remaining>0:
            rejected.append({
                'line':source['sequence'],'sku':source['sku'],'name':source['name'],'qty_milli':remaining,
                'cartons':choice['remaining'],'conditions':dict(Counter(choice['excluded'].values()))
            })
    return {
        'visit':key,'warehouse_id':warehouse,'items':len(lines),'moves':moves,'unplaced':rejected,
        'quantity_milli':sum(m['qty_milli'] for m in moves),'area_weight':plan['area_weight']
    }


@post('/inbound/visits/<key>/suggest')
def suggest(ctx, key):
    return placement(ctx,key)


@post('/inbound/visits/<key>/reserve')
def reserve(ctx, key):
    plan = placement(ctx,key)
    ctx.db.execute("DELETE FROM inbound_putaway WHERE visit=? AND status='held'",(key,))
    ctx.db.executemany(
        """INSERT OR REPLACE INTO inbound_putaway(visit,line,piece,warehouse_id,sku,batch,bay,cartons,
               qty_milli,weight,volume,status,route,operator,recorded,last_change)
           VALUES(:visit,:line,:piece,:warehouse_id,:sku,:batch,:bay,:cartons,
               :qty_milli,:weight,:volume,'held',:route,:clerk,:now,:now)""",
        ({**row,'clerk':office.operator(ctx),'now':ctx.now} for row in plan['moves']))
    office.timeline(ctx,key,'reserve',{'lines':len(plan['moves']),'qty_milli':plan['quantity_milli']})
    return plan


@post('/inbound/visits/<key>/release')
def release(ctx, key):
    office.header(ctx,key,*office.SCHEDULED,'absent')
    ctx.db.execute("UPDATE inbound_putaway SET status='released',last_change=? WHERE visit=? AND status='held'",
                   (ctx.now,key))
    office.timeline(ctx,key,'release')
    return office.detail(ctx,key)


@get('/inbound/visits/<key>/putaway')
def instructions(ctx, key):
    visit = office.header(ctx,key)
    records = ctx.rows(
        """SELECT p.*,i.name,i.unit,i.barcode,l.inspection,l.expiry,l.purchase,d.temperature
           FROM inbound_putaway p JOIN item i ON i.sku=p.sku
           JOIN receiving_load l ON l.visit=p.visit AND l.sequence=p.line
           JOIN wh.bay d ON d.warehouse_id=p.warehouse_id AND d.code=p.bay
           WHERE p.visit=? AND p.status IN ('held','placed') ORDER BY route,line,piece""",(key,))
    route = []
    previous = None
    quantity = 0
    for detail in records:
        if previous!=detail['bay']:
            route.append({'bay':detail['bay'],'area':detail['temperature'],'tasks':[]})
            previous = detail['bay']
        route[-1]['tasks'].append(detail)
        quantity += detail['qty_milli']
    return {
        'visit':key,'day':visit['day'],'dock':visit['bay'],'route':route,'bins':len(route),
        'tasks':len(records),'quantity_milli':quantity
    }
