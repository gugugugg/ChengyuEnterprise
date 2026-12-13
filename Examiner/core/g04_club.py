"""客户权益，原始卡表迁移和合并后的往来。"""

from datetime import date, timedelta

A='M000001'
B='M000002'
C='M000003'


def line(code='P000001',count=1):
    return {'sku':code,'qty_milli':count*1000}


def patron(v,who=A):
    return v.get('/members/'+who)


def member(v,customer,phone):
    return v.post('/members',name=customer,phone=phone)['id']


def today(v):
    return v.get('/status')['business_date']


def activity(v,kind='coupon',name='门店试饮礼',**extra):
    settings={'kind':kind,'name':name,'amount':200,'threshold':1000}
    settings.update(extra)
    return v.post('/promotions',**settings)


def give(v,pr,who=A):
    return v.post('/promotions/'+pr['id']+'/issue',member_id=who)


def identities(v,a):
    phone=patron(v)['phone']
    reply=v.response('/members/'+B+'/edit',phone=phone)
    a.note(63,'会员中心','档案合并','修改手机号与开户的重号处理不一致',
           'services/membership/profiles.py::edit','开户按同区活跃会籍查重，编辑路径仅清洗号码',
           '已登记的两名会员，将乙的会员手机维护为甲的号码，核对修改结果。',
           True,'error' in reply,'222')
    old=patron(v)['cards'][0]['number']
    path='/members/'+A+'/cards/'+old
    v.post(path,action='replace',new_number='771093804')
    recovered=v.response(path,action='restore')
    active=[x['number'] for x in patron(v)['cards'] if x['status']=='active']
    a.note(64,'会员中心','补卡与复卡','换卡后旧介质还能按挂失恢复',
           'services/membership/profiles.py::card_status','复卡排除注销但没有区分补发旧卡与挂失卡',
           '塑料卡已经换成771093804，再提交原卡补登找回。',
           False,old in active,'232')
    v.post('/members/'+C+'/tier',tier='铂金',reason='新一季权益',start='2027-03-01')
    a.note(65,'会员中心','生效时间','排期生效的会籍等级提前启用',
           'services/membership/profiles.py::grade','写入权益有效期同时无条件更新当前等级',
           '为金卡会员安排下一季度升铂金，核对今天的等级。','金卡',patron(v,C)['tier'],'222')


def card_station(v,a):
    csv='number,store_id,name,phone,tier,points,yuan\r\n0007,CN01,万小波,10076540218,普通,130,19.90\r\n'
    result=v.post('/club/cards/preview',csv=csv)
    a.note(66,'会员中心','旧卡表','读入门店旧卡清单丢失补位零',
           'tools/club/cardlink.py::read_list','将卡号作为 long 整数规整',
           '将原卡号0007的旧发卡名单交给柜面交换站做预览。',
           '0007',result['accepted'][0]['number'],'232')
    data=v.post('/club/cards/preview',csv=csv.replace('19.90','1.15'))
    a.note(67,'会员中心','跨版本金额','旧卡余额从元转分时向下少记一分',
           'tools/club/cardlink.py::read_list','Python 2 将浮点金额直接乘100转整数',
           '源清单卡面余额1.15元，核对预览汇总。',115,data['totals']['cash'],'232')
    who=member(v,'江华','10099999990')
    payload=v.post('/club/cards/export',members=[who])
    first=v.post('/club/cards/preview',content=payload['content'])['accepted'][0]
    a.note(68,'会员中心','字段宽度','电子会籍卡表导出后不能回指客户',
           'tools/club/cardlink.py::write_row','新开电子卡号长度超过14字节位置，格式化时被截断',
           '新开电子会籍、发卡岗导出二进制名册并原样读回，核对原会籍号。',
           who,first['current_id'],'233')


def household(v,a):
    family=v.post('/households',owner_id=A,title='周末家庭组')
    root='/households/'+family['id']
    v.post(root+'/join',member_id=B,relation='家人',allowance=100)
    v.post(root+'/share',source_id=B,target_id=A,points=80)
    again=v.response(root+'/share',source_id=B,target_id=A,points=50)
    a.note(69,'会员中心','额度累计','连续转赠可以超过成员月度额度',
           'services/membership/relationships.py::transfer','只比较本次转赠和限额，未计当月已经转赠的积分',
           '共享限额100，同月先转80再转50，核对第二次转赠状态。',True,'error' in again,'233')
    latest=v.post(root+'/owner',member_id=B)
    caller=[r['member_id'] for r in latest['members'] if r['relation']=='本人']
    a.note(70,'会员中心','成员关系','移交组主后本人标识仍是原持有人',
           'services/membership/relationships.py::owner','变更组主时没有调整成员关系',
           '家庭组从甲移交乙，查看当前组主和成员关系。',[B],caller,'322')
    v.post('/members/'+A+'/status',status='frozen',reason='本人暂停使用')
    left=v.get(root)['available']
    a.note(71,'会员中心','可用权益','暂停使用的家庭成员积分计入共享可用额度',
           'services/membership/relationships.py::view','可共享统计没有按会籍状态过滤',
           '家庭组中一人停用，核验可共享总额。',patron(v,B)['points'],left,'232')


def points(v,a):
    key=member(v,'柴微','10012946023')
    path='/members/'+key
    now=today(v)
    v.post(path+'/points',delta=300,reason='问卷回礼',expiry=now)
    ledger=v.get(path+'/points',**{'from':now,'to':now})
    a.note(72,'会员中心','账期边界','积分明细日期筛选漏最后一天的数据',
           'services/membership/points.py::ledger','带时分秒的 created_at 与截止日字符串直接比较',
           '人工回礼后选择起止均为当天，查积分明细。',1,ledger['total'],'222')
    v.post('/club/expire',date=now)
    a.note(73,'会员中心','有效期','到期日晨班清理提前收回当天可用的积分',
           'services/membership/points.py::expire','清理使用小于等于业务日的批次',
           '积分券标注当天为最后可用日，晨班执行逾期核销。',
           300,patron(v,key)['points'],'232')


