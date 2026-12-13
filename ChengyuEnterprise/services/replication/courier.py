"""门店周转箱。专线尚未铺设的门店通过物流班车交接收银日报。"""

from dataclasses import dataclass
from io import BytesIO
import base64
import csv
import io
import json
import struct
import zlib

from infrastructure.runtime import BusinessError,encode
from infrastructure.transport import get,post
from services.replication import station


@dataclass
class Bill:
    sequence:int
    id:str
    kind:str
    ref:str
    issued:str
    payload:str

    def as_bytes(self,codec):
        header=[self.id,self.kind,self.ref,self.issued]
        encoded='\t'.join(header).encode('ascii')
        data=self.payload.encode(codec,errors='replace')
        return struct.pack('<IHI',self.sequence,len(encoded),len(data))+encoded+data

    @classmethod
    def unpack(cls,fp,codec):
        seq,size,payload=struct.unpack('<IHI',fp.read(10))
        parts=fp.read(size).decode('ascii').split('\t')
        content=fp.read(payload).decode(codec)
        return cls(seq,*parts,content)


@dataclass
class Pouch:
    number:str
    destination:str
    sent:str
    edition:int
    documents:list

    @property
    def codec(self):
        return 'gbk' if self.edition==1 else 'utf-8'

    def raw(self):
        summary={
            'number':self.number,'destination':self.destination,'sent':self.sent,
            'edition':self.edition,'total':len(self.documents),
        }
        header=encode(summary).encode('ascii')
        payload=b''.join(record.as_bytes(self.codec) for record in self.documents)
        stream=BytesIO()
        stream.write(b'CYEX')
        stream.write(struct.pack('<H',len(header)))
        stream.write(header)
        stream.write(zlib.compress(payload,6))
        return stream.getvalue()

    @classmethod
    def parse(cls,raw):
        src=BytesIO(raw)
        if src.read(4)!=b'CYEX':
            raise BusinessError('不是门店周转箱文件')
        n,=struct.unpack('<H',src.read(2))
        meta=json.loads(src.read(n).decode('ascii'))
        entry=cls(meta['number'],meta['destination'],meta['sent'],meta['edition'],[])
        contents=BytesIO(zlib.decompress(src.read()))
        for i in range(meta['total']):
            entry.documents.append(Bill.unpack(contents,entry.codec))
        return entry

    def report(self):
        amounts={}
        for row in self.documents:
            value=json.loads(row.payload)
            q=amounts.setdefault(row.kind,{'records':0,'value':0})
            q['records']+=1
            if row.kind=='sale':
                q['value']+=value['net']
            if row.kind=='refund':
                q['value']-=value['amount']
        return {
            'number':self.number,'destination':self.destination,'sent':self.sent,
            'edition':self.edition,'totals':amounts,'count':len(self.documents)
        }


def unpack(ctx):
    raw,=ctx.fields('content')
    try:
        return Pouch.parse(base64.b64decode(raw))
    except (ValueError,struct.error,zlib.error) as err:
        raise BusinessError('无法接收该批门店电子凭证') from err


@post('/sync/parcels')
def export(ctx):
    count=int(ctx.data.get('capacity',200))
    direction=ctx.data.get('kinds')
    include_sent=ctx.data.get('all',False)
    sql='SELECT * FROM till.outbound WHERE 1=1'
    params=[]
    if not include_sent:
        sql+=" AND status IN ('queued','pending')"
    if direction:
        sql+=" AND kind IN (SELECT value FROM json_each(?))"
        params.append(encode(direction))
    if ctx.data.get('after'):
        sql+=' AND seq>?'
        params.append(ctx.data['after'])
    rows=ctx.rows(sql+' ORDER BY seq LIMIT ?',params+[count])
    if not rows:
        raise BusinessError('当前没有可交接的单据')
    number=ctx.serial('BX')
    box=Pouch(number,ctx.store_id,ctx.now,int(ctx.data.get('edition',2)),[
        Bill(r['seq'],r['id'],r['kind'],r['ref'],r['created_at'],r['payload']) for r in rows
    ])
    packed=base64.b64encode(box.raw()).decode('ascii')
    ctx.db.execute(
        '''INSERT INTO till.parcel(id,shop,direction,origin,seq_from,seq_to,includes,
           created,status,note) VALUES(?,?,'up',?,?,?,?,?,'packed',?)''',
        (number,ctx.store_id,'counter',rows[0]['seq'],rows[-1]['seq'],encode(direction),
         ctx.now,ctx.data.get('note'))
    )
    ctx.db.executemany(
        "INSERT INTO till.parcel_item(parcel_id,record,position,state) VALUES(?,?,?,'packed')",
        ((number,r['id'],i) for i,r in enumerate(rows,1)))
    return {**box.report(),'content':packed,'filename':number+'.cyx'}


