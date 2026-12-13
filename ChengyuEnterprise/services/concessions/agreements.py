"""联营签约、续期与合同扣点。合同档使用门店结款机的费用科目。"""

from dataclasses import asdict, fields
from datetime import timedelta
import json

from foundation.abi import RegisterError
from foundation.periods import BankDays
from infrastructure.runtime import BusinessError, encode
from infrastructure.transport import get, post
from integrations.legacy.depstore.catalogue import Directory
from integrations.legacy.depstore.contracts import Covenant
from services.reporting import period
from . import office, tenancy


PROFILE_FIELDS = (
    'commission_bp','hold_bp','payment_days','hold_days','minimum','maximum','tiers','pricing',
    'monthly_fee','minimum_sales','top_up_bp','ignore_refunds','net_credit','cycle','month_day',
    'bank_days','service_bp','reserve_start','ceiling_held','include_tax','billing_group'
)


def calendar(ctx):
    rows = ctx.rows('SELECT date,mode FROM fx_bank_day WHERE region=?',(ctx.store['region'],))
    return BankDays(holidays=tuple(r['date'] for r in rows if r['mode']=='closed'),
                    makeup=tuple(r['date'] for r in rows if r['mode']!='closed'))


def conditions(row):
    settings = json.loads(row['terms']) if isinstance(row['terms'],str) else row['terms']
    return Covenant(
        ref=row['id'],seller=row['tenant'],counter=row['external_code'] or row['unit'],
        start=row['starts'],end=row['ends'] or '',store=row['store_id'],label=row['trade_name'],
        currency=row['currency'],plan=row['plan'],sequence=row['revision'],
        active=row['status']=='signed',contract_number=row['reference'] or '',
        **{k:settings[k] for k in PROFILE_FIELDS if k in settings}
    )


SELECT = '''SELECT c.*,l.tenant,l.external_code,l.store_id,l.trade_name,l.unit,l.space,
             t.name AS enterprise FROM mall.mall_contract c
             JOIN mall.counter_right l ON c.lease=l.id JOIN mall.tenant t ON t.id=l.tenant'''


def load(ctx, key):
    row = ctx.one(SELECT+' WHERE c.id=?',(key,),missing='未登记该联营合同')
    row['terms'] = json.loads(row['terms'])
    return row


def match(ctx, lease, day):
    return ctx.one(
        SELECT+""" WHERE c.lease=? AND c.status='signed' AND c.starts<=?
            AND (c.ends IS NULL OR c.ends>?) ORDER BY c.starts DESC,c.revision DESC LIMIT 1""",
        (lease,day,day))


def contract(row, profile=None):
    catalogue = profile or Directory()
    return conditions(row).expand(catalogue,row['store_id'])


def fees(agreement, bank, day, data):
    sales = int(data['sales'])
    refunds = int(data.get('refunds') or 0)
    net = sales-refunds
    calculation = agreement.charges({
        'sales':sales,'net':net,'tax':int(data.get('tax') or 0)
    })
    due = agreement.payment_day(day,bank)
    release = agreement.release_day(day,due,bank)
    return {
        **calculation,'due':due,'release':release,'total':net-calculation['fee']-calculation['service'],
        'sales':sales,'refunds':refunds,'net':net,'day':day,'currency':agreement.currency,
        'agreement':agreement.ref,'counter':agreement.counter,'tenant':agreement.seller
    }


@get('/mall/plans')
def profiles(ctx):
    catalogue = Directory()
    return {'plans':list(catalogue.contracts.values()),'fields':PROFILE_FIELDS,
            'region':ctx.store['region'],'currency':ctx.store['currency']}


@get('/mall/contracts')
def index(ctx):
    sql = SELECT+' WHERE l.store_id=?'
    args = [ctx.store_id]
    for col in ('status','profile','currency','lease','plan'):
        if ctx.data.get(col):
            sql += ' AND c.'+col+'=?'
            args.append(ctx.data[col])
    for col in ('tenant','unit','external_code'):
        if ctx.data.get(col):
            sql += ' AND l.'+col+'=?'
            args.append(ctx.data[col])
    if ctx.data.get('date'):
        sql += ' AND c.starts<=? AND (c.ends IS NULL OR c.ends>=?)'
        args.extend([ctx.data['date']]*2)
    return ctx.page(sql,args,order='c.starts DESC,c.id DESC',convert=decode)


def decode(row):
    row['terms'] = json.loads(row['terms'])
    return row


@get('/mall/contracts/<key>')
def catalogue(ctx, key):
    item = load(ctx,key)
    item['effective'] = asdict(contract(item))
    item['changes'] = ctx.rows(
        '''SELECT * FROM mall.mall_event WHERE ref=? ORDER BY seq''',(key,))
    item['linked'] = ctx.rows(
        '''SELECT id,revision,starts,ends,status,reference FROM mall.mall_contract
           WHERE lease=? AND id<>? ORDER BY revision DESC''',(item['lease'],key))
    return item


@get('/mall/leases/<lease>/terms')
def dated(ctx, lease):
    day = ctx.data.get('date') or ctx.today
    base = match(ctx,lease,day)
    if not base:
        raise BusinessError('当日无可用合同')
    return {'date':day,**decode(base),'effective':asdict(contract(base))}


