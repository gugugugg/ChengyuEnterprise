"""会籍承接与家庭共享。"""

from infrastructure.runtime import BusinessError
from infrastructure.transport import get, post
from services.membership import points, wallet, profiles
from resources.club import TIERS


def merge_estimate(ctx,source,target):
    if source==target:
        raise BusinessError('请选择另一个要保留的会员档案')
    actor = profiles.member(ctx,source,active=True)
    primary = profiles.member(ctx,target,active=True)
    if actor['currency'] != primary['currency']:
        raise BusinessError('不同币种储值不能合并')
    tier = max((actor['tier'],primary['tier']),key=lambda t:TIERS.index(t))
    return {
        'source_id': source,'target_id':target,'currency':primary['currency'],
        'source_name': actor['name'],'target_name':primary['name'],
        'transferred_balance':actor['balance'],'transferred_points':actor['points'],
        'balance':actor['balance']+primary['balance'],
        'points':actor['points']+primary['points'],'tier':tier,
        'lifetime_spend':actor['lifetime_spend']+primary['lifetime_spend'],
        'lifetime_visits':actor['lifetime_visits']+primary['lifetime_visits']
    }


@post('/members/<key>/merge-preview')
def preview(ctx,key):
    target, = ctx.fields('target_id')
    return merge_estimate(ctx,key,target)


@post('/members/<key>/merge')
def merge(ctx,key):
    target, = ctx.fields('target_id')
    result = merge_estimate(ctx,key,target)
    moved = result['transferred_balance']
    value = result['transferred_points']
    link = ctx.serial('MR')
    if moved:
        wallet.move(ctx,key,-moved,'merge-debit','余额合并转出',link,'transfer')
        wallet.move(ctx,target,moved,'merge-credit','余额合并转入',link,'transfer')
    if value:
        points.award(ctx,key,-value,'merge-debit',link,'积分合并转出')
        points.award(ctx,target,value,'merge-credit',link,'积分合并转入')
    ctx.db.execute(
        '''UPDATE customer SET status='merged',merged_into=?,updated_at=? WHERE id=?''',
        (target,ctx.now,key))
    ctx.db.execute(
        'UPDATE customer SET tier=?,lifetime_spend=?,lifetime_visits=?,updated_at=? WHERE id=?',
        (result['tier'],result['lifetime_spend'],result['lifetime_visits'],ctx.now,target))
    ctx.db.execute(
        "UPDATE coupon SET member_id=? WHERE member_id=? AND status='issued'", (target,key))
    ctx.db.execute(
        'UPDATE identity_card SET member_id=? WHERE member_id=? AND status=?',(target,key,'active'))
    ctx.db.execute(
        '''INSERT INTO customer_merge VALUES(?,?,?,?,?,?,?,?,?,'posted')''',
        (link,key,target,ctx.store_id,ctx.data.get('operator','会籍部'),value,moved,ctx.now,
         ctx.data.get('reason','客户申请合并')))
    profiles.note(ctx,key,'merge',field='merged_into',new=target)
    profiles.note(ctx,target,'receive',field='merged_from',new=key)
    return {**profiles.profile(ctx,target),'merge_id':link,'source_id':key}


@get('/members/<key>/links')
def joined(ctx,key):
    rows=ctx.rows(
        '''SELECT m.*,a.name AS source_name,b.name AS target_name
           FROM customer_merge m JOIN customer a ON m.source_id=a.id JOIN customer b ON m.target_id=b.id
           WHERE m.source_id=? OR m.target_id=? ORDER BY created_at DESC''',(key,key))
    return rows


@get('/members/<key>/orders')
def customer_receipts(ctx,key):
    keys=[key] + [r[0] for r in ctx.db.execute(
        "SELECT source_id FROM customer_merge WHERE target_id=? AND status='posted'", (key,))]
    where=','.join('?' for _ in keys)
    return ctx.page('SELECT * FROM ticket WHERE member_id IN ('+where+')',keys,
                    order='created_at DESC,id DESC')