@post('/sync/parcels/inspect')
def inspect(ctx):
    pouch=unpack(ctx)
    return {**pouch.report(),
            'items':[{'id':item.id,'kind':item.kind,'ref':item.ref,'seq':item.sequence,
                      'issued':item.issued,'payload':json.loads(item.payload)} for item in pouch.documents]}


@post('/office/parcels/receive')
def receive(ctx):
    packet=unpack(ctx)
    receipts=[]
    for row in packet.documents:
        duplicate=ctx.one(
            '''SELECT delivery FROM hub.acceptance WHERE store_id=? AND queue_id=?
               ORDER BY arrived DESC LIMIT 1''',(packet.destination,row.id))
        if duplicate:
            receipts.append({'record':row.id,'accepted':True,'ref':duplicate['delivery']})
            continue
        ticket=ctx.serial('BXH')
        station.update_index(ctx,row.kind,row.ref,row.payload)
        ctx.db.execute(
            '''INSERT INTO hub.acceptance(delivery,store_id,queue_id,kind,ref,occurred,
               arrived,revision,payload) VALUES(?,?,?,?,?,?,?,?,?)''',
            (ticket,packet.destination,row.id,row.kind,row.ref,row.issued,
             ctx.now,row.sequence,row.payload))
        receipts.append({'record':row.id,'accepted':True,'ref':ticket})
    return {'number':packet.number,'store_id':packet.destination,'receipts':receipts,'date':ctx.today}


@post('/sync/parcels/<key>/ack')
def settle(ctx,key):
    rows,=ctx.fields('receipts')
    doc=ctx.one('SELECT * FROM till.parcel WHERE id=?',(key,),missing='门店未登记该周转箱')
    applied=0
    for item in rows:
        if not item['accepted']:
            continue
        existing=ctx.value(
            'SELECT 1 FROM till.parcel_item WHERE parcel_id=? AND record=?',(key,item['record']))
        if not existing:
            raise BusinessError('交接单与周转箱清单不符')
        ctx.db.execute(
            """UPDATE till.parcel_item SET state='received',receipt=? WHERE parcel_id=? AND record=?""",
            (item['ref'],key,item['record']))
        ctx.db.execute(
            """UPDATE till.outbound SET status='sent',attempts=attempts+1,
               delivered_at=?,updated_at=?,error=NULL WHERE id=?""",
            (ctx.now,ctx.now,item['record']))
        applied+=1
    ctx.db.execute('UPDATE till.link SET sent=sent+?,last_sync=? WHERE id=1',(applied,ctx.now))
    ctx.db.execute("UPDATE till.parcel SET status='closed',submitted=? WHERE id=?",(ctx.now,key))
    return show(ctx,key)


@get('/sync/parcels')
def index(ctx):
    return ctx.page('SELECT * FROM till.parcel',order='created DESC,id DESC')


@get('/sync/parcels/<key>')
def show(ctx,key):
    row=ctx.one('SELECT * FROM till.parcel WHERE id=?',(key,),missing='该周转箱未登记')
    row['items']=ctx.rows('SELECT * FROM till.parcel_item WHERE parcel_id=? ORDER BY position',(key,))
    row['received']=sum(x['state']=='received' for x in row['items'])
    return row
