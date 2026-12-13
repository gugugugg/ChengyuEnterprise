"""班组作业卡。旧式 WQ97 只容纳一行备注，营运平台采用带列名的清单。"""

from __future__ import annotations

from dataclasses import dataclass,asdict
from datetime import datetime, date
import base64
import csv
from io import StringIO
import json
import re

from infrastructure.runtime import BusinessError, encode
from infrastructure.transport import get,post
from services.work import catalogue,records


DUTIES = {
    '01':'store_summary', '02':'price_list', '03':'stock_check', '04':'branch_prices',
    '07':'label_run', '11':'order_export', '12':'consignment', '16':'bulk_receipt',
    '20':'credit_report', '27':'member_cards', '28':'sync', '31':'statement_close',
    '34':'online_report', '40':'vendor_daily', '44':'ledger_extract','46':'daybook',
}
STATE_TEXT = {
    '0':'queued','1':'done','2':'failed','3':'cancelled',
    '待办':'queued','已办':'done','撤回':'cancelled','异常':'failed',
}


@dataclass
class DeskForm:
    number:str
    title:str
    store_id:str
    kind:str
    priority:int
    operator:str
    lane:str
    status:str
    due_at:str | None
    memo:str
    params:dict
    notify:str | None
    previous:str | None

    def job(self):
        return {
            'kind':self.kind,'title':self.title,'priority':self.priority,'operator':self.operator,
            'lane':self.lane,'due_at':self.due_at,'source':'duty-book',
            'note':self.memo,'params':self.params,'callback':self.notify,
        }


class DeskCode(Exception):
    def __init__(self,reference):
        self.reference=reference


def resolve(value):
    if value in DUTIES:
        raise DeskCode(DUTIES[value])
    if value in catalogue.CARD:
        return value
    for kind,card in catalogue.CARD.items():
        if card.title==value:
            return kind
    raise BusinessError('未登记的作业名称 '+value)


def parse_moment(value,ctx):
    if not value:
        return None
    try:
        stamp=datetime.fromisoformat(value)
    except ValueError:
        if len(value)==5:
            stamp=datetime.fromisoformat(ctx.today+'T'+value)
        else:
            stamp=datetime.strptime(value,'%Y/%m/%d %H:%M')
    if not stamp.tzinfo:
        stamp=stamp.replace(tzinfo=ctx.zone)
    return stamp.isoformat(timespec='milliseconds')


def convert_key(value):
    if isinstance(value,str) and value.isdigit():
        return str(int(value))
    return value


def read_fields(source,ctx,edition):
    number=source['单号'].strip()
    station=source.get('门店') or ctx.store_id
    code=source['作业'].strip()
    try:
        kind=resolve(code)
    except DeskCode as directory:
        kind=directory.reference
    card=catalogue.lookup(kind)
    lane=source.get('通道') or card.lane
    records.line(ctx,lane)
    if station not in ctx.site.stores:
        raise BusinessError('门店尚未接入该站点')
    priority=int(source.get('级别') or card.default_priority)
    raw=source.get('参数')
    options=json.loads(raw) if raw else {}
    if source.get('货号'):
        options['sku']=source['货号'].strip()
    if source.get('营业日期'):
        options['date']=date.fromisoformat(source['营业日期']).isoformat()
    mark=source.get('处理') or '待办'
    state=STATE_TEXT.get(mark,mark)
    return DeskForm(
        convert_key(number),source.get('名称') or card.title,station,kind,priority,
        source.get('经办') or '当班',lane,state,parse_moment(source.get('计划'),ctx),
        source.get('说明') or '',options,source.get('通知台'),source.get('前项'))


def old_desk(file):
    content=StringIO(file)
    header=content.readline().strip()
    fields=header.split('|')
    if not fields or fields[0]!='WQ97':
        raise BusinessError('请确认旧作业卡的版次')
    day=fields[1]
    shop=fields[2]
    columns=['单号','作业','级别','处理','经办','计划','货号','前项','说明']
    for item in csv.DictReader(content,fieldnames=columns,delimiter='|'):
        item['门店']=shop
        item['营业日期']=day
        yield item


def clean_sheet(file):
    for row in csv.DictReader(StringIO(file)):
        yield {key.strip(): (value or '').strip() for key,value in row.items() if key}


def content(ctx):
    version=ctx.data.get('edition','current')
    if ctx.data.get('text'):
        return ctx.data['text'],version
    raw,=ctx.fields('content')
    body=base64.b64decode(raw)
    if version=='WQ97':
        return body.decode('gbk'),version
    return body.decode(ctx.data.get('encoding','utf-8-sig')),version


