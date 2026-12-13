"""补货口径。公共参数逐层继承，各店可以为指定商品单独发布。"""

import contextlib
from datetime import date
import json

from foundation.forecast import Policy
from infrastructure.runtime import BusinessError, open_database, install
from infrastructure.transport import get, post
from services.stock.layout import site_of
from services.reporting.period import date_of


METHODS = {'daily':'日均','weekday':'星期权重','level_trend':'水平趋势','intermittent':'间歇需求'}
NOTICE = {
    'missing':'闭店或盘点','outage':'中断供应','campaign':'促销季','correction':'校正销量',
    'holiday':'节庆开店','normal':'营业核准'
}
FIELDS = (
    'method','history_days','lead_days','review_days','trend_bp','safety_bp','season_bp',
    'face_milli','pack_milli','minimum_milli','maximum_milli','use_store_count'
)
EXCEPTIONS = ('open_minutes','normal_minutes','stockout_minutes','lost_milli','event_bp','adjust_milli')
DEFAULT = {
    'method':'weekday','history_days':28,'lead_days':3,'review_days':7,'trend_bp':3000,
    'safety_bp':9000,'season_bp':10000,'minimum_milli':0,'maximum_milli':0,'use_store_count':False
}


def user(ctx):
    return ctx.data.get('operator','商品计划岗')


def setup(site):
    with contextlib.closing(open_database(site.master)) as db:
        install(db,'planning.sql')


def decode(data):
    values = {}
    for name in FIELDS:
        if name not in data or data[name] is None or data[name]=='':
            continue
        if name=='method':
            if data[name] not in METHODS:
                raise BusinessError('未登记该需求预测口径')
            values[name] = data[name]
        else:
            values[name] = int(data[name])
    return values


def requested(ctx, key):
    return ctx.one('SELECT * FROM plan_rule WHERE id=?',(key,),missing='未登记此订货口径')


def include(row, item, wh, as_of):
    for field, value in (
        ('warehouse_id',wh),('category',item['category']),('sku',item['sku']),
        ('supplier_id',item['supplier'])
    ):
        if row.get(field) and row[field]!=value:
            return False
    return row['status']=='active' and row['starts']<=as_of and (not row['ends'] or row['ends']>=as_of)


def precedence(record):
    return (
        int(bool(record['sku'])),int(bool(record['category'])),int(bool(record['warehouse_id'])),
        int(bool(record['supplier_id'])),record['starts'],record['issued_at']
    )


def active(ctx, warehouse, on):
    return sorted(ctx.rows(
        """SELECT * FROM plan_rule WHERE status='active' AND starts<=?
           AND (ends IS NULL OR ends>=?) AND (warehouse_id=? OR warehouse_id IS NULL)""",
        (on,on,warehouse)),key=precedence)


def effective(records, item, warehouse, as_of, options):
    active_rule = {
        **DEFAULT,'pack_milli':item['sale_pack']*1000,'face_milli':item['reorder_milli'],
        'lead_days':item.get('lead_days') or DEFAULT['lead_days']
    }
    applied = []
    for entry in records:
        if include(entry,item,warehouse,as_of):
            changes = decode(entry)
            active_rule.update(changes)
            applied.append({'id':entry['id'],'title':entry['title'],'changes':changes})
    active_rule.update(decode(options))
    return active_rule,applied


@get('/planning/methods')
def methods(ctx):
    return {'methods':METHODS,'notice':NOTICE,'defaults':DEFAULT,'fields':list(FIELDS)}


@get('/planning/rules')
def index(ctx):
    sql = 'SELECT * FROM plan_rule WHERE 1'
    args = []
    for field in ('warehouse_id','sku','supplier_id','category','status','method'):
        if ctx.data.get(field):
            sql += ' AND '+field+'=?'
            args.append(ctx.data[field])
    return ctx.page(sql,args,order='starts DESC,issued_at DESC')


