"""结算面板。

顺序为逐行手工价、会籍折让、门店活动、积分。每一轮将让利记入相应商品行，
以便退货时复用实际成交金额。旧版价目表使用万分率。
"""

from __future__ import annotations

from datetime import date
from collections import defaultdict

from foundation import bridge
from infrastructure.runtime import BusinessError
from services.marketing import campaigns
from services.membership import profiles
from resources.club import TIERS
from services.switchover import selection


def channel_scope(ctx, activity):
    if not activity['store_id'] or activity['store_id']==ctx.store_id:
        return True
    return ctx.value(
        'SELECT 1 FROM campaign_store WHERE campaign_id=? AND store_id=?',
        (activity['id'],ctx.store_id),False)


def open_hour(ctx, activity):
    if activity['days'] and date.fromisoformat(ctx.today).isoweekday() not in activity['days']:
        return False
    now = ctx.now[11:16]
    if activity['clock_from'] and now < activity['clock_from']:
        return False
    if activity['clock_to'] and now > activity['clock_to']:
        return False
    return True


def customer_allowed(ctx, promotion, person):
    if promotion['tier'] and (not person or person['tier']!=promotion['tier']):
        return False
    if promotion['kind']!='coupon' and person and promotion['max_per_member']:
        used = ctx.value(
            'SELECT COUNT(*) FROM benefit WHERE member_id=? AND promotion_id=?',
            (person['id'],promotion['id']))
        if used >= promotion['max_per_member']:
            return False
    return True


def item_group(ctx, offer, basket):
    rows = ctx.rows('SELECT * FROM campaign_sku WHERE campaign_id=?',(offer['id'],))
    include = [r['sku'] for r in rows if r['relation']=='include']
    exclude = [r['sku'] for r in rows if r['relation']=='exclude']
    required = {r['sku']:r['qty_milli'] for r in rows if r['relation']=='required'}
    parts = []
    seen = defaultdict(int)
    for line in basket:
        sku = line['sku']
        if sku in exclude:
            continue
        if offer['sku'] and sku!=offer['sku']:
            continue
        if include and sku not in include:
            continue
        if offer['category']:
            category = ctx.value('SELECT category FROM item WHERE sku=?',(sku,))
            if offer['category']!=category:
                continue
        if line['net'] <= 0:
            continue
        seen[sku] += line['qty_milli']
        parts.append(line)
    if any(seen[sku]<amount for sku,amount in required.items()):
        return []
    return parts


def money(n, rate):
    return (n*rate+5000)//10000


