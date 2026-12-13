"""零售市场部活动排期、适用商品与电子券。"""

from datetime import date, timedelta
from infrastructure.runtime import BusinessError, encode
from infrastructure.transport import get, post
from services.membership.profiles import member
import json


KINDS = {
    'minus': '满额立减',
    'rate': '比例折让',
    'coupon': '定额券',
    'bundle': '组合购买',
    'ladder': '阶梯优惠',
    'pair': '第二件特惠',
    'points': '积分加赠',
    'price': '专享价',
}


def resolve_status(row, date_text):
    if row['status'] == 'paused':
        return 'paused'
    if row['starts'] > date_text:
        return 'scheduled'
    if row['ends'] < date_text:
        return 'expired'
    return 'active'


def decode(row, day):
    row['rule'] = json.loads(row['rule'] or '{}')
    row['days'] = json.loads(row['days'] or '[]')
    row['stackable'] = bool(row['stackable'])
    row['status'] = resolve_status(row, day)
    row['type_name'] = KINDS[row['kind']]
    return row


def promotion(ctx, key):
    row = ctx.one('SELECT * FROM campaign WHERE id=?', (key,), missing='找不到该营销活动')
    return decode(row, ctx.today)


def log(ctx, key, text, before=None, after=None):
    ctx.db.execute('INSERT INTO campaign_log VALUES(?,?,?,?,?,?,?)',
                   (ctx.serial('CM'),key,ctx.now,ctx.data.get('operator','市场部'),text,before,after))


@get('/promotion-types')
def types(ctx):
    return [{'kind':key, 'name':value} for key,value in KINDS.items()]


@get('/promotions')
def search(ctx):
    sql = 'SELECT * FROM campaign WHERE 1=1'
    args = []
    status = ctx.data.get('status')
    if status == 'paused':
        sql += " AND status='paused'"
    elif status == 'active':
        sql += " AND status!='paused' AND starts<=? AND ends>=?"
        args.extend([ctx.today,ctx.today])
    elif status == 'scheduled':
        sql += " AND status!='paused' AND starts>?"
        args.append(ctx.today)
    elif status == 'expired':
        sql += " AND status!='paused' AND ends<?"
        args.append(ctx.today)
    if ctx.data.get('store_id'):
        sql += ''' AND (store_id=? OR store_id IS NULL OR id IN (
                   SELECT campaign_id FROM campaign_store WHERE store_id=?))'''
        args.extend([ctx.store_id,ctx.store_id])
    for col in ('tier','category','kind','sku'):
        if ctx.data.get(col):
            sql += ' AND ' + col + '=?'
            args.append(ctx.data[col])
    if ctx.data.get('q'):
        sql += ' AND (name LIKE ? OR id LIKE ?)'
        args.extend(['%'+ctx.data['q']+'%']*2)
    return ctx.page(sql,args,order='created_at DESC,id DESC',
                    convert=lambda row:decode(row,ctx.today))


@get('/promotions/<key>')
def details(ctx,key):
    row = promotion(ctx,key)
    row['products'] = ctx.rows(
        '''SELECT c.sku,c.relation,c.qty_milli,i.name FROM campaign_sku c JOIN item i USING(sku)
           WHERE campaign_id=? ORDER BY relation,sku''', (key,))
    row['stores'] = [value[0] for value in
                     ctx.db.execute('SELECT store_id FROM campaign_store WHERE campaign_id=?',(key,))]
    row['history'] = ctx.rows('SELECT * FROM campaign_log WHERE campaign_id=? ORDER BY id',(key,))
    return row


def save_coverage(ctx,key,payload):
    if 'stores' in payload:
        ctx.db.execute('DELETE FROM campaign_store WHERE campaign_id=?',(key,))
        ctx.db.executemany(
            'INSERT INTO campaign_store(campaign_id,store_id) VALUES(?,?)',
            ((key,store) for store in payload['stores'])
        )
    if 'products' in payload:
        ctx.db.execute('DELETE FROM campaign_sku WHERE campaign_id=?',(key,))
        for line in payload['products']:
            if isinstance(line,str):
                line={'sku':line}
            ctx.db.execute(
                'INSERT INTO campaign_sku(campaign_id,sku,relation,qty_milli) VALUES(?,?,?,?)',
                (key,line['sku'],line.get('relation','include'),int(line.get('qty_milli',1000)))
            )


