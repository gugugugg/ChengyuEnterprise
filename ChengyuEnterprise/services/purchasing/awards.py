"""定标、协议登记和采购交接。询价单以定标当天保留的比价明细为结算凭据。"""

from collections import Counter, defaultdict
import json

from infrastructure.runtime import BusinessError, Request, encode
from infrastructure.transport import get, post
from services.planning import reviews, rules
from services.reporting import period
from services.stock.book import as_money
from . import invitations, selection, ordering, vendors


def move(ctx, key, stage, action, *, reason=None, **fields):
    data = {'stage':stage,**fields}
    if reason is not None:
        data['reason'] = reason
    edits = ','.join(col+'=:'+col for col in data)
    ctx.db.execute('UPDATE sourcing_event SET '+edits+' WHERE id=:key',{**data,'key':key})
    invitations.audit(ctx,key,action,detail=reason)


@post('/sourcing/events/<event>/extend')
def extend(ctx, event):
    end, = ctx.fields('close_at')
    head = invitations.open_for(ctx,event,'collecting','review')
    ctx.db.execute('DELETE FROM sourcing_award WHERE event_id=?',(event,))
    move(ctx,event,'collecting','extend',close_at=end,revision=head['revision']+1,
         submitted=None,reason=ctx.data.get('reason'))
    return invitations.detail(ctx,event)


def selection_for(row, data):
    named = data.get('bid') or row['recommended']
    if not named and not data.get('supplier'):
        raise BusinessError(row['name']+' 未收到符合要求的报价')
    for choice in row['quotes']:
        if data.get('supplier'):
            chosen = data['supplier']==choice['supplier']
        else:
            chosen = choice['id']==named
        if chosen and choice['eligible']:
            if choice['rank']>1 and not data.get('reason'):
                raise BusinessError('请注明未选用首选方案的原因')
            return choice
    raise BusinessError(row['name']+' 无法按指定的报价成交')


