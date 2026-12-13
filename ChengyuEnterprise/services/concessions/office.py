"""联营商户、汇款去向与往来变更日记。"""

from contextlib import closing
from dataclasses import asdict
import json

from infrastructure.runtime import open_database, install, encode, BusinessError
from infrastructure.transport import get, post
from resources import concourse


def setup(site):
    site.mall_db = site.directory / 'concourse.db'
    with closing(open_database(site.mall_db)) as db:
        db.execute('PRAGMA journal_mode=WAL')
        install(db,'concessions.sql')
        install(db,'settling.sql')
        with db:
            db.execute('BEGIN')
            concourse.network(db,site.stores)


def clerk(ctx):
    return ctx.data.get('operator') or '招商科'


def log(ctx, kind, key, action, label, *, lease=None, tenant=None, body=None):
    ctx.db.execute(
        '''INSERT INTO mall.mall_event(happened,store_id,kind,ref,lease,tenant,
           action,title,operator,values_json) VALUES(?,?,?,?,?,?,?,?,?,?)''',
        (ctx.now,ctx.store_id,kind,key,lease,tenant,action,label,clerk(ctx),
         encode(body) if body is not None else None))


@get('/mall/journal')
def journal(ctx):
    sql = 'SELECT * FROM mall.mall_event WHERE store_id=?'
    params = [ctx.store_id]
    for key in ('ref','tenant','kind','action','operator','lease'):
        if ctx.data.get(key):
            sql += ' AND '+key+'=?'
            params.append(ctx.data[key])
    if ctx.data.get('from'):
        sql += ' AND happened>=?'
        params.append(ctx.data['from'])
    if ctx.data.get('to'):
        sql += ' AND substr(happened,1,10)<=?'
        params.append(ctx.data['to'])

    def payload(row):
        row['body'] = json.loads(row.pop('values_json') or 'null')
        return row
    return ctx.page(sql,params,order='seq DESC',convert=payload)


def tenant(ctx, key):
    return ctx.one('SELECT * FROM mall.tenant WHERE id=?',(key,),missing='商户未登记')


def destination(ctx, key, currency, day=None):
    date = day or ctx.today
    return ctx.one(
        """SELECT * FROM mall.tenant_destination WHERE tenant=? AND currency=?
           AND state='valid' AND valid_from<=? AND (valid_to IS NULL OR valid_to>=?)
           ORDER BY valid_from DESC,signed DESC,id DESC LIMIT 1""",(key,currency,date,date))


def creditor(ctx, key, date=None):
    row = tenant(ctx,key)
    channels = {}
    for unit in ('CNY','JPY','USD'):
        record = destination(ctx,key,unit,date)
        if record:
            channels[unit] = record['reference']
    return {
        'seller':key,'title':row['name'],'short_name':row['alias'] or '',
        'channel':row['collector'],'office':row['address'] or '','contact':row['contact'] or '',
        'currency':row['base_currency'],'accounts':channels,'consolidation':row['group_code'] or '',
        'approved':row['status']=='active','stop_payments':bool(row['hold']),
        'first':row['opened'],'last':row['ended'] or '','payment_minimum':row['minimum'],
        'allow_pool':bool(row['combine'])
    }


@get('/mall/tenants')
def companies(ctx):
    query = '''SELECT t.*,
            (SELECT count(DISTINCT l.store_id) FROM mall.counter_right l
              WHERE l.tenant=t.id AND l.status='operating') AS shops,
            (SELECT count(*) FROM mall.counter_right l
              WHERE l.tenant=t.id AND l.status='operating') AS counters
            FROM mall.tenant t WHERE 1=1'''
    args = []
    for name in ('status','category','base_currency','group_code','collector','hold'):
        if ctx.data.get(name) is not None:
            query += ' AND t.'+name+'=?'
            args.append(ctx.data[name])
    if ctx.data.get('local'):
        query += ' AND t.id IN (SELECT tenant FROM mall.counter_right WHERE store_id=?)'
        args.append(ctx.store_id)
    if ctx.data.get('q'):
        query += """ AND (name LIKE ? OR alias LIKE ? OR id LIKE ? OR registration LIKE ?
                            OR contact LIKE ?)"""
        args.extend(['%'+ctx.data['q']+'%']*5)
    return ctx.page(query,args,order='t.alias,t.id')


