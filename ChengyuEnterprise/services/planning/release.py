"""将已签计划按承运方、交货日和货源转入采购或在途，支持一次签批分批执行。"""

from collections import Counter, defaultdict

from infrastructure.runtime import BusinessError, Request
from infrastructure.transport import get, post
from services.purchasing import ordering, vendors
from services.stock import book, transfer
from services.reporting.inventory import currency
from services.reporting.period import percentages
from services.international import rates
from . import reviews, rules


def pick(ctx, plan):
    choices = ctx.data.get('lines')
    selected = {int(r['position']):r for r in (choices or [])}
    for row in plan['lines']:
        pos = row['position']
        if selected and pos not in selected:
            continue
        if row['selection']!='include' or row['remaining_milli']<=0:
            continue
        if ctx.data.get('source') and row['source']!=ctx.data['source']:
            continue
        if ctx.data.get('supplier') and row['supplier']!=ctx.data['supplier']:
            continue
        terms = selected.get(pos,{})
        quantity = int(terms.get('qty_milli',row['remaining_milli']))
        if quantity>row['remaining_milli']:
            raise BusinessError('%s 本次下发量超过未办数量'%row['name'])
        if not quantity:
            continue
        item = book.get_stock(ctx,plan['warehouse_id'],row['sku'])
        book.quantity(item,quantity)
        yield {
            'origin':pos,'sku':row['sku'],'name':row['name'],'unit':row['unit'],
            'qty_milli':quantity,'cost':row['price'],'amount':book.as_money(row['price'],quantity),
            'supplier':row['supplier'],'expected':terms.get('expected',row['expected']),
            'office':row['from_warehouse'],'kind':row['source'],'original_qty':row['planned_milli'],
            'outstanding':row['remaining_milli']-quantity
        }


def units(ctx, amount, money, target, day):
    if money==target:
        return amount
    deal = rates.quote(ctx,{'source':money,'target':target,'date':day,'amount':amount})
    return deal['booked']


def record(ctx, plan, lane, lines):
    kind,party,arrival = lane
    warehouse = plan['warehouse_id']
    if kind=='transfer':
        name = ctx.site.depots[party]['name']
        contact = ctx.data.get('courier')
        tender = currency(ctx,party)
        for line in lines:
            left = book.available(ctx,party,line['sku'])
            line['ready_milli'] = left
            line['short_milli'] = max(0,line['qty_milli']-left)
    else:
        firm = vendors.vendor(ctx,party)
        name = firm['name']
        contact = firm['contact']
        tender = firm['currency']
    freight = int(ctx.data.get('charges',{}).get(party,0))
    rebate = int(ctx.data.get('discounts',{}).get(party,0))
    base = sum(r['amount'] for r in lines)
    net = base+freight-rebate
    return {
        'name':name,'kind':kind,'party':party,'destination':warehouse,'contact':contact,
        'currency':tender,'arrival':arrival,'principal':base,'shipping':freight,'discount':rebate,
        'total':net,'plan_amount':units(ctx,net,tender,plan['currency'],plan['as_of']),
        'items':len(lines),'qty_milli':sum(r['qty_milli'] for r in lines),'lines':lines,
        'shortage':[r['sku'] for r in lines if r.get('short_milli')]
    }


def break_down(ctx, plan):
    bins = defaultdict(list)
    for row in pick(ctx,plan):
        party = row['supplier'] if row['kind']=='purchase' else row['office']
        key = (row['kind'],party,row['expected'])
        bins[key].append(row)
    return [record(ctx,plan,key,lines) for key,lines in sorted(bins.items())]


@post('/planning/reviews/<key>/dispatch-note')
def preview(ctx, key):
    plan = reviews.detail(ctx,key)
    batches = break_down(ctx,plan)
    return {
        'plan':key,'stage':plan['stage'],'revision':plan['revision'],'currency':plan['currency'],
        'batches':batches,'count':len(batches),'lines':sum(r['items'] for r in batches),
        'total':sum(r['plan_amount'] for r in batches),'signed_amount':plan['signed_amount'],
        'quantity_milli':sum(r['qty_milli'] for r in batches)
    }


