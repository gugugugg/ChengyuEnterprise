"""货架夹条登记。每块控制盒有独立排号，排号沿用楼面立牌。"""

import json
from collections import Counter

from foundation import rail_port
from infrastructure.runtime import BusinessError, encode
from infrastructure.transport import get, post
from services.merchandise import floor
from services.retail import catalog


def clerk(ctx):
    return ctx.data.get('operator') or '商品部'


def motion(ctx,panel,kind,*,address=None,document=None,memo=None,old=None,new=None):
    ctx.db.execute(
        '''INSERT INTO till.rail_motion(panel,address,stamp,kind,operator,document,memo,previous,current)
           VALUES(?,?,?,?,?,?,?,?,?)''',
        (panel,address,ctx.now,kind,clerk(ctx),document,memo,
         encode(old) if old is not None else None,encode(new) if new is not None else None))


def panel(ctx,code):
    return ctx.one('SELECT * FROM till.rail_panel WHERE code=?',(code,),missing='未登记该货架控制盒')


def socket(ctx,code,address):
    return ctx.one('SELECT * FROM till.rail_socket WHERE panel=? AND address=?',(code,address),
                   missing='该控制盒未接入此签位')


def sockets(ctx,code,*,idle=False,sku=None):
    query='SELECT * FROM till.rail_socket WHERE panel=?'
    args=[code]
    if not idle:
        query+=' AND active=1'
    if sku:
        query+=' AND sku=?'
        args.append(sku)
    return ctx.rows(query+' ORDER BY address',args)


def glass(ctx,code,address):
    current=ctx.one('SELECT * FROM till.rail_image WHERE panel=? AND address=?',(code,address))
    if current:
        current['image']=json.loads(current['image'])
    return current


def location(label):
    return '%03d-%02d'%divmod(int(label),100)


def inventory(ctx,box,show=False):
    code=box['code']
    labels=sockets(ctx,code,idle=True)
    live=[r for r in labels if r['active']]
    painted={r['address']:r for r in ctx.rows('SELECT * FROM till.rail_image WHERE panel=?',(code,))}
    cells=sum(r['voltage']<box['battery'] for r in live)
    on_air=ctx.value(
        "SELECT count(*) FROM till.rail_reply WHERE panel=? AND state IN ('waiting','posted')",(code,))
    box.update(
        total=len(labels),connected_labels=len(live),sheets=len(painted),
        blank=sum(r['address'] not in painted for r in live),battery_low=cells,
        products=len({r['sku'] for r in live}),replies_due=on_air,
        faces=dict(Counter(r['face'] for r in live)),measures=dict(Counter(r['unit'] for r in live)))
    if show:
        box['items']=[]
        merchandise={r['sku']:r['name'] for r in ctx.rows(
            'SELECT sku,name FROM item WHERE sku IN (SELECT sku FROM till.rail_socket WHERE panel=?)',(code,))}
        for item in labels:
            entry=painted.get(item['address'])
            box['items'].append({
                **item,'name':merchandise.get(item['sku']),'location':location(item['address']),
                'image':json.loads(entry['image']) if entry else None,
                'booklet':entry['packet'] if entry else None,'seen':entry['seen'] if entry else None,
                'low':item['voltage']<box['battery'],
            })
    return box


@get('/rail/panels')
def directory(ctx):
    sql='SELECT * FROM till.rail_panel WHERE 1=1'
    args=[]
    for key in ('fixture','network','desk','face','connected'):
        if ctx.data.get(key) is not None:
            sql+=' AND '+key+'=?'
            args.append(ctx.data[key])
    if ctx.data.get('q'):
        sql+=' AND (name LIKE ? OR code LIKE ? OR printer LIKE ?)'
        args+=['%'+ctx.data['q']+'%']*3
    return ctx.page(sql,args,order='fixture,cabinet,first,code',convert=lambda row:inventory(ctx,row))


@get('/rail/panels/<code>')
def details(ctx,code):
    return inventory(ctx,panel(ctx,code),True)


OPTIONS=(
    'name','fixture','network','cabinet','channel','first','face','bundle','workers',
    'palette','trace','printer','schedule','signoff','battery','desk',
)


@post('/rail/panels')
def create(ctx):
    code,name=ctx.fields('code','name')
    if ctx.data.get('fixture'):
        floor.fixture(ctx,ctx.data['fixture'])
    data={
        'network':'local','cabinet':1,'channel':1,'first':1,'face':'shelf','bundle':4,'workers':2,
        'palette':0,'trace':0,'schedule':'day','printer':'SG/32','signoff':0,'battery':15,**ctx.data,
    }
    if data['face'] not in rail_port.PAGES:
        raise BusinessError('未登记此夹条类型')
    ctx.db.execute(
        'INSERT INTO till.rail_panel(code,'+','.join(OPTIONS)+',operator,updated)'
        ' VALUES(?,'+','.join('?' for _ in OPTIONS)+',?,?)',
        (code,*(data.get(k) for k in OPTIONS),clerk(ctx),ctx.now))
    motion(ctx,code,'entry',memo=name,new=panel(ctx,code))
    if data.get('install') and data.get('fixture'):
        return follow_floor(ctx,code)
    return details(ctx,code)


@post('/rail/panels/<code>/settings')
def settings(ctx,code):
    current=panel(ctx,code)
    delta={}
    for k in OPTIONS+('connected',):
        if k in ctx.data and current[k]!=ctx.data[k]:
            delta[k]=ctx.data[k]
    if delta:
        fields=','.join(k+'=?' for k in delta)
        ctx.db.execute('UPDATE till.rail_panel SET '+fields+',updated=?,operator=? WHERE code=?',
                       (*delta.values(),ctx.now,clerk(ctx),code))
        motion(ctx,code,'amend',memo=ctx.data.get('memo'),old={k:current[k] for k in delta},new=delta)
    return details(ctx,code)


