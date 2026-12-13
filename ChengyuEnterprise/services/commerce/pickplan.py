"""电商仓备货。按货架行走次序合并同商品的取货任务，出库前按顾客分箱。"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
import json
import re

from foundation.stock import dispatch_wave
from infrastructure.runtime import BusinessError
from infrastructure.transport import get, post
from services.commerce import postings
from services.stock import layout, book


def scan_cost(bin_code):
    # A区靠南。双排货架按蛇形通道排序，手持机打印的行号与地面箭头一致。
    parts=re.fullmatch(r'([A-Z])(\d+)-(\d+)',bin_code)
    if not parts:
        return 90000
    section,column,place=parts.groups()
    column=int(column)
    height=int(place) if column%2 else 9-int(place)
    return (ord(section)-65)*1000+column*10+height


def assigned(ctx,lot):
    return ctx.value(
        """SELECT SUM(p.quantity) FROM wv_pick p JOIN wv_order o
           ON p.wave=o.wave AND p.order_id=o.order_id
           WHERE p.lot=? AND o.state NOT IN ('sent','dropped')""",(lot,),0)


def candidates(ctx,warehouse,sku):
    choices=book.choices(ctx,warehouse,sku)
    available=[]
    for row in choices:
        remain=row['qty_milli']-assigned(ctx,row['id'])
        if remain>0:
            available.append({
                'batch':row['batch'] or row['id'],'bin':row['bin'],'section':row['bin'][0],
                'received':row['received_at'][:10],'expires':row['expires'],
                'on_hand':remain,'unit_cost':row['cost'],'route':scan_cost(row['bin'])
            })
    return available


def source(ctx,key):
    row=postings.local(ctx,key)
    if row['stage']!='paid':
        raise BusinessError('请选取已付款且尚未开始拣货的订单 '+key)
    wave=ctx.one("SELECT wave FROM wv_order WHERE order_id=? AND state!='dropped'",(key,))
    if wave:
        raise BusinessError('订单已交波次 '+wave['wave'])
    doc=json.loads(row['details'])
    return doc


def subtitle(doc):
    fields=('id','delivery','channel','weight_grams','net','recipient','currency','created_at',
            'address','point','slot_id','deadline','status')
    row={k:doc.get(k) for k in fields}
    row['detail_count']=len(doc['lines'])
    row['goods']=sum(r['qty_milli'] for r in doc['lines'])
    row['zones']=sorted({r['storage'] for r in doc['lines']})
    row['warehouses']=sorted({r['warehouse_id'] for r in doc['lines']})
    row['slot']=doc.get('slot')
    return row


@get('/picking/available')
def pending(ctx):
    query="""SELECT o.details FROM remote_order o WHERE o.stage='paid' AND o.store_id=?
             AND NOT EXISTS (SELECT 1 FROM wv_order w WHERE w.order_id=o.id AND w.state!='dropped')"""
    params=[ctx.store_id]
    if ctx.data.get('channel'):
        query+=' AND o.channel=?'
        params.append(ctx.data['channel'])
    if ctx.data.get('warehouse_id'):
        query+=' AND o.warehouse_id=?'
        params.append(layout.site_of(ctx))
    if ctx.data.get('delivery'):
        query+=" AND json_extract(o.details,'$.delivery')=?"
        params.append(ctx.data['delivery'])
    if ctx.data.get('before'):
        query+=' AND o.issued<=?'
        params.append(ctx.data['before'])
    return ctx.page(query,params,order='o.issued,o.id',convert=lambda r:subtitle(json.loads(r['details'])))


@dataclass
class Load:
    max_orders:int
    max_grams:int
    max_lines:int
    mixed:bool

    @classmethod
    def read(cls,ctx):
        return cls(int(ctx.data.get('max_orders',18)),int(ctx.data.get('max_grams',180000)),
                   int(ctx.data.get('max_lines',60)),bool(ctx.data.get('mixed',False)))

    def accepts(self,group,next_row):
        if len(group['orders'])>=self.max_orders:
            return False
        if group['grams']+next_row['weight_grams']>self.max_grams:
            return False
        if group['lines']+next_row['detail_count']>self.max_lines:
            return False
        if not self.mixed and group['delivery']!=next_row['delivery']:
            return False
        return True


def pack_group(rows,order):
    if not rows:
        return 0
    same_slot=2 if order['slot_id'] and rows[0]['slot_id']==order['slot_id'] else 0
    overlap=sum(len(set(row['zones'])&set(order['zones'])) for row in rows)
    return same_slot+overlap/len(rows)


@post('/picking/suggest')
def suggest(ctx):
    limit=Load.read(ctx)
    orders=ctx.data.get('orders')
    if orders:
        rows=[subtitle(source(ctx,key)) for key in orders]
    else:
        rows=pending(ctx)['items']
    waves=[]
    rejected=[]
    depot=layout.site_of(ctx)
    for row in rows:
        if row['warehouses']!=[depot]:
            rejected.append({'id':row['id'],'reason':'需跨仓交接'})
            continue
        possibilities=[wave for wave in waves if limit.accepts(wave,row)]
        if possibilities:
            wave=max(possibilities,key=lambda g:pack_group(g['orders'],row))
        else:
            wave={'grams':0,'lines':0,'orders':[],'delivery':row['delivery'],'warehouse_id':depot}
            if not limit.accepts(wave,row):
                rejected.append({'id':row['id'],'reason':'需大件组承接'})
                continue
            waves.append(wave)
        wave['grams']+=row['weight_grams']
        wave['lines']+=row['detail_count']
        wave['orders'].append(row)
    for wave in waves:
        wave['ids']=[r['id'] for r in wave['orders']]
    return {'groups':waves,'rejected':rejected,'count':len(rows)}


class PickPlan:
    def __init__(self,ctx):
        self.ctx=ctx
        self.wh=layout.site_of(ctx)
        self.inputs={}
        self.orders=[]
        self.merchandise={}
        self.lot_records={}
        self.shelves={}
        self.days=int(ctx.data.get('keep_days',0))
        self.travel=int(ctx.data.get('journey',0))
        self.route=ctx.data.get('mode','fefo')
        self.shipments=[]
        self.pick=[]
        self.missing=[]

    def read(self):
        orders,=self.ctx.fields('orders')
        for key in orders:
            doc=source(self.ctx,key)
            if doc['store_id']!=self.ctx.store_id:
                raise BusinessError('请在接单门店下发波次')
            lines=[]
            for line in doc['lines']:
                if line['warehouse_id']!=self.wh:
                    raise BusinessError('多仓订单请采用分仓单独备货')
                code=line['sku']
                if code not in self.inputs:
                    self.inputs[code]=candidates(self.ctx,self.wh,code)
                self.merchandise[code]=line
                lines.append({'sku':code,'need':line['qty_milli']})
            self.orders.append({
                'ref':key,'lines':lines,'as_of':self.ctx.today,'journey':self.travel,
                'keep_days':self.days,'rule':self.route,'entire':True
            })
            self.shipments.append(doc)

    def lot(self,sku,row):
        key=(sku,row['bin'],row['batch'])
        if key not in self.lot_records:
            lot=self.ctx.one(
                """SELECT id,expires FROM wh.lot WHERE warehouse_id=? AND sku=?
                   AND bin=? AND COALESCE(batch,id)=? AND status='available'
                   ORDER BY received_at LIMIT 1""",(self.wh,*key),missing='无法定位库存批号')
            self.lot_records[key]=lot
        return self.lot_records[key]

    def assign(self,document,row,choice):
        lot=self.lot(row['sku'],choice)
        n=choice['picked']
        grams=(row['weight_grams']*n+row['qty_milli']//2)//row['qty_milli']
        self.pick.append({
            'order_id':document['id'],'position':row['position'],'storage':row['storage'],
            'section':choice['section'],'bin':choice['bin'],'route':choice['route'],'sku':row['sku'],
            'name':row['name'],'unit':row['unit'],'batch':choice['batch'],'expires':lot['expires'],
            'lot':lot['id'],'quantity':n,'mass':grams,'memo':row.get('notes')
        })

    def compute(self):
        self.read()
        plan=dispatch_wave(self.inputs,self.orders)
        for doc,shipment in zip(self.shipments,plan['shipments']):
            for source_line,issue in zip(doc['lines'],shipment['lines']):
                if not issue['complete']:
                    self.missing.append({
                        'order_id':doc['id'],'sku':source_line['sku'],'name':source_line['name'],
                        'need':source_line['qty_milli'],'missing':issue['shortage'],
                        'expired':issue['expired'],'blocked':issue['blocked']
                    })
                elif shipment['status']=='allocated':
                    for assignment in issue['pick_list']:
                        self.assign(doc,source_line,assignment)
        self.pick.sort(key=lambda p:(p['route'],p['sku'],p['batch'],p['order_id']))
        return {
            'warehouse_id':self.wh,'orders':[subtitle(doc) for doc in self.shipments],
            'stops':plan['stops'],'missing':self.missing,'lines':self.pick,
            'quantity':sum(r['quantity'] for r in self.pick),'grams':sum(r['mass'] for r in self.pick),
            'eligible':plan['dispatched'],'pending':plan['held'],'complete':not self.missing,
            'sections':sorted({row['section'] for row in self.pick})
        }


@post('/picking/plan')
def preview(ctx):
    return PickPlan(ctx).compute()