def issue(ctx, plan, batch):
    key = ctx.serial('RL')
    purchase = batch['kind']=='purchase'
    form = {
        'lines':batch['lines'],'operator':rules.user(ctx),'expected':batch['arrival'],
        'notes':ctx.data.get('notes') or plan['name'],'freight':batch['shipping'],
        'discount':batch['discount']
    }
    if purchase:
        form.update(warehouse_id=batch['destination'],supplier_id=batch['party'],ref=plan['id'])
        handle = ordering.order
    else:
        form.update(warehouse_id=batch['party'],to_warehouse_id=batch['destination'],
                    courier=batch['contact'],reference=plan['id'])
        handle = transfer.dispatch
    req = Request(ctx.site,ctx.store_id,form,ctx.db)
    voucher = handle(req)
    ctx.after_commit.extend(req.after_commit)
    ctx.db.execute(
        """INSERT INTO supply_release(id,plan_id,reference,office,supplier,warehouse_id,
               kind,currency,principal,shipping,total,lines,released_at,creator,status)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,'open')""",
        (key,plan['id'],voucher['id'],None if purchase else batch['party'],
         batch['party'] if purchase else None,batch['destination'],batch['kind'],batch['currency'],
         batch['principal'],batch['shipping'],batch['total'],batch['items'],ctx.now,rules.user(ctx)))
    for index,line in enumerate(batch['lines'],1):
        ctx.db.execute(
            """INSERT INTO supply_release_line(release_id,position,origin,sku,qty_milli,cost,amount)
               VALUES(?,?,?,?,?,?,?)""",(key,index,line['origin'],line['sku'],line['qty_milli'],
                                         line['cost'],line['amount']))
        ctx.db.execute(
            """UPDATE supply_plan_row SET issued_milli=issued_milli+?,reference=?
               WHERE plan_id=? AND position=?""",(line['qty_milli'],voucher['id'],plan['id'],line['origin']))
    reviews.amend(ctx,plan['id'],'issue',new={
        'id':key,'ref':voucher['id'],'kind':batch['kind'],'qty_milli':batch['qty_milli'],
        'value':batch['total'],'currency':batch['currency'],'items':batch['items']
    })
    return {'id':key,'reference':voucher['id'],'source':batch['kind'],'lines':batch['items']}


@post('/planning/reviews/<key>/release')
def release(ctx, key):
    reviews.active(ctx,key,'approved','partial')
    plan = reviews.detail(ctx,key)
    tasks = break_down(ctx,plan)
    if not tasks:
        raise BusinessError('请选择有剩余量的订单行')
    vouchers = [issue(ctx,plan,task) for task in tasks]
    remain = reviews.sum_rows(reviews.lines(ctx,key))['remainder_milli']
    stage = 'issued' if not remain else 'partial'
    ctx.db.execute(
        'UPDATE supply_plan SET stage=?,released=?,updated=? WHERE id=?',(stage,ctx.now,ctx.now,key))
    return {**reviews.detail(ctx,key),'vouchers':vouchers}


@get('/planning/releases')
def list_releases(ctx):
    sql = """SELECT r.*,p.author,p.name,p.as_of,p.stage FROM supply_release r
             JOIN supply_plan p ON p.id=r.plan_id WHERE 1=1"""
    args = []
    for name in ('warehouse_id','plan_id','supplier','kind','status','reference','office','creator'):
        if ctx.data.get(name):
            sql += ' AND r.'+name+'=?'
            args.append(ctx.data[name])
    if ctx.data.get('sku'):
        sql += ' AND r.id IN (SELECT release_id FROM supply_release_line WHERE sku=?)'
        args.append(ctx.data['sku'])
    return ctx.page(sql,args,order='r.released_at DESC,r.id DESC')


