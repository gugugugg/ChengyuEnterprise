"""按营业时点将零售行归给联营柜台。"""

from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Iterable

from foundation.sales_plan import shares
from infrastructure.runtime import BusinessError
from infrastructure.transport import get, post
from services.reporting import period, facts
from . import agreements, tenancy, office


SPECIFICITY = {'supplier':1,'category':2,'brand':3,'sku':4}


def rule(ctx, key):
    return ctx.one(
        'SELECT * FROM mall.counter_use WHERE id=? AND store_id=?',(key,ctx.store_id),
        missing='未登记此项销售归属')


@post('/mall/leases/<key>/assign')
def assign(ctx, key):
    lease = tenancy.current(ctx,key)
    kind,value = ctx.fields('kind','value')
    if kind not in SPECIFICITY:
        raise BusinessError('经营范围可按供应商、品类、品牌或单品登记')
    seq = ctx.serial('MUC')
    start = ctx.data.get('effective',ctx.today)
    priority = int(ctx.data.get('priority',SPECIFICITY[kind]*10+10))
    ctx.db.execute(
        """INSERT INTO mall.counter_use(id,lease,store_id,effective,expires,kind,value,
           source,priority,share_bp,status,operator,created,notes)
           VALUES(?,?,?,?,?,?,?,?,?,?,'valid',?,?,?)""",
        (seq,key,ctx.store_id,start,ctx.data.get('expires'),kind,value,ctx.data.get('source'),
         priority,int(ctx.data.get('share_bp',10000)),office.clerk(ctx),ctx.now,ctx.data.get('memo')))
    office.log(ctx,'scope',seq,'assign','登记柜组经营范围',lease=key,tenant=lease['tenant'],
               body={'kind':kind,'selection':value,'effective':start})
    return rule(ctx,seq)


@post('/mall/assignments/<key>/expire')
def end(ctx, key):
    item = rule(ctx,key)
    through, = ctx.fields('through')
    status = 'withdrawn' if through<item['effective'] else item['status']
    ctx.db.execute('UPDATE mall.counter_use SET expires=?,status=? WHERE id=?',(through,status,key))
    office.log(ctx,'scope',key,'expire','终止经营授权',lease=item['lease'],body={'through':through})
    return rule(ctx,key)


def matching(ctx, store, day):
    return ctx.rows(
        """SELECT a.*,l.unit,l.external_code,l.tenant,l.trade_name,l.starts,l.ends,
           l.status AS operating,l.agreement FROM mall.counter_use a
           JOIN mall.counter_right l ON a.lease=l.id
           WHERE a.store_id=? AND a.status='valid' AND a.effective<=?
           AND (a.expires IS NULL OR a.expires>=?)
           AND l.status IN ('operating','leaving','ended') AND l.starts<=?
           AND (l.ends IS NULL OR l.ends>=?)
           ORDER BY a.priority DESC,a.effective DESC,a.id""",
        (store,day,day,day,day))


class AssignmentBook:
    def __init__(self, ctx, store, day):
        self.ctx = ctx
        self.store = store
        self.day = day
        self.by_field = defaultdict(list)
        self.signatures = {}
        self.items = matching(ctx,store,day)
        for item in self.items:
            self.by_field[item['kind'],item['value']].append(item)

    def candidates(self, row):
        results = []
        for key in SPECIFICITY:
            for item in self.by_field[key,row.get(key)]:
                if item['source'] and item['source']!=row.get('source'):
                    continue
                results.append(item)
        return sorted(results,key=lambda item:(
            item['priority'],SPECIFICITY[item['kind']],item['effective'],item['id']
        ),reverse=True)

    def active(self, item):
        lease = item['lease']
        if lease not in self.signatures:
            self.signatures[lease] = agreements.match(self.ctx,lease,self.day)
        return self.signatures[lease]

    def select(self, row):
        results = self.candidates(row)
        awarded = {}
        for item in results:
            if item['priority']<results[0]['priority']:
                break
            if item['lease'] in awarded:
                continue
            document = self.active(item)
            if not document:
                continue
            awarded[item['lease']] = {
                'lease':item['lease'],'rule_id':item['id'],'counter':item['external_code'] or item['unit'],
                'tenant':item['tenant'],'contract':document['id'],'share_bp':item['share_bp']
            }
        return list(awarded.values())

    def analyze(self, item):
        matched = self.candidates(item)
        applied = self.select(item)
        shares = sum(a['share_bp'] for a in applied)
        rejected = [r for r in matched if not self.active(r)]
        public = {
            'sku':item['sku'],'name':item['name'],'category':item['category'],'brand':item['brand'],
            'matches':matched,'awarded':applied,'share_bp':shares,'self_bp':max(0,10000-shares),
            'collision':shares>10000,'uncontracted':[r['lease'] for r in rejected]
        }
        return public


def partition(row, owners, fields):
    weights = [line['share_bp'] for line in owners]
    total = sum(weights)
    if total<10000:
        weights.append(10000-total)
    columns = {key:shares(row[key],weights) for key in fields}
    for index,person in enumerate(owners):
        yield {**person,**{k:amounts[index] for k,amounts in columns.items()}}


@get('/mall/allocation')
def quote(ctx):
    sku, = ctx.fields('sku')
    day = ctx.data.get('date',ctx.today)
    product = ctx.one('SELECT * FROM item WHERE sku=?',(sku,),missing='没有此商品')
    product['source'] = ctx.data.get('source','pos')
    book = AssignmentBook(ctx,ctx.store_id,day)
    return {**book.analyze(product),'date':day,'store_id':ctx.store_id}


