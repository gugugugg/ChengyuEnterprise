"""营业目标。接收集团月度预算，按排班日历将计划落到各店和日期。"""

from collections import Counter, defaultdict
from datetime import date, datetime
import json

from foundation import sales_cube, sales_plan
from infrastructure.regional import office
from infrastructure.runtime import BusinessError, encode
from infrastructure.transport import get, post
from services.reporting import period, facts
from services.roster import calendar
from . import baskets


MEASURES = {
    'net':'销售净额','sales':'销售额','tickets':'交易笔数','quantity':'商品数量',
    'margin':'毛利','member_sales':'会员销售','discount':'让利金额','tax':'营业税金'
}
DIST = {
    'calendar':'营业日权重','area':'营业面积','minutes':'排班时长',
    'history':'历史经营贡献','flat':'营业天数'
}
CENTRAL = {'net':'net','transactions':'tickets','margin':'margin'}
PRIVATE = {'net':'net','tickets':'transactions','margin':'margin'}
STAGES = {
    'draft':'拟案','submitted':'待批','approved':'已下达',
    'replaced':'已改版','closed':'已结案','withdrawn':'已撤回'
}
PLAN_FIELDS = ('name','title','region','author','starts','ends','distribution','source','version','currency')


def owner(ctx):
    return ctx.data.get('operator') or '营运计划岗'


def dates(doc):
    return period.Interval(period.date_of(doc['starts']),period.date_of(doc['ends']))


def history(ctx, branches, target, data):
    if data.get('history_to'):
        end = period.date_of(data['history_to'])
    else:
        end = min(target.first-period.DAY,period.date_of(ctx.today))
    if data.get('history_from'):
        begin = period.date_of(data['history_from'])
    else:
        begin = end-(int(data.get('weeks',8))*7-1)*period.DAY
    sample = period.Interval(begin,end)
    filters = {}
    if data.get('department'):
        filters['category'] = data['department']
    table = sales_cube.sales_table(facts.rows(ctx,sample,branches,filters),['store','day'])
    metric = data.get('metric','net')
    amounts = {(r['store'],r['day']):r.get(metric,0) for r in table['items']}
    days = calendar.schedule(ctx,sample,branches)
    return [
        {'store':slot.store,'day':slot.day,'sales':amounts.get((slot.store,slot.day),0),
         'trading':slot.trading}
        for slot in days.enumerate(*sample.values)
    ]


def annual(ctx, scheme, branches, span, data):
    rows = []
    metrics = baskets.codes(data.get('metrics')) or ['net','tickets','margin']
    for interval in span.parts('month'):
        month = interval.start[:7]
        reply = office(ctx,'plan/list',scheme=scheme,period=month,limit=len(ctx.site.stores))
        for record in reply['items']:
            branch = record['store_id']
            if branch not in branches:
                continue
            for measure in metrics:
                if measure not in PRIVATE:
                    raise BusinessError('集团预算可分解净额、毛利和小票笔数')
                amount = record[PRIVATE[measure]]
                if not amount and data.get('skip_empty',True):
                    continue
                rows.append({
                    'ref':'/'.join([month,branch,measure]),'amount':amount,'metric':measure,
                    'since':interval.start,'through':interval.end,'stores':[branch],
                    'remarks':scheme+' '+month+' '+branch+' '+MEASURES[measure]
                })
    if not rows:
        raise BusinessError('集团预算未包含本期所选门店和指标')
    return rows


