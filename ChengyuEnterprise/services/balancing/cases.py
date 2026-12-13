"""地区差异转办，按实际凭单汇集不同核对表的处理意见。"""

from collections import Counter
import json

from infrastructure.runtime import BusinessError,encode
from infrastructure.transport import get,post
from services.handoff import registry
from . import series


STATES={
    'new':('working','returned','accepted'),
    'working':('answered','returned','accepted'),
    'returned':('working','accepted'),
    'answered':('working','checked','returned','accepted'),
    'checked':('closed','returned'),
    'closed':('working',),
    'accepted':('working',),
}


def case(ctx,key):
    return ctx.one(
        '''SELECT c.*,s.run_id,s.first_day,s.last_day,s.store_id
           FROM settlement_case c JOIN comparison_series s ON s.id=c.series
           WHERE c.id=? AND s.store_id=?''',(key,ctx.store_id),missing='未找到本店差异单')


def history(ctx,key,action,text,ref=None,previous=None,target=None,result=None):
    ctx.db.execute(
        '''INSERT INTO case_history(case_id,action,operator,changed_at,note,reference,original_state,
           current_state,decision) VALUES(?,?,?,?,?,?,?,?,?)''',
        (key,action,series.editor(ctx),ctx.now,text,ref,previous,target,encode(result) if result else None))


def associated(ctx,key):
    return ctx.rows(
        '''SELECT s.book,s.kind,s.heading,x.sheet,x.position,x.local_key,x.reference,x.summary,x.situation,
                  x.dimensions,x.branch_count,x.center_count
           FROM comparison_item x JOIN comparison_sheet s ON x.sheet=s.id
           WHERE x.case_id=? ORDER BY s.sequence,x.position''',(key,))


def include(ctx,key,header,entries):
    for item in entries:
        sheet=series.sheet(ctx,item['sheet'])
        if sheet['series']!=header:
            raise BusinessError('请在同一期底稿中选取差异')
        row=series.row_details(ctx,sheet['id'],item['position'])
        if row['case_id'] and row['case_id']!=key:
            raise BusinessError('已交给 '+row['case_id']+' 办理')
        ctx.db.execute('UPDATE comparison_item SET case_id=? WHERE sheet=? AND position=?',
                       (key,sheet['id'],row['position']))


def file_case(ctx,header,positions,data):
    key=ctx.serial('SD')
    ctx.db.execute(
        '''INSERT INTO settlement_case(id,series,department,classification,title,state,responsible,
           created_at,due_date,issuer,recommendation,reason,previous) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)''',
        (key,header['id'],data.get('department'),data.get('classification','difference'),
         data['title'],'new',data.get('responsible'),ctx.now,data.get('due_date'),series.editor(ctx),
         data.get('recommendation'),data.get('reason'),data.get('previous')))
    include(ctx,key,header['id'],positions)
    history(ctx,key,'file',data['title'],target='new')
    return key


@post('/balance/<key>/cases')
def create(ctx,key):
    header=series.load(ctx,key)
    entries,title=ctx.fields('entries','title')
    number=file_case(ctx,header,entries,ctx.data)
    return detail(ctx,number)


@post('/balance/<key>/allocate')
def distribute(ctx,key):
    header=series.load(ctx,key)
    contacts=ctx.data.get('contacts') or {}
    groups={}
    mode=ctx.data.get('group','department')
    rows=ctx.rows(
        """SELECT s.book,s.heading,s.kind,x.sheet,x.position,x.local_key,x.reference,x.situation
           FROM comparison_item x JOIN comparison_sheet s ON x.sheet=s.id
           WHERE s.series=? AND x.case_id IS NULL AND x.situation NOT IN ('match','accepted')
           ORDER BY s.sequence,x.position""",(key,))
    for row in rows:
        if ctx.data.get('tables') and row['kind'] not in ctx.data['tables']:
            continue
        if mode=='reference':
            department=row['book']
            group=department,row['reference']
        elif mode=='sheet':
            group=row['book'],row['heading']
        else:
            group=row['book'],row['situation']
        groups.setdefault(group,[]).append(row)
    cases=[]
    for (area,subject),entries in groups.items():
        label={'different':'核对差异','left':'中心未到件','right':'原始凭单待查','repeated':'重号'}
        title=registry.BOOKS[area]+' · '+label.get(subject,subject)
        case_id=file_case(ctx,header,entries,dict(
            department=area,title=title,classification=entries[0]['situation'],
            responsible=contacts.get(area,ctx.data.get('responsible')),due_date=ctx.data.get('due_date'),
            recommendation=ctx.data.get('memo')))
        cases.append(dict(id=case_id,department=area,title=title,positions=len(entries)))
    return dict(series=key,cases=cases,count=len(cases))