def prepare(ctx, values):
    kind = values['kind']
    if kind not in KINDS:
        raise BusinessError('营销活动类型不存在')
    starts = values.get('starts') or ctx.today
    ends = values.get('ends') or (date.fromisoformat(starts)+timedelta(days=30)).isoformat()
    if ends < starts:
        raise BusinessError('活动结束日期不能早于起始日')
    rate = int(values.get('rate_bp') or 0)
    amount = int(values.get('amount') or 0)
    if rate < 0 or rate > 10000 or amount < 0:
        raise BusinessError('请检查折让比例和优惠金额')
    if kind in ('minus','coupon') and not amount:
        raise BusinessError('请设置本次立减金额')
    shop = values.get('store_id',ctx.store_id)
    if shop == '*' or values.get('all_stores'):
        shop = None
    return {
        'id':ctx.serial('PR'),
        'name':values['name'],
        'kind':kind,
        'store_id':shop,'starts':starts,'ends':ends,
        'status':'paused' if values.get('status')=='paused' else 'active',
        'threshold':int(values.get('threshold') or 0),
        'amount':amount,'rate_bp':rate,'category':values.get('category') or None,
        'sku':values.get('sku') or None,'tier':values.get('tier') or None,
        'stackable':int(bool(values.get('stackable'))),
        'priority':int(values.get('priority',0)), 'days':encode(values.get('days') or []),
        'clock_from':values.get('clock_from'), 'clock_to':values.get('clock_to'),
        'budget':values.get('budget'), 'quota':values.get('quota'),
        'max_per_member':values.get('max_per_member'),
        'rule':encode(values.get('rule') or {}),
        'created_at':ctx.now,'updated_at':ctx.now,
        'created_by':ctx.data.get('operator','营销企划'),'remark':values.get('remark')
    }


@post('/promotions')
def publish(ctx):
    ctx.fields('name','kind')
    row = prepare(ctx,ctx.data)
    ctx.db.execute(
        '''INSERT INTO campaign(id,name,kind,store_id,starts,ends,status,threshold,amount,rate_bp,
           category,sku,tier,stackable,priority,days,clock_from,clock_to,budget,quota,max_per_member,
           rule,created_at,updated_at,created_by,remark)
           VALUES(:id,:name,:kind,:store_id,:starts,:ends,:status,:threshold,:amount,:rate_bp,
           :category,:sku,:tier,:stackable,:priority,:days,:clock_from,:clock_to,:budget,:quota,
           :max_per_member,:rule,:created_at,:updated_at,:created_by,:remark)''',
        row)
    key = row['id']
    save_coverage(ctx,key,ctx.data)
    log(ctx,key,'排期发布',None,row['status'])
    return details(ctx,key)


@post('/promotions/<key>/status')
def state(ctx,key):
    before = promotion(ctx,key)
    target, = ctx.fields('status')
    if target not in ('active','paused'):
        raise BusinessError('营销活动仅可暂停或重新启用')
    ctx.db.execute('UPDATE campaign SET status=?,updated_at=? WHERE id=?',(target,ctx.now,key))
    log(ctx,key,ctx.data.get('reason','排期调整'),before['status'],target)
    return details(ctx,key)


@post('/promotions/<key>/extend')
def extend(ctx,key):
    current = promotion(ctx,key)
    until, = ctx.fields('ends')
    if until < current['starts']:
        raise BusinessError('延期结束日不能早于活动起始日')
    ctx.db.execute('UPDATE campaign SET ends=?,updated_at=? WHERE id=?',(until,ctx.now,key))
    log(ctx,key,'变更截止日',current['ends'],until)
    return details(ctx,key)


@post('/promotions/<key>/scope')
def cover(ctx,key):
    promotion(ctx,key)
    save_coverage(ctx,key,ctx.data)
    log(ctx,key,'变更参与门店及商品')
    return details(ctx,key)


@post('/promotions/<key>/budget')
def finance(ctx,key):
    before = promotion(ctx,key)
    limit, = ctx.fields('budget')
    if int(limit)<before['spent']:
        raise BusinessError('总预算不能低于已经使用的额度')
    ctx.db.execute('UPDATE campaign SET budget=?,updated_at=? WHERE id=?',(limit,ctx.now,key))
    log(ctx,key,'调整活动投入',before['budget'],limit)
    return details(ctx,key)


