"""排班择人。分店按周比较个人工时，兼岗按实际门店列出。"""

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta
import json

from services.reporting import period
from . import people, patterns, calendar


REASONS = {
    'inactive':'非在岗','post':'本店无该岗位','weekday':'本人约定休息日','window':'不在可上班时段',
    'skill':'未获所需技能','leave':'已准假','same':'班次重叠','daily':'超过日工时',
    'weekly':'超过周工时','rest':'两班间隔不足','price':'未登记工时成本'
}


def bucket(date):
    return period.date_of(date).isocalendar()[:2]


def cost(amount, minutes, premium=10000):
    return (minutes*amount*premium+300000)//600000


def pay_for(pay, duty):
    if not pay:
        return 0
    premium = max(pay['premium_bp'],duty['premium_bp'])
    return cost(pay['hourly'],duty['paid'],premium)+duty['fixed']


def decode(row):
    for k in ('skills','breaks'):
        if isinstance(row[k],str):
            row[k] = json.loads(row[k])
    return row


@dataclass
class Employee:
    card: dict
    conditions: dict
    grades: list
    jobs: list
    rates: list
    absences: list
    duties: list = field(default_factory=list)
    week: Counter = field(default_factory=Counter)
    day: Counter = field(default_factory=Counter)
    sessions: Counter = field(default_factory=Counter)
    evenings: Counter = field(default_factory=Counter)
    current: Counter = field(default_factory=Counter)
    rest: int = 0

    @property
    def code(self):
        return self.card['code']

    def commit(self, job):
        day = job['day']
        week = bucket(day)
        self.duties.append(job)
        self.week[week] += job['paid']
        self.day[day] += job['paid']
        self.sessions[week] += 1
        if job['ends'][11:]>'20:00' or job['ends'][:10]>day:
            self.evenings[week] += 1
        self.current[job['pattern']] += 1

    def eligible(self, job):
        date = job['day']
        conditions = self.conditions
        if not self.card['active'] or conditions['last_day'] and conditions['last_day']<date:
            yield 'inactive'
        if period.date_of(date).isoweekday() not in conditions['days']:
            yield 'weekday'
        posts = people.service_on(self.jobs,date)
        if not any(post['role']==job['role'] and post['store_id']==job['store_id'] for post in posts):
            yield 'post'
        available = people.available_skills(self.grades,date)
        for skill in job['skills']:
            if isinstance(skill,str):
                name,minimum = skill,1
            else:
                name,minimum = skill['name'],int(skill.get('level',1))
            if available.get(name,0)<minimum:
                yield 'skill'
                break
        start = conditions['available_from']
        end = conditions['available_until']
        if start!=end:
            begins,ends = calendar.bounds(date,start,end)
            if begins>datetime.fromisoformat(job['starts']) or ends<datetime.fromisoformat(job['ends']):
                yield 'window'
        if any(patterns.overlaps(job,absence) for absence in self.absences):
            yield 'leave'
        for other in self.duties:
            if other['id']==job['id']:
                continue
            if other['day']!=date:
                continue
            gap = patterns.difference(job,other)
            if gap<0:
                yield 'same'
            elif gap<self.rest:
                yield 'rest'
        if self.day[date]+job['paid']>conditions['max_day']:
            yield 'daily'
        week = bucket(date)
        if self.week[week]+job['paid']>conditions['max_week']:
            yield 'weekly'

    def assess(self, job):
        date = job['day']
        week = bucket(date)
        rate = people.rate_on(self.rates,date)
        blockers = set(self.eligible(job))
        if not rate:
            blockers.add('price')
        target = self.conditions['target_week']
        return {
            'staff':self.code,'name':self.card['name'],'home':self.card['store_id'],
            'same_store':self.card['store_id']==job['store_id'],'same_area':self.card['area']==job['area'],
            'grade':self.card['job_grade'],'hourly':rate and rate['hourly'],'cost':pay_for(rate,job),
            'ratio_bp':period.percentages(self.week[week],target) or 0,
            'week_minutes':self.week[week],'day_minutes':self.day[date],
            'target_week':target,'evenings':self.evenings[week],'duties':self.sessions[week],
            'familiar':self.current[job['pattern']],'ok':not blockers,
            'reasons':sorted(blockers),'messages':[REASONS[k] for k in sorted(blockers)]
        }