@get('/mall/coverage')
def coverage(ctx):
    day = ctx.data.get('date',ctx.today)
    book = AssignmentBook(ctx,ctx.store_id,day)
    counts = Counter()
    contracts = Counter()
    conflicts = []
    sql = 'SELECT sku,name,category,supplier,brand FROM item WHERE active=1'
    args = []
    for key in SPECIFICITY:
        if ctx.data.get(key):
            sql += ' AND '+key+'=?'
            args.append(ctx.data[key])
    for product in ctx.rows(sql+' ORDER BY sku',args):
        product['source'] = ctx.data.get('source','pos')
        view = book.analyze(product)
        counts['products'] += 1
        if view['awarded']:
            counts['assigned'] += 1
        if view['self_bp']:
            counts['own'] += 1
        if len(view['awarded'])>1:
            counts['shared'] += 1
        if view['uncontracted']:
            counts['missing'] += 1
        if view['collision']:
            counts['collisions'] += 1
        if view['collision'] or view['uncontracted']:
            conflicts.append(view)
        for row in view['awarded']:
            contracts[row['lease']] += 1
    return {'date':day,'counts':dict(counts),'distribution':dict(contracts),'exceptions':conflicts}


def register(ctx, ticket):
    day = ticket['business_date']
    store = ticket['store_id']
    ownership = AssignmentBook(ctx,store,day)
    tags = []
    for row in ticket['lines']:
        product = ctx.one('SELECT sku,brand,category,supplier FROM item WHERE sku=?',(row['sku'],))
        if not product:
            continue
        source = ticket.get('source','pos')
        owners = ownership.select({**product,'source':source})
        for share in partition(row,owners,('net',)):
            tags.append((
                store,ticket['id'],row['position'],share['lease'],share['rule_id'],share['tenant'],
                share['counter'],share['contract'],share['share_bp'],day,source,share['net']
            ))
    ctx.db.executemany(
        '''INSERT INTO mall.mall_tag(store_id,ticket,line,lease,rule_id,tenant,counter,
           contract,share_bp,business_date,source,amount) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)''',tags)


@get('/mall/receipts/<key>')
def receipt(ctx, key):
    sale = ctx.one('SELECT * FROM ticket WHERE id=?',(key,),missing='没有此张销售小票')
    lines = ctx.rows(
        'SELECT * FROM mall.mall_tag WHERE ticket=? ORDER BY line,lease',(key,))
    submitted = ctx.rows(
        '''SELECT l.*,d.lease,d.counter,f.status,f.business_date
           FROM mall.mall_line l JOIN mall.mall_day d ON l.folio=d.folio AND l.posting=d.seq
           JOIN mall.mall_folio f ON f.id=d.folio WHERE l.ticket=? OR l.original=?
           ORDER BY f.business_date,l.seq''',(key,key))
    return {
        'ticket':key,'date':sale['business_date'],'amount':sale['net'],'assigned':lines,
        'allocated':sum(r['amount'] for r in lines),'settlements':submitted
    }


def originals(ctx, store, span):
    query = """SELECT * FROM mall.mall_tag
               WHERE store_id=? AND business_date BETWEEN ? AND ?
               UNION SELECT a.* FROM mall.mall_tag a JOIN refund r ON a.ticket=r.order_id
                WHERE r.store_id=? AND r.business_date BETWEEN ? AND ?
               ORDER BY ticket,line,lease"""
    result = defaultdict(list)
    for row in ctx.rows(query,(store,*span.values,store,*span.values)):
        result[row['ticket'],row['line']].append(row)
    return result


def movements(ctx, span, *, store=None, policy='original', filters=None, include_own=False):
    store = store or ctx.store_id
    tags = originals(ctx,store,span)
    directory = {}
    codes = {}
    filters = filters or {}
    for row in facts.rows(ctx,span,[store],filters):
        selected = tags.get((row['original'],row['line']))
        if not selected or policy=='current':
            if policy=='current':
                anchor = ctx.today
            elif row['action']=='refund':
                if row['original'] not in codes:
                    codes[row['original']] = ctx.value(
                        'SELECT business_date FROM ticket WHERE id=?',(row['original'],))
                anchor = codes[row['original']]
            else:
                anchor = row['day']
            if anchor not in directory:
                directory[anchor] = AssignmentBook(ctx,store,anchor)
            selected = directory[anchor].select(row)
        if not selected:
            if include_own:
                yield {**row,'lease':None,'tenant':None,'counter':None,'contract':None}
            continue
        fields = ('net','sales','refunds','tax','cost','quantity','discount')
        for award in partition(row,selected,fields):
            data = {**row,**{k:award[k] for k in fields}}
            data.update({k:award[k] for k in ('lease','counter','contract','tenant','rule_id','share_bp')})
            data['margin'] = data['net']-data['cost']
            if any(filters.get(k) and filters[k]!=data[k] for k in ('lease','tenant','contract','counter')):
                continue
            yield data


@get('/mall/movements')
def inquiry(ctx):
    span = period.selection(ctx,days=1)
    items = list(movements(ctx,span,filters=ctx.data,policy=ctx.data.get('policy','original')))
    page = int(ctx.data.get('page',1))
    size = int(ctx.data.get('limit',60))
    amounts = {k:sum(row[k] for row in items) for k in ('sales','refunds','net','cost','quantity','tax')}
    return {**span.fields,'total':len(items),'page':page,'limit':size,'currency':ctx.store['currency'],
            'items':items[(page-1)*size:page*size],'totals':amounts}
