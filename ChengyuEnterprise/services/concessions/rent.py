"""同约多店保底、月租及减免分摊。"""

from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
import json

from foundation.sales_cube import nearest
from foundation.sales_plan import shares
from infrastructure.runtime import BusinessError, Request, encode
from infrastructure.transport import get, post
from integrations.legacy.depstore.contracts import Assignment, Portfolio
from integrations.legacy.depstore.ledger import BillingGroup
from services.finance import journal
from services.merchandise.baskets import branches_in
from services.reporting import period
from . import agreements, payables, closing, office


def subsidiary(ctx, store):
    return Request(ctx.site,store,{'operator':office.clerk(ctx)},ctx.db)


def accounts(ctx, monthly, options):
    keys,currency = branches_in(ctx,options)
    query = agreements.SELECT+"""
       WHERE l.store_id IN (SELECT value FROM json_each(?)) AND c.status='signed'
         AND l.status IN ('operating','leaving','ended') AND c.starts<=?
         AND l.starts<=? AND (l.ends IS NULL OR l.ends>=?) AND (c.ends IS NULL OR c.ends>=?)"""
    params = [encode(keys),monthly.end,monthly.end,monthly.start,monthly.start]
    if options.get('tenant'):
        query += ' AND l.tenant=?'
        params.append(options['tenant'])
    rows = ctx.rows(query+' ORDER BY c.starts,c.revision,l.store_id,l.unit',params)
    return currency,rows


def signed_rows(ctx, forms, month):
    codes = [c['id'] for c in forms]
    return ctx.rows(
        """SELECT f.business_date,f.store_id,d.* FROM mall.mall_folio f
        JOIN mall.mall_day d ON f.id=d.folio
        WHERE f.status='approved' AND d.contract IN (SELECT value FROM json_each(?))
          AND f.business_date BETWEEN ? AND ? ORDER BY f.business_date,d.seq""",
        (encode(codes),*month.values))


def use_days(ctx, contracts, span):
    ordered = {}
    for entry in contracts:
        if entry['lease'] not in ordered:
            ordered[entry['lease']] = {}
        first = max(span.first,period.date_of(entry['starts']))
        last = min(span.last,period.date_of(entry['ends'] or span.end))
        lease = ctx.one('SELECT starts,ends FROM mall.counter_right WHERE id=?',(entry['lease'],))
        first = max(first,period.date_of(lease['starts']))
        last = min(last,period.date_of(lease['ends'] or span.end))
        for n in range((last-first).days+1):
            ordered[entry['lease']][first+n*period.DAY] = entry['id']
    return Counter(k for days in ordered.values() for k in days.values())


def grants(ctx, month, currency):
    concessions = ctx.rows(
        """SELECT * FROM mall.mall_allowance WHERE month=? AND currency=? AND status='approved'
           ORDER BY created,id""",(month,currency))
    index = defaultdict(list)
    for item in concessions:
        index[item['tenant'],item['billing_group']].append(item)
    return index


@dataclass
class Position:
    contract: dict
    rate: object
    days: int
    net: int = 0
    sales: int = 0
    refunds: int = 0
    fee: int = 0
    sheets: int = 0
    accrual: int = 0

    def apply(self, sale):
        calculated = self.rate.charges(sale)
        self.net += sale['net']
        self.sales += sale['sales']
        self.refunds += sale['refunds']
        self.fee += calculated['fee']
        self.accrual += calculated['basis']
        self.sheets += 1

    @property
    def basis(self):
        return self.contract['space']*self.days

    def values(self):
        return {
            'store':self.contract['store_id'],'counter':self.rate.counter,'contract':self.rate.ref,
            'lease':self.contract['lease'],'sales':self.sales,'refunds':self.refunds,'net':self.net,
            'days':self.days,'area':self.contract['space'],'area_days':self.basis,
            'fee':self.fee,'basis':self.accrual,'sheets':self.sheets
        }


def split(items, total, field):
    if field=='area':
        weights = [p.basis for p in items]
    elif field=='days':
        weights = [p.days for p in items]
    elif field=='equal':
        weights = [1 for p in items]
    elif field=='sales':
        weights = [max(0,p.net) for p in items]
    else:
        raise BusinessError('请选择分配方式')
    if not sum(weights):
        weights = [p.basis or 1 for p in items]
    return shares(total,weights)


def combine(items, base, monthly, portfolio, allowance, division, number):
    contract = base.rate
    merchant = portfolio.sellers[contract.seller]
    owner = Assignment(contract.counter,contract.store,monthly.end,contract,merchant,contract.currency,[])
    closing = BillingGroup(owner,monthly.start[:7])
    for position in items:
        line = position.values()
        closing.append(line)
    closing.discount = sum(r['amount'] for r in allowance)
    report,order = closing.total(monthly.end,number,portfolio)
    portions = split(items,report['rent'],division)
    return {
        **report,'due_at':order.due,'net_sales':sum(r.net for r in items),
        'area_days':sum(r.basis for r in items),'trading_days':sum(r.days for r in items),
        'sheets':sum(r.sheets for r in items),'distribution':division,
        'participants':[{**p.values(),'portion':a} for p,a in zip(items,portions)],
        'authorizations':[a['id'] for a in allowance],'plan':contract.plan,
        'minimum_basis':contract.minimum_sales,'basis_contract':contract.ref
    }