@post('/households')
def create(ctx):
    owner, title=ctx.fields('owner_id','title')
    profiles.member(ctx,owner,active=True)
    group=ctx.serial('HG')
    ctx.db.execute(
        "INSERT INTO club_group VALUES(?,?,?,'active',?,?,?,?)",
        (group,title,owner,ctx.now,ctx.store_id,int(ctx.data.get('shared',True)),ctx.data.get('note')))
    ctx.db.execute("INSERT INTO club_link VALUES(?,?,'本人',?,NULL,NULL)",(group,owner,ctx.now))
    return view(ctx,group)


def active_group(ctx,key):
    return ctx.one(
        "SELECT * FROM club_group WHERE id=? AND status='active'",(key,),missing='家庭组不存在')


@get('/households/<key>')
def view(ctx,key):
    row=active_group(ctx,key)
    linked=ctx.rows(
        '''SELECT l.*,c.name,c.status,c.points,c.tier FROM club_link l JOIN customer c
           ON c.id=l.member_id WHERE group_id=? AND closed IS NULL ORDER BY joined''',(key,))
    row['members']=linked
    row['available']=sum(m['points'] for m in linked) if row['shared'] else 0
    return row


@post('/households/<key>/join')
def join(ctx,key):
    who, relation=ctx.fields('member_id','relation')
    group=active_group(ctx,key)
    owner=profiles.member(ctx,group['owner_id'])
    actor=profiles.member(ctx,who,active=True)
    if actor['region']!=owner['region']:
        raise BusinessError('家庭共享限定在本地区')
    if ctx.value('SELECT 1 FROM club_link WHERE member_id=? AND closed IS NULL',(who,)):
        raise BusinessError('此会籍已关联家庭')
    ctx.db.execute(
        '''INSERT INTO club_link(group_id,member_id,relation,joined,allowance) VALUES(?,?,?,?,?)
           ON CONFLICT(group_id,member_id) DO UPDATE SET relation=excluded.relation,
             joined=excluded.joined,closed=NULL,allowance=excluded.allowance''',
        (key,who,relation,ctx.now,ctx.data.get('allowance')))
    profiles.note(ctx,who,'join-household',field='group',new=key)
    return view(ctx,key)


@post('/households/<key>/leave')
def leave(ctx,key):
    who,=ctx.fields('member_id')
    group=active_group(ctx,key)
    if group['owner_id']==who:
        raise BusinessError('组主请先移交')
    ctx.db.execute('UPDATE club_link SET closed=? WHERE group_id=? AND member_id=?',(ctx.now,key,who))
    profiles.note(ctx,who,'leave-household',field='group',old=key)
    return view(ctx,key)


@post('/households/<key>/owner')
def owner(ctx,key):
    successor,=ctx.fields('member_id')
    before=active_group(ctx,key)
    profiles.member(ctx,successor,active=True)
    if not ctx.value(
        'SELECT 1 FROM club_link WHERE member_id=? AND group_id=? AND closed IS NULL',(successor,key)):
        raise BusinessError('先将新组主加入本组')
    ctx.db.execute('UPDATE club_group SET owner_id=? WHERE id=?',(successor,key))
    profiles.note(ctx,successor,'owner',field='group',old=before['owner_id'],new=successor)
    return view(ctx,key)


@post('/households/<key>/share')
def transfer(ctx,key):
    source,target,count=ctx.fields('source_id','target_id','points')
    group=view(ctx,key)
    members={m['member_id']:m for m in group['members']}
    if not group['shared'] or source not in members or target not in members or source==target:
        raise BusinessError('家庭成员未启用共享')
    count=int(count)
    if count<=0:
        raise BusinessError('转赠积分须大于0')
    allowance=members[source]['allowance']
    if allowance is not None and count>allowance:
        raise BusinessError('转赠超过成员月度限额')
    profiles.member(ctx,source,active=True)
    profiles.member(ctx,target,active=True)
    ref=ctx.serial('HS')
    points.award(ctx,source,-count,'share',ref,'家庭积分转出')
    points.award(ctx,target,count,'receive',ref,'家庭积分转入')
    return view(ctx,key)
