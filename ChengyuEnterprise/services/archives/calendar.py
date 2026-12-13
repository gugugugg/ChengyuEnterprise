"""营业存根的起止月、门店值班和季节日历。"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta, datetime, time
from random import Random
from zoneinfo import ZoneInfo

from resources.exchange import catalogue_value
from services.reporting.period import DAY, Interval, beginning, move_month


SIZE = 300000
MONTHS = 36
TRAFFIC = (93,88,90,94,108,132,125)
SEASON = {
    'CN':(112,98,90,91,104,96,105,101,122,117,96,124),
    'JP':(96,91,115,125,111,99,92,106,98,95,101,135),
    'US':(85,89,95,98,110,107,115,104,105,107,139,143)
}
FORMAT_WEIGHT = {'综合店':103,'精品店':85,'社区店':68,'旗舰店':128}
WEATHER = ('晴','晴','晴','多云','多云','阴','阵雨','小雨','大雨','晴间多云')
CASHIERS = {
    'CN':('唐青','邓筱','余嘉禾','池羽','叶晨','许闻','苏晓暖','赵津','欧阳予','任宁','谷曦','梁安'),
    'JP':('松井直','千叶真','深川静','中泽春','大野翔','松田裕','佐藤晴','林泉','井上莲','安井郁','松尾奈绪','长田望'),
    'US':('Amy Wu','June Ellis','Eden Park','Ian Tang','Kim Porter','Alex Lu','Sean Moss','Will Yu',
          'Hannah Cole','Lily Tsai','Tommy Stone','Josie Lin')
}
DUTIES = (
    ('A','早班',7*60,14*60+30,30),
    ('B','晚班',14*60+30,22*60,30)
)


def trading_span(site):
    # 关西和西岸交接未齐时，报账岗统一截在各资金室共同结束的最后一日。
    last = min(site.clock.local(ZoneInfo(shop['zone'])).date()
               for shop in site.stores.values())-DAY
    first = move_month(beginning(last),1-MONTHS)
    return Interval(first,last)


def catchment(site):
    locations = defaultdict(list)
    for record in site.stores.values():
        locations[record['warehouse_id']].append(record)
    return dict(locations)


def weather(shop, day):
    station = shop['accounting_no'] // 100
    return WEATHER[(day.toordinal()*73+station*19+day.day//3)%len(WEATHER)]


def demand(shop, day, index):
    size = FORMAT_WEIGHT[shop['format']]
    weekday = TRAFFIC[day.weekday()]
    month = SEASON[shop['region']][day.month-1]
    year = 90+index//2
    rain = 78 if weather(shop,day)=='大雨' else 100
    wave = 88 + (day.toordinal()*shop['accounting_no'] % 27)
    if day.day in (8,18,28):
        wave += 15
    return size*weekday*month*year*rain*wave


def split_total(size, weights):
    denominator = sum(weights)
    cumulative = 0
    placed = 0
    for weight in weights:
        cumulative += weight
        target = (cumulative*size+denominator//2)//denominator
        yield target-placed
        placed = target


def schedule(site, span, size=SIZE):
    keys = []
    weights = []
    for index,month in enumerate(span.parts('month')):
        for day in month:
            for shop in site.stores.values():
                keys.append((shop['id'],day))
                weights.append(demand(shop,day,index))
    return dict(zip(keys,split_total(size,weights)))


def employee(shop, index):
    pool = CASHIERS[shop['region']]
    local = int(shop['id'][-1])-1
    return {
        'code':shop['id']+'-'+str(index+1).zfill(2),
        'name':pool[(index+local*4)%len(pool)],
        'grade':('主管' if index in (0,4) else '高级' if index%3 else '初级'),
        'role':'柜台' if index < 8 else '卖场',
        'wage':catalogue_value((4100,3250,3100,2750)[index%4],shop['currency'])
    }


def register(db, site, start):
    for key,shop in site.stores.items():
        for n in range(12):
            staff = employee(shop,n)
            area = '生鲜' if n in (8,9) else '百货' if n>=10 else '前厅'
            db.execute(
                """INSERT OR IGNORE INTO roster(code,store_id,name,role,area,since,job_grade,hourly,active)
                   VALUES(?,?,?,?,?,?,?,?,1)""",
                (staff['code'],key,staff['name'],staff['role'],area,start,staff['grade'],staff['wage']))


@dataclass(frozen=True)
class Workday:
    shop: dict
    day: date

    @property
    def tag(self):
        return self.shop['id']+self.day.strftime('%y%m%d')

    @property
    def date(self):
        return self.day.isoformat()

    @property
    def currency(self):
        return self.shop['currency']

    @property
    def zone(self):
        return ZoneInfo(self.shop['zone'])

    @property
    def turnover(self):
        return catalogue_value(50000,self.currency)

    def local(self, minutes, seconds=0):
        return datetime.combine(self.day,time(*divmod(minutes,60),seconds),self.zone).isoformat(timespec='seconds')

    def assignment(self, name):
        offset = 4 if name=='B' else 0
        return employee(self.shop,offset+(self.day.toordinal()//2)%4)

    def rota(self):
        for role,title,start,end,rest in DUTIES:
            yield role,title,start,end,rest,self.assignment(role)

    def visitors(self, counts, rng):
        traffic = CounterByHour(self,counts)
        peak = max(traffic.checks.values(),default=1)
        guests = 0
        previous = 0
        for hour in range(7,22):
            arriving = traffic.count(hour,rng,peak)
            guests += arriving
            on_site = min(arriving,arriving//3+rng.randrange(3)) if hour<21 else 0
            leaving = previous+arriving-on_site
            previous = on_site
            staff = 2 if hour in (7,14) else 1 if hour in (11,16) else 0
            yield (self.shop['id'],self.date,hour*60,'正门',arriving+staff,leaving+staff,staff,
                   '门楣计数器',self.local(hour*60+59,55))


class CounterByHour:
    def __init__(self, work, counts):
        self.work = work
        self.checks = counts

    def count(self, hour, rng, peak):
        checks = self.checks.get(hour,0)
        browsing = rng.randrange(1,5)
        if self.work.shop['format']=='旗舰店':
            browsing += (hour-7)%4
        if hour in (11,12,17,18):
            browsing += peak
        return checks+rng.randrange(checks+1)+browsing


def ticket_slots(rng, size):
    traffic = (10,18,14,13,24,32,19,14,13,17,27,38,24,15,9)
    clock = []
    for hour in rng.choices(range(7,22),weights=traffic,k=size):
        minute = hour*60+rng.randrange(4,57)
        when = minute*60+rng.randrange(60)
        clock.append(when)
    return sorted(clock)
