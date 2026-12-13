"""营业顾客体验与企划部预算核对。"""

from g04_club import A,B,activity,give,line,patron,today,member


def lunch_window(v,a):
    promo=activity(v,kind='minus',name='夜间特价',amount=160,threshold=500,
                   clock_from='20:00',clock_to='11:00')
    value=v.post('/quote',lines=[line()])
    a.note(84,'促销引擎','跨日','夜班延续至次晨的优惠在营业时段内没有生效',
           'services/marketing/pricing.py::open_hour','直接按相同自然日比较时间，未识别跨午夜区间',
           '20:00到次日11:00的满五减1.6，在10点给鲜奶报价。',
           160,value['discount'],'233')
    v.post('/promotions/'+promo['id']+'/status',status='paused')
    promo=activity(v,kind='pair',name='第二件半价',amount=0,threshold=0,rate_bp=5000)
    together=v.post('/quote',lines=[line(count=2)])
    separate=v.post('/quote',lines=[line(),line()])
    a.note(85,'促销引擎','行聚合','相同货号分次扫码不能享第二件折扣',
           'services/marketing/pricing.py::evaluate','逐行取整对数，不按货号汇总数量',
           '第二件半价期间，比较数量2与同商品分两行各1的报价。',
           together['net'],separate['net'],'222')


def stackable(v,a):
    activity(v,kind='minus',name='会员日立减',amount=400,threshold=1000,stackable=True,priority=50)
    activity(v,kind='rate',name='折后再九折',amount=0,rate_bp=1000,threshold=0,stackable=True)
    basket=v.post('/quote',lines=[line()])
    a.note(86,'促销引擎','折后价','可叠加比例活动仍对立减前金额计算',
           'services/marketing/pricing.py::apply','候选阶段缓存减免额，逐项分配时未重算折后基数',
           '12.90元按优先级先减4元再九折，预期实收8.01元。',801,basket['net'],'233')
    larger=activity(v,kind='minus',name='仅限组合',threshold=0,amount=500,stackable=True,
                    rule={'cap':500},products=[{'sku':'P000001','relation':'required','qty_milli':1000},
                                                {'sku':'P000002','relation':'required','qty_milli':1000}])
    quoted=v.post('/quote',lines=[line(),line('P000002'),line('P000004')])
    single=v.post('/quote',lines=[line(),line('P000002')])
    v.post('/promotions/'+larger['id']+'/status',status='paused')
    no_bundle=v.post('/quote',lines=[line(),line('P000002'),line('P000004')])
    a.note(87,'促销引擎','组合归集','组合商品专享折让分到组合以外的饮料行',
           'services/marketing/pricing.py::item_group','符合 required 后返回整篮行，未限定组成组合的商品',
           '鲜奶吐司组合另减5元，额外买一瓶气泡水，比较参加活动和暂停时气泡水行的折扣。',
           no_bundle['lines'][2]['net'],quoted['lines'][2]['net'],'233')


def benefits_after_return(v,a):
    v.selling()
    promo=activity(v,kind='minus',name='乳品立减',category='冷藏乳品',amount=200,threshold=1000)
    ticket=v.order(line(),line('P000002'),member_id=A)
    v.post('/orders/'+ticket['id']+'/refund',lines=[line('P000002')],reason='只退面包')
    usage=v.get('/promotions/'+promo['id']+'/usage')
    a.note(88,'促销引擎','预算分摊','退掉未参加活动的商品仍返还乳品促销预算',
           'services/marketing/posting.py::unwind_campaign','用整票货款比例回滚每笔优惠，不区分适用行',
           '仅乳品减2元，买奶加吐司只退吐司，查乳品活动投入。',
           200,usage['spent'],'134')
    who=member(v,'沈佩','10078217623')
    campaign=activity(v,kind='minus',name='新人首单折让',threshold=500,amount=500,max_per_member=1)
    tx=v.order(line('P000002'),member_id=who)
    v.post('/orders/'+tx['id']+'/refund',lines=[line('P000002')],reason='首单错开')
    second=v.post('/quote',lines=[line('P000002')],member_id=who)
    a.note(89,'促销引擎','次数返还','首笔订单全退仍消耗会员使用机会',
           'services/marketing/pricing.py::customer_allowed','累计使用次数未扣除全额冲回的活动记录',
           '会员限用一次的首单活动，消费后全退，会员再次购买同一商品。',
           500,second['discount'],'233')


def points_restore(v,a):
    v.selling()
    before=patron(v)['points']
    ticket=v.order(line(count=3),member_id=A,points=100)
    for _ in range(3):
        v.post('/orders/'+ticket['id']+'/refund',lines=[line()],reason='售后登记')
    records=v.get('/members/'+A+'/points')['items']
    redeemed=sum(row['delta'] for row in records if row['kind']=='returned')
    a.note(90,'会员中心','抵用尾差','分批退完订单仍有抵用积分未返',
           'services/marketing/posting.py::unwind','每次向下取整，末次没有结清已使用的积分差额',
           '购买三瓶鲜奶抵100积分，再分三次退完，合并查询退回积分。',100,redeemed,'133',[91])
    reclaimed=-sum(row['delta'] for row in records if row['kind']=='reverse')
    a.note(91,'会员中心','积分追回','多次退款分别按实付整数元追回奖励，未冲净原奖励',
           'services/marketing/posting.py::unwind','追回积分按单次退款额换算，没对照原奖励流水',
           '同票实付3770分获37积分，拆三次退款后对照奖励冲回额。',
           ticket['earned'],reclaimed,'133',[90])
    promo=activity(v,kind='points',name='入会礼',amount=80,threshold=500)
    ticket=v.order('P000002',member_id=A)
    begin=patron(v)['points']
    r=v.post('/orders/'+ticket['id']+'/refund',lines=[line('P000002')],reason='商品退回')
    a.note(92,'会员中心','活动权益','购物加赠积分全退后没有按活动出处冲减',
           'services/marketing/posting.py::unwind','没有区分购物基础分和营销奖励分，原活动奖励没有冲回凭据',
           '额外赠送80积分的消费一次性全额退货，核对积分扣减记录。',
           ticket['earned'],r['debit_points'],'233',related=[91])


def expiry_cohort(v,a):
    actor=member(v,'童晓','10097140363')
    v.selling()
    offer=activity(v,kind='coupon',name='一元券',amount=100,threshold=0,rule={'valid_days':5})
    card=give(v,offer,actor)
    first=v.order('P000001',member_id=actor,coupon=card['code'])
    v.post('/orders/'+first['id']+'/refund',lines=[line()],reason='原单全退')
    summary=v.get('/promotions/'+offer['id']+'/usage')
    a.note(93,'促销引擎','核销报表','全额返还券重新可用但已用订单笔数仍非零',
           'services/marketing/campaigns.py::usage','实付金额归零的优惠记录仍计入有效使用订单',
           '新发一张定额券，消费一次后全退，查看活动净使用订单数量。',
           0,summary['performance']['orders'],'332')
    family=v.post('/segments',title='过去买过冷藏',member_filter={'ids':[actor],'category':'冷藏乳品'})
    query=v.get('/segments/'+family['id']+'/members')
    a.note(94,'会员中心','客群识别','全部退货会员仍被归入有净消费的品类客群',
           'services/marketing/segments.py::construct','只看原票曾有分类行，忽略已退数量',
           '唯一一笔乳品消费全额退回后，圈选有冷藏乳品净购买的会籍。',0,query['total'],'332')


scenarios=[lunch_window,stackable,benefits_after_return,points_restore,expiry_cohort]
