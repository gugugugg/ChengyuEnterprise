"""澄友会开账资料。"""

from datetime import date, timedelta

LAST = '赵钱孙李周吴郑王冯陈褚卫蒋沈韩杨朱秦尤许何吕施张孔曹严华金魏陶姜戚谢邹喻柏水窦章'.strip()
FIRST = '晓静云飞山河宇明雯祺晨可志锦心玲睿顺彦君妍芬兰宁小新清海承林平悦琪昀萱楠晓雪一书嘉泽航方恬丽'
END = '宁佳博涛美乐川瑶致远宇华辉月越丹明娟瑾轩宇源文谦和畅峰晨帆敏杰晗玉杉可欣慧风远东希安城鸣青木'
TIERS = ['普通', '银卡', '金卡', '铂金']
CARDS = ['苏南', '江湾', '洲际', '未央', '云浦', '松港']


def person(n):
    if n <= 5:
        return ['周岚', '顾青禾', '杜齐', '韩风', '吴珊珊'][n-1]
    family = LAST[(n*23 + n//97) % len(LAST)]
    name = FIRST[(n//67 + 7*n) % len(FIRST)]
    if n % 6:
        name += END[(n//53 + 11*n + n//820) % len(END)]
    return family + name


def membership_number(idx):
    return 'M%06d' % idx


def people(start, end, stores):
    """用于地区开账的客户行。号码为内部演示号段。"""
    store_rows = list(stores.values())
    epoch = date(2012, 4, 1)
    for i in range(start, end + 1):
        store = store_rows[0] if i <= 20 else store_rows[(i*11+7) % len(store_rows)]
        country = store['region']
        dial = {'CN': '100', 'US': '000', 'JP': '010'}[country] + ('%08d' % i)
        birthday = date(1965, 1, 1) + timedelta(days=i * 269 % 15100)
        joined = epoch + timedelta(days=i * 463 % 3580)
        tier = TIERS[(i-1) % 4] if i < 5 else (
            '铂金' if i % 149 == 0 else '金卡' if i%23==0 else '银卡' if i%5==0 else '普通'
        )
        pts = (i * 47 + 780) % 4800
        value = (i * 137 + 28500) % 50000 if i < 5 or i % 4 == 1 else 0
        yield (
            membership_number(i), person(i), dial, store['id'], country, store['currency'],
            tier, pts, value, joined.isoformat(), birthday.isoformat(), store['id'],
            'counter' if i%7 else 'mall', int(i % 3 == 0)
        )


def seed(db, site, minimum):
    exists = db.execute("SELECT value FROM system_state WHERE key='club_size'").fetchone()
    start = int(exists[0]) + 1 if exists else 1
    if start > minimum:
        return
    booked = site.clock.date()
    rows = list(people(start, minimum, site.stores))
    if site.profile=='full':
        from services.archives.calendar import trading_span
        span = trading_span(site)
        # 各门店近三年受理的新卡分散在各营业月，既有卡保留开卡日。
        for index,person in enumerate(rows):
            serial = int(person[0][1:])
            if serial>60 and (serial*31)%17<5:
                joined = span.first+timedelta(days=(serial*137+serial//53)%span.days)
                rows[index] = (*person[:9],joined.isoformat(),*person[10:])
    db.executemany(
        '''INSERT INTO customer(id,name,phone,store_id,region,currency,tier,points,balance,
           joined_at,birthday,favorite_store,source,opt_in) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
        rows
    )
    db.executemany(
        '''INSERT INTO identity_card(number,member_id,kind,opened,status) VALUES(?,?,'plastic',?,'active')''',
        (('8800' + p[0][1:], p[0], p[9]) for p in rows)
    )
    db.executemany(
        '''INSERT INTO points_log(id,member_id,store_id,kind,delta,balance,reason,ref,created_at,operator,expiry)
           VALUES(?,?,?,'opening',?,?,'地区期初余额','OPENING',?,'会籍部',?)''',
        (('OP'+p[0], p[0], p[3], p[7], p[7], p[9], str(int(booked[:4])+1)+'-12-31') for p in rows)
    )
    db.execute(
        '''INSERT OR IGNORE INTO points_lot(id,member_id,amount,remaining,expiry,status)
           SELECT id,member_id,delta,delta,expiry,'open' FROM points_log WHERE kind='opening' ''')
    db.executemany(
        '''INSERT INTO purse(id,member_id,store_id,kind,method,currency,delta,balance,
           reason,ref,created_at,operator)
           VALUES(?,?,?,'opening','transfer',?,?,?,'地区期初余额','OPENING',?,'会籍部')''',
        (('W'+p[0],p[0],p[3],p[5],p[8],p[8],p[9]) for p in rows if p[8])
    )
    db.execute("INSERT OR REPLACE INTO system_state VALUES('club_size',?)",(str(minimum),))
