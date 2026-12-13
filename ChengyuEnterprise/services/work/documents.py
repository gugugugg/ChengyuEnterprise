"""值班室文件柜。网页预览和离线导出共用一份列定义。"""

from __future__ import annotations

from dataclasses import dataclass, field
import base64
import csv
import io
import json

from infrastructure.runtime import BusinessError, encode
from infrastructure.transport import get, post


@dataclass
class Sheet:
    columns:list
    rows:list
    summary:dict = field(default_factory=dict)
    raw:bytes | None = None
    format:str = 'csv'

    @property
    def width(self):
        return len(self.columns)

    @property
    def count(self):
        if self.raw is not None:
            return self.summary.get('count',len(self.rows))
        return len(self.rows)

    def describe(self):
        return {
            'headings':[title for _,title in self.columns],
            'fields':[key for key,_ in self.columns],
            'count':self.count, 'sample':self.rows[:6],
            'format':self.format,**self.summary
        }

    def render(self,options):
        if self.raw is not None:
            return self.raw
        code=options.get('encoding','utf-8-sig')
        if self.format=='json':
            return encode(self.rows).encode(code)
        sep='\t' if self.format=='tsv' else options.get('delimiter',',')
        stream=io.StringIO()
        writer=csv.writer(stream,delimiter=sep,lineterminator='\r\n')
        if options.get('headings',True):
            writer.writerow([caption for _,caption in self.columns])
        keys=[key for key,_ in self.columns]
        for row in self.rows:
            writer.writerow([row.get(column,'') for column in keys])
        return stream.getvalue().encode(code)


def save(ctx,job,sheet):
    seq=ctx.serial('REP')
    name=job['output_name'] or job['title']
    label=ctx.value(
        'SELECT max(version) FROM work_document WHERE store_id=? AND name=?',
        (ctx.store_id,name),0)+1
    fmt=job['params'].get('format')
    if fmt and sheet.raw is None:
        sheet.format=fmt
    body=sheet.render(job['params'])
    ctx.db.execute(
        '''INSERT INTO work_document(id,task,batch,store_id,name,format,kind,creator,
           created_at,version,rows,bytes,headers,data,body,note)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
        (seq,job['id'],job['batch'],ctx.store_id,name,sheet.format,job['kind'],
         job['operator'],job['created_at'],label,sheet.count,len(body),
         encode(sheet.columns),encode(sheet.rows),body,job['note']))
    return {**sheet.describe(),'name':name,'document_id':seq,'version':label,'bytes':len(body)}


def publish(ctx,key,actor):
    doc=header(ctx,key)
    ctx.db.execute(
        '''INSERT INTO work_shelf(store_id,name,document,source,created,changed,publisher)
           VALUES(?,?,?,?,?,?,?) ON CONFLICT(store_id,name) DO UPDATE SET
           document=excluded.document,source=excluded.source,changed=excluded.changed,
           publisher=excluded.publisher''',
        (ctx.store_id,doc['name'],key,doc['task'],ctx.now,ctx.now,actor))
    return doc


def header(ctx,key):
    meta=ctx.one(
        '''SELECT id,task,batch,store_id,name,format,kind,creator,created_at,
                  version,rows,bytes,headers,note FROM work_document WHERE id=?''',
        (key,),missing='未登记此份文件')
    meta['headers']=json.loads(meta['headers'])
    meta['filename']='%s-%s-%03d.%s'%(meta['store_id'],meta['name'],meta['version'],meta['format'])
    return meta


@get('/work/documents')
def list_files(ctx):
    query='''SELECT id,task,batch,store_id,name,format,kind,creator,
                    created_at,version,rows,bytes,note FROM work_document WHERE store_id=?'''
    params=[ctx.store_id]
    for key in ('kind','creator','format','task','batch','name'):
        if ctx.data.get(key):
            query+=' AND '+key+'=?'
            params.append(ctx.data[key])
    if ctx.data.get('q'):
        query+=' AND (name LIKE ? OR note LIKE ? OR id LIKE ?)'
        params.extend(['%'+ctx.data['q']+'%']*3)
    return ctx.page(query,params,order='created_at DESC,id DESC')


@get('/work/documents/<key>')
def view(ctx,key):
    info=header(ctx,key)
    rows=ctx.page(
        'SELECT value FROM work_document t,json_each(t.data) e WHERE t.id=?',(key,),
        order='CAST(e.key AS INTEGER)',convert=lambda row:json.loads(row['value']))
    return {**info,**rows}


@get('/work/documents/<key>/download')
def download(ctx,key):
    info=header(ctx,key)
    attachment=ctx.value('SELECT body FROM work_document WHERE id=?',(key,))
    info['content']=base64.b64encode(attachment).decode('ascii')
    return info


@post('/work/documents/<key>/publish')
def reissue(ctx,key):
    return publish(ctx,key,ctx.data.get('operator','值班长'))


@get('/work/shelf')
def shelf(ctx):
    query='''SELECT s.*,d.format,d.version,d.rows,d.bytes,d.kind,d.created_at FROM work_shelf s
             JOIN work_document d ON s.document=d.id WHERE s.store_id=?'''
    params=[ctx.store_id]
    if ctx.data.get('kind'):
        query+=' AND d.kind=?'
        params.append(ctx.data['kind'])
    if ctx.data.get('name'):
        query+=' AND d.name=?'
        params.append(ctx.data['name'])
    return ctx.page(query,params,order='s.changed DESC,s.name')


@post('/work/documents/compare')
def compare(ctx):
    before,after,keys=ctx.fields('before','after','keys')
    one=header(ctx,before)
    two=header(ctx,after)
    def load(doc):
        rows=json.loads(ctx.value('SELECT data FROM work_document WHERE id=?',(doc,)))
        return {tuple(row[k] for k in keys):row for row in rows}
    a,b=load(before),load(after)
    created=[row for k,row in b.items() if k not in a]
    removed=[row for k,row in a.items() if k not in b]
    amended=[]
    for key,item in b.items():
        if key not in a:
            continue
        changed=[]
        for k,v in item.items():
            if a[key].get(k)!=v:
                changed.append({'field':k,'from':a[key].get(k),'to':v})
        if changed:
            amended.append({'position':key,'changes':changed})
    return {'before':one,'after':two,'added':created,'removed':removed,'amended':amended}
