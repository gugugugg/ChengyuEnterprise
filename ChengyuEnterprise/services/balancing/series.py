"""会核底稿。比较日封存两侧取数范围、差异、依据和金额。"""

from collections import Counter
import json

from infrastructure.runtime import BusinessError,encode
from infrastructure.transport import get,post
from services.handoff import registry
from .catalogue import PROOFS,choose
from .working import Scope,evaluate


def editor(ctx):
    return ctx.data.get('operator','会核员')


def title(ctx):
    return ctx.data.get('heading') or ctx.store['name'].split(' · ')[-1]+'营业交接核对'


def load(ctx,key):
    row=ctx.one(
        'SELECT * FROM comparison_series WHERE id=? AND store_id=?',
        (key,ctx.store_id),missing='未找到本次核对记录')
    row['tolerance']=json.loads(row['tolerance'])
    return row


def sheet(ctx,key):
    row=ctx.one(
        '''SELECT s.*,h.run_id FROM comparison_sheet s
           JOIN comparison_series h ON h.id=s.series WHERE s.id=? AND h.store_id=?''',
        (key,ctx.store_id),missing='未找到核对分表')
    return expand(row)


def expand(row):
    row['controls']=json.loads(row['controls'])
    row['totals']=json.loads(row['totals'])
    return row


def copies(ctx,key):
    return ctx.rows('SELECT * FROM comparison_sheet WHERE series=? ORDER BY sequence',(key,))


def aggregate(ctx,header):
    tables=copies(ctx,header['id'])
    total=Counter()
    for entry in tables:
        total.update({k[2:]:v for k,v in entry.items() if k.startswith('n_')})
    total['disputes']=sum(total[f] for f in ('missing','added','repeated','changed'))
    total['sheets']=len(tables)
    total['unassigned']=ctx.value(
        """SELECT count(*) FROM comparison_item r JOIN comparison_sheet s ON s.id=r.sheet
           WHERE s.series=? AND r.situation NOT IN ('match','accepted') AND r.case_id IS NULL""",
        (header['id'],))
    total['open_cases']=ctx.value(
        """SELECT count(*) FROM settlement_case WHERE series=? AND state NOT IN ('closed','accepted')""",
        (header['id'],))
    return dict(total)


def reference(proof,entry):
    keys=entry['keys']
    for name in proof.audit:
        if keys.get(name):
            return keys[name]
    return next(iter(keys.values()),'')


def write_rows(ctx,key,proof,columns,rows):
    fields={col['key']:col for col in columns}
    items=[]
    details=[]
    for n,item in enumerate(rows,1):
        code=reference(proof,item)
        identity=' · '.join(item['keys'].values())
        labels=[]
        for value in item['variances']:
            field=fields[value['key']]
            labels.append(field['label'])
            details.append((key,n,value['key'],field['label'],field['format'],
                            encode(value['branch']),encode(value['region']),value['gap'],
                            value['allowance'],int(value['accepted'])))
        items.append((key,n,identity,code,item['result'],item['left_count'],item['right_count'],
                      encode(item['keys']),encode(item['left']),encode(item['right']),
                      encode(item['branch']),encode(item['region']),'、'.join(labels)))
    ctx.db.executemany(
        '''INSERT INTO comparison_item(sheet,position,local_key,reference,situation,branch_count,
           center_count,dimensions,source_record,target_record,source_trace,target_trace,summary)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)''',items)
    ctx.db.executemany('INSERT INTO comparison_difference VALUES(?,?,?,?,?,?,?,?,?,?)',details)


