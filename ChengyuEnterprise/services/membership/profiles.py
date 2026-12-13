"""门店会籍主档与介质管理。"""

from __future__ import annotations

import contextlib
from datetime import date
import re
from infrastructure.runtime import BusinessError, install, open_database
from infrastructure.transport import get, post
from resources.club import seed, TIERS


def setup(site):
    with contextlib.closing(open_database(site.master)) as db:
        install(db, 'members.sql')
        install(db, 'marketing.sql')
        with db:
            db.execute('BEGIN')
            seed(db, site, 50000 if site.profile == 'full' else 600)


def clean_phone(value):
    return re.sub(r'[ ()-]', '', value.strip())


def member(ctx, key, *, active=False):
    row = ctx.one('SELECT * FROM customer WHERE id=?', (key,), missing='会员编号未登记')
    if active and row['status'] != 'active':
        raise BusinessError('会员卡状态为' + {'merged':'已合并','frozen':'冻结'}.get(
            row['status'], '停用'), 409)
    return row


def note(ctx, member_id, kind, *, field=None, old=None, new=None, reason=None):
    ctx.db.execute(
        '''INSERT INTO customer_log(id,member_id,kind,store_id,operator,created_at,field,old,new,reason)
           VALUES(?,?,?,?,?,?,?,?,?,?)''',
        (ctx.serial('CL'),member_id,kind,ctx.store_id,ctx.data.get('operator','会籍专员'),
         ctx.now,field,old,new,reason or ctx.data.get('reason'))
    )


def lookup(ctx, identifier):
    token = str(identifier).strip()
    person = ctx.one('SELECT * FROM customer WHERE id=?', (token,))
    if person is None:
        mapped = ctx.one(
            """SELECT * FROM identity_card WHERE number=? AND status='active'""", (token,)
        )
        if mapped:
            person = member(ctx, mapped['member_id'])
        else:
            person = ctx.one(
                '''SELECT * FROM customer WHERE phone=? AND region=? AND status='active'
                   ORDER BY joined_at DESC LIMIT 1''',
                (clean_phone(token),ctx.store['region'])
            )
    if not person:
        raise BusinessError('找不到可用会籍',404)
    if person['merged_into']:
        person = member(ctx, person['merged_into'])
    return person


@get('/members')
def search(ctx):
    query = 'SELECT * FROM customer WHERE 1=1'
    args = []
    for field in ('region','status','tier','favorite_store','source'):
        if ctx.data.get(field):
            query += ' AND ' + field + '=?'
            args.append(ctx.data[field])
    if ctx.data.get('local') == '1':
        query += ' AND store_id=?'
        args.append(ctx.store_id)
    if ctx.data.get('q'):
        term = ctx.data['q'].strip()
        fragment = '%' + term + '%'
        query += ''' AND (name LIKE ? OR id LIKE ? OR phone LIKE ? OR id IN
                     (SELECT member_id FROM identity_card WHERE number LIKE ?))'''
        args.extend([fragment,fragment,'%'+clean_phone(term)+'%',fragment])
    if ctx.data.get('birthday'):
        query += ' AND substr(birthday,6,2)=?'
        args.append('%02d' % int(ctx.data['birthday']))
    if ctx.data.get('joined_since'):
        query += ' AND joined_at>=?'
        args.append(ctx.data['joined_since'])
    if ctx.data.get('with_points') == '1':
        query += ' AND points>0'
    sort = {'joined':'joined_at DESC,id','spend':'lifetime_spend DESC,id',
            'visits':'lifetime_visits DESC,id','birthday':'substr(birthday,6),id'}
    return ctx.page(query,args,order=sort.get(ctx.data.get('sort'),'id'))


@get('/members/<key>')
def profile(ctx, key):
    row = member(ctx,key)
    row['cards'] = ctx.rows(
        'SELECT * FROM identity_card WHERE member_id=? ORDER BY opened DESC', (key,))
    row['coupon_count'] = ctx.value(
        "SELECT COUNT(*) FROM coupon WHERE member_id=? AND status='issued'", (key,))
    row['next_expiry'] = ctx.value(
        "SELECT MIN(expiry) FROM points_lot WHERE member_id=? AND status='open' AND remaining>0",
        (key,))
    row['addresses'] = ctx.rows(
        '''SELECT * FROM contact_point WHERE member_id=? AND disabled=0
           ORDER BY preferred DESC,updated_at DESC''',(key,))
    return row


