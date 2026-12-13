"""线上订单的本地会计副本。区域中心保留订单，商品的收发仍以各仓流水为准。"""

from datetime import datetime
import json
from infrastructure.runtime import BusinessError, encode
from infrastructure.transport import get
from services.stock import book, reservations
from services.orders import history
from services.retail import trade
from services.finance import journal
from services.membership import wallet
from services.marketing import posting
from services.replication import station


def log(ctx,key,action,*,state='ok',before=None,after=None,ref=None,amount=None,note=None):
    ctx.db.execute(
        '''INSERT INTO web_activity(order_id,store_id,kind,recorded,caller,state,change_from,
           change_to,reference,amount,remarks) VALUES(?,?,?,?,?,?,?,?,?,?,?)''',
        (key,ctx.store_id,action,ctx.now,ctx.data.get('operator','线上营业员'),state,
         before,after,ref,amount,note))


def remember(ctx, order, offer):
    value = sum((r['qty_milli']*r['cost']+500)//1000 for r in offer['lines'])
    key = order['id']
    ctx.db.execute(
        '''INSERT INTO remote_order(id,store_id,warehouse_id,region,stage,version,issued,changed,
           due_at,warehouse_state,channel,member_id,operator,shipping,earned,cost,settlement,contact,details)
           VALUES(?,?,?,?,?,?,?,?,?,'reserved',?,?,?,?,?,?,?,?,?)''',
        (key,order['store_id'],order['warehouse_id'],ctx.store['region'],order['status'],order['revision'],
         order['created_at'],ctx.now,order['deadline'],order['channel'],order['member_id'],
         order['operator'],order['shipping'],offer.get('earned',0),value,order['net'],order['phone'],encode(order)))
    ctx.db.executemany(
        '''INSERT INTO remote_item(order_id,position,warehouse_id,sku,qty_milli,reservation,updated_at)
           VALUES(?,?,?,?,?,?,?)''',
        ((key,row['position'],row['warehouse_id'],row['sku'],row['qty_milli'],row['reservation'],ctx.now)
         for row in order['lines']))
    log(ctx,key,'submit',after=order['status'],amount=order['net'])


def local(ctx,key):
    return ctx.one('SELECT * FROM remote_order WHERE id=?',(key,),missing='该订单尚未进入网点账簿')


def lines(ctx,key):
    return ctx.rows('SELECT * FROM remote_item WHERE order_id=? ORDER BY position',(key,))


def mark(ctx,doc):
    key=doc['id']
    ctx.db.execute(
        '''UPDATE remote_order SET stage=?,version=?,changed=?,details=?
           WHERE id=?''',(doc['status'],doc['revision'],ctx.now,encode(doc),key))


def receive_money(ctx,order):
    wallet.charge(ctx,order.get('member_id'),order['payments'],order['id'])
    method = order['payments'][0]['method']
    ctx.db.execute('UPDATE remote_order SET cash_account=? WHERE id=?',(method,order['id']))


def stage(ctx,order):
    key=order['id']
    ctx.db.execute('UPDATE remote_item SET picked=qty_milli,updated_at=? WHERE order_id=?',(ctx.now,key))
    ctx.db.execute("UPDATE remote_order SET warehouse_state='picking' WHERE id=?",(key,))


def send(ctx,order):
    key=order['id']
    for row in lines(ctx,key):
        movement=reservations.draw(ctx,row['reservation'],kind='online',reference=key)
        ctx.db.execute(
            '''UPDATE remote_item SET posted=?,movement=?,updated_at=?
               WHERE order_id=? AND position=?''',
            (row['qty_milli'],movement['movement_id'],ctx.now,key,row['position']))
    ctx.db.execute("UPDATE remote_order SET warehouse_state='posted' WHERE id=?",(key,))
    if order['delivery']=='pickup':
        return
    ref=ctx.serial('DN')
    ctx.db.execute(
        '''INSERT INTO delivery_note(id,origin,destination,order_id,tracking,warehouse_id,issued,
           issued_by,currency,channel,recipient,receiver_phone,address,weight_grams,fee)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
        (ref,order['store_id'],order.get('district'),key,order['tracking'],order['warehouse_id'],
         ctx.now,ctx.data.get('operator','网店拣货'),order['currency'],order['channel'],order['recipient'],
         order['phone'],order['address'],order['weight_grams'],order['shipping']))
    from services.delivery import waybills
    waybills.register(ctx,ref,order)
    log(ctx,key,'waybill',ref=ref,amount=order['shipping'])


def cancel(ctx,order):
    key=order['id']
    reservations.release_for(ctx,key)
    ctx.db.execute("UPDATE remote_order SET warehouse_state='released' WHERE id=?",(key,))
    refunds=[dict(row,amount=-row['amount']) for row in order['payments'] if row['action']=='cancel']
    wallet.credit(ctx,order.get('member_id'),refunds,key)


def as_ticket(ctx,doc):
    local_copy=local(ctx,doc['id'])
    payments=[row for row in doc['payments'] if row['action']=='sale']
    rows=[dict(row,discount_bp=row.get('discount_bp',0),ex_tax=row['net']-row['tax'])
          for row in doc['lines']]
    fee=doc['shipping']
    if fee:
        rows.append({
            'position':len(rows)+1,'sku':'SRV-FREIGHT','barcode':None,'name':'配送服务费',
            'unit':'次','qty_milli':1000,'price':fee,'cost':0,'tax_bp':0,
            'discount_bp':0,'gross':fee,'discount':0,'net':fee,'tax':0,'ex_tax':fee,
        })
    return {
        'id':doc['id'],'store_id':doc['store_id'],'shift_id':None,
        'operator':doc.get('operator','商城'),'status':'paid','source':'online',
        'created_at':doc['completed_at'],'business_date':ctx.today,'currency':doc['currency'],
        'member_id':doc.get('member_id'),'coupon':doc.get('coupon'),'gross':doc['gross']+fee,
        'discount':doc['discount'],'net':doc['net'],'tax':doc['tax'],'ex_tax':doc['net']-doc['tax'],
        'points_used':doc.get('points_used',0),'earned':local_copy['earned'],
        'offers':doc.get('offers') or [],'change':0,'payments':payments,'lines':rows,'refunded':0,
    }


def settle(ctx,doc):
    ticket=as_ticket(ctx,doc)
    key=ticket['id']
    trade.write_receipt(ctx,ticket)
    ctx.db.execute("UPDATE ticket SET source='online' WHERE id=?",(key,))
    journal.sale(ctx,ticket)
    rewards={**ticket,'payments':[]}
    posting.post(ctx,rewards)
    station.publish(ctx,'sale',key,ticket)
    history.record(ctx,key,'payment',value=doc['net'],description='商城订单交付确认',
                   operator=doc['operator'])
    ctx.db.execute("UPDATE remote_order SET invoice=? WHERE id=?",(key,key))
    ctx.db.execute(
        "UPDATE delivery_note SET status='received',settled=? WHERE order_id=?",(ctx.now,key))
    return key


ACTIONS = {
    'pay':receive_money,'pick':stage,'ship':send,'cancel':cancel,'complete':settle
}


def apply(ctx,order,action):
    key=order['id']
    previous=local(ctx,key)
    value=ACTIONS[action](ctx,order)
    mark(ctx,order)
    log(ctx,key,action,before=previous['stage'],after=order['status'],ref=value,amount=order['net'])


@get('/online/register')
def recorded(ctx):
    sql='SELECT * FROM remote_order WHERE store_id=?'
    params=[ctx.store_id]
    for key in ('stage','warehouse_id','warehouse_state','invoice','channel','member_id'):
        if ctx.data.get(key):
            sql+=' AND '+key+'=?'
            params.append(ctx.data[key])
    if ctx.data.get('q'):
        sql+=' AND (id LIKE ? OR contact LIKE ?)'
        params.extend(['%'+ctx.data['q']+'%']*2)
    def enrich(row):
        row.pop('details')
        return row
    return ctx.page(sql,params,order='issued DESC,id DESC',convert=enrich)


@get('/online/register/<key>')
def detail(ctx,key):
    row=local(ctx,key)
    row['details']=json.loads(row['details'])
    row['lines']=lines(ctx,key)
    row['activities']=ctx.rows('SELECT * FROM web_activity WHERE order_id=? ORDER BY seq',(key,))
    row['deliveries']=ctx.rows('SELECT * FROM delivery_note WHERE order_id=? ORDER BY issued',(key,))
    return row
