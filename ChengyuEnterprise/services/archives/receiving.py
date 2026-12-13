"""由供销交接册复原已领完的历史批次，开账日在库批号继续沿用盘点签收单。"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from zoneinfo import ZoneInfo

from .books import Bookkeeper
from .calendar import DAY, Workday


@dataclass(slots=True)
class Load:
    item: object
    received: date
    turns: list = field(default_factory=list)
    returns: list = field(default_factory=list)
    units: int = 0

    def sell(self, sale, pos, line):
        self.units += line.qty
        self.turns.append((sale.moment,'sale',sale.ref,sale.operator,line.qty,'M'+sale.ref+'-%02d'%pos))

    def reverse(self, credit):
        self.returns.append(credit)
        self.turns.append((credit.moment,'return',credit.ref,credit.operator,credit.quantity,'M'+credit.ref))
        self.turns.append((credit.moment,'waste','Q'+credit.ref,'品控组',credit.quantity,'W'+credit.ref))


class WarehouseDaybook:
    def __init__(self, db, first, last, shop, archive_end, directory, book):
        self.warehouse = shop['warehouse_id']
        self.shop = shop
        self.book = book
        self.first = first
        self.last = last
        self.archive_end = archive_end
        self.bins = dict(db.execute('SELECT sku,bin FROM wh.balance WHERE warehouse_id=?',(self.warehouse,)))
        self.suppliers = directory.suppliers
        self.arrivals = defaultdict(dict)
        self.title = '供应专员'
        self.receiving = '仓库验收'
        self.sku_bins = {}

    def shelf(self, item, day):
        days = min(31,max(1,(item.shelf_days or 365)-1))
        date_key = day[:10],days
        if date_key not in self.sku_bins:
            block = (int(day[8:10])-self.first.day)//days
            self.sku_bins[date_key] = self.first+timedelta(days=block*days)
        received = self.sku_bins[date_key]
        group = self.arrivals[received,item.vendor]
        if item.sku not in group:
            group[item.sku] = Load(item,received)
        return group[item.sku]

    def sell(self, ticket):
        for position,line in enumerate(ticket.lines,1):
            self.shelf(line.item,ticket.business_date).sell(ticket,position,line)

    def reverse(self, credit):
        self.shelf(credit.line.item,credit.day).reverse(credit)

    def note(self, pages, number, vendor, due, delivery, order_stamp, terms, amount, supplier):
        po,ref = 'PO'+number,'GR'+number
        pages.append(
            'purchase',
            'id warehouse_id supplier_id supplier_name status created_at expected delivered_at operator '
            'total freight discount received_cost ref currency terms',
            (po,self.warehouse,vendor,supplier,'received',order_stamp,due,delivery,self.title,
             amount,0,0,amount,self.book,self.shop['currency'],terms))
        carrier = ('临江供应链','东合集配','白鹭运输','岛桥物流')[int(vendor[1:])%4]
        pages.append(
            'goods_note',
            'id purchase_id warehouse_id supplier_id operator created_at carrier waybill accepted_cost rejected_cost ref',
            (ref,po,self.warehouse,vendor,self.receiving,delivery,carrier,'F'+number,amount,0,self.book))
        return po,ref

    def serial(self, received, vendor):
        return self.warehouse+'-'+received.strftime('%y%m%d')+'-'+vendor[1:]

    def receive(self, pages, clerk, received, vendor, shipments):
        account = self.suppliers[vendor]
        lead = account['lead_days']
        run = int(vendor[1:])+received.month+received.year
        # 月初陈列的第一车由夜间班接收，签收日用实际入仓日。
        number = self.serial(received,vendor)
        overnight = received==self.first and run%4!=0
        if overnight:
            received -= DAY
        due = received
        if run%11==3:
            due -= min(2,lead)*DAY
        elif run%13==1:
            due += DAY
        order_day = due-lead*DAY
        term = account['terms']
        ordered = Workday(self.shop,order_day).local(5*60)
        signed_at = (22*60+15+run%86) if overnight else (6*60+10+run%35)
        submitted = Workday(self.shop,received).local(signed_at)
        due_date = received+term*DAY
        settlement = Workday(self.shop,due_date).local(15*60) if due_date<=self.archive_end else ''
        amounts = [(line.units*line.item.cost+500)//1000 for line in shipments]
        total = sum(amounts)
        po,ref = self.note(pages,number,vendor,due.isoformat(),submitted,ordered,term,total,account['name'])
        clerk.delivery(ref,total,vendor,submitted,settlement)
        for pos, (line,cost) in enumerate(zip(shipments,amounts),1):
            item = line.item
            mark = number+'-'+str(pos).zfill(3)
            batch = 'C'+mark
            purchase_movement = 'G'+mark
            expires = None
            if item.shelf_days:
                expires = (received+item.shelf_days*DAY).isoformat()
            pages.append(
                'purchase_line','purchase_id position sku qty_milli received_milli cost total expected',
                (po,pos,item.sku,line.units,line.units,item.cost,cost,due.isoformat()))
            pages.append(
                'goods_line',
                'note_id position po_index sku qty_milli rejected_milli batch expires condition amount movement_id',
                (ref,pos,pos,item.sku,line.units,0,batch,expires,'available',cost,purchase_movement))
            self.movements(pages,ref,submitted,line,batch,expires,purchase_movement)

    def movements(self, pages, ref, stamp, stock, batch, expires, first):
        item = stock.item
        slot = self.bins[item.sku]
        lot = 'L'+batch
        self.lot(pages,stamp,item,stock.units,ref,lot,batch,expires,slot)
        balance = stock.units
        self.post(pages,first,item,'receive',stock.units,balance,ref,batch,stamp,self.receiving,lot,slot,expires)
        for credit in stock.returns:
            self.lot(pages,credit.moment,item,credit.quantity,credit.ref,'Q'+credit.ref,
                     'QC'+credit.ref,expires,'Q01-01',grade='C')
        for when,action,reference,actor,units,move in sorted(stock.turns):
            if action=='sale':
                change = -units
                lot_no = lot
                location = slot
                mark = batch
            else:
                change = units if action=='return' else -units
                lot_no = 'Q'+reference if action=='return' else reference
                location = 'Q01-01'
                mark = 'QC'+lot_no[1:]
            balance += change
            self.post(pages,move,item,action,change,balance,reference,mark,when,actor,lot_no,location,expires)

    def lot(self, pages, stamp, item, units, receipt, key, batch, expires, slot, grade='A'):
        pages.append(
            'wh.lot',
            'id warehouse_id sku batch qty_milli start_milli bin expires status received_at receipt '
            'cost made supplier_id grade',
            (key,self.warehouse,item.sku,batch,0,units,slot,expires,'depleted',stamp,receipt,
             item.cost,stamp[:10],item.vendor,grade))

    def post(self,pages,move,item,action,change,balance,ref,batch,stamp,operator,lot,slot,expires):
        label = {'receive':'收货','sale':'销售','return':'退回待验','waste':'报损'}[action]
        pages.append(
            'wh.movement',
            'id warehouse_id sku kind delta_milli balance_milli cost ref batch reason operator created_at',
            (move,self.warehouse,item.sku,action,change,balance,item.cost,ref,batch,label,operator,stamp))
        pages.append(
            'wh.trace','movement_id position lot_id batch bin cost qty_milli expires',
            (move,1,lot,batch,slot,item.cost,abs(change),expires))

    def write(self, pages):
        clerk = Bookkeeper(pages,self.shop)
        for (on,code),load in sorted(self.arrivals.items()):
            self.receive(pages,clerk,on,code,list(load.values()))


def sign_opening(db, through):
    since = (date.fromisoformat(through)-89*DAY).isoformat()
    turnover = {(r['warehouse_id'],r['sku']):r['volume'] for r in db.execute(
        """SELECT warehouse_id,sku,-SUM(delta_milli) AS volume FROM wh.movement
           WHERE kind IN ('sale','online') AND created_at>=? AND created_at<?
           GROUP BY warehouse_id,sku""",(since,(date.fromisoformat(through)+DAY).isoformat()))}
    entries = db.execute(
        """SELECT l.id,l.warehouse_id,l.sku,l.batch,l.qty_milli,l.bin,l.expires,l.cost,
                  b.reorder_milli,l.received_at
           FROM wh.lot l JOIN wh.balance b ON b.warehouse_id=l.warehouse_id AND b.sku=l.sku
           WHERE l.receipt='OPENING' AND l.qty_milli>0""")
    movements = []
    traces = []
    counted = []
    lots = []
    for row in entries:
        count = row['qty_milli']
        sequence = int(row['sku'][1:])
        if sequence>20:
            sample = sequence+int(row['warehouse_id'][-1])*3
            weekly = (turnover.get((row['warehouse_id'],row['sku']),0)*7+89999)//90000
            threshold = max(1,weekly+int(sequence%5==0))
            quantity = threshold+1+((sequence*17+sample//6)%5)+weekly
            if sample%29==0:
                quantity = threshold-1
            count = quantity*1000
            counted.append((count,threshold*1000,row['warehouse_id'],row['sku']))
            lots.append((count,count,row['id']))
        ref = 'BL-'+row['warehouse_id']
        key = 'M'+row['id']
        if count:
            movements.append((
                key,row['warehouse_id'],row['sku'],'opening',count,count,row['cost'],ref,
                row['batch'],'联合盘点结转','资产清册岗',row['received_at']
            ))
            traces.append((key,1,row['id'],row['batch'],row['bin'],row['cost'],count,row['expires']))
    db.executemany(
        'UPDATE wh.balance SET on_hand_milli=?,reorder_milli=? WHERE warehouse_id=? AND sku=?',counted)
    db.executemany('UPDATE wh.lot SET start_milli=?,qty_milli=? WHERE id=?',lots)
    db.executemany(
        """INSERT INTO wh.movement(id,warehouse_id,sku,kind,delta_milli,balance_milli,cost,
           ref,batch,reason,operator,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",movements)
    db.executemany(
        'INSERT INTO wh.trace(movement_id,position,lot_id,batch,bin,cost,qty_milli,expires)'
        ' VALUES(?,?,?,?,?,?,?,?)',traces)
