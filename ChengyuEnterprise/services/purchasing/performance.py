"""履约回顾。按约定交付日归属采购周期，验收和退货金额以实单为依据。"""

from collections import Counter, defaultdict
from statistics import mean

from infrastructure.runtime import BusinessError
from infrastructure.transport import get, post
from services.reporting import period
from services.stock.book import as_money
from . import vendors, ordering


COLUMNS = ('quality','accuracy','service')
WEIGHTS = {'delivered':30,'timely':30,'quality':20,'accuracy':10,'service':10}
GRADE_POINTS = {'A':9200,'B':8100,'C':7200,'D':6000}


def evaluation(ctx, ref):
    return ctx.one('SELECT * FROM supplier_service WHERE id=?',(ref,),missing='查不到这一笔考评')


@post('/suppliers/<key>/ratings')
def rate(ctx, key):
    contact = vendors.vendor(ctx,key)
    reference = ctx.data.get('purchase')
    if reference:
        ticket = ordering.header(ctx,reference)
        if ticket['supplier_id']!=contact['id']:
            raise BusinessError('考评关联单据属于其他供方')
        wh = ticket['warehouse_id']
    else:
        wh = ctx.data.get('warehouse_id')
    grades = [int(value) for value in ctx.fields(*COLUMNS)]
    if min(grades)<0 or max(grades)>100:
        raise BusinessError('请按百分制给出质量、送货准确性、服务三个分项的成绩')
    doc = ctx.serial('VR')
    ctx.db.execute(
        """INSERT INTO supplier_service(id,supplier_id,warehouse_id,purchase,created,clerk,
                quality,accuracy,service,event,reason,issue,state)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,'posted')""",
        (doc,key,wh,reference,ctx.now,ctx.data.get('operator','验收班长'),*grades,
         ctx.data.get('event'),ctx.data.get('reason'),ctx.data.get('issue')))
    return evaluation(ctx,doc)


@get('/suppliers/<key>/ratings')
def reviews(ctx, key):
    vendors.vendor(ctx,key)
    sql = 'SELECT * FROM supplier_service WHERE supplier_id=?'
    params = [key]
    for field in ('warehouse_id','purchase','state','clerk','event'):
        if ctx.data.get(field):
            sql += ' AND '+field+'=?'
            params.append(ctx.data[field])
    return ctx.page(sql,params,order='created DESC,id DESC')


@post('/supplier-ratings/<ref>/withdraw')
def cancel(ctx, ref):
    issue = evaluation(ctx,ref)
    reason, = ctx.fields('reason')
    ctx.db.execute(
        """UPDATE supplier_service SET state='withdrawn',reason=?,clerk=? WHERE id=?""",
        (reason,ctx.data.get('operator',issue['clerk']),ref))
    return evaluation(ctx,ref)


def purchase_rows(ctx, span, data):
    sql = """SELECT p.id,p.supplier_id,p.warehouse_id,p.expected AS header_day,p.created_at,p.status,
                    p.currency,p.delivered_at,l.position,l.sku,l.qty_milli,l.received_milli,l.cost,l.total,
                    l.rejected_milli,l.returned_milli,COALESCE(l.expected,p.expected) AS day,
                    i.name,i.category,i.brand,i.unit
             FROM purchase p JOIN purchase_line l ON p.id=l.purchase_id
               JOIN item i ON i.sku=l.sku
             WHERE COALESCE(l.expected,p.expected) BETWEEN ? AND ? AND p.status!='cancelled'"""
    terms = list(span.values)
    for name in ('supplier_id','warehouse_id','currency','operator'):
        if data.get(name):
            sql += ' AND p.'+name+'=?'
            terms.append(data[name])
    for name in ('category','brand','sku'):
        if data.get(name):
            sql += ' AND i.'+name+'=?'
            terms.append(data[name])
    yield from ctx.db.execute(sql+' ORDER BY day,p.id,l.position',terms)


def tally(row, day):
    scheduled = row['qty_milli']
    received = row['received_milli']
    returned = row['returned_milli']
    refused = row['rejected_milli']
    date = row['delivered_at']
    fulfilled = received>=scheduled
    due = row['day']
    delay = period.date_of(date[:10] if date else day)-period.date_of(due)
    on_time = bool(date and date[:10]<=due)
    closed = row['status'] in ('received','closed')
    attempted = received+refused
    return {
        'lines':1,'ordered_milli':scheduled,'delivered_milli':received,
        'received_milli':received-returned,'refused_milli':refused,'returned_milli':returned,
        'requested_amount':row['total'],'received_amount':as_money(row['cost'],received-returned),
        'refused_amount':as_money(row['cost'],refused),'arrivals_milli':attempted,
        'gap_milli':scheduled-received+returned,'unfinished':int(not closed),
        'late':int(delay.days>0),'late_days':max(0,delay.days),'timely':int(on_time),
        'in_full':int(fulfilled),'complete':int(on_time and fulfilled),
        'in_transit_milli':scheduled-received if not closed else 0
    }


def factors(values):
    pct = period.percentages
    return {
        'complete_bp':pct(values['complete'],values['lines']),
        'timely_bp':pct(values['timely'],values['lines']),
        'delivered_bp':pct(values['received_milli'],values['ordered_milli']),
        'rejection_bp':pct(values['refused_milli'],values['arrivals_milli']),
        'return_bp':pct(values['returned_milli'],values['delivered_milli']),
        'average_delay':period.ratio(values['late_days'],values['late']),
        'value_bp':pct(values['received_amount'],values['requested_amount'])
    }


