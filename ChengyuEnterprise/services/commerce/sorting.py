"""复核台按订单收箱，打印箱贴并交给店配或提货点。"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from infrastructure.runtime import BusinessError
from infrastructure.transport import get,post
from services.commerce import waves, picking, gateway
from services.commerce.waves import record, staff, require, ticket
from services.stock import book


def active(ctx,key):
    tote=ctx.one('SELECT * FROM wv_tote WHERE id=?',(key,),missing='未登记周转箱')
    if tote['state']!='open':
        raise BusinessError('周转箱已封签')
    return tote


def begin(ctx,header,order,storage,label=None):
    key=ctx.serial('BX')
    wave=header['id']
    current=ctx.value('SELECT COUNT(*) FROM wv_tote WHERE wave=? AND order_id=?',(wave,order['order_id']))
    prefix=order['lane']+'-'+storage
    label=label or f'{prefix}{current+1:02d}'
    if order['state'] not in ('open','checking'):
        raise BusinessError('该订单已离开复核台')
    ctx.db.execute(
        """INSERT INTO wv_tote(id,wave,order_id,label,storage,max_grams,tare,state,loaded_at,area)
           VALUES(?,?,?,?,?,?,?,'open',?,?)""",
        (key,wave,order['order_id'],label,storage,int(ctx.data.get('max_grams',header['capacity'])),
         int(ctx.data.get('tare',350)),ctx.now,order['lane']))
    ctx.db.execute("UPDATE wv_order SET state='checking' WHERE wave=? AND order_id=?",(wave,order['order_id']))
    record(ctx,wave,'tote',key,details={'lane':order['lane'],'order_id':order['order_id']})
    return active(ctx,key)


@post('/picking/waves/<key>/totes')
def start(ctx,key):
    wave=require(ctx,key,'active')
    ref,zone=ctx.fields('order_id','storage')
    return begin(ctx,wave,ticket(ctx,key,ref),zone,ctx.data.get('label'))


@get('/picking/totes/<ref>')
def detail(ctx,ref):
    tote=ctx.one('SELECT * FROM wv_tote WHERE id=?',(ref,),missing='周转箱不存在')
    rows=ctx.rows(
        '''SELECT s.*,p.sku,p.batch,p.expires,p.bin,p.memo,i.name,i.unit,i.barcode
           FROM wv_sorted s JOIN wv_pick p ON s.assignment=p.id JOIN item i ON p.sku=i.sku
           WHERE s.tote=? ORDER BY s.placed_at,p.position''',(ref,))
    tote['contents']=rows
    tote['units']=sum(row['quantity'] for row in rows)
    tote['net_grams']=sum(row['mass'] for row in rows)
    tote['expected']=tote['net_grams']+tote['tare']
    tote['free']=tote['max_grams']-tote['net_grams']
    return tote


def weight(row,n):
    return (row['mass']*n+row['quantity']//2)//row['quantity']


def place(ctx,tote,item,n):
    if item['order_id']!=tote['order_id']:
        raise BusinessError('亮灯货格与订单不符')
    if item['storage']!=tote['storage']:
        raise BusinessError('请用正确温层的周转箱')
    if n>item['picked']-item['sorted']:
        raise BusinessError('超出待分货数量')
    grams=weight(item,n)
    if grams>detail(ctx,tote['id'])['free']:
        raise BusinessError('本箱已满，请换箱')
    ctx.db.execute(
        """INSERT INTO wv_sorted(tote,assignment,operator,placed_at,quantity,mass)
           VALUES(?,?,?,?,?,?) ON CONFLICT(tote,assignment) DO UPDATE SET
           quantity=quantity+excluded.quantity,mass=mass+excluded.mass,placed_at=excluded.placed_at""",
        (tote['id'],item['id'],staff(ctx),ctx.now,n,grams))
    ctx.db.execute('UPDATE wv_pick SET sorted=sorted+?,updated=? WHERE id=?',(n,ctx.now,item['id']))
    record(ctx,tote['wave'],'in',tote['id'],n,{'line':item['id'],'sku':item['sku']})


@post('/picking/totes/<ref>/put')
def put(ctx,ref):
    tote=active(ctx,ref)
    ref_line,=ctx.fields('line')
    row=picking.assignment(ctx,tote['wave'],ref_line)
    qty=book.quantity(row,ctx.data.get('qty_milli',row['picked']-row['sorted']))
    place(ctx,tote,row,qty)
    return detail(ctx,ref)


@post('/picking/totes/<ref>/take')
def take(ctx,ref):
    tote=active(ctx,ref)
    line,=ctx.fields('line')
    item=picking.assignment(ctx,tote['wave'],line)
    content=ctx.one('SELECT * FROM wv_sorted WHERE tote=? AND assignment=?',(ref,line),missing='未装入该商品')
    n=book.quantity(item,ctx.data.get('qty_milli',content['quantity']))
    if n>content['quantity']:
        raise BusinessError('请核对本箱商品数量')
    if n==content['quantity']:
        ctx.db.execute('DELETE FROM wv_sorted WHERE tote=? AND assignment=?',(ref,line))
    else:
        ctx.db.execute(
            'UPDATE wv_sorted SET quantity=quantity-?,mass=mass-? WHERE tote=? AND assignment=?',
            (n,weight(item,n),ref,line))
    ctx.db.execute('UPDATE wv_pick SET sorted=sorted-?,updated=? WHERE id=?',(n,ctx.now,line))
    record(ctx,tote['wave'],'out',ref,-n,{'line':line,'sku':item['sku']})
    return detail(ctx,ref)


@post('/picking/waves/<key>/sort')
def sort(ctx,key):
    wave=require(ctx,key,'active')
    ref,=ctx.fields('order_id')
    order=ticket(ctx,key,ref)
    available=ctx.rows(
        "SELECT * FROM wv_tote WHERE wave=? AND order_id=? AND state='open'",(key,ref))
    open_by_zone={r['storage']:r for r in available}
    for row in waves.assignments(ctx,key,ref):
        remaining=row['to_sort']
        unit=1 if row['weighted'] else 1000
        zone=row['storage']
        while remaining>0:
            tote=open_by_zone.get(zone)
            if tote is None:
                tote=begin(ctx,wave,order,zone)
                open_by_zone[zone]=tote
            free=detail(ctx,tote['id'])['free']
            if weight(row,remaining)<=free:
                qty=remaining
            else:
                qty=(free*row['quantity']//row['mass'])//unit*unit
            if qty>0:
                place(ctx,tote,row,qty)
                remaining-=qty
            elif free==tote['max_grams']:
                raise BusinessError('最小包装超过周转箱承重，请换大件箱')
            if remaining:
                open_by_zone.pop(zone,None)
    return order_contents(ctx,key,ref)


@post('/picking/totes/<ref>/seal')
def seal(ctx,ref):
    active(ctx,ref)
    tote=detail(ctx,ref)
    if not tote['contents']:
        raise BusinessError('空箱不能封签')
    scale=int(ctx.data.get('weight',tote['expected']))
    difference=scale-tote['expected']
    tolerance=int(ctx.data.get('tolerance',30))
    if abs(difference)>tolerance and not ctx.data.get('note'):
        raise BusinessError('与清单差异 %d 克，请复称或登记差异原因'%difference)
    sign=ctx.data.get('seal') or ctx.serial('WX')
    ctx.db.execute(
        """UPDATE wv_tote SET state='sealed',scan_code=?,weight=?,staged_at=?,checker=? WHERE id=?""",
        (sign,scale,ctx.now,staff(ctx),ref))
    record(ctx,tote['wave'],'seal',ref,details={'weight':scale,'variance':difference,'note':ctx.data.get('note')})
    return detail(ctx,ref)


@post('/picking/totes/<ref>/reopen')
def reopen(ctx,ref):
    reason,=ctx.fields('reason')
    tote=detail(ctx,ref)
    if tote['state']!='sealed':
        raise BusinessError('请选择已封签的箱子')
    ctx.db.execute("UPDATE wv_tote SET state='open',scan_code=NULL,weight=NULL,checker=NULL WHERE id=?",(ref,))
    record(ctx,tote['wave'],'unseal',ref,details={'seal':tote['scan_code'],'reason':reason})
    return detail(ctx,ref)


@get('/picking/totes/<ref>/label')
def label(ctx,ref):
    row=detail(ctx,ref)
    order=ticket(ctx,row['wave'],row['order_id'])
    title='门店自提' if order['delivery']=='pickup' else '即时配送'
    header=[title+'  '+row['label'],row['wave']+' / '+order['lane'],row['order_id'],
            '顾客 '+order['recipient'],'箱签 '+(row.get('scan_code') or '待复核')]
    for line in row['contents']:
        header.append('%s  %g%s  %s'%(line['name'],line['quantity']/1000,line['unit'],line['batch']))
    header.extend(['净重 %s 克   毛重 %s 克'%(row['net_grams'],row.get('weight') or row['expected']),
                   '复核人 '+(row.get('checker') or '')])
    return {'id':row['id'],'text':'\n'.join(header)}


@get('/picking/waves/<key>/orders/<ref>')
def order_contents(ctx,key,ref):
    order=ticket(ctx,key,ref)
    lines=waves.assignments(ctx,key,ref)
    order['materials']=waves.summary(lines)
    order['totes']=[detail(ctx,row['id']) for row in ctx.rows(
        'SELECT id FROM wv_tote WHERE wave=? AND order_id=? ORDER BY id',(key,ref))]
    order['checks']={
        'full':all(row['sorted']==row['quantity'] for row in lines),
        'sealed':all(row['state']=='sealed' for row in order['totes']),
        'investigated':not ctx.value(
            "SELECT COUNT(*) FROM wv_short WHERE wave=? AND order_id=? AND state='open'",(key,ref)),
    }
    return order


@post('/picking/waves/<key>/orders/<ref>/check')
def check(ctx,key,ref):
    require(ctx,key,'active')
    order=order_contents(ctx,key,ref)
    if order['state']!='checking' or not all(order['checks'].values()):
        raise BusinessError('请完成分货、缺货处理及封箱再交接')
    ctx.db.execute(
        """UPDATE wv_order SET state='ready',checked_by=?,checked_at=?,cube=?
           WHERE wave=? AND order_id=?""",
        (staff(ctx),ctx.now,','.join(t['id'] for t in order['totes']),key,ref))
    record(ctx,key,'check',ref,len(order['totes']))
    return order_contents(ctx,key,ref)


@post('/picking/waves/<key>/orders/<ref>/send')
def send(ctx,key,ref):
    require(ctx,key,'active')
    order=ticket(ctx,key,ref)
    if order['state']!='ready':
        raise BusinessError('请先复核分货单')
    current=gateway.detail(ctx,ref)
    if current['status']=='paid':
        current=gateway.progress(ctx,ref,'pick')
    if current['status']!='picking':
        raise BusinessError('顾客订单已变更，请交主管处理')
    result=gateway.progress(ctx,ref,'ship')
    ctx.db.execute("UPDATE wv_order SET state='sent',released=? WHERE wave=? AND order_id=?",(ctx.now,key,ref))
    ctx.db.execute("UPDATE wv_tote SET state='sent',output=? WHERE wave=? AND order_id=?",
                   (result['tracking'],key,ref))
    record(ctx,key,'ship',ref,details={'tracking':result['tracking'],'packed':order['cube']})
    return result


@post('/picking/waves/<key>/close')
def close(ctx,key):
    require(ctx,key,'active','released')
    remaining=ctx.value(
        "SELECT COUNT(*) FROM wv_order WHERE wave=? AND state NOT IN ('sent','dropped')",(key,))
    if remaining:
        raise BusinessError('尚有订单未移交')
    ctx.db.execute(
        "UPDATE wv_batch SET state='closed',closed_by=?,finished_at=? WHERE id=?",(staff(ctx),ctx.now,key))
    record(ctx,key,'close')
    return waves.detail(ctx,key)
