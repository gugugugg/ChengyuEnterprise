"""报表日历。所有切片均为营业日期，查询上界包含当日。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from calendar import monthrange

from infrastructure.runtime import BusinessError


DAY = timedelta(days=1)
WEEKDAYS = ('周一','周二','周三','周四','周五','周六','周日')
WEEK_NAMES = ('周日','周一','周二','周三','周四','周五','周六')


def date_of(value):
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(value)
    except (TypeError,ValueError) as error:
        raise BusinessError('请按年、月、日指定营业日期') from error


def beginning(day):
    return day.replace(day=1)


def ending(day):
    return day.replace(day=monthrange(day.year,day.month)[1])


def move_month(day, count):
    year,month = divmod(day.year*12+day.month-1+count,12)
    last = monthrange(year,month+1)[1]
    return date(year,month+1,min(last,day.day))


@dataclass(frozen=True)
class Interval:
    first: date
    last: date

    def __post_init__(self):
        if self.last < self.first:
            raise BusinessError('报表结束日早于起始日')

    @property
    def start(self):
        return self.first.isoformat()

    @property
    def end(self):
        return self.last.isoformat()

    @property
    def days(self):
        return (self.last-self.first).days+1

    @property
    def values(self):
        return self.start,self.end

    @property
    def fields(self):
        return {'from':self.start,'to':self.end,'days':self.days}

    def __iter__(self):
        day = self.first
        while day <= self.last:
            yield day
            day += DAY

    def prior(self, mode='previous'):
        if mode == 'previous':
            return Interval(self.first-self.days*DAY,self.first-DAY)
        if mode == 'month':
            return Interval(move_month(self.first,-1),move_month(self.last,-1))
        if mode == 'year':
            return Interval(move_month(self.first,-12),move_month(self.last,-12))
        if mode == 'weekday':
            return Interval(self.first-364*DAY,self.last-364*DAY)
        if mode == 'week':
            return Interval(self.first-7*DAY,self.last-7*DAY)
        raise BusinessError('未登记的比较周期')

    def parts(self, frequency):
        day = self.first
        while day<=self.last:
            if frequency=='week':
                last = day+(6-day.weekday())*DAY
            elif frequency=='month':
                last = ending(day)
            elif frequency=='quarter':
                last = ending(move_month(day,2-(day.month-1)%3))
            elif frequency=='year':
                last = day.replace(month=12,day=31)
            else:
                last = day
            yield Interval(day,min(last,self.last))
            day = last+DAY


def selection(ctx, options=None, days=30):
    data = ctx.data if options is None else options
    if data.get('month'):
        month = date_of(str(data['month'])+'-01')
        return Interval(month,ending(month))
    through = date_of(data.get('to') or ctx.today)
    first = data.get('from')
    if first:
        return Interval(date_of(first),through)
    preset = data.get('range')
    if preset=='today':
        return Interval(through,through)
    if preset=='yesterday':
        return Interval(through-DAY,through-DAY)
    if preset=='week':
        return Interval(through-through.weekday()*DAY,through)
    if preset=='month':
        return Interval(beginning(through),through)
    if preset=='last_month':
        last = beginning(through)-DAY
        return Interval(beginning(last),last)
    if preset=='quarter':
        return Interval(beginning(move_month(through,-((through.month-1)%3))),through)
    if preset=='year':
        return Interval(through.replace(month=1,day=1),through)
    count = int(data.get('days') or days)
    return Interval(through-(count-1)*DAY,through)


def reference(ctx, period):
    if ctx.data.get('prior_from') and ctx.data.get('prior_to'):
        return Interval(date_of(ctx.data['prior_from']),date_of(ctx.data['prior_to']))
    return period.prior(ctx.data.get('comparison','previous'))


def percentages(numerator,denominator):
    if not denominator:
        return None
    return round(numerator*10000/denominator)


def ratio(numerator,denominator):
    if not denominator:
        return None
    return round(numerator/denominator)