def coupon_info(ctx,code):
    row = ctx.one(
        '''SELECT c.*,a.name,a.threshold,a.amount,a.category,a.sku
           FROM coupon c JOIN campaign a ON a.id=c.promotion_id WHERE code=?''',
        (code,),missing='优惠券号不存在')
    if row['status']=='issued' and row['expires']<ctx.today:
        row['status']='expired'
    return row


def issue(ctx,activity,key,source='desk'):
    customer = member(ctx,key,active=True)
    if activity['kind']!='coupon' or activity['status'] not in ('active','scheduled'):
        raise BusinessError('该活动当前无法发券')
    if activity['quota'] is not None and activity['issued']>=activity['quota']:
        raise BusinessError('本批优惠券已全部发完')
    if activity['tier'] and customer['tier']!=activity['tier']:
        raise BusinessError('会员不在领取范围')
    one = activity['max_per_member']
    serial=activity['id']
    if one:
        count = ctx.value(
            '''SELECT COUNT(*) FROM coupon WHERE promotion_id=? AND member_id=?
               AND status!='cancelled' ''',(serial,key))
        if count >= one:
            raise BusinessError('会员已达领取上限')
    expires=activity['ends']
    if activity['rule'].get('valid_days'):
        life=timedelta(days=int(activity['rule']['valid_days']))
        expires=min(expires,(date.fromisoformat(ctx.today)+life).isoformat())
    code=ctx.serial('CP')
    ctx.db.execute(
        '''INSERT INTO coupon(code,promotion_id,member_id,store_id,issued_at,starts,expires,status,source)
           VALUES(?,?,?,?,?,?,?,'issued',?)''',
        (code,serial,key,ctx.store_id,ctx.now,activity['starts'],expires,source))
    ctx.db.execute('UPDATE campaign SET issued=issued+1 WHERE id=?',(serial,))
    return coupon_info(ctx,code)


@post('/promotions/<key>/issue')
def grant(ctx,key):
    holder, = ctx.fields('member_id')
    return issue(ctx,promotion(ctx,key),holder)


@get('/members/<key>/coupons')
def coupons(ctx,key):
    rows=ctx.rows('SELECT code FROM coupon WHERE member_id=? ORDER BY issued_at DESC,code DESC',(key,))
    return [coupon_info(ctx,r['code']) for r in rows]


@get('/coupons/<key>')
def single(ctx,key):
    return coupon_info(ctx,key)


@post('/coupons/<key>/cancel')
def recall(ctx,key):
    coupon=coupon_info(ctx,key)
    if coupon['status']!='issued':
        raise BusinessError('优惠券不在可撤回状态')
    ctx.db.execute("UPDATE coupon SET status='cancelled' WHERE code=?",(key,))
    log(ctx,coupon['promotion_id'],'撤销发放 '+key)
    return coupon_info(ctx,key)


@post('/coupons/<key>/give')
def transfer(ctx,key):
    recipient, = ctx.fields('target_id')
    member(ctx,recipient,active=True)
    coupon=coupon_info(ctx,key)
    if coupon['status']!='issued':
        raise BusinessError('仅未使用券可转赠')
    promo=promotion(ctx,coupon['promotion_id'])
    if not promo['rule'].get('transferable'):
        raise BusinessError('活动不允许转赠')
    ctx.db.execute('UPDATE coupon SET member_id=?,transferred_from=? WHERE code=?',
                   (recipient,coupon['member_id'],key))
    return coupon_info(ctx,key)


@get('/promotions/<key>/usage')
def usage(ctx,key):
    activity=details(ctx,key)
    stats=ctx.one(
        '''SELECT count(*) AS orders,count(DISTINCT member_id) AS members,
           COALESCE(SUM(amount),0) AS gross,COALESCE(SUM(rollback),0) AS returns
           FROM benefit WHERE promotion_id=?''',(key,))
    by_store=ctx.rows(
        '''SELECT store_id,SUM(amount-rollback) AS amount,COUNT(*) AS tickets
           FROM benefit WHERE promotion_id=? GROUP BY store_id ORDER BY amount DESC''',(key,))
    issues=ctx.rows(
        'SELECT status,count(*) AS quantity FROM coupon WHERE promotion_id=? GROUP BY status',(key,))
    return {
        'id':key,'name':activity['name'],'spent':activity['spent'],'budget':activity['budget'],
        'issued':activity['issued'],'by_store':by_store,'coupons':issues,'performance':stats
    }