def save(ctx, lease, parent=None):
    form = ctx.data
    settings = {**(parent['terms'] if parent else {}),**form.get('terms',{})}
    merged = {**(parent or {}),**form}
    plan = merged.get('plan','F01')
    if plan not in Directory().contracts:
        raise BusinessError('请选择已登记的扣点档次')
    number = ctx.serial('MCT')
    revision = 1+ctx.value('SELECT max(revision) FROM mall.mall_contract WHERE lease=?',(lease['id'],),0)
    first = merged.get('starts') or lease['starts']
    last = merged.get('ends') or lease['ends']
    if first<lease['starts'] or last and last<first:
        raise BusinessError('合同区间与进场时间不符')
    profile = merged.get('profile') or 'current'
    ctx.db.execute(
        '''INSERT INTO mall.mall_contract(id,lease,revision,reference,starts,ends,plan,currency,
           profile,terms,status,prepared,created,note,parent)
           VALUES(?,?,?,?,?,?,?,?,?,?,'draft',?,?,?,?)''',
        (number,lease['id'],revision,merged.get('reference') or number,first,last,plan,
         ctx.store['currency'],profile,encode(settings),office.clerk(ctx),ctx.now,form.get('memo'),
         parent['id'] if parent else None))
    office.log(ctx,'contract',number,'new','拟定第 %s 版联营合约'%revision,
               lease=lease['id'],tenant=lease['tenant'],body=settings)
    return catalogue(ctx,number)


@post('/mall/leases/<key>/contracts')
def issue(ctx, key):
    return save(ctx,tenancy.current(ctx,key))


@post('/mall/contracts/<key>/amend')
def revise(ctx, key):
    previous = load(ctx,key)
    return save(ctx,tenancy.current(ctx,previous['lease']),previous)


@post('/mall/contracts/<key>/review')
def endorse(ctx, key):
    action, = ctx.fields('action')
    record = load(ctx,key)
    entry = tenancy.current(ctx,record['lease'])
    if record['status']!='draft':
        raise BusinessError('本次申请已经处理')
    if action=='approve':
        if entry['status'] in ('withdrawn','ended'):
            raise BusinessError('铺位已退，无法签约')
        tenancy.agreement_space(ctx,entry)
        status = 'signed'
        ctx.db.execute(
            '''UPDATE mall.counter_right SET agreement=?,modified=?,
               status=CASE WHEN status='applied' THEN 'reserved' ELSE status END
               WHERE id=?''',(key,ctx.now,entry['id']))
    elif action=='return':
        status = 'returned'
    else:
        raise BusinessError('请选择签约或退回')
    ctx.db.execute(
        'UPDATE mall.mall_contract SET status=?,approved=?,signed=? WHERE id=?',
        (status,office.clerk(ctx),ctx.now,key))
    office.log(ctx,'contract',key,action,'联营合同审结',lease=entry['id'],tenant=entry['tenant'],
               body=ctx.data.get('memo'))
    return catalogue(ctx,key)


@post('/mall/contracts/<key>/estimate')
def estimate(ctx, key):
    terms = contract(load(ctx,key))
    dates = calendar(ctx)
    lines = ctx.data.get('days') or [ctx.data]
    output = []
    totals = {k:0 for k in ('sales','refunds','net','basis','fee','service','retention','payable')}
    for line in lines:
        result = fees(terms,dates,line.get('date') or ctx.today,line)
        output.append(result)
        for k in totals:
            totals[k] += result[k]
    return {'contract':key,'counter':terms.counter,'currency':terms.currency,
            'days':output,'terms':asdict(terms),'totals':totals}


@post('/mall/contracts/compare')
def compare(ctx):
    earlier,later,days = ctx.fields('before','after','days')
    records = [load(ctx,k) for k in (earlier,later)]
    terms = [contract(row) for row in records]
    first,second = map(asdict,terms)
    field_changes = [{'field':k,'before':first[k],'after':second[k]}
                     for k in PROFILE_FIELDS if first[k]!=second[k]]
    bank = calendar(ctx)
    lines = []
    totals = CounterBalances()
    for line in days:
        now = line.get('date',ctx.today)
        old,new = [fees(item,bank,now,line) for item in terms]
        effects = {k:new[k]-old[k] for k in totals.fields}
        totals.add(effects)
        lines.append({'date':now,'before':old,'after':new,'difference':effects})
    return {'before':earlier,'after':later,'changes':field_changes,'days':lines,'totals':totals.values}


class CounterBalances:
    fields = ('basis','fee','service','retention','payable','total')

    def __init__(self):
        self.values = dict.fromkeys(self.fields,0)

    def add(self, row):
        for k in self.fields:
            self.values[k] += row[k]


@get('/mall/renewals')
def reminders(ctx):
    first = ctx.data.get('as_of',ctx.today)
    through = (period.date_of(first)+timedelta(days=int(ctx.data.get('days',60)))).isoformat()
    expiring = ctx.rows(
        SELECT+""" WHERE l.store_id=? AND c.ends BETWEEN ? AND ? AND c.status='signed'
                 AND l.status<>'withdrawn' ORDER BY c.ends,l.unit,c.revision""",
        (ctx.store_id,first,through))
    waiting = []
    renewed = []
    for row in expiring:
        tomorrow = (period.date_of(row['ends'])+period.DAY).isoformat()
        follow = match(ctx,row['lease'],tomorrow)
        if follow and follow['id']!=row['id']:
            row['renewed'] = follow['id']
            renewed.append(decode(row))
        else:
            row['days'] = (period.date_of(row['ends'])-period.date_of(first)).days
            waiting.append(decode(row))
    return {'through':through,'date':first,'renewed':renewed,'waiting':waiting}