def bill(ctx, number):
    return ctx.one('SELECT * FROM supply_release WHERE id=?',(number,),missing='交办单不存在')


@get('/planning/releases/<number>')
def view(ctx, number):
    invoice = bill(ctx,number)
    reference = invoice['reference']
    buying = invoice['kind']=='purchase'
    actual = ordering.detail(ctx,reference) if buying else transfer.detail(ctx,reference)
    entries = ctx.rows(
        """SELECT l.*,i.name,i.unit,r.expected,r.planned_milli
           FROM supply_release_line l JOIN item i USING(sku)
             JOIN supply_plan_row r ON r.plan_id=? AND r.position=l.origin
           WHERE l.release_id=? ORDER BY l.position""",(invoice['plan_id'],number))
    amounts = Counter()
    latest = {r['position']:r for r in actual['lines']}
    for row in entries:
        line = latest[row['position']]
        done = line['received_milli']
        refused = line['rejected_milli']
        returned = line.get('returned_milli',0)
        short = line['qty_milli']-done-(0 if buying else refused)
        used = done-returned
        row.update(accepted_milli=done,refused_milli=refused,returned_milli=returned,
                   remaining_milli=short,accepted_cost=book.as_money(line['cost'],done),
                   latest_qty=line['qty_milli'],latest_cost=line['cost'],
                   net_milli=used,net=book.as_money(line['cost'],used),
                   price_diff=line['cost']-row['cost'],supply_gap=row['qty_milli']-used)
        amounts.update(request=row['qty_milli'],received=done,refused=refused,returned=returned,
                       accepted=row['accepted_cost'],missing=row['supply_gap'],pending=short,
                       net_milli=used,total=row['net'])
    closed = actual['status'] in ('received','closed','cancelled')
    invoice['state'] = 'closed' if closed else 'partial' if amounts['received'] else 'open'
    invoice['execution'] = actual['status']
    invoice['entries'] = entries
    invoice['amounts'] = dict(amounts)
    invoice['receipts'] = actual.get('receipts',[])
    invoice['fill_bp'] = percentages(amounts['net_milli'],amounts['request'])
    invoice['received_at'] = actual.get('delivered_at') or actual.get('received_at')
    invoice['diff'] = amounts['total']-invoice['principal']
    return invoice
def update(ctx, invoice):
    values = invoice['amounts']
    ctx.db.execute(
        """UPDATE supply_release SET status=?,received=?,actual=?,closed=? WHERE id=?""",
        (invoice['state'],values['received'],values['total'],
         ctx.now if invoice['state']=='closed' else None,invoice['id']))
    ctx.db.executemany(
        """UPDATE supply_release_line SET accepted_milli=?,refused_milli=?
           WHERE release_id=? AND position=?""",
        [(row['accepted_milli'],row['refused_milli'],invoice['id'],row['position'])
         for row in invoice['entries']])