def current_plan(ctx, data):
    month = data.get('month') or ctx.today[:7]
    monthly = period.selection(ctx,{'month':month})
    method = data.get('distribution','sales')
    currency,raw = accounts(ctx,monthly,data)
    names = list(dict.fromkeys(c['tenant'] for c in raw))
    merchants = [office.creditor(ctx,k,monthly.end) for k in names]
    portfolio = Portfolio.open(merchants,[],calendar=asdict(agreements.calendar(ctx)))
    day_counts = use_days(ctx,raw,monthly)
    items = []
    lookup = {}
    discounts = grants(ctx,month,currency)
    by_section = defaultdict(list)
    for record in raw:
        terms = agreements.contract(record,portfolio.archive)
        group = terms.billing_group or terms.ref
        if data.get('billing_group') and group!=data['billing_group']:
            continue
        account = Position(record,terms,day_counts[terms.ref])
        by_section[terms.seller,group].append(account)
        lookup[terms.ref] = account
    for line in signed_rows(ctx,raw,monthly):
        if line['contract'] in lookup:
            lookup[line['contract']].apply(line)
    for pair,entries in sorted(by_section.items()):
        active = [p for p in entries if p.days or p.sheets]
        if not active:
            continue
        base = active[-1]
        rate = base.rate
        if not (rate.monthly_fee or rate.minimum_sales or rate.cycle=='monthly' or discounts[pair]):
            continue
        plan = combine(active,base,monthly,portfolio,discounts[pair],method,len(items)+1)
        plan['previous'] = ctx.rows(
            """SELECT id,store_id,state,due,posted FROM mall.mall_rent
               WHERE tenant=? AND billing_group=? AND currency=? AND month=?
               AND state IN ('approved','proposed')""",(*pair,currency,month))
        items.append(plan)
    totals = {
        key:sum(r[key] for r in items) for key in (
            'net_sales','net','commission','floor','top_up','monthly_fee','discount','rent','area_days')
    }
    return {'month':month,'currency':currency,'groups':len(items),'rows':items,'totals':totals}


@get('/mall/rent/preview')
def forecast(ctx):
    return current_plan(ctx,ctx.data)


@post('/mall/allowances')
def request(ctx):
    tenant,group,month,value,reason = ctx.fields('tenant','billing_group','month','amount','reason')
    key = ctx.serial('MAL')
    ctx.db.execute(
        """INSERT INTO mall.mall_allowance(id,store_id,tenant,currency,billing_group,
           month,amount,reason,operator,created,status) VALUES(?,?,?,?,?,?,?,?,?,?,'review')""",
        (key,ctx.store_id,tenant,ctx.store['currency'],group,month,int(value),reason,
         office.clerk(ctx),ctx.now))
    office.log(ctx,'rent',key,'discount',reason,tenant=tenant,body={'amount':value,'month':month})
    return allowance(ctx,key)


@get('/mall/allowances')
def list_allowances(ctx):
    sql = 'SELECT * FROM mall.mall_allowance WHERE store_id=?'
    args = [ctx.store_id]
    for name in ('tenant','billing_group','status','month','posted_to'):
        if ctx.data.get(name):
            sql += ' AND '+name+'=?'
            args.append(ctx.data[name])
    return ctx.page(sql,args,order='month DESC,id DESC')


@get('/mall/allowances/<key>')
def allowance(ctx, key):
    return ctx.one('SELECT * FROM mall.mall_allowance WHERE id=?',(key,),missing='没有此份减免申请')


@post('/mall/allowances/<key>/review')
def decision(ctx, key):
    action, = ctx.fields('action')
    state = 'approved' if action=='approve' else 'returned'
    ctx.db.execute(
        'UPDATE mall.mall_allowance SET status=?,reviewer=?,approval=? WHERE id=?',
        (state,office.clerk(ctx),ctx.now,key))
    return allowance(ctx,key)


def file(ctx, row):
    key = ctx.serial('MRT')
    ctx.db.execute(
        """INSERT INTO mall.mall_rent(id,store_id,tenant,currency,billing_group,month,
           schedule,net,floor_value,basis,difference,monthly,supplement,discount,due,
           remarks,state,creator,created) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'proposed',?,?)""",
        (key,ctx.store_id,row['seller'],row['currency'],row['billing_group'],row['month'],encode(row),
         row['net_sales'],row['floor'],row['net'],row['shortfall'],row['monthly_fee'],
         row['top_up'],row['discount'],row['rent'],ctx.data.get('memo'),office.clerk(ctx),ctx.now))
    ctx.db.executemany(
        '''INSERT INTO mall.mall_share(rent,item,store_id,lease,contract,counter,
            sales,refunds,net,days,fee,portion,basis) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)''',
        ((key,i,p['store'],p['lease'],p['contract'],p['counter'],p['sales'],p['refunds'],
          p['net'],p['days'],p['fee'],p['portion'],p['basis'])
         for i,p in enumerate(row['participants'],1)))
    office.log(ctx,'rent',key,'new','合并月租 '+row['month'],tenant=row['seller'],
               body={'amount':row['rent'],'stores':row['stores']})
    return key


