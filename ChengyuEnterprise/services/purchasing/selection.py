"""比价。单品的包装、梯度和费用交给采购计价程序，商品部对可供方案综合排序。"""

from collections import Counter, defaultdict
from decimal import Decimal, ROUND_HALF_UP

from foundation import sourcing
from foundation.abi import RegisterError
from infrastructure.runtime import BusinessError
from infrastructure.transport import get, post
from services.reporting import period
from services.international import rates
from services.stock.book import as_money
from . import performance, invitations


REJECTIONS = {
    'acceptable':'符合','supply_limit':'可供量不足','outside_date':'报价期外','past_eta':'超交期',
    'not_packed':'不足整件','over_shelf':'超容量','credit_limit':'信用额度不足',
    'budget':'高于限价','inactive':'供方暂停'
}


def conversion(ctx, source, target, day):
    if source==target:
        return Decimal(1)
    quote = rates.pair_rates(ctx,{'source':source,'target':target,'date':day})
    scale = 1 if source=='JPY' else 100
    multiplier = 1 if target=='JPY' else 100
    return Decimal(quote['rate'])*multiplier/scale


def money(raw, rate):
    return int((Decimal(raw)*rate).quantize(1,rounding=ROUND_HALF_UP))


def normalize(ctx, response, head):
    tender = response['currency']
    factor = conversion(ctx,tender,head['currency'],head['pricing_day'])
    data = dict(response['terms'])
    for name in invitations.AMOUNTS:
        if data.get(name):
            data[name] = money(data[name],factor)
    if data.get('breaks'):
        data['breaks'] = [{**item,'pack_cost':money(item['pack_cost'],factor)} for item in data['breaks']]
    data['supplier'] = response['supplier_id']
    return data


def query_for(head, item):
    return {
        'requested_milli':item['units'],'order_day':head['pricing_day'],'warehouse_limit':item['max_units'] or 0,
        'delivery_day':item['expected'],'preference':head['preference'],'funding_bp':head['funding_bp'],
        'claim_tax':bool(head['claim_tax']),'allow_extra':bool(head['allow_extra'])
    }


def enrich(offer, request, response, normalized, company):
    old = as_money(request['baseline'],offer['acceptable_milli'])
    offer.update({
        'id':response['id'],'price_version':response['version'],'name':response['name'],
        'baseline':old,'difference':offer['effective']-old,'pack_milli':normalized['pack_milli'],
        'terms':normalized.get('terms_days',0),'submitted':response['published'],'source':response['currency'],
        'delivery_days':normalized.get('dispatch_days',0)+normalized.get('journey_days',0),
        'service':company['score'],'factory_price':response['terms']['pack_cost'],
        'pack_price':normalized['pack_cost'],'scorecard':company
    })
    if request['ceiling'] is not None and offer['per_unit']>request['ceiling']:
        offer.update(eligible=False,reason='budget')
    offer['message'] = REJECTIONS[offer['reason']]
    return offer


def weights(entries, criteria):
    available = [row for row in entries if row['eligible']]
    if not available:
        return
    cheapest = min(row['per_unit'] for row in available)
    earliest = min(row['delivery_days'] for row in available)
    longest = max(row['terms'] for row in available)
    denominator = sum(criteria.values())
    for row in available:
        price = row['per_unit']
        quote = 10000 if price==cheapest else round(cheapest*10000/price)
        delay = row['delivery_days']-earliest
        credit = 10000 if not longest else round(row['terms']*10000/longest)
        components = {
            'price':quote,'delivery':max(0,10000-delay*800),'service':row['service'],'credit':credit
        }
        row['points'] = components
        raw = sum(value*criteria.get(key,0) for key,value in components.items())
        row['score'] = round(raw/denominator) if denominator else 0


def ranking(preference, row):
    if preference=='first_available':
        return row['promised_day'],row['per_unit']
    if preference=='working_capital':
        return row['effective'],row['per_unit']
    return row['per_unit'],row['promised_day']


def select(rows, mode, preference, suggested=None):
    active = [row for row in rows if row['eligible']]
    if mode=='balanced':
        active.sort(key=lambda r:(-r['score'],r['per_unit'],r['supplier']))
    else:
        active.sort(key=lambda r:ranking(preference,r))
        if suggested and suggested in active:
            active.insert(0,active.pop(active.index(suggested)))
    for i,row in enumerate(active,1):
        row['rank'] = i
    if active:
        return active[0]
    return None


def format_row(ctx, event, request, offered, cards):
    offers = []
    winner = None
    if offered:
        need = query_for(event,request)
        proposals = [normalize(ctx,r,event) for r in offered]
        try:
            result = sourcing.compare_bids(need,proposals)
        except (RegisterError,ValueError) as exc:
            raise BusinessError(request['name']+' 的报价单位、交期或价格阶梯需要复核') from exc
        for price,response,proposal in zip(result['quotes'],offered,proposals):
            record = enrich(price,request,response,proposal,cards[response['supplier_id']])
            offers.append(record)
        weights(offers,event['weights'])
        winner = select(offers,event['mode'],event['preference'],result['selection'])
    base = as_money(request['baseline'],request['units'])
    return {
        **request,'bids':len(offers),'quotes':offers,'recommended':winner and winner['id'],
        'reference':base,'selected_supplier':winner and winner['supplier'],
        'required':request['units'],'expected_payment':winner['payable'] if winner else 0,
        'equivalent':winner['acceptable_milli'] if winner else 0,
        'feasible':len([r for r in offers if r['eligible']]),
        'best_price':winner and winner['per_unit'],'best_score':winner and winner['score'],
        'saving':-winner['difference'] if winner else 0
    }


