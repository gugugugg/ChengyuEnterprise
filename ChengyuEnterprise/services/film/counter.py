"""调阅单的放大件、凭证袋和差异附件。"""

from infrastructure.runtime import BusinessError
from infrastructure.transport import get,post
from services.balancing import cases,followup
from services.devices import printer

from . import circulation as loans
from . import shelf


def letter(ctx,ref):
    key,number=ref.rsplit('.',1)
    request=loans.active(ctx,key)
    slip=loans.slip(ctx,request,int(number))
    lines=['营业资料调阅联',request['label'],key,
           '卷号 '+request['volume'],'原件 %06d  第 %d 页'%(slip['serial'],slip['leaf']),
           '保管店 '+request['branch']+'    调阅店 '+request['store_id'],
           '调阅人 '+request['reader'],'='*30]
    lines.extend(slip['text'])
    lines.extend(['='*30,'用途 '+request['reason'],'登记 '+request['issued'][:10],
                  '打印 '+ctx.now[:16].replace('T',' '),'交接签名 _________________'])
    return '\n'.join(lines)


def copies(ctx,entry,positions,count):
    key=entry['id']
    findings=[]
    for choice in loans.choices(ctx,key):
        index=choice['position']
        if index not in positions:
            continue
        if count+choice['ordered']>entry['copies']:
            raise BusinessError('第 %s 项的打印联数超过本次批复'%index)
        ref=key+'.'+str(index)
        job=printer.stage(ctx,ref,'archive',count,shelf.clerk(ctx),'reading',entry['reason'],
                          ctx.data.get('ack')!='later')
        loans.log(ctx,key,'print',position=index,job=job['id'],copies=count,memo=job['status'])
        findings.append(dict(position=index,serial=choice['serial'],reference=choice['reference'],
                             id=job['id'],copies=count,status=job['status'],printed=job['printed']))
    if not findings:
        raise BusinessError('请选择需要提供给客户的原件')
    ctx.db.execute('UPDATE film_request SET print_count=print_count+? WHERE id=?',
                   (sum(r['copies'] for r in findings),key))
    loans.dispatch(ctx,key)
    return findings


@post('/film-readers/<key>/print')
def print_copy(ctx,key):
    order=loans.active(ctx,key)
    positions=ctx.data.get('positions')
    if not positions:
        positions=[r['position'] for r in loans.choices(ctx,key)]
    copies_requested=int(ctx.data.get('copies',1))
    tasks=copies(ctx,order,[int(p) for p in positions],copies_requested)
    return dict(request=loans.detail(ctx,key),jobs=tasks)


@get('/film-readers/<key>/copies')
def account(ctx,key):
    loan=loans.request(ctx,key)
    result=[]
    for choice in loans.choices(ctx,key):
        position=choice['position']
        docs=ctx.rows(
            '''SELECT t.id,t.order_id,t.status,t.copies,t.printed,t.sends,t.last_error,t.attempts,
                      t.operator,t.completed_at,t.created_at,t.source,
                      (SELECT count(*) FROM till.paper_log p WHERE p.print_id=t.id AND p.state='printed') AS paper
               FROM till.print_queue t WHERE t.template='archive' AND t.order_id=? ORDER BY t.created_at''',
            (key+'.'+str(position),))
        written=sum(j['paper'] for j in docs)
        allowance=loan['copies']-choice['ordered']
        result.append(dict(choice,available=allowance,jobs=docs,paper=written,
                           gap=written-choice['ordered']))
    return dict(request=key,items=result,printed=sum(p['paper'] for p in result),
                copies=loan['print_count'],viewed=loan['view_count'])


@get('/settlement-cases/<key>/films')
def find(ctx,key):
    header=cases.case(ctx,key)
    positions=cases.associated(ctx,key)
    selected=ctx.data.get('sheet')
    result={}
    for item in positions:
        if selected and selected!=item['sheet']:
            continue
        ref=item['reference'] or item['local_key']
        if not ref:
            continue
        where="""SELECT f.id AS volume,f.label,f.state,f.box,f.box_slot,f.section,f.purpose,
                        s.serial,s.reference,s.kind,s.parent,s.day,s.amount,s.currency,o.leaf,o.span
                   FROM film_source s JOIN film_volume f ON f.id=s.volume
                   JOIN film_original o ON o.volume=s.volume AND o.serial=s.serial
                  WHERE f.branch=? AND f.state IN ('shelved','sealed','out')
                    AND (s.reference=? OR s.parent=? OR EXISTS (
                        SELECT 1 FROM film_relation m WHERE m.volume=s.volume AND m.serial=s.serial
                         AND m.reference=?)) ORDER BY f.sealed DESC,s.serial"""
        records=ctx.rows(where,(header['store_id'],ref,ref,ref))
        for record in records:
            record['matches']=[]
            row=result.setdefault((record['volume'],record['serial']),record)
            row['matches'].append(dict(sheet=item['sheet'],position=item['position'],reference=ref))
    issues=ctx.rows('SELECT id,reader,volume,opened,status,returned FROM film_request WHERE related=?',(key,))
    return dict(case=key,items=list(result.values()),requests=issues)


@post('/film-readers/<key>/attach')
def attach(ctx,key):
    order=loans.active(ctx,key)
    case=ctx.data.get('case') or order['related']
    cases.case(ctx,case)
    positions=ctx.data.get('positions')
    documents=[]
    for item in loans.choices(ctx,key):
        if positions and item['position'] not in positions:
            continue
        doc=loans.slip(ctx,order,item['position'])
        documents.append(doc)
        loans.log(ctx,key,'attach',position=item['position'],memo=case)
    content=dict(volume=order['volume'],request=key,branch=order['branch'],label=order['label'],
                 reader=order['reader'],clerk=order['reviewer'],issued=order['issued'],documents=documents)
    title=ctx.data.get('title') or '原柜面留存联 · '+order['label']
    attachment=followup.attach(ctx,case,'film',key,title,content)
    cases.history(ctx,case,'attach',title,ref=str(attachment))
    shelf.log(ctx,order['volume'],'evidence',reference=case,notes=title)
    return dict(case=case,request=key,attachment=attachment,title=title,documents=len(documents))