@post('/mall/rent')
def close(ctx):
    ctx.fields('month')
    scope = current_plan(ctx,ctx.data)
    issued = []
    for entry in scope['rows']:
        if entry['previous'] and not ctx.data.get('amend'):
            continue
        issued.append(file(ctx,entry))
    return {**scope,'issued':issued}


def details(ctx, key):
    row = ctx.one('SELECT * FROM mall.mall_rent WHERE id=?',(key,),missing='未登记月费单')
    row['schedule'] = json.loads(row['schedule'])
    row['shares'] = ctx.rows('SELECT * FROM mall.mall_share WHERE rent=? ORDER BY item',(key,))
    row['vouchers'] = json.loads(row['voucher'] or '[]')
    row['obligations'] = json.loads(row['obligation'] or '[]')
    return row


@get('/mall/rent')
def index(ctx):
    query = '''SELECT id,store_id,tenant,currency,billing_group,month,net,floor_value,basis,
               difference,monthly,supplement,discount,due,remarks,state,creator,created,
               authorized,posted FROM mall.mall_rent r WHERE (store_id=? OR EXISTS
               (SELECT 1 FROM mall.mall_share s WHERE s.rent=r.id AND s.store_id=?))'''
    args = [ctx.store_id,ctx.store_id]
    for col in ('tenant','month','billing_group','state'):
        if ctx.data.get(col):
            query += ' AND r.'+col+'=?'
            args.append(ctx.data[col])
    return ctx.page(query,args,order='month DESC,id DESC')


@get('/mall/rent/<key>')
def show(ctx, key):
    return details(ctx,key)


def post_charge(ctx, rent, share, date):
    entity = subsidiary(ctx,share['store_id'])
    journal.ensure_open(entity,date)
    partner = rent['tenant']
    amount = share['portion']
    description = rent['month']+' 联营月费与保底'
    voucher = journal.Voucher('mall-rent',rent['id'],description,office.clerk(ctx),date,'concession')
    voucher.line('2203',amount,'应付抵减',share['counter'],partner)
    voucher.line('6051',-amount,'柜组费用',share['counter'],partner)
    bill = voucher.post(entity)
    obligation = payables.record(
        entity,-amount,partner,'cost',date,rent['schedule']['due_at'],description,
        source=rent['id'],origin='rent',position=share['item'],counter=share['counter'],
        contract=share['contract'],lease=share['lease'],bill=bill)
    return bill,obligation


@post('/mall/rent/<key>/review')
def approve(ctx, key):
    action, = ctx.fields('action')
    item = details(ctx,key)
    if item['state']!='proposed':
        raise BusinessError('这份费用已经处理')
    day = ctx.data.get('posting_date') or item['schedule']['closed']
    vouchers = []
    obligations = []
    state = 'returned'
    if action=='approve':
        state = 'approved'
        for share in item['shares']:
            if not share['portion']:
                continue
            bill,doc = post_charge(ctx,item,share,day)
            vouchers.append(bill)
            obligations.append(doc)
        ctx.db.executemany(
            'UPDATE mall.mall_allowance SET posted_to=? WHERE id=?',
            ((key,ref) for ref in item['schedule']['authorizations']))
    ctx.db.execute(
        '''UPDATE mall.mall_rent SET state=?,authorized=?,posted=?,voucher=?,obligation=?
           WHERE id=?''',(state,office.clerk(ctx),ctx.now,encode(vouchers),encode(obligations),key))
    office.log(ctx,'rent',key,state,'月费审核',tenant=item['tenant'],body={'charges':obligations})
    return details(ctx,key)


@post('/mall/rent/<key>/cancel')
def reverse(ctx, key):
    item = details(ctx,key)
    if item['state']!='approved':
        raise BusinessError('只有已扣月租支持冲销')
    day = ctx.data.get('posting_date',ctx.today)
    returns = []
    for code in item['vouchers']:
        current = journal.detail(ctx,code)
        shop = subsidiary(ctx,current['store_id'])
        journal.ensure_open(shop,day)
        reversal = closing.reverse_voucher(shop,code,key,day)
        returns.append(reversal)
        ctx.db.execute(
            "UPDATE mall.mall_obligation SET status='reversed',reversal=? WHERE book=?",
            (reversal,code))
    ctx.db.execute('UPDATE mall.mall_allowance SET posted_to=NULL WHERE posted_to=?',(key,))
    ctx.db.execute(
        "UPDATE mall.mall_rent SET state='cancelled',reversal=? WHERE id=?",(encode(returns),key))
    office.log(ctx,'rent',key,'cancel','已冲销月费',tenant=item['tenant'],body={'vouchers':returns})
    return details(ctx,key)
