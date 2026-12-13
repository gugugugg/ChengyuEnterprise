"""补货例会。货号建议、采购岗改量和主管批示保留在同一审议表。"""

import csv
from collections import Counter, defaultdict
from io import StringIO
import json

from infrastructure.runtime import BusinessError, encode
from infrastructure.transport import get, post
from services.stock import book
from services.purchasing import vendors
from services.reporting.period import date_of
from . import rules, demand


STAGES = {
    'draft':'待议','submitted':'待审','approved':'已签','issued':'已交采购',
    'partial':'部分发出','finished':'办结','cancelled':'撤回'
}
OPTIONS = (
    'warehouse_id','as_of','scope','category','supplier','sku','skus','brand','q','bin',
    'include_inactive','show',*rules.FIELDS
)


def document(ctx, key):
    return ctx.one('SELECT * FROM supply_plan WHERE id=?',(key,),missing='补货计划未登记')


def active(ctx, key, *stages):
    row = document(ctx,key)
    if row['stage'] not in stages:
        raise BusinessError('当前单据'+STAGES[row['stage']]+'，请核对处理进度',409)
    return row


def one(ctx, key, position):
    return ctx.one(
        'SELECT * FROM supply_plan_row WHERE plan_id=? AND position=?',(key,int(position)),missing='查无这笔计划')


def amend(ctx, key, event, old=None, new=None, position=None, note=None):
    ctx.db.execute(
        """INSERT INTO supply_action(plan_id,position,stamp,operator,action,note,previous,next)
           VALUES(?,?,?,?,?,?,?,?)""",
        (key,position,ctx.now,rules.user(ctx),event,note or ctx.data.get('reason'),
         encode(old) if old is not None else None,encode(new) if new is not None else None))


def read_line(row):
    row['amount'] = book.as_money(row['price'],row['planned_milli'])
    row['remaining_milli'] = row['planned_milli']-row['issued_milli']
    row['edited'] = bool(row['edited'])
    row['difference_milli'] = row['planned_milli']-row['suggested_milli']
    row['packs'] = row['planned_milli']/row['pack_milli'] if row['pack_milli'] else 0
    row['detail'] = json.loads(row['detail'])
    return row


def lines(ctx, key):
    return [read_line(r) for r in ctx.rows(
        'SELECT * FROM supply_plan_row WHERE plan_id=? ORDER BY position',(key,))]


def sum_rows(rows):
    scope = [r for r in rows if r['selection']=='include']
    qty = sum(r['planned_milli'] for r in scope)
    counted = sum(r['issued_milli'] for r in scope)
    purchase = [r for r in scope if r['source']=='purchase']
    transfers = [r for r in scope if r['source']=='transfer']
    return {
        'items':len(rows),'included':len(scope),'assigned':len(purchase),
        'adjusted':sum(1 for r in rows if r['edited']),
        'suggested_milli':sum(r['suggested_milli'] for r in rows),
        'quantity_milli':qty,'issued_milli':counted,'remainder_milli':qty-counted,
        'purchase':sum(r['amount'] for r in purchase),'transfer':sum(r['amount'] for r in transfers),
        'target':sum(r['need_milli'] for r in scope),
        'total':sum(r['amount'] for r in scope),'suppliers':len(set(r['supplier'] for r in purchase))
    }


def grouped(ctx, rows):
    choice = defaultdict(list)
    for row in rows:
        if row['selection']!='include':
            continue
        key = row['supplier'] if row['source']=='purchase' else row['from_warehouse']
        choice[row['source'],key].append(row)
    result = []
    for (kind,party),entries in choice.items():
        amounts = sum_rows(entries)
        if kind=='purchase':
            supplier = vendors.vendor(ctx,party)
            name = supplier['name']
            limit = supplier['freight_threshold']
            minimum = supplier['minimum_order']
        else:
            name = ctx.site.depots[party]['name']
            limit,minimum = 0,0
        result.append({
            'source':kind,'key':party,'name':name,'details':[r['position'] for r in entries],
            'short_by':max(0,minimum-amounts['total']),'freight_by':max(0,limit-amounts['total']),
            'expected':min(r['expected'] for r in entries),
            **amounts
        })
    return sorted(result,key=lambda r:(r['source'],-r['total']))


