"""留存卷的缩印及箱内目录。"""

import base64
import io
import json
from zipfile import ZIP_DEFLATED, ZipFile

from foundation import folio
from infrastructure.runtime import BusinessError, encode
from infrastructure.transport import get,post
from . import letterpress,shelf


def clear(ctx,key):
    for table in ('film_segment','film_page','film_original','film_image'):
        ctx.db.execute('DELETE FROM '+table+' WHERE volume=?',(key,))


def captions(paper,card):
    return ' '.join([str(card.number).zfill(6),paper['day'],folio.time_on_label(card.second),
                     paper['title'],paper['reference'],paper.get('subject') or ''])


def lines(volume,slip):
    rows=letterpress.render(volume,slip)
    data=('\r\n'.join(rows)+'\r\n').encode(volume['encoding'],'replace')
    return data,len(rows)


def develop(ctx,record):
    key=record['id']
    sheet=folio.Format.sheet(**record['format'])
    body=io.BytesIO()
    index=io.BytesIO()
    queue=[]
    labels=[]
    for n,slip in enumerate(shelf.records(ctx,key),1):
        data,count=lines(record,slip)
        reference=dict(slip,store=record['branch'])
        card=folio.Card.document(reference,n,body.tell(),len(data),count)
        labels.append(captions(slip,card))
        body.write(data)
        queue.append(card)

    with folio.Reader(queue,sheet) as viewer:
        card_rows=[]
        catalogue=viewer.cards()
        for card,label in zip(catalogue,labels):
            image=card.pack(record['edition'])
            index.write(image)
            card_rows.append((key,card.number,image,card.lines,card.first,card.span,card.offset,card.length,label))
        ctx.db.executemany(
            '''INSERT INTO film_original(volume,serial,record,row_count,leaf,span,address,length,caption)
               VALUES(?,?,?,?,?,?,?,?,?)''',card_rows)
        store_layout(ctx,key,viewer)
        net=folio.total(catalogue)
        header=dict(id=key,edition=record['edition'],label=record['label'],currency=record['currency'],
                    store=record['branch'],encoding=record['encoding'],template=record['template'],
                    width=record['line_width'],format=viewer.sheet(),directory='JB',count=viewer.rows,
                    leaves=viewer.leaves,frames=viewer.frames,body=body.tell(),summary=net,
                    start=record['start_date'],through=record['end_date'])
        ctx.db.execute('INSERT INTO film_image(volume,published_at,note,directory,body) VALUES(?,?,?,?,?)',
                       (key,ctx.now,encode(header),index.getvalue(),body.getvalue()))
        ctx.db.execute(
            '''UPDATE film_volume SET prepared=?,leaves=?,frames=?,payload_bytes=?,net=?,tax=?
               WHERE id=?''',(ctx.now,viewer.leaves,viewer.frames,body.tell(),net['amount'],net['tax'],key))
    return header


def store_layout(ctx,key,viewer):
    pages=[]
    frames=[]
    for n in range(1,viewer.leaves+1):
        page=viewer.page(n).describe()
        pages.append((key,n,page['first_day'],page['last_day'],page['documents'],page['ends'],
                      page['starts'],page['continuations'],page['used'],page['free_lines'],
                      page['turnover'],page['taxable'],page['cash_returned'],page['units']))
        for part in viewer.contents(n):
            frames.append((key,len(frames)+1,part.number,part.leaf,part.column,part.row,
                           part.line,part.count,part.incoming,part.outgoing))
    ctx.db.executemany(
        '''INSERT INTO film_page(volume,leaf,first_day,last_day,entries,ends,starts,continued,lines,
           blank,net,tax,refunded,qty_milli) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',pages)
    ctx.db.executemany(
        '''INSERT INTO film_segment(volume,frame,serial,leaf,lane,start_row,start_line,line_count,resume,next)
           VALUES(?,?,?,?,?,?,?,?,?,?)''',frames)


@post('/films/<key>/prepare')
def prepare(ctx,key):
    doc=shelf.volume(ctx,key,'selected','prepared')
    clear(ctx,key)
    try:
        header=develop(ctx,doc)
    except folio.RegisterError as ex:
        raise BusinessError('缩印工作台未完成装订，'+str(ex))
    shelf.change(ctx,doc,'prepare','prepared','%d 张，%d 页'%(header['count'],header['leaves']))
    return shelf.detail(ctx,key)


def load(ctx,key,body=True):
    fields='note,directory,body' if body else 'note,directory'
    row=ctx.one('SELECT '+fields+' FROM film_image WHERE volume=?',(key,),missing='请先制成缩印卷')
    row['note']=json.loads(row['note'])
    return row


def extract(ctx,key,serial):
    row=ctx.one(
        '''SELECT m.body IS NOT NULL AS ready,substr(m.body,o.address+1,o.length) AS fragment,
                  o.record,o.caption,v.encoding FROM film_original o JOIN film_image m ON m.volume=o.volume
                  JOIN film_volume v ON v.id=m.volume WHERE o.volume=? AND o.serial=?''',
        (key,serial),missing='未见相应卷内编号')
    card=folio.Card.read(row['record'])
    return dict(text=row['fragment'].decode(row['encoding'],'replace').splitlines(),
                card=card.fields(),caption=row['caption'])


def pack(ctx,key):
    payload=load(ctx,key)
    result=io.BytesIO()
    with ZipFile(result,'w',ZIP_DEFLATED) as z:
        z.writestr('VOLUME.JSON',json.dumps(payload['note'],indent=2,ensure_ascii=False).encode('utf-8'))
        z.writestr('CATALOG.JB',payload['directory'])
        z.writestr('DETAIL.PRN',payload['body'])
        contents=['序号\t始页\t跨页\t条目']
        for row in ctx.rows(
                'SELECT serial,leaf,span,caption FROM film_original WHERE volume=? ORDER BY serial',(key,)):
            contents.append('{serial:06d}\t{leaf}\t{span}\t{caption}'.format(**row))
        z.writestr('INDEX.TXT','\r\n'.join(contents).encode('utf-8-sig'))
    return result.getvalue()


@get('/films/<key>/media')
def export(ctx,key):
    shelf.volume(ctx,key,'prepared','sealed','shelved','out')
    data=pack(ctx,key)
    return dict(name=key+'.zip',mime='application/zip',size=len(data),content=base64.b64encode(data).decode('ascii'))


@get('/films/<key>/cards')
def cards(ctx,key):
    directory=load(ctx,key,False)['directory']
    rows=folio.read_index(directory)
    kind=ctx.data.get('kind')
    first=ctx.data.get('from')
    last=ctx.data.get('to')
    mark=ctx.data.get('mark')
    if kind:
        rows=[r for r in rows if r.series==ord(folio.SERIES[kind])]
    if first:
        rows=[r for r in rows if r.trading_day>=folio.numeric_day(first)]
    if last:
        rows=[r for r in rows if r.trading_day<=folio.numeric_day(last)]
    if mark:
        rows=[r for r in rows if r.marks&folio.MARKS[mark]]
    limit=int(ctx.data.get('limit',40))
    page=int(ctx.data.get('page',1))
    kinds=[k for k,code in folio.SERIES.items() if any(r.series==ord(code) for r in rows)]
    return dict(total=len(rows),page=page,limit=limit,
                items=[r.fields() for r in rows[(page-1)*limit:page*limit]],
                categories=[folio.total(rows,k) for k in kinds],summary=folio.total(rows))