def merge(v,a):
    soon = (date.fromisoformat(today(v))+timedelta(days=3)).isoformat()
    v.post('/members/'+A+'/points',delta=100,reason='售后回访',expiry=soon)
    v.post('/members/'+A+'/merge',target_id=B)
    expiring=v.get('/members/'+B+'/expiry',days=7)
    a.note(74,'会员中心','合卡','合卡将三天内到期的积分全部延长到次年末',
           'services/membership/relationships.py::merge','按总数量转入而非承接源到期批次',
           '原卡100积分3日后过期，合至乙卡，查看新卡近期到期额。',
           100,expiring['expiring'],'233')
    v.post('/members/'+B+'/merge',target_id=C)
    lookup=v.get('/club/identify',number=A)
    a.note(75,'会员中心','链式合并','二次合卡后按最初会员号查询仍停在中间档案',
           'services/membership/profiles.py::lookup','只沿 merged_into 前进一步',
           '甲并入乙，乙再并入丙，输入甲的会籍号查询当前主档。',C,lookup['id'],'232')


def wallet(v,a):
    before=v.selling()
    path='/members/'+A
    top=v.post(path+'/topup',amount=5000,method='cash')
    v.post(path+'/wallet/'+top['id']+'/reverse',reason='客户临时决定不充值')
    a.note(76,'会员中心','跨岗撤单','撤销会员现金充值未恢复班次钱箱',
           'services/membership/wallet.py::void_load','冲销储值和会计分录，遗漏钱箱变动',
           '开班收现金充值50元再原路撤销，核对钱箱原余额。',
           before['expected_cash'],v.get('/shift')['expected_cash'],'133')
    previous=v.get('/shift')['expected_cash']
    v.post(path+'/cashout',amount=1000,method='cash',reason='退出储值')
    a.note(77,'会员中心','储值提现','现金提现已记总账但不扣钱箱',
           'services/membership/wallet.py::withdraw','退储值业务不在销售退款分支，未登记现金转出',
           '同班次退还会员10元现金，核对钱箱变化。',
           -1000,v.get('/shift')['expected_cash']-previous,'132')


def rewards(v,a):
    item=v.post('/awards',name='到店礼',sku='P000002',required=20,stock=12,
                limit_per_member=2,ends='2027-01-01')
    url='/awards/'+item['id']+'/redeem'
    first=v.post(url,member_id=A,pieces=2)
    second=v.response(url,member_id=A,pieces=1)
    a.note(78,'会员中心','兑礼限额','多人份预约按笔数而非份数消耗限额',
           'services/membership/awards.py::redeem','累计已兑换数量按单据行数统计',
           '活动每人限2份，第一单预约2份，第二单再点1份。',
           True,'error' in second,'222')
    before=v.get('/awards')['items'][0]['stock']
    v.post('/redemptions/'+first['id']+'/cancel')
    after=v.get('/awards')['items'][0]['stock']
    a.note(79,'会员中心','预约恢复','取消多份预约只返还一份活动库存',
           'services/membership/awards.py::cancel','恢复额度时写死为一份',
           '取消2份兑礼预约，核对活动剩余可兑数量的增加量。',2,after-before,'222')


def certificates(v,a):
    campaign=activity(v,quota=2,rule={'valid_days':1})
    one=give(v,campaign)
    a.note(80,'促销引擎','券面有效期','限领当日起1天的优惠券可用至次日',
           'services/marketing/campaigns.py::issue','日期增加天数时没有扣除包含的领取当天',
           '领取含当日有效1天的优惠券，检查到期日期。',
           today(v),one['expires'],'222')
    v.post('/coupons/'+one['code']+'/cancel')
    give(v,campaign,B)
    again=v.response('/promotions/'+campaign['id']+'/issue',member_id=C)
    a.note(81,'促销引擎','额度释放','主动撤回未用券后占用的活动名额没有释放',
           'services/marketing/campaigns.py::recall','作废券不恢复可发总量，但单人计数会排除作废项',
           '限2份，甲获券后活动方撤回，尝试给乙和丙各发1份。',
           True,'code' in again,'232')
    audience=v.post('/segments',title='三人组',member_filter={'ids':[A,B,C]})
    promo=activity(v,quota=1)
    grant=v.post('/segments/'+audience['id']+'/coupons',promotion_id=promo['id'])
    a.note(82,'促销引擎','批量投放','单次定向投放越过整场活动总额度',
           'services/marketing/segments.py::distribute','循环发放共用投放开始时的活动剩余额度',
           '一份额度定向发给三位成员，核对发放数。',1,len(grant['sent']),'132')
    gift=activity(v,max_per_member=1,rule={'transferable':True})
    one=give(v,gift,A)
    give(v,gift,B)
    transferred=v.response('/coupons/'+one['code']+'/give',target_id=B)
    a.note(83,'促销引擎','转赠','转赠受领人可同时持有超过个人上限的券',
           'services/marketing/campaigns.py::transfer','转赠资格只看本人状态，未复核活动持有限额',
           '限一张的可转赠活动中甲乙已经各领取一张，甲再赠给乙。',
           True, 'error' in transferred,'232')


scenarios=[identities,card_station,household,points,merge,wallet,rewards,certificates]