def components(ctx, branches, span, data):
    parts = data.get('targets') or data.get('lines')
    if not parts and data.get('scheme'):
        parts = annual(ctx,data['scheme'],branches,span,data)
    if not parts and data.get('amount') is not None:
        parts = [{k:data[k] for k in ('ref','metric','amount','fixed','factor','department') if k in data}]
    prepared = []
    for seq,record in enumerate(parts or [],1):
        key = record.get('ref') or 'T%02d'%seq
        metric = record.get('metric','net')
        if metric not in MEASURES:
            raise BusinessError('未启用的营业目标指标 '+metric)
        selected = baskets.codes(record.get('stores')) or branches
        if any(code not in branches for code in selected):
            raise BusinessError('目标涉及计划外门店')
        mode = record.get('method') or data.get('method','calendar')
        if mode not in DIST:
            raise BusinessError('请选择有效的分配依据')
        department = record.get('department',data.get('department',''))
        if department and not ctx.value('SELECT name FROM department WHERE name=?',(department,)):
            raise BusinessError('集团未登记品类 '+department)
        item = {
            'ref':key,'metric':metric,'method':mode,'amount':int(record['amount']),
            'stores':selected,'department':department,'remarks':record.get('remarks',''),
            'since':record.get('since',span.start),'through':record.get('through',span.end),
            'fixed':[{'store':r.get('store',selected[0]),'day':r['day'],'amount':int(r['amount'])}
                     for r in record.get('fixed',[])],
            'factor':{k:int(v) for k,v in record.get('factor',{}).items()}
        }
        prepared.append(item)
    if not prepared:
        raise BusinessError('请填写目标或选择集团预算')
    return prepared


def book(ctx, data):
    span = period.selection(ctx,data)
    branches,tender = baskets.branches_in(ctx,data)
    lines = components(ctx,branches,span,data)
    windows = [calendar.policy(ctx,code) for code in branches]
    agenda = calendar.changes(ctx,span,branches)
    actual = []
    if any(r['method']=='history' for r in lines):
        actual = history(ctx,branches,span,data)
    plan = sales_plan.allocate_plan(windows,*span.values,lines,agenda,actual)
    negative = [r['ref'] for r in plan['lines'] if r['amount']<0 and r['metric'] not in ('margin','net')]
    plan.update(branches=branches,currency=tender,items=lines,negative=sorted(set(negative)),
                basis_days=len(actual),source=data.get('scheme'))
    return plan


@get('/targets/options')
def vocabulary(ctx):
    return {'metrics':MEASURES,'methods':DIST,'stages':STAGES}


@post('/targets/preview')
def preview(ctx):
    return book(ctx,ctx.data)