def grouped(ctx, span, field, data, drill=False):
    suppliers = {}
    master = defaultdict(Counter)
    documents = defaultdict(set)
    evidence = defaultdict(list)
    for row in purchase_rows(ctx,span,data):
        if field=='month':
            key = row['day'][:7]
        else:
            key = row[field]
        tender = row['currency']
        name = (key,tender)
        documents[name].add(row['id'])
        counts = tally(row,ctx.today)
        master[name].update(counts)
        if drill:
            evidence[name].append({**dict(row),**counts})
        if field=='supplier_id':
            suppliers[key] = True
    if suppliers:
        names = dict(ctx.db.execute('SELECT id,name FROM vendor'))
    results = []
    for (key,tender),amounts in master.items():
        record = {
            'key':key,'currency':tender,'documents':len(documents[key,tender]),**amounts,**factors(amounts)
        }
        if field=='supplier_id':
            record['name'] = names[key]
        if drill:
            record['detail'] = evidence[key,tender]
        results.append(record)
    return results


def reviews_of(ctx, vendor, scope, warehouse=None):
    query = """SELECT quality,accuracy,service,issue,reason FROM supplier_service
               WHERE supplier_id=? AND created>=? AND created<? AND state='posted'"""
    terms = [vendor,scope.start,(scope.last+period.DAY).isoformat()]
    if warehouse:
        query += ' AND (warehouse_id=? OR warehouse_id IS NULL)'
        terms.append(warehouse)
    ratings = ctx.rows(query,terms)
    if not ratings:
        return {},0
    values = {field:round(mean(r[field] for r in ratings)*100) for field in COLUMNS}
    return values,len(ratings)


def consolidate(rows):
    merged = defaultdict(Counter)
    for row in rows:
        for field,value in row.items():
            if isinstance(value,int) and not field.endswith('_bp') and field!='average_delay':
                merged[row['key']][field] += value
    return {code:{**amounts,**factors(amounts)} for code,amounts in merged.items()}


def points(ctx, key, scope, warehouse=None, weights=None, delivery=None):
    firm = vendors.vendor(ctx,key)
    if delivery is None:
        service = grouped(ctx,scope,'supplier_id',{'supplier_id':key,'warehouse_id':warehouse})
        delivery = consolidate(service).get(key,{})
    criteria = weights or WEIGHTS
    rates,forms = reviews_of(ctx,key,scope,warehouse)
    if delivery:
        rates.update(delivered=delivery['delivered_bp'],timely=delivery['timely_bp'])
        if 'quality' not in rates and delivery['rejection_bp'] is not None:
            rates['quality'] = 10000-delivery['rejection_bp']
    available = {name:int(criteria[name]) for name,value in rates.items() if name in criteria and value is not None}
    denominator = sum(available.values())
    if denominator:
        score = round(sum(weight*rates[name] for name,weight in available.items())/denominator)
    else:
        score = GRADE_POINTS.get(firm['grade'],7500)
    return {
        'supplier_id':key,'name':firm['name'],'warehouse_id':warehouse,'grade':firm['grade'],
        'score':score,'scores':rates,'weights':available,'ratings':forms,
        'documents':delivery.get('documents',0),'grade_only':not denominator
    }


@get('/reports/procurement')
def report(ctx):
    group = ctx.data.get('group','supplier_id')
    if group not in ('supplier_id','month','warehouse_id','category','day','sku','brand','status','id'):
        raise BusinessError('请选择采购履行情况的分析维度')
    when = period.selection(ctx)
    values = grouped(ctx,when,group,ctx.data,ctx.data.get('detail') in ('yes',True,'1'))
    values.sort(key=lambda r:(r['currency'],-r['requested_amount']))
    summary = defaultdict(Counter)
    for row in values:
        for field in ('ordered_milli','received_milli','requested_amount','received_amount',
                      'refused_amount','refused_milli','returned_milli','in_transit_milli',
                      'lines','complete','timely','late_days','late','arrivals_milli','delivered_milli'):
            summary[row['currency']][field] += row[field]
    return {
        **when.fields,'group':group,'rows':values,
        'totals':[{'currency':code,**v,**factors(v)} for code,v in summary.items()]
    }


@get('/sourcing/scores')
def suppliers(ctx):
    data = ctx.data
    scope = period.selection(ctx,days=90)
    present = grouped(ctx,scope,'supplier_id',data)
    ranked = [points(ctx,code,scope,data.get('warehouse_id'),delivery=row)
              for code,row in consolidate(present).items()]
    if not ranked and data.get('supplier_id'):
        ranked.append(points(ctx,data['supplier_id'],scope,data.get('warehouse_id'),delivery={}))
    ranked.sort(key=lambda r:(-r['score'],-r['documents'],r['supplier_id']))
    return {**scope.fields,'ranking':ranked,'weights':WEIGHTS}


@get('/suppliers/<key>/history')
def profile(ctx, key):
    scope = period.selection(ctx,days=90)
    data = {**ctx.data,'supplier_id':key}
    marks = points(ctx,key,scope,data.get('warehouse_id'))
    weeks = grouped(ctx,scope,'day',data)
    problems = [r for r in weeks if r['late'] or r['refused_milli'] or r['returned_milli']]
    return {
        **scope.fields,'assessment':marks,'months':grouped(ctx,scope,'month',data),
        'categories':grouped(ctx,scope,'category',data),'exceptions':problems,
        'days':len(weeks),'failure_days':len(problems)
    }