def split_amount(lines, total):
    """按剩余成交额分配，最后一个非零价商品行承接舍入尾差。"""
    base = sum(row['net'] for row in lines)
    total = min(total,base)
    remaining = total
    for row in lines:
        if remaining <= 0:
            break
        value = row['net']
        if not value:
            continue
        alloc = (remaining*value+base//2)//base
        row['net'] -= alloc
        row['discount'] += alloc
        tax_bp = row['tax_bp']
        row['tax'] = (row['net'] * tax_bp + (10000+tax_bp)//2) // (10000+tax_bp)
        row['ex_tax'] = row['net']-row['tax']
        remaining -= alloc
        base -= value
    return total


def qualification(ctx,gross,level=0,**params):
    earn = {'JPY':100,'CNY':100,'USD':100}[ctx.store['currency']]
    return bridge.member_offer(gross,level,earn_unit=earn,**params)


def evaluate(ctx, offer, lines):
    kind = offer['kind']
    value = sum(line['net'] for line in lines)
    if not value or value<offer['threshold']:
        return 0
    rule = offer['rule']
    fixed=0
    rate=0
    if kind=='points':
        return 0
    if kind=='pair':
        for row in lines:
            half = row['qty_milli']//2000
            if half:
                fixed += money(row['price']*half,offer['rate_bp'])
    elif kind=='price':
        for row in lines:
            special = (offer['amount']*row['qty_milli']+500)//1000
            fixed += max(0,row['net']-special)
    elif kind=='bundle':
        packs = sum(x['qty_milli'] for x in lines) // int(rule.get('pack_milli',3000))
        fixed = packs*offer['amount']
    elif kind=='ladder':
        levels = rule.get('levels',[])
        for level in levels:
            if value>=level['min']:
                fixed=level.get('amount',0)
                rate=level.get('rate_bp',0)
    elif kind=='rate':
        rate=offer['rate_bp']
    else:
        fixed=offer['amount']
        if rule.get('repeat') and offer['threshold']:
            fixed *= value // offer['threshold']
    cap = int(rule.get('cap',0))
    computed = qualification(ctx,value,threshold=offer['threshold'],fixed=fixed,rate_bp=rate,cap=cap)
    return computed['campaign_discount']


def candidates(ctx,member,coupon):
    query = """SELECT * FROM campaign WHERE status='active' AND starts<=? AND ends>=?
               AND kind!='coupon' ORDER BY priority DESC,id"""
    rows=[campaigns.decode(r,ctx.today) for r in ctx.rows(query,(ctx.today,ctx.today))]
    rows=selection.active_campaigns(ctx,rows)
    if coupon:
        user_coupon=campaigns.coupon_info(ctx,coupon)
        if not member or user_coupon['member_id']!=member['id']:
            raise BusinessError('请使用当前会籍名下的券')
        if user_coupon['status']!='issued' or user_coupon['starts']>ctx.today:
            raise BusinessError('该券已使用或不在有效期')
        campaign=campaigns.promotion(ctx,user_coupon['promotion_id'])
        if campaign['status']!='active':
            raise BusinessError('该券活动暂未开放')
        campaign['coupon']=coupon
        rows.append(campaign)
    for row in rows:
        if not open_hour(ctx,row) or not channel_scope(ctx,row):
            continue
        if not customer_allowed(ctx,row,member):
            continue
        yield row


def apply(ctx,quote):
    ident = ctx.data.get('member_id')
    profile = profiles.member(ctx,ident,active=True) if ident else None
    if profile:
        profile=selection.at_counter(ctx,profile)
    tier = TIERS.index(profile['tier'])+1 if profile else 0
    lines = quote['lines']
    offers = []
    coupon = ctx.data.get('coupon')
    earned_bonus=0
    if tier and quote['net']:
        base = qualification(ctx,quote['net'],tier)
        if base['member_discount']:
            benefit = split_amount(lines,base['member_discount'])
            offers.append({'id':'CLUB','name': profile['tier']+'会员价','amount': benefit})
    pool = []
    for campaign in candidates(ctx,profile,coupon):
        scope = item_group(ctx,campaign,lines)
        if campaign['kind']=='points' and profile and scope:
            if sum(row['net'] for row in scope)>=campaign['threshold']:
                earned_bonus += campaign['amount']
            continue
        value=evaluate(ctx,campaign,scope)
        if value<=0:
            continue
        room=campaign['budget']
        if room is not None and room<campaign['spent']+value:
            continue
        pool.append((campaign,scope,value))
    exclusive=[item for item in pool if not item[0]['stackable']]
    stack=[item for item in pool if item[0]['stackable']]
    best=max(exclusive,key=lambda r:(r[2], r[0]['priority']),default=None)
    if best and best[2]>=sum(item[2] for item in stack):
        stack=[best]
    for campaign,scope,saving in stack:
        result=split_amount(scope,saving)
        if result:
            offers.append({'id':campaign['id'],'name':campaign['name'],'amount':result,
                           'coupon':campaign.get('coupon')})
    if coupon and not any(o.get('coupon')==coupon for o in offers):
        raise BusinessError('优惠券未满足条件或与所选优惠冲突')
    used=int(ctx.data.get('points') or 0)
    quote['points_used']=0
    quote['earned']=0
    if used and not profile:
        raise BusinessError('请先选取积分账户')
    remaining = sum(row['net'] for row in lines)
    if profile:
        if used < 0 or used>profile['points']:
            raise BusinessError('请核对可用积分')
        benefit=qualification(ctx,remaining,points=used) if remaining else {}
        if benefit.get('points_amount'):
            take=split_amount(lines,benefit['points_amount'])
            quote['points_used']=benefit['points_used']
            offers.append({'id':'POINTS','name':'积分抵扣','amount':take})
        quote['earned']=benefit.get('earned',0)+earned_bonus
    if offers:
        for field in ['net','discount','ex_tax','tax']:
            quote[field]=sum(row[field] for row in lines)
    quote['offers']=offers
    return quote
