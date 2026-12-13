"""营业资料岗 · 商品组合、会员常购及档期折让。"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache
from datetime import timedelta

from foundation.bridge import price_line
from resources.exchange import band, catalogue_value
from services.reporting.period import DAY


EVENTS = (
    '暖冬食集','春日团圆','焕新生活','轻食野餐','家居焕新','夏日清凉',
    '冰饮节','开学好物','丰收市集','秋季焙坊','焕彩好物','岁末礼遇'
)
MORNING = (1,2,4,6,8,9,11,19)
NOON = (3,4,7,10,13,14,15,16,18,19)
EVENING = (1,3,5,7,9,10,11,12,16,17,20)
COMPANIONS = {
    1:(2,3,6,8,11), 2:(1,6,9,11), 3:(10,16), 4:(13,14,18), 5:(7,11,16),
    6:(1,8,13), 7:(16,17), 8:(1,9,6), 9:(2,3,10), 10:(3,16), 11:(1,2,5),
    12:(17,19), 13:(4,6,15), 14:(4,15), 15:(8,13,14), 16:(5,7,11),
    17:(7,9,20), 18:(4,11,19), 19:(4,12,18), 20:(1,6,17)
}


@dataclass(frozen=True, slots=True)
class Article:
    sku: str
    label: str
    category: str
    barcode: str
    unit: str
    weighted: bool
    price: int
    cost: int
    tax: int
    shelf_days: int | None
    vendor: str

    @classmethod
    def posted(cls, row, shop):
        code = shop['currency']
        return cls(
            row['sku'],row['name'],row['category'],row['barcode'],row['unit'],bool(row['weighted']),
            catalogue_value(row['price'],code),catalogue_value(row['cost'],code),
            band(shop['region'],row['category'],row['tax_bp']),row['shelf_days'],row['supplier']
        )


@dataclass(frozen=True, slots=True)
class Promotion:
    id: str
    title: str
    shop: str
    start: str
    stop: str
    category: str | None
    rate: int
    cap: int

    def applies(self, day, article):
        return self.start<=day<=self.stop and (not self.category or article.category==self.category)


def campaigns(site, period):
    categories = ('冷藏乳品','现烤烘焙','新鲜果蔬','冲调饮料','粮油调味',
                  '肉禽水产','日用家清','休闲零食','方便食品')
    for month,span in enumerate(period.parts('month')):
        shops = list(site.stores)
        for position,key in enumerate(shops):
            shop = site.stores[key]
            label = EVENTS[span.first.month-1]
            category = categories[(month+position*5)%len(categories)]
            first = min(span.first+timedelta(days=(position*7)%16),span.last)
            last = min(first+timedelta(days=6+month%8),span.last)
            amount = catalogue_value(900000,shop['currency'])
            short = shop['name'].split(' · ')[-1]
            yield Promotion(
                f'EM{month:02d}{key}',f'{short} · {label} {category}',key,
                first.isoformat(),last.isoformat(),category,(500,800,1000,1500)[(month+position)%4],amount
            )
        # 两个巡回档期分别覆盖周末市集和店庆。
        if month>=34:
            continue
        for offset,name in ((0,'周末市集'),(1,'月末答谢')):
            key = shops[(month*5+offset*6)%len(shops)]
            first = span.first + ((5-span.first.weekday())%7)*DAY if not offset else span.last-2*DAY
            stop = min(first+(1+offset)*DAY,span.last)
            cap = catalogue_value(1800000,site.stores[key]['currency'])
            yield Promotion(f'EX{month:02d}{offset}',name+' · '+span.start[:7],key,first.isoformat(),
                            stop.isoformat(),None,300+offset*200,cap)


def seed_campaigns(db, site, period):
    programs = list(campaigns(site,period))
    db.executemany(
        """INSERT INTO campaign(id,name,kind,store_id,starts,ends,status,rate_bp,category,
           priority,budget,rule,created_at,updated_at,created_by)
           VALUES(?,?,'rate',?,?,?,'expired',?,?,10,?,'{}',?,?,'区域市场部')""",
        ((p.id,p.title,p.shop,p.start,p.stop,p.rate,p.category,p.cap,p.start,p.stop) for p in programs))
    db.executemany(
        """INSERT INTO campaign_store(campaign_id,store_id) VALUES(?,?)""",
        ((p.id,p.shop) for p in programs))
    db.executemany(
        """INSERT INTO campaign_log(id,campaign_id,created_at,operator,note,old_state,new_state)
           VALUES(?,?,?,'区域市场部','季度签呈','draft','active')""",
        (('PUB'+p.id,p.id,p.start) for p in programs))


class Directory:
    def __init__(self, db, site, span):
        self.selection = {}
        self.departments = defaultdict(list)
        self.customers = defaultdict(list)
        self.programs = defaultdict(list)
        self.joined = {}
        self.regions = defaultdict(list)
        for branch,store in site.stores.items():
            self.regions[store['region']].append(branch)
        self.suppliers = {r['id']:dict(r) for r in db.execute('SELECT * FROM vendor')}
        raw = db.execute('SELECT * FROM item ORDER BY sku').fetchall()
        for shop in site.stores.values():
            zone = shop['region']
            if zone not in self.selection:
                self.selection[zone] = [Article.posted(row,shop) for row in raw]
        for index,item in enumerate(raw,1):
            self.departments[item['category']].append(index)
        for person in db.execute("SELECT id,store_id,joined_at FROM customer WHERE status='active' ORDER BY id"):
            self.customers[person['store_id']].append(person['id'])
            self.joined[person['id']] = person['joined_at'][:10]
        for promotion in campaigns(site,span):
            self.programs[promotion.shop,promotion.start[:7]].append(promotion)

    def floor(self, day):
        records = self.programs[day.shop['id'],day.date[:7]]
        return SellingFloor(self,day,[r for r in records if r.start<=day.date<=r.stop])


@lru_cache(maxsize=90000)
def offer(price, quantity, discount, tax):
    line = price_line(price,quantity,discount,tax)
    return line['gross'],line['discount'],line['net'],line['tax'],line['ex_tax']


@dataclass(slots=True)
class Sold:
    item: Article
    qty: int
    unit_price: int
    discount_bp: int
    gross: int
    discount: int
    net: int
    tax: int
    ex_tax: int
    cost: int
    campaign: Promotion | None


class SellingFloor:
    def __init__(self, directory, day, campaigns):
        self.directory = directory
        self.day = day
        self.campaigns = campaigns
        self.listing = directory.selection[day.shop['region']]
        self.customers = directory.customers[day.shop['id']]
        self.section = (day.day.month*3+day.day.year+day.shop['accounting_no'])%8

    def customer(self, rng):
        if rng.random()>=0.67 or not self.customers:
            return None
        if rng.random()<0.43:
            return rng.choice(self.customers)
        size = len(self.customers)
        center = (self.day.day.toordinal()//60)*53
        offset = int(rng.random()**2*(size//8))
        return self.customers[(center+offset)%size]

    def member(self, rng, seq, minute):
        original = self.customer(rng)
        if not original:
            return None
        local = self.day.shop['id']
        region = self.directory.regions[self.day.shop['region']]
        series = self.day.day.toordinal()*97+seq*73+minute*7+self.day.shop['accounting_no']
        members = self.customers
        if len(region)>1 and series%100<9:
            stop = 1+(series//100)%(len(region)-1)
            nearby = region[(region.index(local)+stop)%len(region)]
            members = self.directory.customers[nearby] or members
            index = (series*389+minute*17)%len(members)
        elif self.directory.joined[original]<=self.day.date:
            return original
        else:
            index = (series*29+minute)%len(members)
        for candidate in range(index,index+len(members)):
            code = members[candidate%len(members)]
            if self.directory.joined[code]<=self.day.date:
                return code
        return None

    def first(self, rng, hour):
        if self.campaigns and rng.random()<.22:
            promo = rng.choice(self.campaigns)
            if promo.category:
                return rng.choice(self.directory.departments[promo.category][:90])
        if rng.random()<.53:
            return rng.choice(MORNING if hour<11 else NOON if hour<16 else EVENING)
        if rng.random()<.35:
            return min(len(self.listing),1+rng.randrange(340)+self.section*50)
        return 1+rng.randrange(len(self.listing))

    def basket(self, rng, hour):
        n = rng.choices((1,2,3,4,5,6,7),weights=(23,28,22,13,8,4,2))[0]
        first = self.first(rng,hour)
        indices = [first]
        if n>1 and first in COMPANIONS and rng.random()<.74:
            indices.append(rng.choice(COMPANIONS[first]))
        while len(indices)<n:
            index = self.first(rng,hour) if rng.random()<.62 else 1+rng.randrange(len(self.listing))
            if index not in indices:
                indices.append(index)
        return [self.purchase(self.listing[index-1],rng) for index in indices]

    def purchase(self, article, rng):
        if article.weighted:
            units = rng.randrange(18,270)*5
        else:
            draw = rng.randrange(100)
            units = (1 if draw<65 else 2 if draw<88 else 3 if draw<96 else 6)*1000
        program = next((r for r in self.campaigns if r.applies(self.day.date,article)),None)
        discount = program.rate if program else 0
        months = (self.day.day.year-2020)*12+self.day.day.month
        season = (months+int(article.sku[1:]))%10
        price = max(1,(article.price*(96+season)+50)//100)
        gross,reduction,net,tax,pre_tax = offer(price,units,discount,article.tax)
        cost = (article.cost*units+500)//1000
        return Sold(article,units,price,discount,gross,reduction,net,tax,pre_tax,cost,program)