def compare(ctx, key, commit=False):
    plan = reviews.detail(ctx,key)
    counts = defaultdict(Counter)
    notes = defaultdict(list)
    currency_groups = defaultdict(Counter)
    base = Counter()
    results = []
    closed = 0
    for move in plan['movements']:
        invoice = view(ctx,move['id'])
        if commit:
            update(ctx,invoice)
        if invoice['state']=='closed':
            closed += 1
        tender = invoice['currency']
        current = invoice['amounts']
        currency_groups[tender].update(documents=1,principal=invoice['principal'],
                                        shipping=invoice['shipping'],net=current['total'])
        amount = units(ctx,current['total'],tender,plan['currency'],plan['as_of'])
        base[invoice['kind']] += amount
        results.append({
            'id':move['id'],'kind':move['kind'],'reference':move['reference'],
            'state':invoice['state'],'status':invoice['execution'],'expected':invoice['principal'],
            'received_at':invoice['received_at'],'value':current['total'],'currency':tender,
            'receipt_amount':amount,'fill_bp':invoice['fill_bp']
        })
        for line in invoice['entries']:
            slot = counts[line['origin']]
            slot.update(issued=line['qty_milli'],refused=line['refused_milli'],
                        received=line['accepted_milli'],returned=line['returned_milli'],
                        net=line['net_milli'],value=line['net'])
            if invoice['state']!='closed':
                slot['transit'] += line['remaining_milli']
            notes[line['origin']].append(move['reference'])
    rows = []
    totals = Counter()
    for row in plan['lines']:
        if row['selection']!='include':
            continue
        index = row['position']
        balances = counts[index]
        requested = row['planned_milli']
        missing = requested-balances['net']
        balances.update(planned=requested,outstanding=missing,
                        shortage=max(0,missing-balances['transit']),
                        unissued=requested-balances['issued'])
        rows.append({
            'position':index,'sku':row['sku'],'name':row['name'],'unit':row['unit'],
            'source':row['source'],'references':notes[index],'quantities':dict(balances),
            'fill_bp':percentages(balances['net'],requested)
        })
        totals.update(balances)
    return {
        'id':key,'name':plan['name'],'stage':plan['stage'],'warehouse_id':plan['warehouse_id'],
        'currency':plan['currency'],'references':results,'closed_documents':closed,
        'pending_documents':len(results)-closed,'amounts':dict(base),'currencies':dict(currency_groups),
        'rows':rows,'totals':dict(totals),'expected_purchase':plan['signed_amount'],
        'difference':base['purchase']-(plan['signed_amount'] or 0),
        'fill_bp':percentages(totals['net'],totals['planned'])
    }


@get('/planning/reviews/<key>/progress')
def progress(ctx, key):
    return compare(ctx,key)


@post('/planning/reviews/<key>/reconcile')
def reconcile(ctx, key):
    reviews.active(ctx,key,'partial','issued','finished')
    result = compare(ctx,key,True)
    reviews.amend(ctx,key,'reconcile',new=result['totals'])
    return result


@post('/planning/reviews/<key>/finish')
def complete(ctx, key):
    reviews.active(ctx,key,'partial','issued')
    report = compare(ctx,key,True)
    if report['pending_documents']:
        raise BusinessError('请先办理剩余交货和调拨单')
    if report['totals'].get('outstanding',0) and not ctx.data.get('reason'):
        raise BusinessError('请填写供应不足的处理意见')
    ctx.db.execute(
        "UPDATE supply_plan SET stage='finished',updated=?,closed=?,reason=? WHERE id=?",
        (ctx.now,ctx.now,ctx.data.get('reason'),key))
    reviews.amend(ctx,key,'finish',new=report['amounts'])
    report['stage'] = 'finished'
    return report


@post('/planning/reviews/<key>/reorder')
def carry(ctx, key):
    plan = reviews.active(ctx,key,'partial','issued','finished')
    report = compare(ctx,key)
    pending = [r for r in report['rows'] if r['quantities']['shortage']>0]
    if not pending:
        raise BusinessError('当前计划没有需要追补的项目')
    call = Request(ctx.site,ctx.store_id,{
        'warehouse_id':plan['warehouse_id'],'skus':[r['sku'] for r in pending],
        'name':plan['name']+' 追补','show':'all','operator':rules.user(ctx)
    },ctx.db)
    target = reviews.create(call)
    amounts = {row['sku']:row['quantities']['shortage'] for row in pending}
    for row in target['lines']:
        reviews.revise(ctx,target,{
            'position':row['position'],'planned_milli':amounts[row['sku']],
            'explanation':key+' 差额追单'
        })
    reviews.amend(ctx,key,'carry',new=target['id'])
    reviews.amend(ctx,target['id'],'origin',old=key)
    return reviews.detail(ctx,target['id'])