@get('/club/identify')
def identify(ctx):
    number, = ctx.fields('number')
    from services.switchover import selection
    result=selection.at_club(ctx,number,lookup)
    record=profile(ctx,result['id'])
    for field in ('tier','name','phone'):
        record[field]=result[field]
    return record


@post('/members')
def enroll(ctx):
    name, phone = ctx.fields('name','phone')
    mobile = clean_phone(phone)
    region = ctx.store['region']
    previous = ctx.one(
        "SELECT * FROM customer WHERE phone=? AND region=? AND status='active'",
        (mobile,region))
    if previous:
        raise BusinessError('此号码已经登记为 ' + previous['id'],409)
    birthday = ctx.data.get('birthday') or None
    if birthday:
        date.fromisoformat(birthday)
    key = ctx.serial('M')
    ctx.db.execute(
        '''INSERT INTO customer(id,name,phone,store_id,region,currency,tier,joined_at,
           birthday,favorite_store,email,opt_in,note,source,updated_at)
           VALUES(?,?,?,?,?,?,'普通',?,?,?,?,?,?,?,?)''',
        (key,name,mobile,ctx.store_id,region,ctx.store['currency'],ctx.now,birthday,
         ctx.data.get('favorite_store',ctx.store_id),ctx.data.get('email'),int(ctx.data.get('opt_in',False)),
         ctx.data.get('note',''),ctx.data.get('source','counter'),ctx.now)
    )
    card = ctx.data.get('card_number') or 'E' + key[1:]
    kind = 'plastic' if ctx.data.get('card_number') else 'mobile'
    ctx.db.execute(
        "INSERT INTO identity_card(number,member_id,kind,opened,status) VALUES(?,?,?,?,'active')",
        (card,key,kind,ctx.now))
    note(ctx,key,'join',field='card',new=card)
    return profile(ctx,key)


@post('/members/<key>/edit')
def edit(ctx, key):
    row = member(ctx,key,active=True)
    for field in ('name','phone','favorite_store','email','birthday','opt_in','note'):
        if field not in ctx.data:
            continue
        new = ctx.data[field]
        if field == 'phone':
            new = clean_phone(new)
        if field == 'birthday' and new:
            date.fromisoformat(new)
        if field == 'favorite_store' and new not in ctx.site.stores:
            raise BusinessError('请选择有效的常用门店')
        if new != row[field]:
            note(ctx,key,'amend',field=field,old=row[field],new=new)
            ctx.db.execute('UPDATE customer SET ' + field + '=?,updated_at=? WHERE id=?',
                           (new,ctx.now,key))
    return profile(ctx,key)


@post('/members/<key>/status')
def set_status(ctx, key):
    state, reason = ctx.fields('status','reason')
    profile_row = member(ctx,key)
    if state not in ('active','frozen') or profile_row['status']=='merged':
        raise BusinessError('会员状态不能直接变更')
    if state != profile_row['status']:
        ctx.db.execute('UPDATE customer SET status=?,updated_at=? WHERE id=?',(state,ctx.now,key))
        note(ctx,key,'state',field='status',old=profile_row['status'],new=state,reason=reason)
    return profile(ctx,key)


@get('/members/<key>/events')
def events(ctx, key):
    return ctx.page('SELECT * FROM customer_log WHERE member_id=?',(key,),order='created_at DESC,id DESC')


@post('/members/<key>/cards')
def add_card(ctx, key):
    number, = ctx.fields('number')
    member(ctx,key,active=True)
    ctx.db.execute(
        '''INSERT INTO identity_card(number,member_id,kind,opened,status,remark)
           VALUES(?,?,?,?,'active',?)''',
        (number,key,ctx.data.get('kind','plastic'),ctx.now,ctx.data.get('remark')))
    note(ctx,key,'issue',field='number',new=number)
    return profile(ctx,key)


