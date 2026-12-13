"""联营柜组日清。组单沿用商场收银机的柜号和费率顺序。"""

from base64 import b64encode
from collections import defaultdict, Counter
from dataclasses import dataclass, field
from typing import Optional
import json

from foundation.abi import RegisterError
from infrastructure.runtime import BusinessError, encode
from infrastructure.transport import get, post
from integrations.legacy.depstore import turnover, read_turnover
from integrations.legacy.depstore.catalogue import Directory
from services.finance import journal
from services.reporting import period
from . import agreements, office, posting


@dataclass
class Activity:
    contract: dict
    lease: str
    counter: str
    label: str
    tenant: str
    rows: list = field(default_factory=list)
    tenders: set = field(default_factory=set)
    returns: set = field(default_factory=set)
    totals: Counter = field(default_factory=Counter)

    def add(self, row):
        self.rows.append(row)
        for measure in ('quantity','cost','sales','refunds','net','tax','discount'):
            self.totals[measure] += row[measure]
        if row['action']=='sale':
            self.tenders.add(row['ticket'])
        else:
            self.returns.add(row['ticket'])

    def report(self, archive):
        band = agreements.contract(self.contract,archive)
        return {
            'code':self.counter,'sales':self.totals['sales'],'refunds':self.totals['refunds'],
            'cost':self.totals['cost'],'tickets':len(self.tenders),
            'commission_bp':band.commission_bp,'hold_bp':band.hold_bp
        }

    def wrap(self, line, contract, bank, day):
        tax = self.totals['tax']
        charges = agreements.fees(contract,bank,day,{**line,'tax':tax})
        return {
            **line,'contract':self.contract['id'],'counter':self.counter,'tenant':self.tenant,
            'lease':self.lease,'brand':self.label,'tax':tax,'quantity':self.totals['quantity'],
            'discount':self.totals['discount'],'return_tickets':len(self.returns),
            'details':self.rows,'estimate':charges,
            'variance':charges['payable']-line['payable']
        }


def day_range(day):
    date = period.date_of(day)
    return period.Interval(date,date)


def stations(ctx, span, filters):
    grouped = defaultdict(dict)
    contracts = {}
    for line in posting.movements(ctx,span,filters=filters,policy=filters.get('policy','original')):
        day = line['day']
        key = line['contract']
        if key not in contracts:
            contracts[key] = agreements.load(ctx,key)
        record = contracts[key]
        if key not in grouped[day]:
            grouped[day][key] = Activity(
                record,line['lease'],line['counter'],record['trade_name'],line['tenant'])
        grouped[day][key].add(line)
    return grouped


def compose(ctx, day, contributions, edition=None):
    archive = Directory()
    bank = agreements.calendar(ctx)
    reports = []
    merchants = {}
    titles = []
    for item in contributions.values():
        totals = item.report(archive)
        if not edition:
            edition = item.contract['profile']
        reports.append(totals)
        merchants[totals['code'],totals['commission_bp'],totals['hold_bp']] = item
        titles.append(item.label)
    try:
        dps = turnover(reports,day,ctx.store_id,edition or 'current')
    except RegisterError as error:
        raise BusinessError(str(error)) from error
    rows = []
    for row in dps['rows']:
        source = merchants[row['code'],row['commission_bp'],row['hold_bp']]
        contract = agreements.contract(source.contract,archive)
        enriched = source.wrap(row,contract,bank,day)
        rows.append(enriched)
    return {
        'store_id':ctx.store_id,'date':day,'currency':ctx.store['currency'],
        'edition':dps['edition'],'totals':{**dps['totals'],**adjustments(rows)},
        'counters':len(rows),'brands':titles,'rows':rows,'document':dps
    }


def adjustments(rows):
    return {
        'estimated':sum(r['estimate']['payable'] for r in rows),
        'difference':sum(r['variance'] for r in rows),
        'service':sum(r['estimate']['service'] for r in rows),
        'quantity':sum(r['quantity'] for r in rows),'tax':sum(r['tax'] for r in rows),
        'returns':sum(r['return_tickets'] for r in rows)
    }


