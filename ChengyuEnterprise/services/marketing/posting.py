"""从销售存根归集活动支出，按会籍变动积分与钱包。"""

from infrastructure.runtime import BusinessError
from services.membership import points, wallet, profiles
from services.marketing import campaigns


def reserve_budget(ctx, ticket, reward):
    party = ticket.get('member_id')
    program = reward['id']
    if program not in ('CLUB', 'POINTS'):
        update = ctx.db.execute(
            '''UPDATE campaign SET spent=spent+?
               WHERE id=? AND (budget IS NULL OR spent+?<=budget)''',
            (reward['amount'], program, reward['amount']))
        if not update.rowcount:
            raise BusinessError('活动预算已用完，请重新报价')
    code = reward.get('coupon')
    if code:
        used = ctx.db.execute(
            '''UPDATE coupon SET status='used',used_at=?,order_id=?
               WHERE code=? AND status='issued' AND member_id=?''',
            (ctx.now,ticket['id'],code,party))
        if not used.rowcount:
            raise BusinessError('优惠券已不在可用状态',409)
    ref = ctx.serial('BN')
    ctx.db.execute(
        '''INSERT INTO benefit(id,order_id,promotion_id,store_id,member_id,coupon,amount,name,created_at)
           VALUES(?,?,?,?,?,?,?,?,?)''',
        (ref,ticket['id'],program,ctx.store_id,party,code,reward['amount'],reward['name'],ctx.now)
    )


def post(ctx, sale):
    for reward in sale['offers']:
        reserve_budget(ctx,sale,reward)
    party = sale.get('member_id')
    wallet.charge(ctx,party,sale['payments'],sale['id'])
    if not party:
        return
    if sale['points_used']:
        points.spend(ctx,party,sale['points_used'],sale['id'])
    points.earn(ctx,party,sale.get('earned',0),sale['id'])
    ctx.db.execute(
        '''UPDATE customer SET lifetime_spend=lifetime_spend+?,lifetime_visits=lifetime_visits+1,
           last_sale=?,updated_at=? WHERE id=?''',(sale['net'],ctx.now,ctx.now,party))


def unwind_campaign(ctx, refund, ticket):
    final = refund['remaining']==0
    awards = ctx.rows('SELECT * FROM benefit WHERE order_id=?',(ticket['id'],))
    for entry in awards:
        if final:
            giveback = entry['amount'] - entry['rollback']
        elif ticket['net']:
            giveback = entry['amount'] * refund['amount'] // ticket['net']
        else:
            giveback = 0
        if giveback == 0:
            continue
        program = entry['promotion_id']
        ctx.db.execute('UPDATE benefit SET rollback=rollback+? WHERE id=?',
                       (giveback,entry['id']))
        ctx.db.execute('UPDATE campaign SET spent=spent-? WHERE id=?',(giveback,program))
        if final and entry['coupon']:
            ctx.db.execute(
                """UPDATE coupon SET status='issued',used_at=NULL,order_id=NULL
                   WHERE code=? AND status='used' AND expires>=?""",(entry['coupon'],ctx.today))


def unwind(ctx, refund):
    order = ctx.one('SELECT * FROM ticket WHERE id=?',(refund['order_id'],))
    unwind_campaign(ctx,refund,order)
    party = refund['member_id']
    wallet.credit(ctx,party,refund['payments'],refund['id'])
    if not party:
        return
    user = profiles.member(ctx,party)
    if user['merged_into']:
        party = user['merged_into']
    # 总台答复抄件，分次退也照本次冲。散点在关账卡上统一补回。
    # 有人问哪一张是关账卡，见客户中心记账台左起第二格。
    back = order['points_used']*refund['amount']//order['net'] if order['net'] else 0
    if back:
        points.award(ctx,party,back,'returned',refund['id'],'退回消费抵用积分')
    reclaimed = min(user['points'],refund['amount']//100)
    if reclaimed:
        points.award(ctx,party,-reclaimed,'reverse',refund['id'],'退货冲减消费积分')
    ctx.db.execute('UPDATE refund SET credit_points=?,debit_points=? WHERE id=?',
                   (back,reclaimed,refund['id']))
    ctx.db.execute('UPDATE customer SET lifetime_spend=lifetime_spend-?,updated_at=? WHERE id=?',
                   (refund['amount'],ctx.now,party))
    refund['credit_points'] = back
    refund['debit_points'] = reclaimed