def run_sheet(ctx,scope,header,index,kind):
    item=PROOFS[kind]
    table=item.build(scope)
    plan=table.plan(scope,kind)
    result=evaluate(plan)
    key=ctx.serial('BS')
    ctx.db.execute(
        '''INSERT INTO comparison_sheet(id,series,sequence,book,kind,heading,basis,premises,opposing,
           currency,operator,measured_at,controls,totals,n_source,n_target,n_compared,n_agreed,n_allowed,
           n_missing,n_added,n_changed,n_repeated) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
        (key,header,index,item.area,kind,item.title,table.subject,table.left['source'],table.right['source'],
         scope.currency,editor(ctx),ctx.site.clock.iso(ctx.zone),encode(table.controls(plan)),
         encode(result['totals']),result['left'],result['right'],result['compared'],result['agreed'],
         result['allowed'],result['unpaired_left'],result['unpaired_right'],result['differences'],
         result['repeated']))
    write_rows(ctx,key,item,plan['columns'],result['items'])
    return key


def conduct(ctx,run,options,previous=None):
    from . import policies
    scope=Scope(ctx,run,options)
    chosen=choose(scope)
    if options.get('policy'):
        scope.thresholds=policies.rules(ctx,options['policy'],scope.span.end)
    key=ctx.serial('BC')
    ctx.db.execute(
        '''INSERT INTO comparison_series(id,store_id,run_id,heading,first_day,last_day,previous,
           began,operator,state,notes,profile,tolerance) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)''',
        (key,ctx.store_id,scope.key,title(ctx),*scope.span.values,previous,ctx.now,editor(ctx),'open',
         options.get('notes'),options.get('profile','morning'),encode(scope.thresholds)))
    for n,kind in enumerate(chosen,1):
        run_sheet(ctx,scope,key,n,kind)
    ctx.db.execute('UPDATE handoff SET last_check=? WHERE id=?',(key,scope.key))
    registry.log(ctx,run,'compare',title(ctx),reference=key)
    return detail(ctx,key)


@post('/handoffs/<key>/balance')
def perform(ctx,key):
    return conduct(ctx,key,ctx.data)


@get('/balance')
def register(ctx):
    sql='SELECT * FROM comparison_series WHERE store_id=?'
    values=[ctx.store_id]
    for field in ('run_id','state','operator','previous','profile'):
        if ctx.data.get(field):
            sql+=' AND '+field+'=?'
            values.append(ctx.data[field])
    def show(row):
        row['summary']=aggregate(ctx,row)
        return row
    return ctx.page(sql,values,order='began DESC,id DESC',convert=show)


@get('/balance/<key>')
def detail(ctx,key):
    data=load(ctx,key)
    data['summary']=aggregate(ctx,data)
    data['sheets']=[expand(r) for r in copies(ctx,key)]
    data['next']=ctx.rows('SELECT id,began,operator,state FROM comparison_series WHERE previous=?',(key,))
    return data


@post('/balance/<key>/repeat')
def again(ctx,key):
    earlier=load(ctx,key)
    options={
        'from':earlier['first_day'],'to':earlier['last_day'],'tolerance':earlier['tolerance'],
        'tables':[row['kind'] for row in copies(ctx,key)],'profile':earlier['profile'],**ctx.data,
    }
    return conduct(ctx,earlier['run_id'],options,key)


@post('/balance/<key>/sign')
def sign(ctx,key):
    before=load(ctx,key)
    opinion,memo=ctx.fields('decision','memo')
    if opinion not in ('confirmed','follow','returned'):
        raise BusinessError('请填写通过、跟踪或退回意见')
    ctx.db.execute(
        '''UPDATE comparison_series SET state=?,reviewed_by=?,reviewed_at=?,decision=? WHERE id=?''',
        (opinion,editor(ctx),ctx.now,memo,key))
    registry.log(ctx,before['run_id'],'balance-review',memo,before=before['state'],after=opinion,reference=key)
    return detail(ctx,key)


def item(row):
    for name in ('dimensions','source_record','target_record','source_trace','target_trace'):
        row[name]=json.loads(row[name])
    return row


def row_details(ctx,key,n):
    earlier=ctx.one('SELECT * FROM comparison_item WHERE sheet=? AND position=?',(key,n),
                    missing='本表没有这条核对记录')
    row=item(earlier)
    differences=ctx.rows(
        'SELECT * FROM comparison_difference WHERE sheet=? AND position=? ORDER BY key_name',(key,n))
    for field in differences:
        field['source_value']=json.loads(field['source_value'])
        field['center_value']=json.loads(field['center_value'])
    row['changes']=differences
    return row


@get('/balance-sheets/<key>')
def report(ctx,key):
    page=sheet(ctx,key)
    page['distribution']=ctx.rows(
        '''SELECT situation,count(*) AS entries,count(distinct reference) AS refs
           FROM comparison_item WHERE sheet=? GROUP BY situation ORDER BY situation''',(key,))
    page['columns']=ctx.rows(
        '''SELECT key_name,title,format,count(*) AS entries,sum(accepted) AS accepted,
                  sum(amount) AS net,sum(abs(amount)) AS exposure,max(abs(amount)) AS peak
           FROM comparison_difference WHERE sheet=? GROUP BY key_name,title,format ORDER BY entries DESC''',
        (key,))
    return page


@get('/balance-sheets/<key>/rows')
def rows(ctx,key):
    sheet(ctx,key)
    sql='SELECT * FROM comparison_item x WHERE sheet=?'
    args=[key]
    for field in ('reference','situation','case_id'):
        if ctx.data.get(field):
            sql+=' AND '+field+'=?'
            args.append(ctx.data[field])
    if ctx.data.get('unassigned')=='1':
        sql+=" AND case_id IS NULL AND situation NOT IN ('match','accepted')"
    if ctx.data.get('q'):
        sql+=' AND (local_key LIKE ? OR summary LIKE ?)'
        args.extend(['%'+ctx.data['q']+'%']*2)
    if ctx.data.get('field'):
        sql+=''' AND EXISTS (SELECT 1 FROM comparison_difference d
                 WHERE d.sheet=x.sheet AND d.position=x.position AND d.key_name=?)'''
        args.append(ctx.data['field'])
    return ctx.page(sql,args,order='position',convert=item)


@get('/balance-sheets/<key>/rows/<n>')
def lookup(ctx,key,n):
    heading=sheet(ctx,key)
    row=row_details(ctx,key,n)
    row['sheet_name']=heading['heading']
    row['columns']=heading['controls']['columns']
    return row


def scheduled(ctx):
    key,=ctx.fields('run')
    record=conduct(ctx,key,ctx.data)
    return dict(id=record['id'],count=record['summary']['compared'],summary=record['summary'])
