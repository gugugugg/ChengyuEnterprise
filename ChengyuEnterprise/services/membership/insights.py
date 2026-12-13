"""会员经营分析。消费与退回以各自营业日入表。"""

from calendar import monthrange
from datetime import date, timedelta
from infrastructure.transport import get
from services.membership.profiles import member

GROUP_FIELDS = {
    'tier':'c.tier',
    'source':'c.source',
    'cohort':"substr(c.joined_at,1,7)",
    'shop':'c.store_id'
}


def window(ctx):
    begin = ctx.data.get('from',ctx.today[:7]+'-01')
    end = ctx.data.get('to',ctx.today)
    return begin,end


@get('/club/summary')
def overview(ctx):
    begin,end=window(ctx)
    day_segment=ctx.one(
        '''SELECT COUNT(*) AS customers,SUM(CASE WHEN substr(joined_at,1,10)
           BETWEEN ? AND ? THEN 1 ELSE 0 END) AS acquired,
           COALESCE(SUM(points),0) AS points, COALESCE(SUM(balance),0) AS balance,
           SUM(CASE WHEN status='active' THEN 1 ELSE 0 END) AS active
           FROM customer WHERE store_id=?''',(begin,end,ctx.store_id))
    tickets=ctx.one(
        '''SELECT COUNT(*) AS tickets,COUNT(DISTINCT member_id) AS shoppers,
           COALESCE(SUM(net),0) AS total,COALESCE(SUM(CASE WHEN member_id IS NOT NULL
           THEN net ELSE 0 END),0) AS club_sales,COUNT(member_id) AS member_tickets
           FROM ticket WHERE store_id=? AND business_date BETWEEN ? AND ?''',
        (ctx.store_id,begin,end))
    back=ctx.value(
        '''SELECT SUM(amount) FROM refund WHERE store_id=? AND member_id IS NOT NULL
           AND business_date BETWEEN ? AND ?''',(ctx.store_id,begin,end),0)
    return {
        'store_id':ctx.store_id,'from':begin,'to':end,**day_segment,**tickets,
        'member_returns':back,'member_net':tickets['club_sales']-back,
        'penetration_bp':10000*tickets['club_sales']//tickets['total'] if tickets['total'] else 0
    }


@get('/club/statistics')
def grouped(ctx):
    period=window(ctx)
    field=GROUP_FIELDS[ctx.data.get('by','tier')]
    sql = '''SELECT %s AS label,COUNT(DISTINCT c.id) AS customers,COUNT(t.id) AS tickets,
             COUNT(DISTINCT t.member_id) AS shoppers,coalesce(SUM(t.net),0) AS gross,
             COALESCE(SUM(t.discount),0) AS saved
             FROM customer c LEFT JOIN ticket t ON t.member_id=c.id AND t.business_date BETWEEN ? AND ?
             WHERE c.store_id=? GROUP BY label ORDER BY gross DESC''' % field
    rows=ctx.rows(sql,(*period,ctx.store_id))
    for row in rows:
        row['spend_per_order']=round(row['gross']/row['tickets']) if row['tickets'] else 0
        row['spend_per_person']=round(row['gross']/row['shoppers']) if row['shoppers'] else 0
    return rows


@get('/members/<key>/overview')
def highlights(ctx,key):
    actor=member(ctx,key)
    begin,end=window(ctx)
    args=[key,begin,end]
    visits=ctx.rows(
        '''SELECT store_id,count(*) AS visits,sum(net) AS total,
                  MAX(business_date) AS last_visit FROM ticket
           WHERE member_id=? AND business_date BETWEEN ? AND ? GROUP BY store_id
           ORDER BY visits DESC,last_visit DESC''',args)
    categories=ctx.rows(
        '''SELECT i.category,SUM(r.net) AS amount,SUM(r.qty_milli) AS quantity_milli,
                  COUNT(DISTINCT r.ticket_id) AS tickets
           FROM receipt_row r JOIN ticket t ON r.ticket_id=t.id JOIN item i USING(sku)
           WHERE member_id=? AND t.business_date BETWEEN ? AND ?
           GROUP BY i.category ORDER BY amount DESC''',args)
    frequent=ctx.rows(
        '''SELECT r.sku,r.name,COUNT(DISTINCT t.id) AS times,
                  SUM(r.qty_milli) AS qty_milli,SUM(r.net) AS amount
           FROM receipt_row r JOIN ticket t ON t.id=r.ticket_id
           WHERE t.member_id=? AND t.business_date BETWEEN ? AND ?
           GROUP BY r.sku ORDER BY times DESC,amount DESC LIMIT 15''',args)
    receipts=ctx.one(
        '''SELECT COUNT(*) AS tickets,COUNT(DISTINCT business_date) AS visiting_days,
                  COALESCE(SUM(net),0) AS sales,COALESCE(SUM(discount),0) AS savings,
                  COALESCE(SUM(points_used),0) AS points_used
           FROM ticket WHERE member_id=? AND business_date BETWEEN ? AND ?''',args)
    returns=ctx.value(
        '''SELECT SUM(amount) FROM refund WHERE member_id=? AND business_date BETWEEN ? AND ?''',args,0)
    return {
        'member_id':actor['id'],'name':actor['name'],'currency':actor['currency'],
        'tier':actor['tier'],'from':begin,'to':end,'visits':visits,
        'categories':categories,'frequent':frequent,'returns':returns,
        **receipts,'net':receipts['sales']-returns
    }


@get('/club/retention')
def retention(ctx):
    months=int(ctx.data.get('months',6))
    end=date.fromisoformat(ctx.data.get('to',ctx.today))
    current=end.replace(day=1)
    labels=[]
    for n in range(months):
        labels.insert(0,current.strftime('%Y-%m'))
        current=(current-timedelta(days=1)).replace(day=1)
    recent=ctx.rows(
        '''SELECT member_id,substr(business_date,1,7) AS segment,count(*) AS visits,
                  SUM(net)-SUM(refunded) AS net
           FROM ticket WHERE member_id IS NOT NULL AND store_id=? AND business_date>=?
           AND business_date<=? GROUP BY segment,member_id''',
        (ctx.store_id,labels[0]+'-01',end.isoformat()))
    groups={label:set() for label in labels}
    totals={label:0 for label in labels}
    for row in recent:
        if row['net']>0:
            groups[row['segment']].add(row['member_id'])
            totals[row['segment']]+=row['net']
    out=[]
    ever=set()
    previous=set()
    for label in labels:
        segment=groups[label]
        retained=len(segment & previous)
        out.append({
            'month':label,'active':len(segment),'first_in_period':len(segment-ever),
            'retained':retained,'returning':len((segment&ever)-previous),
            'dormant':len(previous-segment),
            'retention_bp':round(10000*retained/len(previous)) if previous else None,
            'amount':totals[label]
        })
        ever.update(segment)
        previous=segment
    return out
