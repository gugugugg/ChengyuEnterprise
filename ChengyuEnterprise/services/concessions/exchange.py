"""商场独立收款点的定宽交接单。柜号与当前铺位之间按原单营业日对照。"""

from base64 import b64decode, b64encode
from collections import Counter, defaultdict
import json

from foundation.abi import RegisterError
from infrastructure.runtime import BusinessError, encode
from infrastructure.transport import get, post
from integrations.legacy.depstore import read_turnover
from . import agreements, daily, office, tenancy


DAY_FIELDS = ('tickets','sales','refunds','cost','net','commission','retention','payable')
META = '''id,store_id,machine,family,reference,name,arrived,operator,business_date,rows,total,encoding,
          parent,folio,status,reviewed,signer,note'''


def split(document):
    return {key:value for key,value in document.items() if key!='text'}


def inspect(raw):
    try:
        return read_turnover(raw.decode('gb18030'))
    except (RegisterError,ValueError,UnicodeError) as exc:
        raise BusinessError('独立收银日报无法核对，'+str(exc)) from exc


def resolve(ctx, machine, name, day):
    item = ctx.one(
        '''SELECT lease FROM mall.counter_alias WHERE store_id=? AND terminal IN (?, '*')
              AND printed=? AND starts<=? AND (ends IS NULL OR ends>=?)
           ORDER BY starts DESC,terminal DESC LIMIT 1''',(ctx.store_id,machine,name,day,day))
    if item:
        return tenancy.current(ctx,item['lease'])
    base = ctx.rows(
        '''SELECT * FROM mall.counter_right WHERE store_id=? AND (external_code=? OR unit=?)
           AND starts<=? AND (ends IS NULL OR ends>=?) ORDER BY starts DESC''',
        (ctx.store_id,name,name,day,day))
    return next((r for r in base if tenancy.valid(r,day)),None)


@get('/mall/aliases')
def aliases(ctx):
    sql = '''SELECT a.*,t.trade_name,t.tenant,t.unit FROM mall.counter_alias a
             JOIN mall.counter_right t ON t.id=a.lease WHERE a.store_id=?'''
    args = [ctx.store_id]
    for k in ('printed','terminal','lease'):
        if ctx.data.get(k):
            sql += ' AND a.'+k+'=?'
            args.append(ctx.data[k])
    return ctx.page(sql,args,order='a.terminal,a.printed,a.starts DESC')


@post('/mall/aliases')
def add(ctx):
    code,lease = ctx.fields('printed','lease')
    unit = tenancy.current(ctx,lease)
    terminal = ctx.data.get('terminal','*')
    seq = ctx.serial('MALX')
    ctx.db.execute(
        'INSERT INTO mall.counter_alias VALUES(?,?,?,?,?,?,?,?,?,?)',
        (seq,ctx.store_id,terminal,code,lease,ctx.data.get('starts',unit['starts']),
         ctx.data.get('ends'),office.clerk(ctx),ctx.now,ctx.data.get('memo')))
    office.log(ctx,'exchange',seq,'alias','营业机柜号对照',tenant=unit['tenant'],lease=lease,
               body={'terminal':terminal,'printed':code})
    return ctx.one('SELECT * FROM mall.counter_alias WHERE id=?',(seq,))


def compare(ctx, doc, machine, internal=None):
    date = doc['business_day']
    candidates = daily.plan(ctx,date,{}) if internal is None else internal
    expected = defaultdict(list)
    for entry in candidates['rows']:
        expected[entry['lease']].append(entry)
    observations = []
    for line in doc['rows']:
        fields = {}
        matched = resolve(ctx,machine,line['code'],date)
        if not matched:
            state = 'missing'
            lease = None
            terms = None
        else:
            lease = matched['id']
            terms = agreements.match(ctx,lease,date)
            state = 'external' if terms else 'no_contract'
            if expected.get(lease):
                current = expected[lease][0]
                fields = {k:line[k]-current[k] for k in DAY_FIELDS if current[k]!=line[k]}
                state = 'variance' if fields else 'agrees'
        observations.append({
            'line':line['serial'],'origin':line,'lease':lease,
            'tenant':matched['tenant'] if matched else None,'state':state,
            'contract':terms['id'] if terms else None,'differences':fields
        })
    return {
        'source':split(doc),'items':observations,'machine':machine,
        'local':ctx.store_id,'counts':dict(Counter(r['state'] for r in observations))
    }


def unpack(ctx):
    return b64decode(ctx.data['content']) if ctx.data.get('content') else ctx.data['text'].encode('gb18030')


@post('/mall/arrivals/preview')
def preview(ctx):
    return compare(ctx,inspect(unpack(ctx)),ctx.data.get('machine','DP'))


def origin(ctx, key):
    return ctx.value('SELECT payload FROM mall.mall_arrival WHERE id=?',(key,))


def header(ctx, key):
    return ctx.one(
        'SELECT '+META+' FROM mall.mall_arrival WHERE id=? AND store_id=?',
        (key,ctx.store_id),missing='此交接件未到柜')