@get('/planning/reviews')
def reviews(ctx):
    sql = """SELECT p.*, (SELECT COUNT(*) FROM supply_plan_row r WHERE r.plan_id=p.id) AS items,
            (SELECT COUNT(*) FROM supply_plan_row r WHERE r.plan_id=p.id AND r.edited) AS edits
            FROM supply_plan p WHERE 1=1"""
    args = []
    for name in ('stage','author','category','supplier','as_of','warehouse_id'):
        if ctx.data.get(name):
            sql += ' AND p.'+name+'=?'
            args.append(ctx.data[name])
    if ctx.data.get('sku'):
        sql += ' AND p.id IN (SELECT plan_id FROM supply_plan_row WHERE sku=?)'
        args.append(ctx.data['sku'])
    if ctx.data.get('q'):
        sql += ' AND (p.name LIKE ? OR p.id LIKE ?)'
        args.extend(['%'+ctx.data['q']+'%']*2)
    return ctx.page(sql,args,order='p.created DESC,p.id DESC')


@get('/planning/reviews/<key>')
def detail(ctx, key):
    plan = document(ctx,key)
    plan['options'] = json.loads(plan['options'])
    plan['stage_name'] = STAGES[plan['stage']]
    plan['lines'] = lines(ctx,key)
    plan['totals'] = sum_rows(plan['lines'])
    plan['batches'] = grouped(ctx,plan['lines'])
    plan['movements'] = ctx.rows(
        'SELECT * FROM supply_release WHERE plan_id=? ORDER BY released_at',(key,))
    if plan['ceiling'] is not None:
        plan['remaining'] = plan['ceiling']-plan['totals']['purchase']
    return plan


def register(ctx, key, index, suggestion):
    doc = suggestion
    amount = doc['advice_milli']
    offer = vendors.lookup(ctx,doc['supplier'],doc['sku'],amount,doc['as_of'])
    price = offer['price'] if offer else doc['cost']
    selection = 'include' if amount>0 else 'ignore'
    ctx.db.execute(
        """INSERT INTO supply_plan_row(plan_id,position,sku,name,unit,category,current_milli,
               available_milli,incoming_milli,need_milli,closing_milli,coverage_days,
               suggested_milli,planned_milli,supplier,cost,price,pack_milli,expected,
               source,selection,detail)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'purchase',?,?)""",
        (key,index,doc['sku'],doc['name'],doc['unit'],doc['category'],doc['on_hand_milli'],
         doc['available_milli'],doc['on_order_milli'],doc['need_milli'],doc['closing_milli'],
         doc['due_days'],amount,amount,doc['supplier'],doc['cost'],price,
         doc['policy']['pack_milli'],doc['delivery'],selection,encode(doc)))


def write_items(ctx, model, key, keep_all):
    suggestions = model.prepare(keep_all)
    if not suggestions:
        raise BusinessError('本次范围内没有需要补货的货号，可把未达补货量的项目一起列出')
    for position,proposal in enumerate(suggestions,1):
        register(ctx,key,position,proposal)
    return len(suggestions)


@post('/planning/reviews')
def create(ctx):
    model = demand.Demand(ctx,ctx.data)
    key = ctx.serial('PL')
    params = {k:ctx.data[k] for k in OPTIONS if k in ctx.data}
    params.update(warehouse_id=model.warehouse,as_of=model.date.isoformat())
    title = ctx.data.get('name') or model.date.isoformat()+' 商品补足'
    ctx.db.execute(
        """INSERT INTO supply_plan(id,warehouse_id,as_of,name,currency,stage,category,
               supplier,ceiling,author,created,updated,options)
           VALUES(?,?,?,?,?,'draft',?,?,?,?,?,?,?)""",
        (key,model.warehouse,model.date.isoformat(),title,model.money,ctx.data.get('category'),
         ctx.data.get('supplier'),ctx.data.get('ceiling'),rules.user(ctx),ctx.now,ctx.now,encode(params)))
    count = write_items(ctx,model,key,params.get('show')=='all')
    amend(ctx,key,'open',new={'rows':count,'options':params})
    return detail(ctx,key)