def award(ctx, event, row, choice, reason):
    ctx.db.execute(
        """INSERT INTO sourcing_award(event_id,line,bid,supplier_id,sku,ordered_milli,
               pack_price,amount,delivery,rank,score,reason,report,signed_by,stamp)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (event,row['line'],choice['id'],choice['supplier'],row['sku'],choice['delivered_milli'],
         choice['selected_cost'],choice['payable'],choice['promised_day'],choice['rank'],
         choice['score'],reason,encode(choice),rules.user(ctx),ctx.now))
    invitations.audit(ctx,event,'nominate',row['line'],choice['id'],reason)


@post('/sourcing/events/<event>/nominate')
def nominate(ctx, event):
    invitations.open_for(ctx,event,'collecting')
    comparison = selection.tabulate(ctx,event)
    overrides = {int(item['line']):item for item in ctx.data.get('lines',[])}
    single = ctx.data.get('supplier_id')
    notes = ctx.data.get('reason')
    count = 0
    for row in comparison['rows']:
        data = overrides.get(row['line'],{'supplier':single,'reason':notes})
        if data.get('defer'):
            invitations.audit(ctx,event,'defer',row['line'],detail=data.get('reason'))
            continue
        chosen = selection_for(row,data)
        award(ctx,event,row,chosen,data.get('reason'))
        count += 1
    if not count:
        raise BusinessError('本次没有可提交的成交结果')
    move(ctx,event,'review','submit',submitted=ctx.now)
    return invitations.detail(ctx,event)


@post('/sourcing/events/<event>/approve')
def approve(ctx, event):
    invitations.open_for(ctx,event,'review')
    person = rules.user(ctx)
    move(ctx,event,'approved','approve',approver=person,approved=ctx.now,reason=ctx.data.get('reason'))
    return invitations.detail(ctx,event)


@post('/sourcing/events/<event>/return')
def reject(ctx, event):
    reason, = ctx.fields('reason')
    old = invitations.open_for(ctx,event,'review','approved')
    ctx.db.execute('DELETE FROM sourcing_award WHERE event_id=?',(event,))
    move(ctx,event,'collecting','return',reason=reason,approved=None,submitted=None,
         approver=None,revision=old['revision']+1)
    return invitations.detail(ctx,event)


@post('/sourcing/events/<event>/cancel')
def cancel(ctx, event):
    reason, = ctx.fields('reason')
    invitations.open_for(ctx,event,'collecting','review','approved')
    move(ctx,event,'cancelled','cancel',reason=reason)
    return invitations.detail(ctx,event)


def unit_cost(report):
    included = report['goods']-report['off']
    units = report['delivered_milli']
    return (included*1000+units//2)//units


def agreement(ctx, event, awarded, day, end, priority):
    supplier = awarded['supplier_id']
    record = awarded['report']
    vendor = vendors.vendor(ctx,supplier)
    scale = selection.conversion(ctx,event['currency'],vendor['currency'],event['pricing_day'])
    terms = {
        'sku':awarded['sku'],'start':day,'end':end,'price':selection.money(unit_cost(record),scale),
        'min_milli':int(ctx.data.get('min_milli',0)),'pack':max(1,record['pack_milli']//1000),
        'delivery_days':record['delivery_days'],'priority':priority
    }
    saved = vendors.agree(Request(ctx.site,ctx.store_id,terms,ctx.db),supplier)
    ctx.db.execute(
        'UPDATE sourcing_award SET agreement=? WHERE event_id=? AND line=?',
        (saved['id'],event['id'],awarded['line']))
    invitations.audit(ctx,event['id'],'agreement',awarded['line'],saved['id'])
    return saved


@post('/sourcing/events/<event>/agreements')
def register(ctx, event):
    invitations.open_for(ctx,event,'approved','assigned')
    head = invitations.detail(ctx,event)
    start = period.date_of(ctx.data.get('start') or ctx.today)
    end = period.date_of(ctx.data['end']) if ctx.data.get('end') else period.ending(start)
    priority = int(ctx.data.get('priority',50))
    chosen = ctx.data.get('lines')
    posted = []
    for decision in head['decisions']:
        if chosen and decision['line'] not in chosen:
            continue
        if not decision['agreement']:
            posted.append(agreement(ctx,head,decision,start.isoformat(),end.isoformat(),priority))
    return {'event':event,'agreements':posted}


def item_for(ctx, head, accepted):
    proposal = accepted['report']
    supplier = vendors.vendor(ctx,accepted['supplier_id'])
    scale = selection.conversion(ctx,head['currency'],supplier['currency'],head['pricing_day'])
    return {
        'sku':accepted['sku'],'qty_milli':accepted['ordered_milli'],'expected':accepted['delivery'],
        'supplier':supplier['id'],'cost':selection.money(unit_cost(proposal),scale),
        'freight':selection.money(proposal['transport'],scale),
        'deposit':selection.money(proposal['deposit'],scale),
        'award':accepted['line'],'currency':supplier['currency']
    }


def bind(ctx, event, rows, reference):
    ctx.db.executemany(
        'UPDATE sourcing_award SET voucher=? WHERE event_id=? AND line=?',
        [(reference,event,r['award']) for r in rows])
    invitations.audit(ctx,event,'assign',ref=reference,detail='共 %d 个品项'%len(rows))


def deliver_to_review(ctx, head):
    plan = reviews.active(ctx,head['plan_id'],'draft')
    needs = {r['line']:r for r in head['needs']}
    changed = []
    for bid in head['decisions']:
        row = item_for(ctx,head,bid)
        before = needs[row['award']]
        revision = {
            'position':before['origin'],'planned_milli':row['qty_milli'],'supplier':row['supplier'],
            'price':row['cost'],'source':'purchase','expected':row['expected'],
            'explanation':head['id']+' 确认成交'
        }
        reviews.revise(ctx,plan,revision)
        changed.append(row)
    bind(ctx,head['id'],changed,plan['id'])
    ctx.db.execute('UPDATE supply_plan SET updated=?,revision=revision+1 WHERE id=?',(ctx.now,plan['id']))
    reviews.amend(ctx,plan['id'],'tender',new=head['id'])
    return [reviews.detail(ctx,plan['id'])]


def deliver_to_purchase(ctx, head):
    groups = defaultdict(list)
    for bid in head['decisions']:
        row = item_for(ctx,head,bid)
        groups[row['supplier'],row['expected']].append(row)
    assignments = []
    for (vendor,day),lines in groups.items():
        params = {
            'warehouse_id':head['warehouse_id'],'supplier_id':vendor,'expected':day,
            'ref':head['id'],'operator':rules.user(ctx),'lines':lines,
            'freight':sum(r['freight'] for r in lines),'notes':head['title']
        }
        purchase = ordering.order(Request(ctx.site,ctx.store_id,params,ctx.db))
        bind(ctx,head['id'],lines,purchase['id'])
        assignments.append(purchase)
    return assignments


@post('/sourcing/events/<event>/assign')
def deliver(ctx, event):
    invitations.open_for(ctx,event,'approved')
    head = invitations.detail(ctx,event)
    if head['plan_id']:
        output = deliver_to_review(ctx,head)
        kind = 'plan'
    else:
        output = deliver_to_purchase(ctx,head)
        kind = 'purchase'
    move(ctx,event,'assigned','handover',assigned=ctx.now)
    return {'event':event,'kind':kind,'documents':output}


@get('/sourcing/events/<event>/statement')
def confirmation(ctx, event):
    head = invitations.detail(ctx,event)
    totals = Counter()
    parties = defaultdict(list)
    needs = {r['line']:r for r in head['needs']}
    for decision in head['decisions']:
        item = needs[decision['line']]
        offer = decision['report']
        row = {
            'line':item['line'],'name':item['name'],'sku':item['sku'],'expected_milli':item['units'],
            'ordered_milli':decision['ordered_milli'],'accepted_milli':offer['acceptable_milli'],
            'pack_milli':offer['pack_milli'],'packs':offer['packs'],'free':offer['free_packs'],
            'cost':offer['selected_cost'],'discount':offer['off'],'principal':offer['goods'],
            'tax':offer['tax'],'transport':offer['transport'],'deposit':offer['deposit'],
            'payment':offer['payable'],'delivery':offer['promised_day'],'due':offer['due_day'],
            'bid':decision['bid'],'voucher':decision['voucher'],'agreement':decision['agreement'],
            'score':decision['score'],'difference':offer['difference']
        }
        parties[decision['supplier_id']].append(row)
        for term in ('payment','transport','tax','deposit','expected_milli','ordered_milli','difference'):
            totals[term] += row[term]
    records = []
    for key,lines in parties.items():
        vendor = vendors.vendor(ctx,key)
        records.append({
            'supplier':key,'name':vendor['name'],'contact':vendor['contact'],'lines':lines,
            'payment':sum(r['payment'] for r in lines),'delivery':max(r['delivery'] for r in lines)
        })
    return {
        'event':head['id'],'title':head['title'],'stage':head['stage'],'owner':head['owner'],
        'approved':head['approved'],'approver':head['approver'],'pricing_day':head['pricing_day'],
        'currency':head['currency'],'suppliers':records,'sums':dict(totals)
    }