def assessment(ctx, event):
    end = period.date_of(event['pricing_day'])
    scope = period.Interval(end-89*period.DAY,end)
    return {
        person['supplier_id']:performance.points(ctx,person['supplier_id'],scope,event['warehouse_id'])
        for person in event['parties'] if not person['declined'] or person['offers']
    }


def single_source(head, rows):
    summary = {}
    for person in head['parties']:
        key = person['supplier_id']
        records = [r for item in rows for r in item['quotes'] if r['supplier']==key and r['eligible']]
        summary[key] = {
            'key':key,'name':person['name'],'needs':len(rows),'responded':person['offers'],
            'matched':len(records),'promised':max((r['promised_day'] for r in records),default=None),
            'effective':sum(r['effective'] for r in records),'payment':sum(r['payable'] for r in records),
            'savings':-sum(r['difference'] for r in records),'charges':sum(r['transport'] for r in records),
            'won':sum(r['rank']==1 for r in records),'service':records[0]['service'] if records else None,
            'average_score':period.ratio(sum(r['score'] for r in records),len(records)),
            'complete':len(records)==len(rows)
        }
    possible = [entry for entry in summary.values() if entry['complete']]
    if head['mode']=='balanced':
        possible.sort(key=lambda r:-r['average_score'])
    else:
        possible.sort(key=lambda r:r['effective'])
    return {'suppliers':list(summary.values()),'one_supplier':possible[0] if possible else None}


def tabulate(ctx, event, change=None):
    head = invitations.detail(ctx,event)
    if change:
        for key in ('preference','pricing_day','funding_bp','claim_tax','allow_extra','mode'):
            if key in change:
                head[key] = change[key]
        head['weights'].update(change.get('weights',{}))
    by_line = defaultdict(list)
    for response in head['quotes']:
        by_line[response['line']].append(response)
    cards = assessment(ctx,head)
    choices = []
    for row in head['needs']:
        choices.append(format_row(ctx,head,row,by_line[row['line']],cards))
    all_in_one = single_source(head,choices)
    full = all_in_one['one_supplier']
    matched = [r for r in choices if r['recommended']]
    total = sum(r['expected_payment'] for r in matched)
    summary = {
        'quotations':len(head['quotes']),'lines':len(choices),'matched':len(matched),
        'missing':[r['line'] for r in choices if not r['recommended']],
        'baseline':sum(r['reference'] for r in choices),'quoted_payment':total,
        'amount_saved':sum(r['saving'] for r in matched),
        'single_difference':full['payment']-total if full else None
    }
    return {
        'id':event,'currency':head['currency'],'pricing_day':head['pricing_day'],'mode':head['mode'],
        'preference':head['preference'],'weights':head['weights'],'stage':head['stage'],
        'rows':choices,'totals':summary,**all_in_one
    }


@get('/sourcing/events/<event>/matrix')
def matrix(ctx, event):
    return tabulate(ctx,event)


@post('/sourcing/events/<event>/what-if')
def variants(ctx, event):
    cases, = ctx.fields('options')
    rows = []
    for proposal in cases:
        comparison = tabulate(ctx,event,proposal)
        rows.append({
            'name':proposal.get('name') or comparison['mode'],'settings':proposal,
            'totals':comparison['totals'],'one_supplier':comparison['one_supplier'],
            'mix':[{'sku':r['sku'],'quantity':r['equivalent'],'supplier':r['selected_supplier'],
                    'amount':r['expected_payment'],'score':r['best_score']} for r in comparison['rows']]
        })
    return {'event':event,'variants':rows}


@get('/sourcing/events/<event>/lines/<line>')
def analyze(ctx, event, line):
    head = invitations.detail(ctx,event)
    request = next((r for r in head['needs'] if r['line']==int(line)),None)
    if not request:
        raise BusinessError('未选中询价单行')
    offers = [r for r in head['quotes'] if r['line']==request['line']]
    cards = assessment(ctx,head)
    breaks = set()
    for quote in offers:
        terms = quote['terms']
        pack = terms['pack_milli']
        breaks.add(pack*((request['units']+pack-1)//pack))
        for step in terms['breaks']:
            breaks.add(pack*step['at_packs'])
        if terms.get('minimum_milli'):
            breaks.add(terms['minimum_milli'])
    costs = []
    for units in sorted({request['units'],*breaks}):
        values = format_row(ctx,head,{**request,'units':units},offers,cards)
        costs.append({
            'units':units,'payment':values['expected_payment'],'supplier':values['selected_supplier'],
            'unit_cost':values['best_price'],'overstock':values['equivalent']-units,
            'suppliers':[{'id':row['supplier'],'value':row['per_unit'],'packs':row['packs'],
                          'charge':row['transport'],'eligible':row['eligible']} for row in values['quotes']]
        })
    return {'event':event,'sku':request['sku'],'name':request['name'],'demand':request['units'],'prices':costs}