def register(ctx, key, rows):
    ctx.db.executemany(
        """INSERT INTO target_day(target,item,metric,store,department,day,basis,amount,fixed,original,memo,schedule)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
        ((key,row['ref'],row['metric'],row['store'],row['department'],row['day'],row['basis'],
          row['amount'],int(row['fixed']),row.get('original',row['amount']),row.get('memo'),encode({
              k:v for k,v in row.items() if k not in ('amount','original','memo','fixed','basis')
          })) for row in rows))


def save(ctx, plan, data, previous=None):
    title = data.get('name') or '营业目标 '+plan['since']
    key = ctx.serial('YG')
    prior = previous and previous['id']
    rev = previous['version']+1 if previous else 1
    opts = {
        'items':plan['items'],'branches':plan['branches'],'targets':plan['targets'],
        'basis_days':plan.get('basis_days',0),'review':plan.get('review',[]),
        'options':{k:v for k,v in data.items() if k not in ('targets','lines','items','operator')}
    }
    ctx.db.execute(
        """INSERT INTO sales_target(id,store_id,name,starts,ends,version,title,author,created,region,currency,
              kind,stage,distribution,terms,source,supersedes)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,'draft',?,?,?,?)""",
        (key,ctx.store_id,title,plan['since'],plan['through'],rev,
         data.get('title') or title,owner(ctx),ctx.now,data.get('region'),plan['currency'],
         'budget' if plan.get('source') else 'local',data.get('method','calendar'),
         encode(opts),plan.get('source'),prior))
    register(ctx,key,plan['lines'])
    return key


def header(ctx, key, stage=None):
    data = ctx.one('SELECT * FROM sales_target WHERE id=?',(key,),missing='未找到营业目标')
    if stage and data['stage']!=stage:
        raise BusinessError('计划目前为'+STAGES[data['stage']])
    data['terms'] = json.loads(data['terms'])
    return data


def entries(ctx, key):
    for r in ctx.rows('SELECT * FROM target_day WHERE target=? ORDER BY item,store,day',(key,)):
        yield {**json.loads(r['schedule']),'amount':r['amount'],'basis':r['basis'],
               'fixed':bool(r['fixed']),'memo':r['memo'],'original':r['original']}


def allocated(lines, terms):
    assigned = Counter()
    index = Counter()
    day = defaultdict(Counter)
    shop = defaultdict(Counter)
    metric_days = defaultdict(set)
    metric_shops = defaultdict(set)
    changed = 0
    for r in lines:
        measure = r['metric']
        index[r['ref']] += r['amount']
        assigned[measure] += r['amount']
        day[r['day']][measure] += r['amount']
        shop[r['store']][measure] += r['amount']
        metric_days[measure].add(r['day'])
        metric_shops[measure].add(r['store'])
        changed += int(r['amount']!=r['original'])
    unplaced = []
    for row in terms['items']:
        ref = row['ref']
        if row['amount']!=index[ref]:
            unplaced.append({'ref':ref,'metric':row['metric'],'amount':row['amount'],
                             'assigned':index[ref],'unplaced':row['amount']-index[ref]})
    return {
        'allocated':dict(assigned),'unplaced':unplaced,'manual':changed,
        'by_measure':[{'metric':name,'assigned':value,'days':len(metric_days[name]),
                       'branches':len(metric_shops[name])} for name,value in assigned.items()],
        'stores':[{'store':s,**values} for s,values in sorted(shop.items())],
        'daily':[{'day':d,**values} for d,values in sorted(day.items())]
    }


def identify(ctx, data):
    lines = data
    for key in ('ref','metric','store','day','department'):
        if ctx.data.get(key):
            lines = [r for r in lines if r[key]==ctx.data[key]]
    if ctx.data.get('branch'):
        lines = [r for r in lines if r['store']==ctx.data['branch']]
    return lines


@get('/targets/<key>')
def detail(ctx, key):
    doc = header(ctx,key)
    rows = list(entries(ctx,key))
    selected = identify(ctx,rows)
    return {
        **doc,'targets':doc['terms']['targets'],'branches':doc['terms']['branches'],
        **allocated(rows,doc['terms']),**baskets.sliced(selected,ctx.data)
    }


@post('/targets')
def create(ctx):
    data = ctx.data
    plan = book(ctx,data)
    key = save(ctx,plan,data)
    return detail(ctx,key)


@get('/targets')
def index(ctx):
    clauses = []
    values = []
    for field in ('stage','region','currency','source','kind'):
        if ctx.data.get(field):
            clauses.append('a.'+field+'=?')
            values.append(ctx.data[field])
    if ctx.data.get('branch'):
        clauses.append('EXISTS(SELECT 1 FROM target_day l WHERE l.target=a.id AND l.store=?)')
        values.append(ctx.data['branch'])
    if ctx.data.get('month'):
        span = period.selection(ctx)
        clauses.append('a.starts<=? AND a.ends>=?')
        values.extend([span.end,span.start])
    if ctx.data.get('q'):
        clauses.append('(a.name LIKE ? OR a.title LIKE ?)')
        values.extend(['%'+ctx.data['q']+'%']*2)
    sql = 'SELECT a.* FROM sales_target a'
    if clauses:
        sql += ' WHERE '+' AND '.join(clauses)
    def present(row):
        terms = json.loads(row.pop('terms'))
        row.update(targets=terms['targets'],stores=terms['branches'],status=STAGES[row['stage']])
        return row
    return ctx.page(sql,values,order='a.created DESC,a.id DESC',convert=present)

def day_line(ctx, key, target, location, day):
    return ctx.one(
        'SELECT * FROM target_day WHERE target=? AND item=? AND store=? AND day=?',
        (key,target,location,day),missing='本期没有这项目标或营业日期')


def amend(ctx, key, line, amount, memo, fixed):
    ctx.db.execute(
        """UPDATE target_day SET amount=?,fixed=?,memo=?
           WHERE target=? AND item=? AND store=? AND day=?""",
        (amount,int(fixed),memo,key,line['item'],line['store'],line['day']))


@post('/targets/<key>/edit')
def edit(ctx, key):
    header(ctx,key,'draft')
    updates, = ctx.fields('edits')
    for row in updates:
        current = day_line(ctx,key,row['ref'],row['store'],row['day'])
        fixed = row.get('fixed',True)
        value = int(row.get('amount',current['amount']))
        if value and not json.loads(current['schedule'])['trading']:
            raise BusinessError('休息日不安排销售指标')
        amend(ctx,key,current,value,row.get('memo',current['memo']),fixed)
    return detail(ctx,key)


@post('/targets/<key>/transfer')
def transfer(ctx, key):
    header(ctx,key,'draft')
    ref,source,destination,amount = ctx.fields('ref','source','destination','amount')
    first = day_line(ctx,key,ref,source['store'],source['day'])
    last = day_line(ctx,key,ref,destination['store'],destination['day'])
    amount = int(amount)
    if not json.loads(last['schedule'])['trading']:
        raise BusinessError('请指定正常营业日')
    if amount<=0 or amount>first['amount']:
        raise BusinessError('调出额应在当天目标内')
    note = ctx.data.get('reason') or '营业日调剂'
    amend(ctx,key,first,first['amount']-amount,note+' · 调出',True)
    amend(ctx,key,last,last['amount']+amount,note+' · 调入',True)
    return detail(ctx,key)


def redistribute(ctx, key, doc, lines, changes):
    for component in doc['terms']['items']:
        ref = component['ref']
        if changes and ref not in changes:
            continue
        subset = [r for r in lines if r['ref']==ref]
        fixed = sum(r['amount'] for r in subset if r['fixed'])
        available = [r for r in subset if not r['fixed']]
        requested = int(changes.get(ref,component['amount']))
        values = sales_plan.shares(requested-fixed,[r['basis'] for r in available])
        for record,amount in zip(available,values):
            ctx.db.execute(
                """UPDATE target_day SET amount=? WHERE target=? AND item=? AND store=? AND day=?""",
                (amount,key,ref,record['store'],record['day']))
        if requested!=component['amount']:
            metric = component['metric']
            doc['terms']['targets'][metric] += requested-component['amount']
            component['amount'] = requested
    ctx.db.execute('UPDATE sales_target SET terms=? WHERE id=?',(encode(doc['terms']),key))


@post('/targets/<key>/distribute')
def balance(ctx, key):
    doc = header(ctx,key,'draft')
    redistribute(ctx,key,doc,list(entries(ctx,key)),ctx.data.get('adjustments') or {})
    return detail(ctx,key)


@post('/targets/<key>/submit')
def submit(ctx, key):
    doc = header(ctx,key,'draft')
    lines = list(entries(ctx,key))
    summary = allocated(lines,doc['terms'])
    if summary['unplaced']:
        raise BusinessError('请将未分配金额落实到门店')
    ctx.db.execute("UPDATE sales_target SET stage='submitted',discussion=? WHERE id=?",
                   (ctx.data.get('note'),key))
    return detail(ctx,key)


@post('/targets/<key>/approve')
def approve(ctx, key):
    doc = header(ctx,key,'submitted')
    stage = 'approved' if ctx.data.get('approve',True) else 'draft'
    if stage=='approved' and doc['supersedes']:
        ctx.db.execute("UPDATE sales_target SET stage='replaced' WHERE id=?",(doc['supersedes'],))
    ctx.db.execute(
        """UPDATE sales_target SET stage=?,confirmed=?,approver=?,discussion=? WHERE id=?""",
        (stage,ctx.now,owner(ctx),ctx.data.get('note') or doc['discussion'],key))
    return detail(ctx,key)


@post('/targets/<key>/withdraw')
def withdraw(ctx, key):
    doc = header(ctx,key)
    note, = ctx.fields('note')
    if doc['stage'] not in ('draft','submitted'):
        raise BusinessError('已下达的计划需通过修订单变更')
    ctx.db.execute("UPDATE sales_target SET stage='withdrawn',discussion=? WHERE id=?",(note,key))
    return detail(ctx,key)


def pinned(ctx, key, plan, previous, since):
    saved = defaultdict(list)
    for line in entries(ctx,key):
        if line['fixed'] or line['day']<since:
            saved[line['ref']].append({k:line[k] for k in ('store','day','amount')})
    for term in plan:
        term['fixed'] = saved[term['ref']]
    return plan


@post('/targets/<key>/revise')
def revise(ctx, key):
    prior = header(ctx,key,'approved')
    terms = prior['terms']
    on = period.date_of(ctx.data.get('effective') or ctx.today).isoformat()
    updates = ctx.data.get('adjustments',{})
    options = {**terms['options'],'branches':terms['branches'],'name':prior['name'],**ctx.data}
    items = pinned(ctx,key,terms['items'],prior,on)
    for entry in items:
        if 'method' in ctx.data:
            entry['method'] = ctx.data['method']
        if entry['ref'] in updates:
            entry['amount'] = int(updates[entry['ref']])
    options['targets'] = items
    options.update(dates(prior).fields)
    prepared = book(ctx,options)
    return detail(ctx,save(ctx,prepared,options,prior))


def lookup(lines):
    return {(r['ref'],r['store'],r['day']):r for r in lines}


@get('/targets/<key>/difference')
def compare(ctx, key):
    current = header(ctx,key)
    base = ctx.data.get('baseline') or current['supersedes']
    if not base:
        raise BusinessError('请选择另一张计划')
    previous = header(ctx,base)
    left,right = lookup(entries(ctx,base)),lookup(entries(ctx,key))
    changes = []
    delta = Counter()
    per_store = defaultdict(Counter)
    for ref,store,day in sorted(set(left)|set(right)):
        a = left.get((ref,store,day),{})
        b = right.get((ref,store,day),{})
        amount = b.get('amount',0)-a.get('amount',0)
        if not amount and a.get('fixed')==b.get('fixed'):
            continue
        metric = (b or a)['metric']
        delta[metric] += amount
        per_store[store][metric] += amount
        changes.append({
            'ref':ref,'store':store,'day':day,'metric':metric,'department':(b or a)['department'],
            'before':a.get('amount',0),'after':b.get('amount',0),'increase':amount,
            'change_bp':period.percentages(amount,a.get('amount',0)),
            'fixed':b.get('fixed',False),'was_fixed':a.get('fixed',False)
        })
    return {
        'current':{k:current[k] for k in PLAN_FIELDS},'prior':{k:previous[k] for k in PLAN_FIELDS},
        'delta':delta,'stores':[{'store':s,**row} for s,row in sorted(per_store.items())],
        **baskets.sliced(identify(ctx,changes),ctx.data)
    }


@get('/targets/<key>/check')
def check(ctx, key):
    doc = header(ctx,key)
    rows = list(entries(ctx,key))
    branches = doc['terms']['branches']
    span = dates(doc)
    valid = calendar.schedule(ctx,span,branches)
    days = {(r.store,r.day):r for r in valid.enumerate(*span.values)}
    changes = []
    for line in rows:
        current = days[line['store'],line['day']]
        columns = {}
        for k in ('trading','opens','closes','weight','minutes'):
            if line[k]!=getattr(current,k):
                columns[k] = {'original':line[k],'current':getattr(current,k)}
        if columns:
            changes.append({
                'ref':line['ref'],'day':line['day'],'store':line['store'],'amount':line['amount'],
                'fields':columns,'reasons':current.changes
            })
    central = []
    if doc['source']:
        fresh = annual(ctx,doc['source'],branches,span,doc['terms']['options'])
        compare = {r['ref']:r for r in fresh}
        for item in doc['terms']['items']:
            head = compare.pop(item['ref'],{})
            delta = head.get('amount',0)-item['amount']
            if delta:
                central.append({'ref':item['ref'],'delta':delta,'central':head.get('amount',0),
                                'applied':item['amount']})
        for ref,plan in compare.items():
            central.append({'ref':ref,'delta':plan['amount'],'central':plan['amount'],'applied':0})
    return {
        'id':key,'current':not (central or changes),'calendar':changes,'head_office':central,
        'confirmed':doc['confirmed'],'version':doc['version']
    }
