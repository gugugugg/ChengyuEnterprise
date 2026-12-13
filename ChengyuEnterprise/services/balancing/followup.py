"""会核员调取原单、自助补交并以复查底稿签结。"""

import json

from infrastructure.runtime import Request,BusinessError,encode
from infrastructure.transport import get,post
from services.handoff import desk,registry,capture,mail
from . import cases,catalogue,series


def attach(ctx,key,category,source,title,body):
    position=ctx.value(
        'SELECT max(position) FROM settlement_attachment WHERE case_id=?',(key,),0)+1
    ctx.db.execute('INSERT INTO settlement_attachment VALUES(?,?,?,?,?,?,?,?)',
                   (key,position,category,source,title,series.editor(ctx),ctx.now,encode(body)))
    return position


@post('/settlement-cases/<key>/notes')
def add(ctx,key):
    cases.case(ctx,key)
    title,content=ctx.fields('title','content')
    number=attach(ctx,key,'note',ctx.data.get('source'),title,content)
    cases.history(ctx,key,'attach',title,ref=str(number))
    return cases.detail(ctx,key)


@get('/settlement-cases/<key>/notes/<n>')
def detail(ctx,key,n):
    cases.case(ctx,key)
    found=ctx.one(
        'SELECT * FROM settlement_attachment WHERE case_id=? AND position=?',(key,n),missing='未找到核对附件')
    found['content']=json.loads(found['content'])
    return found


def original(line):
    proof=catalogue.PROOFS[line['kind']]
    keys=json.loads(line['dimensions'])
    if line['kind']=='changes':
        return keys['operation'].lower(),keys['slip']
    if proof.original:
        return proof.original,keys[proof.audit[0]]
    return None,None


def selected(ctx,key):
    choices=ctx.data.get('entries')
    match=None if choices is None else {(x['sheet'],x['position']) for x in choices}
    for row in cases.associated(ctx,key):
        if match is None or (row['sheet'],row['position']) in match:
            yield row


def evidence(ctx,header,row):
    prior=series.row_details(ctx,row['sheet'],row['position'])
    run=registry.run(ctx,header['run_id'])
    kind,doc=original(row)
    case=dict(sheet=row['sheet'],position=row['position'],original=prior)
    if kind and doc:
        try:
            case['local']=capture.fetch(ctx,run,kind,doc)
        except BusinessError as error:
            case['local_reason']=str(error)
        case['regional']=desk.trace(ctx,run['id'],doc)
    return case


@post('/settlement-cases/<key>/collect')
def collect(ctx,key):
    header=cases.case(ctx,key)
    refs=[]
    for line in selected(ctx,key):
        content=evidence(ctx,header,line)
        name=line['heading']+' '+line['local_key']
        refs.append(attach(ctx,key,'business',line['reference'],name,content))
    cases.history(ctx,key,'collect',ctx.data.get('memo','提取会核凭单'),result=dict(attachments=refs))
    return cases.detail(ctx,key)


@post('/settlement-cases/<key>/supply')
def supply(ctx,key):
    header=cases.case(ctx,key)
    memo,=ctx.fields('memo')
    rows=[]
    seen=set()
    manual=[]
    for line in selected(ctx,key):
        kind,number=original(line)
        if not kind:
            manual.append(line['local_key'])
            continue
        if (kind,number) not in seen:
            rows.append(dict(kind=kind,ref=number))
            seen.add((kind,number))
    result=dict(additions=[],manual=manual)
    if rows:
        request=Request(ctx.site,ctx.store_id,dict(entries=rows,memo=memo,operator=series.editor(ctx)),ctx.db)
        delivered=capture.replace(request,header['run_id'])
        result['additions']=delivered['items']
        if ctx.data.get('deliver'):
            for item in delivered['items']:
                form=dict(numbers=[item['first']],book=item['book'],memo=memo,operator=series.editor(ctx))
                branch=Request(ctx.site,ctx.store_id,form,ctx.db)
                prepared=mail.pack(branch,header['run_id'])
                for envelope in prepared['items']:
                    posted=mail.send(branch,envelope['document'])
                    item['packet']=envelope['document']
                    item['receipt']=posted['central']['reply']
    cases.history(ctx,key,'supplement',memo,result=result)
    return result


def later(ctx,header,key):
    check=series.load(ctx,key)
    if check['run_id']!=header['run_id']:
        raise BusinessError('只能使用本次账务交接的复查记录')
    return {row['kind']:row for row in series.copies(ctx,key)}


def difference(ctx,lookup,row):
    sheet=lookup.get(row['kind'])
    original=series.row_details(ctx,row['sheet'],row['position'])
    follow=None
    if sheet:
        current=ctx.one('SELECT * FROM comparison_item WHERE sheet=? AND local_key=?',
                        (sheet['id'],row['local_key']))
        if current:
            follow=series.row_details(ctx,current['sheet'],current['position'])
    before=original['situation']
    after=follow['situation'] if follow else 'match'
    return dict(kind=row['kind'],key=row['local_key'],before=before,after=after,
                settled=after in ('match','accepted'),prior=original,current=follow)


@get('/settlement-cases/<key>/recheck')
def view(ctx,key):
    header=cases.case(ctx,key)
    reference,=ctx.fields('comparison')
    lookup=later(ctx,header,reference)
    details=[difference(ctx,lookup,row) for row in cases.associated(ctx,key)]
    return dict(case=key,comparison=reference,count=len(details),
                unresolved=sum(not d['settled'] for d in details),items=details)


@post('/settlement-cases/<key>/recheck')
def check(ctx,key):
    data=view(ctx,key)
    number=attach(ctx,key,'evidence',data['comparison'],'复查底稿',data)
    target='checked' if data['unresolved']==0 else 'returned'
    cases.status(ctx,key,target,ctx.data.get('memo','底稿复查'),ref=data['comparison'],
                 data=dict(attachment=number,pending=data['unresolved']))
    return cases.detail(ctx,key)


@get('/balance/<key>/movements')
def evolution(ctx,key):
    form=series.load(ctx,key)
    before=ctx.data.get('previous') or form['previous']
    if not before:
        raise BusinessError('请选择对照底稿')
    parent=series.load(ctx,before)
    if parent['run_id']!=form['run_id']:
        raise BusinessError('请选同次交接的两次勾稽结果')
    def failed(edition):
        rows=ctx.rows(
            """SELECT s.kind,s.heading,s.book,r.local_key,r.sheet,r.position,r.situation,r.summary
               FROM comparison_item r JOIN comparison_sheet s ON r.sheet=s.id
               WHERE s.series=? AND r.situation NOT IN ('accepted','match') ORDER BY s.sequence,r.position""",
            (edition,))
        return {(row['kind'],row['local_key']):row for row in rows}
    baseline,current=failed(before),failed(key)
    scope={entry['kind'] for entry in series.copies(ctx,key)}
    result=[]
    for code in sorted(set(baseline)|set(current)):
        prev=baseline.get(code)
        now=current.get(code)
        if prev and now:
            state='pending'
        elif now:
            state='new'
        elif code[0] not in scope:
            state='omitted'
        else:
            state='settled'
        result.append(dict(status=state,kind=code[0],key=code[1],previous=prev,current=now))
    totals={status:sum(r['status']==status for r in result) for status in ('new','pending','settled','omitted')}
    return dict(previous=before,comparison=key,items=result,totals=totals)
