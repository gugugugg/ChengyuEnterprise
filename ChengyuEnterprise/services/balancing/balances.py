"""会员储值、积分和仓库实物勾稽。余额以采集时点为准。"""

from services.stock.book import as_money
from .working import Table,source,key,amount,units,number,text


def customers(scope):
    rows=scope.local(
        '''SELECT id,store_id,name,tier,status,points,balance,lifetime_visits,lifetime_spend,updated_at
           FROM customer WHERE currency=? ORDER BY id''',(scope.currency,))
    return Table(
        '逐户核对本币会员的当前余额',[key('member_id','会员',branch='id')],[
            text('home','归属店',branch='store_id'),text('name','姓名'),text('tier','等级'),
            text('state','状态',branch='status'),number('points','可用积分'),
            amount('funds','储值余额',branch='balance'),number('lifetime_visits','累计次数'),
            amount('lifetime_spend','累计消费')
        ],source('原会籍簿',rows,stamp='updated_at'),source('区域会员卡',scope.pages('members'),'member_id'))


def movements(scope):
    rows=[]
    for kind,source_book in [('purse','purse'),('points','points_log')]:
        records=scope.local(
            '''SELECT id,member_id,store_id,kind,ref,delta,balance,created_at FROM '''+source_book+'''
               WHERE id IN (SELECT ref FROM handoff_notice WHERE run_id=? AND kind=?
               AND day BETWEEN ? AND ?)''',(scope.key,kind,*scope.span.values))
        for row in records:
            row['operation']=kind
            rows.append(row)
    return Table(
        '交接后会员权益变动逐笔核销',[key('operation','账别'),key('slip','流水',branch='id')],[
            text('member_id','会员卡'),text('store_id','受理店'),text('kind','原因'),
            text('reference','原单',branch='ref'),number('amount','变动额',branch='delta'),
            number('current_value','结余',branch='balance')
        ],source('会籍流水',rows,stamp='created_at'),
        source('地区变动账',scope.pages('changes'),'slip','occurred'))


def account_totals(scope):
    left=scope.pages('members')
    right=scope.pages('rights',differences=False)
    expected=[]
    for row in right:
        expected.append(dict(member_id=row['member_id'],
                             points=row['opening_points']+row['points_delta'],
                             funds=row['opening_funds']+row['funds_delta']))
    return Table(
        '地区开账余额加变动与当前账户对照',[key('member_id','会员')],[
            number('points','积分'),amount('funds','储值')
        ],source('地区账户',left,'member_id'),source('期初加发生',expected,'member_id'))


def storefront(scope):
    records=scope.local(
        '''SELECT store_id AS home,tier,status AS state,count(*) AS members,
                  sum(points) AS points,sum(balance) AS funds,sum(lifetime_visits) AS visits,
                  sum(lifetime_spend) AS spend
           FROM customer WHERE currency=? GROUP BY store_id,tier,status''',(scope.currency,))
    return Table(
        '按归属门店、等级、状态核对户数与权益',[
            key('home','归属店'),key('tier','卡种'),key('state','状态')
        ],[number('members','账户数'),number('points','积分'),amount('funds','储值'),
           number('visits','累计人次'),amount('spend','累计消费')],
        source('原会籍汇总',records,'home'),source('地区权益汇总',scope.ask('benefits')['items'],'home'))


def inventory(scope):
    rows=scope.local(
        '''SELECT sku,on_hand_milli,reserved_milli,blocked_milli,cost,bin,modified_at,
                  on_hand_milli-reserved_milli-blocked_milli AS available
           FROM wh.balance WHERE warehouse_id=? ORDER BY sku''',(scope.warehouse,))
    for row in rows:
        row['book_value']=as_money(row['cost'],row['on_hand_milli'])
    return Table(
        '逐货号核对仓位和可售数',[key('sku','货号')],[
            text('location','储位',branch='bin'),units('on_hand','实存',branch='on_hand_milli'),
            units('reserved_qty','预占',branch='reserved_milli'),units('blocked_qty','冻结',branch='blocked_milli'),
            units('available','可售'),amount('rate','单位成本',branch='cost'),amount('book_value','存货价值')
        ],source('原仓库账',rows,'sku','modified_at'),source('中心仓卡',scope.pages('stock'),'sku','last_seen'))


def physical(scope):
    raw=scope.pages('count',differences=False)
    left=[]
    right=[]
    for row in raw:
        left.append(dict(sku=row['sku'],units=row['on_hand']))
        right.append(dict(sku=row['sku'],units=row['opened_milli']+row['moved']))
    return Table(
        '本仓开账实存加出入库与地区余额',[key('sku','货号')],[units('units','应有实存')],
        source('中心仓卡',left,'sku'),source('中心收发账',right,'sku'))


def transfers(scope):
    rows=scope.local(
        """SELECT id,warehouse_id,sku,kind,delta_milli,balance_milli,cost,ref,created_at
           FROM wh.movement WHERE warehouse_id=? AND id IN
            (SELECT ref FROM handoff_notice WHERE run_id=? AND kind='move' AND day BETWEEN ? AND ?)""",
        (scope.warehouse,scope.key,*scope.span.values))
    return Table(
        '逐笔核对交接后的出入库记录',[key('transfer_no','移动单号',branch='id')],[
            text('sku','货号'),text('warehouse','库号',branch='warehouse_id'),text('kind','作业'),
            units('qty','移动量',branch='delta_milli'),units('on_hand','余额',branch='balance_milli'),
            amount('rate','单位成本',branch='cost'),text('source','来源单据',branch='ref')
        ],source('仓库收发簿',rows,stamp='created_at'),
        source('中心移动单',scope.pages('moves'),'transfer_no','occurred'))


def batches(scope):
    rows=scope.local(
        """SELECT t.movement_id,t.position,t.lot_id,t.batch,t.bin,t.cost,t.qty_milli,t.expires
           FROM wh.trace t WHERE t.movement_id IN
           (SELECT ref FROM handoff_notice WHERE run_id=? AND kind='move' AND day BETWEEN ? AND ?)""",
        (scope.key,*scope.span.values))
    return Table(
        '出入库来源的批号与有效期',[
            key('transfer_no','移动单号',branch='movement_id'),key('position_no','行号','number',branch='position')
        ],[text('lot_id','货批编号'),text('batch','生产批号'),text('location','仓位',branch='bin'),
           amount('rate','单位成本',branch='cost'),units('qty','数量',branch='qty_milli'),
           text('expiry','有效期',branch='expires')],
        source('仓库追溯表',rows,'movement_id'),source('中心批次表',scope.pages('lots'),'transfer_no'))