def order(record, mode):
    normal = (
        not record['same_area'],not record['same_store'],record['ratio_bp'],record['duties'],
        record['evenings'],record['cost'],record['staff']
    )
    if mode=='budget':
        return not record['ok'],record['cost'],normal
    if mode=='rotation':
        return not record['ok'],record['familiar'],record['evenings'],normal
    if mode=='team':
        return not record['ok'],not record['same_store'],record['grade']!='主管',normal
    return not record['ok'],normal


def dates_for(plan):
    start = period.date_of(plan['begins'])
    end = period.date_of(plan['ends'])
    monday = start-timedelta(days=start.weekday())
    sunday = end+timedelta(days=6-end.weekday())
    return period.Interval(monday,sunday)


def catalog(ctx, plan, min_rest=0):
    scope = dates_for(plan)
    assignments = defaultdict(list)
    query = """SELECT * FROM staff_assignment WHERE store_id=? AND state='active'
               AND starts<=? AND (ends IS NULL OR ends>=?)"""
    for row in ctx.rows(query,(plan['store_id'],scope.end,scope.start)):
        assignments[row['staff']].append(row)
    staff = {}
    for code,posts in assignments.items():
        grants = ctx.rows('SELECT * FROM staff_grade WHERE staff=?',(code,))
        rules = ctx.rows('SELECT * FROM staff_rate WHERE staff=?',(code,))
        leave = ctx.rows(
            """SELECT * FROM staff_absence WHERE staff=? AND state='approved' AND starts<?
               AND ends>?""",(code,(scope.last+period.DAY).isoformat(),scope.start))
        staff[code] = Employee(
            people.identify(ctx,code),people.terms(ctx,code),grants,posts,rules,leave,rest=min_rest)
    return staff


class Planner:
    def __init__(self, ctx, plan, skip=None, locked_only=False):
        self.ctx = ctx
        self.plan = plan
        self.people = catalog(ctx,plan,int(ctx.data.get('rest_minutes',0)))
        self.mode = ctx.data.get('method') or plan['method']
        self.members = ctx.data.get('members')
        self.accepted = []
        self.rejected = []
        self.selected = Counter()
        self.log = []
        self.previous(skip or set(),locked_only)

    def previous(self, skip, locked_only):
        scope = dates_for(self.plan)
        for job in self.ctx.rows(
            """SELECT d.* FROM staffing_duty d JOIN staffing_plan p ON p.id=d.plan
               WHERE d.day BETWEEN ? AND ? AND d.state!='cancelled' AND d.staff IS NOT NULL
                 AND (p.stage='published' OR p.id=?) ORDER BY d.starts,d.id""",
            (*scope.values,self.plan['id'])):
            if job['id'] in skip:
                continue
            if locked_only and job['plan']==self.plan['id'] and not job['locked']:
                continue
            employee = self.people.get(job['staff'])
            if employee:
                employee.commit(decode(job))

    def available(self, job):
        rows = []
        for code,employee in self.people.items():
            if self.members and code not in self.members:
                continue
            rows.append(employee.assess(job))
        return sorted(rows,key=lambda r:order(r,self.mode))

    def schedule(self, rows):
        active = [r for r in rows if r['state']!='cancelled' and not r['locked']]
        priority = {}
        for job in active:
            choices = self.available(job)
            free = sum(1 for c in choices if c['ok'])
            priority[job['id']] = (job['day'],free,-job['priority'],job['starts'],job['id'])
        for job in sorted(active,key=lambda row:priority[row['id']]):
            ranked = self.available(job)
            good = [r for r in ranked if r['ok']]
            selection = good[0] if good else None
            log = {'id':job['id'],'pattern':job['pattern'],'starts':job['starts'],
                   'role':job['role'],'area':job['area'],'prior':job['staff'],'candidates':len(good)}
            if selection:
                member = self.people[selection['staff']]
                member.commit(job)
                self.selected[member.code] += job['paid']
                log.update(staff=member.code,name=selection['name'],cost=selection['cost'])
                self.accepted.append(log)
            else:
                counts = Counter(reason for r in ranked for reason in r['reasons'])
                log.update(staff=None,obstacles=[{'reason':REASONS[k],'people':v} for k,v in counts.most_common()])
                self.rejected.append(log)
            self.log.append(log)
        return self.result()

    def result(self):
        return {
            'id':self.plan['id'],'method':self.mode,'selected':self.accepted,'open':self.rejected,
            'assigned':len(self.accepted),'vacant':len(self.rejected),
            'cost':sum(r['cost'] for r in self.accepted),'minutes':dict(self.selected)
        }