@get('/mall/tenants/<key>')
def identity(ctx, key):
    page = tenant(ctx,key)
    page['destinations'] = ctx.rows(
        '''SELECT * FROM mall.tenant_destination WHERE tenant=?
           ORDER BY valid_from DESC,id DESC''',(key,))
    page['terms'] = creditor(ctx,key,ctx.data.get('as_of'))
    page['counters'] = ctx.rows(
        '''SELECT id,store_id,unit,external_code,trade_name,starts,ends,status,agreement
             FROM mall.counter_right WHERE tenant=? ORDER BY store_id,unit,starts''',(key,))
    return page


FIELDS = (
    'name','alias','registration','category','base_currency','group_code','province','postal',
    'address','legal_name','contact','phone','opened','ended','collector','minimum','combine'
)


@post('/mall/tenants')
def open_company(ctx):
    name,contact = ctx.fields('name','contact')
    key = ctx.data.get('id') or ctx.serial('MTN')
    data = {
        'base_currency':ctx.store['currency'],'opened':ctx.today,'collector':'bank',
        'minimum':0,'combine':1,'alias':name,'group_code':key,**ctx.data
    }
    ctx.db.execute(
        'INSERT INTO mall.tenant(id,'+','.join(FIELDS)+',status,hold,operator,changed) '
        'VALUES(?,'+','.join('?' for _ in FIELDS)+", 'active',0,?,?)",
        (key,*(data.get(k) for k in FIELDS),clerk(ctx),ctx.now))
    log(ctx,'tenant',key,'open',name+' 开户',tenant=key)
    return identity(ctx,key)


@post('/mall/tenants/<key>/amend')
def amend(ctx, key):
    current = tenant(ctx,key)
    selected = [k for k in (*FIELDS,'status','hold') if k in ctx.data]
    changes = {k:{'from':current[k],'to':ctx.data[k]} for k in selected if ctx.data[k]!=current[k]}
    if changes:
        clause = ','.join(k+'=?' for k in changes)
        ctx.db.execute(
            'UPDATE mall.tenant SET '+clause+',operator=?,changed=? WHERE id=?',
            (*(ctx.data[k] for k in changes),clerk(ctx),ctx.now,key))
        log(ctx,'tenant',key,'amend',ctx.data.get('memo') or '商户往来维护',
            tenant=key,body=changes)
    return identity(ctx,key)


@post('/mall/tenants/<key>/accounts')
def account(ctx, key):
    reference,channel = ctx.fields('reference','channel')
    info = tenant(ctx,key)
    code = ctx.serial('MRC')
    ctx.db.execute(
        '''INSERT INTO mall.tenant_destination(id,tenant,currency,channel,account_name,reference,
           bank,branch,valid_from,valid_to,state,applicant,applied,comment)
           VALUES(?,?,?,?,?,?,?,?,?,?,'review',?,?,?)''',
        (code,key,ctx.data.get('currency',info['base_currency']),channel,
         ctx.data.get('account_name',info['name']),reference,ctx.data.get('bank'),
         ctx.data.get('branch'),ctx.data.get('valid_from',ctx.today),ctx.data.get('valid_to'),
         clerk(ctx),ctx.now,ctx.data.get('memo')))
    log(ctx,'destination',code,'prepare','新收款指示',tenant=key)
    return account_details(ctx,code)


@get('/mall/accounts/<key>')
def account_details(ctx, key):
    return ctx.one(
        'SELECT * FROM mall.tenant_destination WHERE id=?',(key,),missing='未找到收款指示')


@post('/mall/accounts/<key>/review')
def approve(ctx, key):
    action, = ctx.fields('action')
    entry = account_details(ctx,key)
    if action=='approve':
        new = 'valid'
    elif action=='return':
        new = 'returned'
    elif action=='cancel':
        new = 'cancelled'
    else:
        raise BusinessError('请选择通过、退回或注销')
    ctx.db.execute(
        '''UPDATE mall.tenant_destination SET state=?,signer=?,signed=?,comment=?
           WHERE id=?''',(new,clerk(ctx),ctx.now,ctx.data.get('memo',entry['comment']),key))
    log(ctx,'destination',key,new,'审核收款指示',tenant=entry['tenant'])
    return account_details(ctx,key)
