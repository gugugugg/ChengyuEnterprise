"""目标追踪、晨会辅导记录和门店签回。"""

from collections import Counter, defaultdict
from datetime import datetime, time
import json

from foundation import sales_plan, summary
from infrastructure.runtime import BusinessError, encode
from infrastructure.transport import get, post
from services.reporting import facts, period
from services.roster import calendar
from . import targets, baskets


def cutoff(ctx):
    param = ctx.data.get('at') or ctx.now[:19]
    end = datetime.fromisoformat(param)
    if len(param)==10:
        end = datetime.combine(end.date(),time(23,59,59))
    return end.replace(tzinfo=None).isoformat(timespec='seconds')


def progress(ctx, key):
    doc = targets.header(ctx,key)
    branches = doc['terms']['branches']
    lines = list(targets.entries(ctx,key))
    span = targets.dates(doc)
    end = cutoff(ctx)
    options = {
        'since':span.start,'through':span.end,'lines':lines
    }
    postings = list(facts.rows(ctx,span,branches))
    report = sales_plan.track_plan(options,postings,end,warn_bp=int(ctx.data.get('warning',9000)))
    return {
        **report,'id':key,'currency':doc['currency'],'period':span.fields,'name':doc['name'],
        'stage':doc['stage'],'source':doc['source'],'version':doc['version']
    }


@get('/targets/<key>/progress')
def review(ctx, key):
    table = progress(ctx,key)
    daily = table.pop('daily')
    table['stores'] = targets.identify(ctx,table['stores']) if not ctx.data.get('day') else table['stores']
    return {**table,**baskets.sliced(targets.identify(ctx,daily),ctx.data)}


def dashboard(rows, by):
    layout = defaultdict(Counter)
    scope = defaultdict(set)
    recorded = defaultdict(set)
    for row in rows:
        date = period.date_of(row['day'])
        if by=='week':
            name = date.strftime('%G-W%V')
        elif by=='month':
            name = row['day'][:7]
        elif by=='weekday':
            name = period.WEEKDAYS[date.weekday()]
        elif by=='day':
            name = row['day']
        elif by=='department':
            name = row['department'] or '全店'
        elif by=='metric':
            name = row['metric']
        elif by=='item':
            name = row['ref']
        else:
            name = row['store']
        identity = name,row['metric']
        line = layout[identity]
        scope[identity].add(row['store'])
        recorded[identity].add(row['day'])
        for field in ('planned','expected','posted','delta'):
            line[field] += row[field]
        line['ahead'] += int(row['delta']>0)
        line['behind'] += int(row['delta']<0)
    distribution = []
    for index,stats in sorted(layout.items()):
        name,metric = index
        distribution.append({
            'value':name,'metric':metric,'title':targets.MEASURES[metric],**stats,
            'stores':len(scope[index]),'days':len(recorded[index]),
            'achievement_bp':period.percentages(stats['posted'],stats['planned']),
            'pace_bp':period.percentages(stats['posted'],stats['expected']),
            'remaining':stats['planned']-stats['posted']
        })
    if by=='weekday':
        distribution.sort(key=lambda r:period.WEEKDAYS.index(r['value']))
    return distribution


@get('/targets/<key>/board')
def board(ctx, key):
    kind = ctx.data.get('group','store')
    value = progress(ctx,key)
    included = targets.identify(ctx,value['daily'])
    displayed = dashboard(included,kind)
    return {
        'id':key,'name':value['name'],'group':kind,'as_of':value['at'],'metric':ctx.data.get('metric'),
        'currency':value['currency'],'rows':displayed,'totals':dashboard(included,'metric')
    }


