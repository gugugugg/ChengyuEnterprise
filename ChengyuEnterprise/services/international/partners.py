"""跨区域往来协议、资金归口及开户行资料。"""

from infrastructure.runtime import BusinessError
from infrastructure.transport import get, post
from . import rates


SEED = [
    ('GT01', '集团常备商品供销', 'CNY', 'delivery', 7, 'net', 0, 0),
    ('GT02', '亚太陈列与场地委托', 'JPY', 'issue', 15, 'net', 8, 10),
    ('GT03', '境外代采及物流', 'USD', 'period', 2, 'gross', 12, 50),
    ('GT04', '周转物料回收', 'CNY', 'issue', 3, 'net', 0, 0),
]


def open_accounts(db, site):
    if db.execute('SELECT 1 FROM branch_account LIMIT 1').fetchone():
        return
    now = site.clock.iso()
    db.executemany(
        """INSERT INTO branch_agreement(code,name,settlement,source,due_days,processing,
            fee_bp,minimum,active_from,status,signed,author)
            VALUES(?,?,?,?,?,?,?,?,'1999-01-01','active',?,'资金中心')""",
        [(*row, now) for row in SEED])
    banks = {'CN':'云浦银行', 'JP':'波见银行', 'US':'Lakeside Pacific'}
    db.executemany(
        """INSERT INTO branch_account(store_id,account,bank,beneficiary,branch_no,operator,revised)
           VALUES(?,?,?,?,?,'资金中心',?)""",
        [(r['id'], r['region'] + '-' + str(r['accounting_no']), banks[r['region']],
          r['name'], r['id'], now) for r in site.stores.values()])


def storefront(ctx, key):
    if key not in ctx.site.stores:
        raise BusinessError('机构档案没有登记这家网点')
    return ctx.site.stores[key]


def bank(ctx, key):
    office = storefront(ctx, key)
    row = ctx.one('SELECT * FROM branch_account WHERE store_id=?', (key,))
    return {**row, 'currency':office['currency'], 'name':office['name'], 'region':office['region']}


@get('/intercompany/offices')
def offices(ctx):
    return [bank(ctx, key) for key in ctx.site.stores]


@post('/intercompany/account')
def register(ctx):
    account, name = ctx.fields('account','bank')
    store = ctx.store_id
    if ctx.data.get('treasury'):
        storefront(ctx, ctx.data['treasury'])
    ctx.db.execute(
        """UPDATE branch_account SET account=?,bank=?,treasury=?,beneficiary=?,
           branch_no=?,operator=?,revised=? WHERE store_id=?""",
        (account, name, ctx.data.get('treasury'), ctx.data.get('beneficiary',ctx.store['name']),
         ctx.data.get('branch_no'),rates.user(ctx),ctx.now,store))
    rates.note(ctx,'bank',store,'update',name)
    return bank(ctx, store)


def office_records(ctx):
    rows = []
    for company in offices(ctx):
        rows.append({
            'code':company['store_id'], 'account':company['account'], 'currency':company['currency'],
            'name':company['name'], 'region':company['region'], 'bank':company['bank'],
            'treasury':company.get('treasury') or ''
        })
    return rows


def get_agreement(ctx, key):
    return ctx.one('SELECT * FROM branch_agreement WHERE code=?', (key,), missing='往来协议未登记')


def agreements(ctx):
    return ctx.rows('''SELECT code,settlement,source,due_days,processing,fee_bp,minimum,
                     maximum,fixed,allow_offset,debit_account,credit_account FROM branch_agreement''')


def applicable(agreement, source, target, day):
    if agreement['status'] != 'active' or agreement['active_from'] > day:
        return False
    if agreement['active_to'] and agreement['active_to'] <= day:
        return False
    return (agreement['origin'] in (None,source) and agreement['destination'] in (None,target))


@get('/intercompany/agreements')
def list_agreements(ctx):
    rows = ctx.rows('SELECT * FROM branch_agreement ORDER BY status,code')
    day = rates.as_day(ctx.data.get('date',ctx.today))
    if ctx.data.get('destination'):
        return [row for row in rows if applicable(row, ctx.store_id, ctx.data['destination'], day)]
    return rows


@post('/intercompany/agreements')
def create(ctx):
    key, name, settlement = ctx.fields('code','name','settlement')
    record = ctx.data
    for branch in ('origin','destination'):
        if record.get(branch):
            storefront(ctx, record[branch])
    start = rates.as_day(record.get('active_from') or ctx.today)
    end = rates.as_day(record['active_to']) if record.get('active_to') else None
    source = record.get('source','delivery')
    processing = record.get('processing','net')
    if source not in ('issue','delivery','period') or processing not in ('net','gross'):
        raise BusinessError('请指定折算日和资金清算方式')
    ctx.db.execute(
        """INSERT INTO branch_agreement(code,name,origin,destination,settlement,source,due_days,
            fee_bp,minimum,maximum,fixed,allow_offset,processing,debit_account,credit_account,
            active_from,active_to,credit_limit,status,signed,author,notes)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'active',?,?,?)""",
        (key, name, record.get('origin'), record.get('destination'), rates.notation(settlement),
         source, int(record.get('due_days',0)), int(record.get('fee_bp',0)), int(record.get('minimum',0)),
         int(record.get('maximum',0)), int(record.get('fixed',0)), int(record.get('allow_offset',True)),
         processing, record.get('debit_account'), record.get('credit_account'), start, end,
         int(record.get('credit_limit',0)), ctx.now, rates.user(ctx), record.get('notes')))
    rates.note(ctx,'agreement',key,'signed',name)
    return get_agreement(ctx, key)


@get('/intercompany/agreements/<key>')
def overview(ctx, key):
    record = get_agreement(ctx, key)
    record['usage'] = ctx.rows(
        """SELECT origin,destination,currency,COUNT(*) AS documents,SUM(amount) AS balance,
                  MIN(issued) AS since FROM branch_order
           WHERE agreement=? AND status IN ('confirmed','pending','clearing')
           GROUP BY origin,destination,currency""",(key,))
    return record


@post('/intercompany/agreements/<key>/status')
def file_contract(ctx, key):
    status, = ctx.fields('status')
    record = get_agreement(ctx, key)
    if status not in ('active','closed','suspended'):
        raise BusinessError('协议状态仅有有效、终止和暂停')
    ctx.db.execute('UPDATE branch_agreement SET status=? WHERE code=?',(status, key))
    rates.note(ctx,'agreement',key,status,ctx.data.get('reason'),{'previous':record['status']})
    return overview(ctx, key)