@get('/settlement-cases')
def queue(ctx):
    query='''SELECT c.*,s.run_id,(SELECT count(*) FROM comparison_item i WHERE i.case_id=c.id) AS entries
             FROM settlement_case c JOIN comparison_series s ON s.id=c.series WHERE s.store_id=?'''
    args=[ctx.store_id]
    for key in ('department','classification','responsible','issuer','state','series'):
        if ctx.data.get(key):
            query+=' AND c.'+key+'=?'
            args.append(ctx.data[key])
    if ctx.data.get('run'):
        query+=' AND s.run_id=?'
        args.append(ctx.data['run'])
    if ctx.data.get('late')=='1':
        query+=" AND c.due_date<? AND c.state NOT IN ('closed','accepted')"
        args.append(ctx.today)
    if ctx.data.get('q'):
        query+=' AND (c.id LIKE ? OR c.title LIKE ?)'
        args.extend(['%'+ctx.data['q']+'%']*2)
    return ctx.page(query,args,order='c.created_at DESC,c.id DESC')


@get('/settlement-cases/<key>')
def detail(ctx,key):
    row=case(ctx,key)
    row['entries']=associated(ctx,key)
    row['next']=STATES[row['state']]
    row['history']=ctx.rows('SELECT * FROM case_history WHERE case_id=? ORDER BY seq',(key,))
    for entry in row['history']:
        if entry['decision']:
            entry['decision']=json.loads(entry['decision'])
    row['attachments']=ctx.rows(
        '''SELECT position,type,source,title,supplied_by,added_at FROM settlement_attachment
           WHERE case_id=? ORDER BY position''',(key,))
    row['overdue']=bool(row['due_date'] and row['due_date']<ctx.today and
                        row['state'] not in ('closed','accepted'))
    return row


@post('/settlement-cases/<key>/include')
def associate(ctx,key):
    header=case(ctx,key)
    entries,memo=ctx.fields('entries','memo')
    include(ctx,key,header['series'],entries)
    history(ctx,key,'include',memo,result=dict(added=len(entries)))
    return detail(ctx,key)


@post('/settlement-cases/<key>/assign')
def assign(ctx,key):
    current=case(ctx,key)
    who,memo=ctx.fields('responsible','memo')
    due=ctx.data.get('due_date',current['due_date'])
    department=ctx.data.get('department',current['department'])
    ctx.db.execute('UPDATE settlement_case SET department=?,responsible=?,due_date=? WHERE id=?',
                   (department,who,due,key))
    history(ctx,key,'assign',memo,result=dict(before=current['responsible'],after=who,due=due))
    return detail(ctx,key)


def status(ctx,key,state,comment,ref=None,data=None):
    current=case(ctx,key)
    if state not in STATES[current['state']]:
        raise BusinessError('该差异单暂时不能转到指定状态')
    start=current['active_from']
    if state=='working':
        start=start or ctx.now
    closed=ctx.now if state in ('closed','accepted') else None
    remedy=ctx.data.get('remedy',current['remedy'])
    ctx.db.execute(
        'UPDATE settlement_case SET state=?,active_from=?,closed_at=?,remedy=?,reason=? WHERE id=?',
        (state,start,closed,remedy,comment,key))
    history(ctx,key,'state',comment,ref,current['state'],state,data)


@post('/settlement-cases/<key>/state')
def change(ctx,key):
    state,comment=ctx.fields('state','memo')
    status(ctx,key,state,comment,ctx.data.get('reference'))
    return detail(ctx,key)


@post('/settlement-cases/<key>/split')
def split(ctx,key):
    base=case(ctx,key)
    lines,title=ctx.fields('entries','title')
    matches={(s['sheet'],s['position']) for s in associated(ctx,key)}
    selected={(r['sheet'],r['position']) for r in lines}
    if not selected<matches:
        raise BusinessError('请选择本单中需要另行转出的部分资料')
    ctx.db.executemany('UPDATE comparison_item SET case_id=NULL WHERE sheet=? AND position=?',selected)
    replacement={**base,**ctx.data,'previous':key,'title':title}
    new=file_case(ctx,series.load(ctx,base['series']),lines,replacement)
    history(ctx,key,'split',title,new)
    return detail(ctx,new)


@post('/settlement-cases/<key>/combine')
def merge(ctx,key):
    target=case(ctx,key)
    others,note=ctx.fields('cases','memo')
    for other in others:
        source=case(ctx,other)
        if other==key or source['series']!=target['series']:
            raise BusinessError('请选择同期其他差异单')
        ctx.db.execute('UPDATE comparison_item SET case_id=? WHERE case_id=?',(key,other))
        ctx.db.execute("UPDATE settlement_case SET state='closed',closed_at=?,remedy='combined' WHERE id=?",
                       (ctx.now,other))
        history(ctx,other,'combine',note,key,source['state'],'closed')
        history(ctx,key,'absorb',note,other)
    return detail(ctx,key)


@get('/balance/<key>/progress')
def progress(ctx,key):
    series.load(ctx,key)
    rows=ctx.rows(
        """SELECT department,responsible,count(*) AS received,
                  sum(state='new') AS waiting,sum(state IN ('working','answered','returned')) AS processing,
                  sum(state='checked') AS checked,sum(state='accepted') AS accepted,
                  sum(state='closed') AS finished,sum(due_date<? AND state NOT IN ('closed','accepted')) AS late
           FROM settlement_case WHERE series=? GROUP BY department,responsible ORDER BY department,responsible""",
        (ctx.today,key))
    result=Counter()
    for row in rows:
        for field,value in row.items():
            if field not in ('department','responsible'):
                result[field]+=value or 0
    return dict(series=key,items=rows,totals=result)