@get('/targets/<key>/pace')
def pace(ctx, key):
    report = progress(ctx,key)
    chosen = targets.identify(ctx,report['daily'])
    cells = dashboard(chosen,'day')
    progress_by_metric = defaultdict(Counter)
    changes = defaultdict(list)
    for entry in cells:
        metric = entry['metric']
        cumulative = progress_by_metric[metric]
        cumulative.update({k:entry[k] for k in ('planned','expected','posted','delta')})
        changes[metric].append({
            'day':entry['value'],'posted':entry['posted'],'expected':entry['expected'],'planned':entry['planned'],
            'cumulative':dict(cumulative),'pace_bp':period.percentages(cumulative['posted'],cumulative['expected'])
        })
    return {
        'id':key,'currency':report['currency'],'at':report['at'],
        'series':[{'metric':name,'points':points} for name,points in changes.items()]
    }


@get('/targets/<key>/drill')
def receipts(ctx, key):
    store,ref = ctx.fields('branch','ref')
    header = targets.header(ctx,key)
    amounts = {r['day']:r for r in targets.entries(ctx,key) if r['ref']==ref and r['store']==store}
    if not amounts:
        raise BusinessError('所选门店没有该项目标')
    sample = next(iter(amounts.values()))
    filters = {}
    if sample['department']:
        filters['category'] = sample['department']
    span = targets.dates(header)
    start = ctx.data.get('day') or ctx.data.get('from') or span.start
    last = ctx.data.get('day') or ctx.data.get('to') or span.end
    when = cutoff(ctx)
    timeline = period.Interval(period.date_of(start),period.date_of(last))
    tickets = facts.tickets(ctx,timeline,[store],filters)
    rows = []
    for group in tickets:
        if group[0]['day'] not in amounts or group[0]['at']>when:
            continue
        head = group[0]
        gross = sum(r['net'] for r in group)
        numeric = {
            'net':gross,'margin':sum(r['margin'] for r in group),
            'tickets':int(head['action']=='sale'),'member_sales':gross if head['member'] else 0,
            **{m:sum(r[m] for r in group) for m in ('sales','quantity','discount','tax')}
        }
        rows.append({
            'id':head['ticket'],'at':head['at'],'day':head['day'],'shift':head['shift'],
            'operator':head['operator'],'source':head['source'],'member':head['member'],
            'net':gross,'margin':numeric['margin'],'contribution':numeric[sample['metric']],
            'items':len(group),'detail':group if ctx.data.get('detail') else []
        })
    rows.sort(key=lambda r:r['at'],reverse=True)
    return {
        'branch':store,'ref':ref,'metric':sample['metric'],'category':sample['department'],
        'posted':sum(row['contribution'] for row in rows),**baskets.sliced(rows,ctx.data)
    }


@get('/reports/like-for-like')
def combined(ctx):
    span = period.selection(ctx)
    prior = period.reference(ctx,span)
    branches,currency = baskets.branches_in(ctx,ctx.data)
    full = period.Interval(min(span.first,prior.first),max(span.last,prior.last))
    windows = [calendar.policy(ctx,store) for store in branches]
    changes = calendar.changes(ctx,full,branches)
    values = period.Interval(min(span.first,prior.first),min(span.last,prior.last))
    if values.last+period.DAY<max(span.first,prior.first):
        rows = list(facts.rows(ctx,prior,branches,ctx.data))
        rows.extend(facts.rows(ctx,span,branches,ctx.data))
    else:
        rows = list(facts.rows(ctx,full,branches,ctx.data))
    metric = ctx.data.get('metric','net')
    if metric not in targets.MEASURES:
        raise BusinessError('请选择同店指标')
    report = sales_plan.like_for_like(
        windows,rows,{'since':span.start,'through':span.end},{'since':prior.start,'through':prior.end},
        changes=changes,metric=metric,require_days=int(ctx.data.get('required_days',1)),
        comparable_days=baskets.switches(ctx.data,'shared',True))
    for store in report['stores']:
        store['name'] = ctx.site.stores[store['store']]['name']
        if not baskets.switches(ctx.data,'detail'):
            store.pop('pairs')
    return {'current':span.fields,'previous':prior.fields,'currency':currency,**report}


