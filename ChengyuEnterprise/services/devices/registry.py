"""门店终端档案。每台工作站有自己的外设配置与耗材台账。"""

from __future__ import annotations

import json
from datetime import datetime
from infrastructure.runtime import BusinessError, encode
from infrastructure.transport import get, post


DEVICES = {
    'printer': ('热敏小票机','CY-R80','USB001',{
        'width':42,'encoding':'utf-8','feed_mm':18,'line_mm':4,'copies':1,
        'cut':True,'logo':'澄屿商业','notify_drawer':True
    }),
    'scale': ('生鲜计价秤','H-15 Plus','COM3',{
        'rounding':1,'capacity':15000,'offset':0,'mode':'gross','tare_grams':0,
        'unit':'kg','idle_seconds':90
    }),
    'scanner': ('条码扫描器','CB-90','HID',{
        'prefix':'','suffix':'','repeat':'add','beep':True,'start':'trigger',
        'normalize':'upper'
    }),
    'terminal': ('综合收单终端','LQ-Pay S5','COM4',{
        'methods':['card','wallet'],'settle_hour':'22:00','merchant':'CYR',
        'auto_settle':False,'receipt':True,'network':'direct'
    })
}


def base_settings(store):
    return {
        'store_id':store['id'],'receipt_title':store['name'],
        'footer':'谢谢光临，退换货请保留此联','auto_print':False,
        'show_tax':True,'low_stock':True,'language':'zh-CN','sync_interval':5,
        'receipt_copies':1,'ticket_width':42,'open_drawer':True,
        'handover_mode':'operator','receipt_locale':store['region'],
        'receipt_phone':'','show_operator':True,'training':False,
    }


def register(db, store, now):
    store_id = store['id']
    for order,(kind,(name,model,port,options)) in enumerate(DEVICES.items(),1):
        device_id='%s-%s' % (store_id,kind.upper())
        serial='%s%03d-%04d' % (model.replace(' ','')[:5],store['accounting_no']%1000,order)
        db.execute(
            '''INSERT OR IGNORE INTO peripheral
               (id,store_id,name,kind,serial,model,port,status,revision,registered_at,updated_at,profile)
               VALUES(?,?,?,?,?,?,?,'ready',1,?,?,?)''',
            (device_id,store_id,name,kind,serial,model,port,now,now,encode(options)))
        if kind=='printer':
            db.execute(
                '''INSERT OR IGNORE INTO paper_roll(id,serial,installed,length_mm,left_mm,name)
                   VALUES(?,?,?,60000,60000,'白色80mm')''',(device_id+'-01',serial,now))
    db.execute(
        "INSERT OR IGNORE INTO device_setting(key,payload,updated_at) VALUES('counter',?,?)",
        (encode(base_settings(store)),now))


def readable(row):
    row['profile']=json.loads(row['profile'])
    return row


def device(ctx, selector, ready=False):
    item=ctx.one(
        '''SELECT * FROM till.peripheral WHERE id=? OR kind=?
           ORDER BY registered_at, id LIMIT 1''',(selector,selector),missing='未设置该设备')
    if ready and item['status']!='ready':
        raise BusinessError(item['name']+' 暂不可用',409)
    return readable(item)


def event(ctx, item, operation, result, ref=None, detail=None):
    key=ctx.serial('DL')
    ctx.db.execute(
        'INSERT INTO till.operation VALUES(?,?,?,?,?,?,?,?,?)',
        (key,item['id'],item['kind'],operation,result,ref,ctx.now,
         encode(detail) if detail is not None else None,ctx.data.get('operator','营业员')))
    return key


@get('/settings')
def settings(ctx):
    raw=ctx.value("SELECT payload FROM till.device_setting WHERE key='counter'")
    return {**base_settings(ctx.store),**json.loads(raw)}


@post('/settings')
def update_settings(ctx):
    current=settings(ctx)
    for name in base_settings(ctx.store):
        if name!='store_id' and name in ctx.data:
            current[name]=ctx.data[name]
    ctx.db.execute("UPDATE till.device_setting SET payload=?,updated_at=? WHERE key='counter'",
                   (encode(current),ctx.now))
    return current


@get('/devices')
def all_devices(ctx):
    return [readable(row) for row in ctx.rows('SELECT * FROM till.peripheral ORDER BY rowid')]


@post('/devices/<key>/status')
def change_state(ctx,key):
    state,=ctx.fields('status')
    current=device(ctx,key)
    if state not in ('ready','offline','paper_out','busy','maintenance'):
        raise BusinessError('请选择正确的设备状态')
    ctx.db.execute(
        'UPDATE till.peripheral SET status=?, updated_at=? WHERE id=?',
        (state,ctx.now,current['id']))
    event(ctx,current,'switch',state,detail={'from':current['status']})
    return device(ctx,key)


@post('/devices/<key>/configure')
def configure(ctx,key):
    current=device(ctx,key)
    profile=current['profile']
    values=ctx.data.get('profile',{})
    profile.update({k:values[k] for k in profile if k in values})
    changes={
        'name':ctx.data.get('name',current['name']),
        'port':ctx.data.get('port',current['port']),
        'model':ctx.data.get('model',current['model']),
        'profile':encode(profile),
        'updated_at':ctx.now,
        'id':current['id'],
    }
    ctx.db.execute(
        '''UPDATE till.peripheral SET name=:name,port=:port,model=:model,
           profile=:profile,revision=revision+1,updated_at=:updated_at WHERE id=:id''',changes)
    event(ctx,current,'settings','saved',detail=values)
    return device(ctx,key)


@post('/devices/<key>/replace')
def replace(ctx,key):
    model,serial,reason=ctx.fields('model','serial','reason')
    row=device(ctx,key)
    old=row['serial']
    ctx.db.execute(
        '''UPDATE till.peripheral SET serial=?,model=?,status='ready',
           registered_at=?,updated_at=?,revision=1 WHERE id=?''',
        (serial,model,ctx.now,ctx.now,row['id']))
    event(ctx,row,'replace','ok',detail={'old':old,'new':serial,'reason':reason})
    return device(ctx,key)


@get('/devices/log')
def operations(ctx):
    sql='SELECT * FROM till.operation WHERE 1=1'
    params=[]
    for name in ('device_id','kind','operation','result','operator','request_ref'):
        if ctx.data.get(name):
            sql+=' AND '+name+'=?'
            params.append(ctx.data[name])
    if ctx.data.get('date'):
        sql+=' AND happened LIKE ?'
        params.append(ctx.data['date']+'%')
    return ctx.page(sql,params,order='happened DESC,id DESC')


@get('/devices/summary')
def summary(ctx):
    items=all_devices(ctx)
    day=ctx.data.get('date',ctx.today)
    for row in items:
        data=ctx.rows(
            '''SELECT operation,result,COUNT(*) AS events,MAX(happened) AS last
               FROM till.operation WHERE device_id=? AND happened LIKE ?
               GROUP BY operation,result''',(row['id'],day+'%'))
        row['summary']=data
        row['count']=sum(d['events'] for d in data)
    return {'store_id':ctx.store_id,'date':day,'items':items}