def mapping(ctx,box,spec,position):
    sku=spec['sku']
    item=catalog.register_lookup(ctx,sku)
    kind=spec.get('face') or box['face']
    unit=spec.get('unit') or ('kg' if item['weighted'] else 'piece')
    if kind not in rail_port.PAGES or unit not in rail_port.MEASURES:
        raise BusinessError('请核对夹条和计价单位')
    address=int(spec.get('address') or box['cabinet']*100+box['first']+position)
    if not 1<=address<=65535:
        raise BusinessError('夹条地址应在 1 至 65535 之间')
    pack=spec.get('package_milli')
    if pack is None:
        pack=round(1000*item.get('scan_pack',1))
    return dict(
        panel=box['code'],address=address,place=spec.get('place'),sku=item['sku'],
        capacity=spec.get('capacity',1),face=kind,unit=unit,package_milli=int(pack),
        edition=spec.get('edition') or ('desk' if box['desk'] else 'local'),
        stock=sku,heading=spec.get('heading'),tail=spec.get('tail'),
        voltage=int(spec.get('voltage',100)),active=int(spec.get('active',True)),
    )


def assign(ctx,box,spec,index):
    values=mapping(ctx,box,spec,index)
    code,address=values['panel'],values['address']
    old=ctx.one('SELECT * FROM till.rail_socket WHERE panel=? AND address=?',(code,address))
    if old:
        values['voltage']=int(spec.get('voltage',old['voltage']))
    binding=old['binding']+1 if old else 1
    ctx.db.execute(
        '''INSERT OR REPLACE INTO till.rail_socket(
           panel,address,place,sku,capacity,face,unit,package_milli,edition,stock,heading,tail,voltage,
           active,binding,operator,updated) VALUES(
           :panel,:address,:place,:sku,:capacity,:face,:unit,:package_milli,:edition,:stock,:heading,:tail,
           :voltage,:active,:binding,:operator,:updated)''',
        {**values,'binding':binding,'operator':clerk(ctx),'updated':ctx.now})
    motion(ctx,code,'reassign' if old else 'bind',address=address,memo=ctx.data.get('memo'),old=old,new=values)
    return address


@post('/rail/panels/<code>/bind')
def plug(ctx,code):
    box=panel(ctx,code)
    items,=ctx.fields('items')
    mapped=[assign(ctx,box,item,n) for n,item in enumerate(items)]
    return {**details(ctx,code),'installed':mapped}


@post('/rail/panels/<code>/follow')
def follow_floor(ctx,code):
    box=panel(ctx,code)
    if not box['fixture']:
        raise BusinessError('请先登记对应的楼面货架')
    when=ctx.data.get('date') or ctx.today
    plan=floor.positions(ctx,when,code=box['fixture'])
    rows=plan[:int(ctx.data.get('limit') or len(plan))]
    installed=[]
    for n,r in enumerate(rows):
        address=assign(ctx,box,{'sku':r['sku'],'place':r['id'],'capacity':r['face']},n)
        installed.append(address)
    if ctx.data.get('replace'):
        for row in sockets(ctx,code):
            if row['address'] not in installed:
                unplug(ctx,code,row['address'])
    return {**details(ctx,code),'installed':installed,'remaining':len(plan)-len(rows),'date':when}


@post('/rail/panels/<code>/slots/<address>/remove')
def unplug(ctx,code,address):
    old=socket(ctx,code,address)
    ctx.db.execute(
        '''UPDATE till.rail_socket SET active=0,successor=?,operator=?,updated=?
           WHERE panel=? AND address=?''',(ctx.data.get('successor'),clerk(ctx),ctx.now,code,address))
    motion(ctx,code,'leave',address=address,memo=ctx.data.get('memo'),old=old)
    return socket(ctx,code,address)


@post('/rail/panels/<code>/slots/<address>/cell')
def voltage(ctx,code,address):
    voltage,=ctx.fields('voltage')
    old=socket(ctx,code,address)
    ctx.db.execute('UPDATE till.rail_socket SET voltage=?,updated=?,operator=? WHERE panel=? AND address=?',
                   (int(voltage),ctx.now,clerk(ctx),code,address))
    motion(ctx,code,'cell',address=address,memo=ctx.data.get('memo'),old=old['voltage'],new=voltage)
    return socket(ctx,code,address)


@get('/rail/panels/<code>/events')
def events(ctx,code):
    sql='SELECT * FROM till.rail_motion WHERE panel=?'
    args=[code]
    for k in ('address','kind','operator','document'):
        if ctx.data.get(k):
            sql+=' AND '+k+'=?'
            args.append(ctx.data[k])
    def convert(row):
        for k in ('previous','current'):
            if row[k] is not None:
                row[k]=json.loads(row[k])
        return row
    return ctx.page(sql,args,order='id DESC',convert=convert)


@get('/rail/panels/<code>/slots/<address>')
def check_slot(ctx,code,address):
    record=socket(ctx,code,address)
    row=glass(ctx,code,address)
    record['last']=row
    record['outstanding']=ctx.rows(
        """SELECT ticket,booklet,issued,sku,state FROM till.rail_reply WHERE panel=? AND address=?
           AND state IN ('waiting','posted') ORDER BY issued,ordinal""",(code,address))
    record['labels']=ctx.rows(
        '''SELECT l.booklet,l.sku,l.amount,l.display,l.outcome,l.position,h.compiled,h.generation
           FROM till.rail_letter l JOIN till.rail_order h ON h.id=l.booklet
           WHERE h.panel=? AND l.address=? ORDER BY h.generation DESC LIMIT 24''',(code,address))
    return record