@post('/planning/rules')
def publish(ctx):
    title, = ctx.fields('title')
    starts = date_of(ctx.data.get('starts') or ctx.today)
    ends = date_of(ctx.data['ends']) if ctx.data.get('ends') else None
    if ends and ends<starts:
        raise BusinessError('适用起止日期有误')
    params = decode(ctx.data)
    warehouse = site_of(ctx) if ctx.data.get('scope')!='group' else None
    key = ctx.serial('SR')
    record = {
        'id':key,'title':title,'warehouse_id':warehouse,'category':ctx.data.get('category'),
        'sku':ctx.data.get('sku'),'supplier_id':ctx.data.get('supplier_id'),
        'starts':starts.isoformat(),'ends':ends and ends.isoformat(),
        'issued_at':ctx.now,'issued_by':user(ctx),'status':ctx.data.get('status','active'),
        'supersedes':ctx.data.get('supersedes'),'comment':ctx.data.get('comment'),**params
    }
    names = ','.join(record)
    ctx.db.execute('INSERT INTO plan_rule('+names+') VALUES ('+','.join(':'+k for k in record)+')',record)
    if record['supersedes']:
        previous = requested(ctx,record['supersedes'])
        ctx.db.execute("UPDATE plan_rule SET status='replaced' WHERE id=?",(previous['id'],))
    return requested(ctx,key)


@post('/planning/rules/<key>/status')
def change(ctx, key):
    next_state, = ctx.fields('status')
    requested(ctx,key)
    if next_state not in ('active','suspended','withdrawn'):
        raise BusinessError('口径状态可选在用、暂停或撤回')
    ctx.db.execute('UPDATE plan_rule SET status=? WHERE id=?',(next_state,key))
    return requested(ctx,key)

def read_notice(ctx, key):
    return ctx.one('SELECT * FROM demand_notice WHERE id=?',(key,),missing='未找到营业情况记录')


def register(ctx, row):
    stamp = date_of(row['date']).isoformat()
    kind = row['kind']
    if kind not in NOTICE:
        raise BusinessError('请先选择营业情况')
    key = ctx.serial('SD')
    raw = {k:int(row[k]) for k in EXCEPTIONS if row.get(k) is not None}
    if kind=='missing':
        raw.setdefault('open_minutes',0)
    fields = {
        'id':key,'warehouse_id':site_of(ctx,row.get('warehouse_id')),'sku':row.get('sku'),
        'category':row.get('category'),'store_id':row.get('outlet'),'date':stamp,'kind':kind,
        'notes':row.get('notes'),'state':'posted','updated':ctx.now,'clerk':user(ctx),**raw
    }
    sql = 'INSERT INTO demand_notice('+','.join(fields)+') VALUES('+','.join(':'+k for k in fields)+')'
    ctx.db.execute(sql,fields)
    return read_notice(ctx,key)


@post('/planning/notices')
def notice(ctx):
    if ctx.data.get('entries'):
        return [register(ctx,r) for r in ctx.data['entries']]
    ctx.fields('date','kind')
    return register(ctx,ctx.data)


@get('/planning/notices')
def journal(ctx):
    query = 'SELECT * FROM demand_notice WHERE warehouse_id=?'
    args = [site_of(ctx)]
    for field in ('category','sku','state','kind','date'):
        if ctx.data.get(field):
            query += ' AND '+field+'=?'
            args.append(ctx.data[field])
    if ctx.data.get('outlet'):
        query += ' AND store_id=?'
        args.append(ctx.data['outlet'])
    return ctx.page(query,args,order='date DESC,updated DESC')


@post('/planning/notices/<key>/void')
def void(ctx, key):
    read_notice(ctx,key)
    ctx.db.execute(
        "UPDATE demand_notice SET state='void',updated=?,clerk=? WHERE id=?",(ctx.now,user(ctx),key))
    return read_notice(ctx,key)


def exceptions(ctx, warehouse, first, last):
    return ctx.rows(
        """SELECT * FROM demand_notice WHERE warehouse_id=? AND state='posted'
              AND date BETWEEN ? AND ? ORDER BY updated""",(warehouse,first,last))


def trading_day(records, item, day, actual):
    fields = {
        'sold':actual,'normal_minutes':900,'open_minutes':900,
        'stockout_minutes':0,'lost':0,'event_bp':10000
    }
    references = []
    for entry in records:
        if entry['date']!=day:
            continue
        if entry['category'] and entry['category']!=item['category']:
            continue
        if entry['sku'] and entry['sku']!=item['sku']:
            continue
        for name in ('open_minutes','normal_minutes','event_bp'):
            if entry[name] is not None:
                fields[name] = entry[name]
        fields['stockout_minutes'] += entry['stockout_minutes'] or 0
        fields['lost'] += entry['lost_milli'] or 0
        fields['sold'] = max(0,fields['sold']+(entry['adjust_milli'] or 0))
        references.append(entry['id'])
    return fields,references