def inspect(ctx,body,edition):
    source=old_desk(body) if edition=='WQ97' else clean_sheet(body)
    rows=[]
    totals={}
    for i,row in enumerate(source,1):
        submitted=row.get('单号')
        try:
            doc=read_fields(row,ctx,edition)
            action='skip' if doc.status in ('done','cancelled') else 'take'
            info={'row':i,'reference':doc.number,'action':action,'data':asdict(doc)}
            if doc.store_id!=ctx.store_id:
                info['memo']='来自其他营业厅'
            totals[doc.status]=totals.get(doc.status,0)+1
        except (BusinessError,KeyError,ValueError,TypeError) as exc:
            info={'row':i,'reference':submitted,'action':'error','message':str(exc)}
        rows.append(info)
    return {
        'edition':edition,'rows':rows,'totals':totals,'count':len(rows),
        'valid':sum(r['action']=='take' for r in rows),
        'rejected':sum(r['action']=='error' for r in rows)
    }


@post('/work/handovers/preview')
def trial(ctx):
    body,edition=content(ctx)
    return inspect(ctx,body,edition)


@post('/work/handovers')
def receive(ctx):
    body,version=content(ctx)
    report=inspect(ctx,body,version)
    key=ctx.serial('BKI')
    title=ctx.data.get('title','交班作业卡')
    ctx.db.execute(
        '''INSERT INTO work_import(id,origin,destination,heading,created,
           acquired,count,status,operator,body) VALUES(?,?,?,?,?,?,?,?,?,?)''',
        (key,version,ctx.store_id,title,ctx.data.get('issued',ctx.now),ctx.now,report['count'],
         'partial' if report['rejected'] else 'received',ctx.data.get('operator','值班领班'),body))
    known={}
    for row in report['rows']:
        reference=row.get('reference')
        dest=None
        if row['action']=='take':
            doc=DeskForm(**row['data'])
            converted=doc.job()
            # 值班员在领取前可以换班，不需要再按营业厅拆分作业卡。
            parent=known.get(doc.previous)
            if parent:
                converted['after']=[parent]
            dest=records.add(ctx,converted)['id']
            known[reference]=dest
        ctx.db.execute(
            'INSERT INTO work_source(import_id,row_no,task,reference,result,notes) VALUES(?,?,?,?,?,?)',
            (key,row['row'],dest,reference,row['action'],row.get('message') or row.get('memo')))
    return detail(ctx,key)


@get('/work/handovers')
def index(ctx):
    query='''SELECT id,origin,destination,heading,created,acquired,count,status,operator
             FROM work_import WHERE destination=?'''
    return ctx.page(query,(ctx.store_id,),order='acquired DESC,id DESC')


@get('/work/handovers/<key>')
def detail(ctx,key):
    doc=ctx.one('SELECT * FROM work_import WHERE id=?',(key,),missing='未登记本次交接')
    doc['rows']=ctx.rows(
        '''SELECT r.*,w.kind,w.title,w.stage_text,w.error,w.priority,w.due_at,w.finished_at
           FROM work_source r LEFT JOIN (
               SELECT id,kind,title,status AS stage_text,error,priority,due_at,finished_at FROM work_item
           ) w ON r.task=w.id WHERE r.import_id=? ORDER BY r.row_no''',(key,))
    return doc


def for_export(ctx):
    sql='SELECT * FROM work_item WHERE store_id=?'
    values=[ctx.store_id]
    for key in ('status','lane','batch'):
        if ctx.data.get(key):
            sql+=' AND '+key+'=?'
            values.append(ctx.data[key])
    if ctx.data.get('date'):
        sql+=' AND created_at LIKE ?'
        values.append(ctx.data['date']+'%')
    rows=ctx.rows(sql+' ORDER BY seq',values)
    for job in rows:
        record=ctx.one('SELECT parent FROM work_dependency WHERE task=? ORDER BY linked LIMIT 1',(job['id'],))
        params=json.loads(job['params'])
        yield {
            '单号':job['id'],'门店':job['store_id'],'名称':job['title'],'通道':job['lane'],
            '作业':job['kind'],'经办':job['operator'],'级别':job['priority'],
            '处理':job['status'],'计划':job['due_at'],'通知台':job['callback'],
            '参数':job['params'],'营业日期':params.get('date'),'货号':params.get('sku'),
            '前项':record['parent'] if record else '','说明':job['note'] or '',
        }


@get('/work/handover-file')
def export(ctx):
    version=ctx.data.get('edition','current')
    rows=list(for_export(ctx))
    stream=StringIO()
    if version=='WQ97':
        stream.write('WQ97|'+ctx.today+'|'+ctx.store_id+'\r\n')
        cards={name:code for code,name in DUTIES.items()}
        writer=csv.writer(stream,delimiter='|',lineterminator='\r\n')
        for row in rows:
            flag=1 if row['处理']=='queued' else 0
            writer.writerow([row['单号'],cards.get(row['作业'],row['作业']),
                             row['级别'],flag,row['经办'],row['计划'],
                             row['货号'],row['前项'],row['说明']])
        payload=stream.getvalue().encode('gbk')
    else:
        fields=list(rows[0]) if rows else ['单号','作业','经办','处理','计划']
        writer=csv.DictWriter(stream,fieldnames=fields,lineterminator='\r\n')
        writer.writeheader()
        writer.writerows(rows)
        payload=stream.getvalue().encode('utf-8-sig')
    return {'count':len(rows),'edition':version,'content':base64.b64encode(payload).decode('ascii')}