@get('/planning/reviews/<key>/log')
def log(ctx, key):
    document(ctx,key)
    query = 'SELECT * FROM supply_action WHERE plan_id=?'
    values = [key]
    if ctx.data.get('position'):
        query += ' AND position=?'
        values.append(int(ctx.data['position']))
    history = ctx.rows(query+' ORDER BY seq',values)
    for row in history:
        for name in ('previous','next'):
            if row[name]:
                row[name] = json.loads(row[name])
    return history


@get('/planning/reviews/<key>/lines/<position>')
def decision(ctx, key, position):
    plan = document(ctx,key)
    row = read_line(one(ctx,key,position))
    rule = json.loads(plan['options'])
    model = demand.Demand(ctx,{**rule,'sku':row['sku']})
    row['current'] = model.estimate(row['sku'],True)
    row['stock_change_milli'] = row['current']['available_milli']-row['available_milli']
    row['suggestion_change_milli'] = row['current']['advice_milli']-row['suggested_milli']
    return row

def purchase_terms(ctx, plan, row, edit):
    supplier = edit.get('supplier',row['supplier'])
    company = vendors.vendor(ctx,supplier)
    units = edit.get('planned_milli',row['planned_milli'])
    agreement = vendors.lookup(ctx,supplier,row['sku'],int(units),plan['as_of'])
    if 'price' in edit:
        price = int(edit['price'])
    elif company['id']!=row['supplier']:
        price = agreement['price'] if agreement else row['cost']
    else:
        price = row['price']
    return supplier,price


def revise(ctx, plan, edit):
    key = plan['id']
    row = one(ctx,key,edit['position'])
    units = int(edit.get('planned_milli',row['planned_milli']))
    action = edit.get('source',row['source'])
    source = edit.get('from_warehouse',row['from_warehouse'])
    included = edit.get('selection') or ('include' if units else 'ignore')
    item = book.get_stock(ctx,plan['warehouse_id'],row['sku'])
    book.quantity(item,units,allow_zero=True)
    if action=='purchase':
        supplier,price = purchase_terms(ctx,plan,row,edit)
    elif action=='transfer':
        if not source or source==plan['warehouse_id']:
            raise BusinessError('请选择调出仓')
        available = book.get_stock(ctx,source,row['sku'])
        supplier,price = row['supplier'],available['cost']
    else:
        raise BusinessError('请指定向供应商采购或从其他仓调入')
    expected = date_of(edit.get('expected') or row['expected']).isoformat()
    approved = edit.get('explanation') or ctx.data.get('reason')
    fields = {
        'planned_milli':units,'source':action,'from_warehouse':source,'supplier':supplier,
        'price':price,'selection':included,'expected':expected,'explanation':approved
    }
    ctx.db.execute(
        """UPDATE supply_plan_row SET planned_milli=:planned_milli,source=:source,from_warehouse=:from_warehouse,
                  supplier=:supplier,price=:price,selection=:selection,expected=:expected,
                  explanation=:explanation,edited=1
            WHERE plan_id=:key AND position=:position""",{**fields,'key':key,'position':row['position']})
    amend(ctx,key,'edit',{k:row[k] for k in fields},fields,row['position'],approved)


@post('/planning/reviews/<key>/edit')
def edit(ctx, key):
    plan = active(ctx,key,'draft','submitted')
    for row in ctx.data.get('lines',[]):
        revise(ctx,plan,row)
    ctx.db.execute(
        """UPDATE supply_plan SET name=?,ceiling=?,updated=?,revision=revision+1 WHERE id=?""",
        (ctx.data.get('name',plan['name']),ctx.data.get('ceiling',plan['ceiling']),ctx.now,key))
    return detail(ctx,key)


@post('/planning/reviews/<key>/refresh')
def recalculate(ctx, key):
    plan = active(ctx,key,'draft')
    params = json.loads(plan['options'])
    params.update({k:ctx.data[k] for k in OPTIONS if k in ctx.data})
    previous = {r['position']:r for r in lines(ctx,key) if r['edited']}
    model = demand.Demand(ctx,params)
    ctx.db.execute('DELETE FROM supply_plan_row WHERE plan_id=?',(key,))
    count = write_items(ctx,model,key,params.get('show')=='all')
    if ctx.data.get('retain_edits',True):
        for position,decision in previous.items():
            if position<=count:
                revise(ctx,plan,decision)
    ctx.db.execute(
        """UPDATE supply_plan SET as_of=?,options=?,updated=?,revision=revision+1 WHERE id=?""",
        (model.date.isoformat(),encode(params),ctx.now,key))
    amend(ctx,key,'refresh',plan['revision'],plan['revision']+1)
    return detail(ctx,key)