def append(ctx, machine, reference, name, raw, folder=None, internal=None):
    old = ctx.one(
        '''SELECT id,reference,machine FROM mall.mall_arrival
           WHERE store_id=? AND reference=? AND status<>'rejected' ORDER BY arrived DESC LIMIT 1''',
        (ctx.store_id,reference))
    if old:
        return {**header(ctx,old['id']),'repeat':True}
    data = inspect(raw)
    findings = compare(ctx,data,machine,internal)
    seq = ctx.serial('MRX')
    ctx.db.execute(
        """INSERT INTO mall.mall_arrival(id,store_id,machine,family,reference,name,arrived,
           operator,business_date,rows,total,encoding,payload,parent,status)
           VALUES(?,?,?,'DPS',?,?,?,?,?,?,?,?,?,?,'review')""",
        (seq,ctx.store_id,machine,reference,name,ctx.now,office.clerk(ctx),data['business_day'],
         data['count'],data['totals']['net'],data['encoding'],raw,folder))
    for record in findings['items']:
        line = record['origin']
        decision = 'confirm' if record['state']=='agrees' else None
        ctx.db.execute(
            '''INSERT INTO mall.mall_reconciliation(id,arrival,line,cabinet,lease,difference,
               decision,mapped) VALUES(?,?,?,?,?,?,?,?)''',
            (ctx.serial('MRXH'),seq,record['line'],line['code'],record['lease'],encode(record),
             decision,record['contract']))
    office.log(ctx,'exchange',seq,'receive',name,body=findings['counts'])
    return {**header(ctx,seq),'repeat':False,'counts':findings['counts']}


@post('/mall/arrivals')
def receive(ctx):
    machine,reference = ctx.fields('machine','reference')
    return append(ctx,machine,reference,ctx.data.get('name') or reference+'.dps',unpack(ctx))


@get('/mall/arrivals')
def recent(ctx):
    sql = 'SELECT '+META+' FROM mall.mall_arrival WHERE store_id=?'
    params = [ctx.store_id]
    for key in ('machine','reference','business_date','family','parent','status','folio','operator'):
        if ctx.data.get(key):
            sql += ' AND '+key+'=?'
            params.append(ctx.data[key])
    return ctx.page(sql,params,order='arrived DESC,id DESC')


@get('/mall/arrivals/<key>')
def index(ctx, key):
    base = header(ctx,key)
    rows = ctx.rows(
        'SELECT * FROM mall.mall_reconciliation WHERE arrival=? ORDER BY line',(key,))
    for row in rows:
        row['difference'] = json.loads(row['difference'])
    base['items'] = rows
    base['pending'] = sum(1 for row in rows if not row['decision'])
    base['source'] = split(inspect(origin(ctx,key)))
    return base


@get('/mall/arrivals/<key>/download')
def original(ctx, key):
    doc = header(ctx,key)
    body = origin(ctx,key)
    return {'name':doc['name'],'encoding':doc['encoding'],'bytes':len(body),
            'content':b64encode(body).decode('ascii')}


@post('/mall/arrivals/<key>/lines')
def resolve_items(ctx, key):
    arrival = index(ctx,key)
    updates, = ctx.fields('items')
    if arrival['status']!='review':
        raise BusinessError('此件已经签收')
    known = {r['line']:r for r in arrival['items']}
    for change in updates:
        row = known[int(change['line'])]
        action = change['decision']
        lease = change.get('lease') or row['lease']
        term = None
        if action in ('accept','confirm'):
            contract = agreements.match(ctx,lease,arrival['business_date'])
            if not contract:
                raise BusinessError('请先确认柜号及当日有效约定')
            term = contract['id']
        elif action not in ('exclude','query'):
            raise BusinessError('请选择接账、只核对、不采用或待询')
        ctx.db.execute(
            '''UPDATE mall.mall_reconciliation SET decision=?,lease=?,mapped=?,response=?,
               operator=?,decided=? WHERE id=?''',
            (action,lease,term,change.get('memo'),office.clerk(ctx),ctx.now,row['id']))
    office.log(ctx,'exchange',key,'respond','交接差异处理',
               body={'lines':[x['line'] for x in updates]})
    return index(ctx,key)


def convert(ctx, document):
    from integrations.legacy.depstore import turnover
    raw = document['source']
    accepted = []
    for decision in document['items']:
        if decision['decision']!='accept':
            continue
        item = raw['rows'][decision['line']-1]
        lease = tenancy.current(ctx,decision['lease'])
        accepted.append({
            **item,'lease':lease['id'],'tenant':lease['tenant'],'counter':lease['external_code'],
            'contract':decision['mapped'],'quantity':0,'tax':0,'return_tickets':0,
            'note':decision['response'] or '独立营业机 '+document['reference']
        })
    if not accepted:
        return None
    rebuilt = turnover(accepted,document['business_date'],ctx.store_id,raw['edition'])
    book = {'document':rebuilt,'rows':accepted}
    approved = daily.save(
        ctx,document['business_date'],book,section='machine='+document['machine'],
        origin='exchange',original=ctx.data.get('original'),note='外柜交接 '+document['id'])
    return approved['id']


@post('/mall/arrivals/<key>/sign')
def sign(ctx, key):
    doc = index(ctx,key)
    if doc['status']!='review':
        raise BusinessError('此件已收讫')
    action = ctx.data.get('action','approve')
    day_form = None
    if action=='approve':
        if any(not r['decision'] or r['decision']=='query' for r in doc['items']):
            raise BusinessError('尚有待询的柜号或金额')
        day_form = convert(ctx,doc)
        state = 'received'
    elif action=='return':
        state = 'rejected'
    else:
        raise BusinessError('请选择签收或退件')
    ctx.db.execute(
        '''UPDATE mall.mall_arrival SET status=?,reviewed=?,signer=?,folio=?,note=? WHERE id=?''',
        (state,ctx.now,office.clerk(ctx),day_form,ctx.data.get('memo'),key))
    office.log(ctx,'exchange',key,state,'交接单签回',body={'folio':day_form})
    return index(ctx,key)


@get('/mall/arrivals/<key>/refresh')
def recalculate(ctx, key):
    doc = header(ctx,key)
    return compare(ctx,inspect(origin(ctx,key)),doc['machine'])