def coaching(ctx, ref):
    note = ctx.one('SELECT * FROM sales_review WHERE id=?',(ref,),missing='未找到跟踪意见')
    note['summary'] = json.loads(note['summary'])
    note['actions'] = json.loads(note['actions'])
    return note


@get('/targets/<key>/reviews')
def index(ctx, key):
    query = 'SELECT id FROM sales_review WHERE target=?'
    args = [key]
    for name,field in (('branch','store'),('ref','item'),('state','state'),('owner','owner')):
        if ctx.data.get(name):
            query += ' AND '+field+'=?'
            args.append(ctx.data[name])
    return ctx.page(query,args,order='due,id',convert=lambda row:coaching(ctx,row['id']))


@post('/targets/<key>/reviews')
def raise_note(ctx, key):
    targets.header(ctx,key,'approved')
    branch,ref,agenda = ctx.fields('branch','ref','actions')
    state = progress(ctx,key)
    data = next((r for r in state['stores'] if r['store']==branch and r['ref']==ref),None)
    if not data:
        raise BusinessError('未找到门店跟踪目标')
    person = ctx.data.get('owner') or calendar.policy(ctx,branch)['manager']
    due = period.date_of(ctx.data.get('due',ctx.today))
    code = ctx.serial('CB')
    tasks = []
    for detail in agenda:
        if isinstance(detail,str):
            detail = {'task':detail}
        tasks.append({
            'task':detail['task'],'assignee':detail.get('assignee',person),'due':detail.get('due',due.isoformat()),
            'goal':detail.get('goal'),'note':detail.get('note'),'result':None,'checked':False
        })
    ctx.db.execute(
        """INSERT INTO sales_review(id,target,created,store,department,day,type,item,summary,actions,
               owner,due,state) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,'open')""",
        (code,key,ctx.now,branch,data['department'],state['at'][:10],ctx.data.get('type','改善'),
         ref,encode(data),encode(tasks),person,due.isoformat()))
    return coaching(ctx,code)


@get('/targets/reviews/<ref>')
def note(ctx, ref):
    result = coaching(ctx,ref)
    latest = progress(ctx,result['target'])
    item = next(r for r in latest['stores'] if r['store']==result['store'] and r['ref']==result['item'])
    result['current'] = item
    result['change'] = {
        name:summary.compare(item[name],result['summary'][name])
        for name in ('planned','applied','posted','delta')
    }
    result['late'] = result['state']!='closed' and result['due']<ctx.today
    return result


@post('/targets/reviews/<ref>/report')
def answer(ctx, ref):
    old = coaching(ctx,ref)
    if old['state']=='closed':
        raise BusinessError('跟踪意见已结案')
    actions = old['actions']
    for update in ctx.data.get('lines',[]):
        work = actions[int(update['index'])-1]
        work['checked'] = update.get('checked',True)
        work['result'] = update['result']
        work['updated'] = ctx.now
        work['by'] = targets.owner(ctx)
    state = 'answered' if all(r['checked'] for r in actions) else 'open'
    ctx.db.execute(
        'UPDATE sales_review SET actions=?,state=?,response=? WHERE id=?',
        (encode(actions),state,ctx.data.get('comment') or old['response'],ref))
    return note(ctx,ref)


@post('/targets/reviews/<ref>/close')
def conclude(ctx, ref):
    old = coaching(ctx,ref)
    if old['state']!='answered':
        raise BusinessError('各项均签回后再结案')
    ctx.db.execute("UPDATE sales_review SET state='closed',closed=? WHERE id=?",(ctx.now,ref))
    return note(ctx,ref)


@post('/targets/<key>/close')
def settle(ctx, key):
    targets.header(ctx,key,'approved')
    if ctx.value("SELECT count(*) FROM sales_review WHERE target=? AND state!='closed'",(key,)):
        raise BusinessError('请先结清已下达的门店跟踪意见')
    ctx.db.execute("UPDATE sales_target SET stage='closed' WHERE id=?",(key,))
    return board(ctx,key)