def plan(ctx, day, options):
    allocation = stations(ctx,day_range(day),options)
    return compose(ctx,day,allocation[day],options.get('edition'))


def measures(rows):
    keys = ('sales','refunds','net','quantity','tax','cost','tickets','return_tickets',
            'commission','retention','payable')
    return {k:sum(r[k] for r in rows) for k in keys}


def scope(data):
    for key in ('lease','tenant','counter','contract','source','category'):
        if data.get(key):
            return key+'='+data[key]
    return 'store'


@get('/mall/daily')
def preview(ctx):
    date = ctx.data.get('date',ctx.today)
    book = plan(ctx,date,ctx.data)
    if not ctx.data.get('file'):
        book.pop('document')
    if not ctx.data.get('detail'):
        for row in book['rows']:
            row.pop('details')
    return book


@get('/mall/daily/series')
def summaries(ctx):
    span = period.selection(ctx)
    grid = stations(ctx,span,ctx.data)
    days = []
    totals = Counter()
    for current in span:
        day = current.isoformat()
        rows = grid[day]
        if not rows and not ctx.data.get('empty'):
            continue
        book = compose(ctx,day,rows,ctx.data.get('edition'))
        days.append({'day':day,'counters':len(rows),'edition':book['edition'],**book['totals']})
        totals.update(book['totals'])
    return {'rows':days,'totals':dict(totals),'currency':ctx.store['currency'],**span.fields}