@post('/planning/reviews/<key>/submit')
def submit(ctx, key):
    plan = active(ctx,key,'draft')
    amounts = sum_rows(lines(ctx,key))
    if not amounts['included'] or amounts['quantity_milli']<=0:
        raise BusinessError('尚未选中需要补充的商品')
    if plan['ceiling'] is not None and amounts['purchase']>plan['ceiling']:
        raise BusinessError('本次采购超过分配的额度')
    ctx.db.execute(
        """UPDATE supply_plan SET requested=?,updated=?,stage='submitted',signed_amount=? WHERE id=?""",
        (ctx.now,ctx.now,amounts['purchase'],key))
    amend(ctx,key,'submit',new=amounts)
    return detail(ctx,key)


@post('/planning/reviews/<key>/approve')
def approve(ctx, key):
    plan = active(ctx,key,'submitted')
    ctx.db.execute(
        "UPDATE supply_plan SET approved=?,supervisor=?,updated=?,stage='approved' WHERE id=?",
        (ctx.now,rules.user(ctx),ctx.now,key))
    amend(ctx,key,'approve',new={'amount':plan['signed_amount'],'revision':plan['revision']})
    return detail(ctx,key)


@post('/planning/reviews/<key>/return')
def send_back(ctx, key):
    reason, = ctx.fields('reason')
    current = active(ctx,key,'submitted','approved')
    ctx.db.execute(
        """UPDATE supply_plan SET requested=NULL,approved=NULL,supervisor=NULL,
               signed_amount=NULL,reason=?,stage='draft',updated=? WHERE id=?""",(reason,ctx.now,key))
    amend(ctx,key,'send-back',current['stage'],'draft')
    return detail(ctx,key)


@post('/planning/reviews/<key>/cancel')
def cancel(ctx, key):
    reason, = ctx.fields('reason')
    plan = active(ctx,key,'draft','submitted','approved')
    ctx.db.execute(
        "UPDATE supply_plan SET reason=?,stage='cancelled',updated=?,closed=? WHERE id=?",
        (reason,ctx.now,ctx.now,key))
    amend(ctx,key,'cancel',plan['stage'],'cancelled')
    return detail(ctx,key)


@get('/planning/reviews/<key>/file')
def export(ctx, key):
    plan = detail(ctx,key)
    output = StringIO()
    csv_out = csv.writer(output)
    csv_out.writerow(['行号','货号','名称','本次订量','单位','参考成本','拟购单价','币种',
                      '供方','来源','调出仓','预计到达','采纳','批注'])
    for row in plan['lines']:
        csv_out.writerow([
            row['position'],row['sku'],row['name'],'%.3f'%(row['planned_milli']/1000),
            row['unit'],row['cost'],row['price'],plan['currency'],row['supplier'],
            row['source'],row['from_warehouse'],row['expected'],row['selection'],row['explanation']
        ])
    return {'name':key+'-R'+str(plan['revision'])+'.csv','text':output.getvalue(),'rows':len(plan['lines'])}


@post('/planning/reviews/<key>/import')
def overwrite(ctx, key):
    plan = active(ctx,key,'draft')
    raw, = ctx.fields('text')
    for row in csv.DictReader(StringIO(raw.lstrip('\ufeff'))):
        edit = {
            'position':int(row['行号']),'planned_milli':int(float(row['本次订量'])*1000),
            'price':int(row['拟购单价']),'supplier':row['供方'],'source':row['来源'],
            'from_warehouse':row['调出仓'] or None,'expected':row['预计到达'],
            'selection':row['采纳'],'explanation':row['批注']
        }
        revise(ctx,plan,edit)
    ctx.db.execute('UPDATE supply_plan SET revision=revision+1,updated=? WHERE id=?',(ctx.now,key))
    amend(ctx,key,'import')
    return detail(ctx,key)