@post('/members/<key>/cards/<number>')
def card_status(ctx, key, number):
    mode, = ctx.fields('action')
    card = ctx.one('SELECT * FROM identity_card WHERE member_id=? AND number=?',
                   (key,number),missing='会员名下没有此卡')
    if mode=='replace':
        successor, = ctx.fields('new_number')
        ctx.db.execute(
            "INSERT INTO identity_card(number,member_id,kind,opened,status) VALUES(?,?,?,?,'active')",
            (successor,key,card['kind'],ctx.now))
        ctx.db.execute(
            "UPDATE identity_card SET status='replaced',successor=?,closed=? WHERE number=?",
            (successor,ctx.now,number))
        note(ctx,key,mode,field='number',old=number,new=successor)
    elif mode in ('lose','restore','close'):
        state = {'lose':'lost','restore':'active','close':'closed'}[mode]
        if card['status']=='closed':
            raise BusinessError('卡片已注销')
        ctx.db.execute('UPDATE identity_card SET status=?,closed=? WHERE number=?',
                       (state,ctx.now if mode=='close' else None,number))
        note(ctx,key,mode,field='number',old=card['status'],new=state)
    else:
        raise BusinessError('未知卡片业务')
    return profile(ctx,key)


@post('/members/<key>/addresses')
def add_address(ctx,key):
    name,phone,city,street = ctx.fields('name','phone','city','street')
    row = member(ctx,key,active=True)
    label = ctx.data.get('label','家庭')
    preferred = int(bool(ctx.data.get('preferred')))
    if preferred:
        ctx.db.execute('UPDATE contact_point SET preferred=0 WHERE member_id=?',(key,))
    key_id = ctx.serial('AD')
    ctx.db.execute(
        '''INSERT INTO contact_point(id,member_id,name,phone,region,city,street,postcode,label,
           preferred,disabled,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,0,?)''',
        (key_id,key,name,phone,ctx.data.get('region',row['region']),city,street,
         ctx.data.get('postcode'),label,preferred,ctx.now)
    )
    return ctx.one('SELECT * FROM contact_point WHERE id=?',(key_id,))


@post('/members/<key>/addresses/<ref>')
def amend_address(ctx,key,ref):
    original = ctx.one(
        'SELECT * FROM contact_point WHERE member_id=? AND id=?',(key,ref),missing='地址不存在')
    if ctx.data.get('preferred'):
        ctx.db.execute('UPDATE contact_point SET preferred=0 WHERE member_id=?',(key,))
    for column in ('preferred','disabled','name','phone','region','city','street','postcode','label'):
        if column in ctx.data:
            ctx.db.execute('UPDATE contact_point SET '+column+'=?,updated_at=? WHERE id=?',
                           (ctx.data[column],ctx.now,ref))
    return profile(ctx,key)


@get('/club/tiers')
def levels(ctx):
    return [{'id':index+1,'name':tier,'threshold':spend,'discount_bp':off}
            for index,(tier,spend,off) in enumerate(zip(TIERS,(0,100000,500000,1500000),(0,200,500,800)))]


@post('/members/<key>/tier')
def grade(ctx,key):
    new, reason = ctx.fields('tier','reason')
    source = member(ctx,key,active=True)
    if new not in TIERS:
        raise BusinessError('会籍等级不存在')
    start = ctx.data.get('start',ctx.today)
    until = ctx.data.get('until',str(int(start[:4])+1)+'-12-31')
    doc = ctx.serial('LV')
    ctx.db.execute(
        '''INSERT INTO grade_period(id,member_id,old_tier,tier,start,until,reason,
           qualifying_spend,visits,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)''',
        (doc,key,source['tier'],new,start,until,reason,
         source['lifetime_spend'],source['lifetime_visits'],ctx.now))
    ctx.db.execute('UPDATE customer SET tier=?,updated_at=? WHERE id=?',(new,ctx.now,key))
    note(ctx,key,'grade',field='tier',old=source['tier'],new=new)
    return profile(ctx,key)


@get('/members/<key>/tier')
def history(ctx,key):
    person = member(ctx,key)
    current = TIERS.index(person['tier'])
    due = levels(ctx)[current+1] if current+1<len(TIERS) else None
    return {
        'member_id':key, 'tier':person['tier'], 'next': due,
        'to_next':max(0,due['threshold']-person['lifetime_spend']) if due else 0,
        'records':ctx.rows(
            'SELECT * FROM grade_period WHERE member_id=? ORDER BY start DESC,created_at DESC',(key,))
    }