def save(ctx, day, book, *, section='store', origin='sales', original=None, note=None):
    code = ctx.serial('MDF')
    cycle = 1+ctx.value(
        '''SELECT max(cycle) FROM mall.mall_folio WHERE store_id=? AND business_date=?
             AND counter_group=?''',(ctx.store_id,day,section),0)
    title = ctx.data.get('title') or '%s %s 联营日报'%(ctx.store['name'],day)
    dps = book['document']
    ctx.db.execute(
        '''INSERT INTO mall.mall_folio(id,store_id,business_date,cycle,edition,origin,
           counter_group,currency,status,original,title,creator,created,data,notes)
           VALUES(?,?,?,?,?,?,?,?,'pending',?,?,?,?,?,?)''',
        (code,ctx.store_id,day,cycle,dps['edition'],origin,section,ctx.store['currency'],
         original,title,office.clerk(ctx),ctx.now,dps['text'].encode(dps['encoding']),note))
    position = 0
    for seq,item in enumerate(book['rows'],1):
        ctx.db.execute(
            '''INSERT INTO mall.mall_day(folio,seq,lease,counter,tenant,contract,sales,
               refunds,net,cost,tax,quantity,tickets,return_tickets,commission,retention,payable,note)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
            (code,seq,item['lease'],item['counter'],item['tenant'],item['contract'],
             item['sales'],item['refunds'],item['net'],item['cost'],item['tax'],item['quantity'],
             item['tickets'],item['return_tickets'],item['commission'],item['retention'],item['payable'],
             item.get('note')))
        detail = []
        for row in item.get('details',[]):
            position += 1
            detail.append((
                code,position,seq,row['ticket'],row['source'],row['original'],row['line'],
                row['sku'],row['name'],row['action'],row['operator'],row['at'],row['quantity'],
                row['net'],row['cost'],row['tax'],row['discount'],row.get('rule_id')
            ))
        ctx.db.executemany(
            '''INSERT INTO mall.mall_line(folio,seq,posting,ticket,source,original,row_no,
               sku,description,action,operator,at,qty_milli,net,cost,tax,discount,rule_id)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',detail)
    office.log(ctx,'day',code,'prepare',title,body={'count':len(book['rows']),'origin':origin})
    return show(ctx,code)


@post('/mall/daily')
def issue(ctx):
    day = ctx.data.get('date',ctx.today)
    book = plan(ctx,day,ctx.data)
    if not book['rows']:
        raise BusinessError('该日无柜组销售或退货记录')
    return save(ctx,day,book,section=scope(ctx.data),original=ctx.data.get('original'),
                note=ctx.data.get('memo'))


META = '''id,store_id,business_date,cycle,edition,origin,counter_group,currency,status,
          original,title,creator,created,signer,decided,response,notes,vouchers'''


def header(ctx, key):
    record = ctx.one(
        'SELECT '+META+' FROM mall.mall_folio WHERE id=? AND store_id=?',
        (key,ctx.store_id),missing='未找到联营日报')
    record['vouchers'] = json.loads(record['vouchers'] or '[]')
    return record


def lines(ctx, key):
    return ctx.rows(
        '''SELECT d.*,l.trade_name,t.name AS company FROM mall.mall_day d
           JOIN mall.counter_right l ON d.lease=l.id JOIN mall.tenant t ON t.id=d.tenant
           WHERE d.folio=? ORDER BY d.seq''',(key,))


@get('/mall/folios')
def index(ctx):
    sql = 'SELECT '+META+''' ,(SELECT count(*) FROM mall.mall_day WHERE folio=f.id) AS counters,
                   (SELECT sum(net) FROM mall.mall_day WHERE folio=f.id) AS net
                   FROM mall.mall_folio f WHERE store_id=?'''
    args = [ctx.store_id]
    for col in ('edition','origin','counter_group','creator','signer','status','business_date'):
        if ctx.data.get(col):
            sql += ' AND '+col+'=?'
            args.append(ctx.data[col])
    if ctx.data.get('from'):
        sql += ' AND business_date>=?'
        args.append(ctx.data['from'])
    if ctx.data.get('to'):
        sql += ' AND business_date<=?'
        args.append(ctx.data['to'])
    for col in ('tenant','lease','contract'):
        if ctx.data.get(col):
            sql += ' AND EXISTS(SELECT 1 FROM mall.mall_day d WHERE d.folio=f.id AND d.'+col+'=?)'
            args.append(ctx.data[col])
    return ctx.page(sql,args,order='business_date DESC,cycle DESC,id DESC')


@get('/mall/folios/<key>')
def show(ctx, key):
    doc = header(ctx,key)
    items = lines(ctx,key)
    return {**doc,'rows':items,'totals':measures(items)}


@get('/mall/folios/<key>/lines')
def particulars(ctx, key):
    head = header(ctx,key)
    sql = '''SELECT l.*,t.lease,t.tenant,t.contract,t.counter
             FROM mall.mall_line l JOIN mall.mall_day t ON t.folio=l.folio AND t.seq=l.posting
             WHERE l.folio=?'''
    args = [key]
    for col in ('ticket','sku','action','source','posting','operator'):
        if ctx.data.get(col):
            sql += ' AND l.'+col+'=?'
            args.append(ctx.data[col])
    for col in ('lease','tenant','counter','contract'):
        if ctx.data.get(col):
            sql += ' AND t.'+col+'=?'
            args.append(ctx.data[col])
    return {'header':head,**ctx.page(sql,args,order='l.seq')}


def raw(ctx, key):
    return ctx.value('SELECT data FROM mall.mall_folio WHERE id=?',(key,))


@get('/mall/folios/<key>/download')
def exchange(ctx, key):
    doc = header(ctx,key)
    profile = ctx.data.get('edition')
    content = raw(ctx,key)
    if profile and profile!=doc['edition']:
        original = read_turnover(content.decode('gb18030'))
        result = turnover(original['rows'],doc['business_date'],ctx.store_id,profile)
        content = result['text'].encode('gb18030')
    return {
        'name':key+'.dps','encoding':'gb18030','bytes':len(content),
        'reference':doc['id'],'store':doc['store_id'],'date':doc['business_date'],
        'edition':profile or doc['edition'],'content':b64encode(content).decode('ascii')
    }
