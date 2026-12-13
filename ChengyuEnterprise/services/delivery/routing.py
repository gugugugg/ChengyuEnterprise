"""同城车班的配载和走访顺序。路程单位米，预约窗口记录当地时钟。"""

from __future__ import annotations

from dataclasses import dataclass,field
from datetime import date,datetime,time,timedelta
from functools import cached_property
from math import ceil
from typing import Iterable

from infrastructure.runtime import BusinessError
from infrastructure.transport import get,post
from services.delivery import locations,waybills,fleet


def local_time(day,value):
    return datetime.fromisoformat(day+'T'+value)


def minutes(delta):
    return ceil(delta.total_seconds()/60)


def rounded(moment):
    return moment.isoformat(timespec='minutes')


@dataclass(frozen=True)
class Cargo:
    mass:int=0
    chilled:int=0
    frozen:int=0
    crates:int=0
    stops:int=0

    @classmethod
    def load(cls, drops):
        return cls(
            sum(item['weight_grams'] for item in drops),
            sum(item['cold'] for item in drops),
            sum(item['frozen'] for item in drops),
            sum(item['crates'] for item in drops),len(drops))

    @classmethod
    def capacity(cls, truck, driver):
        return cls(truck['capacity_grams'],truck['cold_grams'],truck['frozen_grams'],
                   truck['boxes'],driver['maximum_stops'])

    def excess(self,limit):
        result=[]
        for field,name in [('mass','总质量'),('chilled','冷藏'),('frozen','冷冻'),('crates','箱数'),('stops','到访点')]:
            loaded=getattr(self,field)
            capacity=getattr(limit,field)
            if loaded>capacity:
                result.append({'field':field,'label':name,'actual':loaded,
                               'limit':capacity,'over':loaded-capacity})
        return result

    def as_dict(self):
        return {'load_grams':self.mass,'cold_grams':self.chilled,'frozen_grams':self.frozen,
                'crates':self.crates,'drops':self.stops}


@dataclass(frozen=True)
class Pause:
    start:datetime
    end:datetime
    description:str

    @classmethod
    def create(cls,day,row):
        start=local_time(day,row['from'])
        end=local_time(day,row['to'])
        if end<start:
            end+=timedelta(days=1)
        return cls(start,end,row.get('name','交班休息'))

    def overlaps(self,start,end):
        return start<self.end and end>self.start


@dataclass
class Visit:
    document:dict
    distance:int
    drive:int
    idle:int
    wait:int
    arrival:datetime
    departure:datetime
    late:int

    def serial(self,number,total):
        return {
            'position':number,'note':self.document['id'],'tracking':self.document['tracking'],
            'address':self.document['address'],'customer':self.document['recipient'],
            'phone':self.document['receiver_phone'],'east':self.document['east'],
            'north':self.document['north'],'leg_meters':self.distance,'drive_minutes':self.drive,
            'pause_minutes':self.idle,'wait_minutes':self.wait,
            'planned_in':rounded(self.arrival),'planned_out':rounded(self.departure),
            'late_minutes':self.late,'load_order':total-number+1,
            'weight_grams':self.document['weight_grams'],'crates':self.document['crates'],
            'area':self.document['area'],'priority':self.document['priority'],
            'window':[self.document['opens'],self.document['shuts']]
        }


@dataclass
class Route:
    start:datetime
    return_at:datetime
    end_shift:datetime
    visits:list
    return_meters:int
    payload:Cargo
    conflicts:list=field(default_factory=list)

    @cached_property
    def total(self):
        return self.return_meters+sum(drop.distance for drop in self.visits)

    @cached_property
    def tardy(self):
        return sum(drop.late for drop in self.visits)

    @cached_property
    def elapsed(self):
        return minutes(self.return_at-self.start)

    @cached_property
    def extra(self):
        return max(0,minutes(self.return_at-self.end_shift))

    def objective(self,goal):
        violations=len(self.conflicts)
        if goal=='distance':
            return violations,self.total,self.tardy,self.elapsed
        if goal=='priority':
            cost=sum((i+1)*v.document['priority']+v.late*8 for i,v in enumerate(self.visits))
            return violations,cost,self.total
        fair=sum(v.late*(1+v.document['priority']) for v in self.visits)
        return violations,self.tardy>0,fair+self.extra*4,self.elapsed,self.total

    def display(self):
        return {
            'start_at':rounded(self.start),'planned_end':rounded(self.return_at),
            'schedule_minutes':self.elapsed,'planned_meters':self.total,'return_meters':self.return_meters,
            'late_minutes':self.tardy,'overtime':self.extra,
            'stops':[drop.serial(i,len(self.visits)) for i,drop in enumerate(self.visits,1)],
            'conflicts':self.conflicts,**self.payload.as_dict()
        }


class RoadTime:
    def __init__(self,head,duty,form):
        self.hub=head
        self.van=duty['van']
        self.driver=duty['driver']
        self.capacity=Cargo.capacity(self.van,self.driver)
        self.goal=form.get('objective','arrival')
        self.day=duty['day']
        self.rate=float(form.get('mean_kph') or head['mean_kph'])
        self.minimum=head['min_minutes']
        self.start=local_time(self.day,form.get('starts') or duty['starts'])
        self.earliest,self.finish=fleet.work_span(self.day,duty['starts'],duty['ends'])
        self.pauses=sorted([Pause.create(self.day,row) for row in form.get('pauses',[])],
                           key=lambda row:row.start)
        self.keep_order=form.get('keep_order',False)
        self.distances={}

    def route_time(self,source,destination):
        origin=source.get('id')
        target=destination.get('id')
        key=(origin,target)
        if key not in self.distances:
            meters=locations.distance(source,destination)
            span=max(self.minimum,ceil(meters*60/(self.rate*1000)))
            self.distances[key]=(meters,span)
            self.distances[(target,origin)]=(meters,span)
        return self.distances[key]

    def pass_breaks(self,start,duration):
        result=start+timedelta(minutes=duration)
        rest=0
        for pause in self.pauses:
            if pause.overlaps(start,result):
                delay=minutes(pause.end-max(start,pause.start))
                rest+=delay
                result+=timedelta(minutes=delay)
        return rest,result

    def service(self,source,row,leave):
        distance,drive=self.route_time(source,row)
        opens,shuts=waybills.plan_window(row,self.day)
        paused,arrival=self.pass_breaks(leave,drive)
        waiting=max(0,minutes(opens-arrival))
        check_in=max(opens,arrival)
        late=max(0,minutes(check_in-shuts))
        depart=check_in+timedelta(minutes=row['service_minutes'])
        return Visit(row,distance,drive,paused,waiting,check_in,depart,late)

    def evaluate(self,path):
        cursor=self.hub
        current=self.start
        stops=[]
        load=Cargo.load(path)
        conflicts=load.excess(self.capacity)
        for row in path:
            drop=self.service(cursor,row,current)
            stops.append(drop)
            cursor=row
            current=drop.departure
            if row['restricted']=='工作日' and self.start.weekday()>=5:
                conflicts.append({'field':'workday','label':row['area_name'],'note':row['id']})
            if row['promised']!=self.day:
                conflicts.append({'field':'date','label':'约定日期不符','note':row['id']})
        meters,span=self.route_time(cursor,self.hub) if stops else (0,0)
        idle,back=self.pass_breaks(current,span)
        used=sum(stop.distance for stop in stops)
        if self.van['distance_km'] and used>self.van['distance_km']*1000:
            conflicts.append({'field':'distance','label':'预计里程超出可用续航','actual':used})
        return Route(self.start,back,self.finish,stops,meters,load,conflicts)

    def nearest(self,points):
        pending=list(points)
        origin=self.hub
        path=[]
        while pending:
            next_stop=min(pending,key=lambda r:(self.route_time(origin,r)[0],r['shuts'],r['id']))
            pending.remove(next_stop)
            path.append(next_stop)
            origin=next_stop
        return path

    def improve(self,path):
        ordered=list(path)
        current=self.evaluate(ordered)
        another=True
        while another:
            another=False
            for i in range(len(ordered)-1):
                for j in range(i+1,len(ordered)):
                    nxt=ordered[:i]+list(reversed(ordered[i:j+1]))+ordered[j+1:]
                    plan=self.evaluate(nxt)
                    if plan.objective(self.goal)<current.objective(self.goal):
                        current=plan
                        ordered=nxt
                        another=True
        return current

    def optimize(self,drops):
        if self.keep_order:
            return self.evaluate(drops)
        by_due=sorted(drops,key=lambda row:(row['shuts'],-row['priority'],row['opens'],row['id']))
        by_road=self.nearest(drops)
        initial=[self.evaluate(by_due),self.evaluate(by_road)]
        best=min(initial,key=lambda itinerary:itinerary.objective(self.goal))
        return self.improve([stop.document for stop in best.visits])


def plan(ctx,form,*,current=None):
    head=locations.hub(ctx)
    crew=fleet.duty_assignment(ctx,form)
    engine=RoadTime(head,crew,form)
    if 'notes' in form:
        jobs=waybills.assignable(ctx,form['notes'],current)
    else:
        jobs=waybills.for_date(ctx,crew['day'],area=form.get('area'))
    if not jobs:
        raise BusinessError('本班没有可配载的配送单')
    route=engine.optimize(jobs)
    return {
        'store_id':ctx.store_id,'day':crew['day'],'roster':crew['roster'],
        'carrier_id':crew['carrier']['id'],'driver':crew['driver']['id'],'van':crew['van']['id'],
        'driver_name':crew['driver']['name'],'plate':crew['van']['plate'],
        'objective':engine.goal,'pauses':form.get('pauses',[]),**route.display()
    }


@get('/delivery/areas/distances')
def matrix(ctx):
    hub=locations.hub(ctx)
    zones=list(locations.candidates(ctx))
    points=[{'id':ctx.store_id,'title':hub['title'],'east':hub['east'],'north':hub['north']},*zones]
    columns=[{'id':item['id'],'title':item['title']} for item in points]
    distances=[]
    for item in points:
        row={'id':item['id'],'title':item['title'],'meters':[],'minutes':[]}
        for target in points:
            meters=locations.distance(item,target)
            row['meters'].append(meters)
            row['minutes'].append(ceil(meters*60/(hub['mean_kph']*1000)))
        distances.append(row)
    return {'speed':hub['mean_kph'],'columns':columns,'rows':distances}


@post('/delivery/plan')
def estimate(ctx):
    return plan(ctx,ctx.data)


@post('/delivery/plan/allocate')
def split(ctx):
    day=ctx.data.get('day',ctx.today)
    stops=waybills.for_date(ctx,day)
    if ctx.data.get('notes'):
        stops=waybills.assignable(ctx,ctx.data['notes'])
    teams,=ctx.fields('drivers')
    crew={}
    for key in teams:
        assignment=fleet.duty_assignment(ctx,{'driver':key,'day':day})
        fit=RoadTime(locations.hub(ctx),assignment,ctx.data)
        crew[key]={'assignment':assignment,'service':fit,'stops':[],'route':fit.evaluate([])}
    remains=[]
    for drop in sorted(stops,key=lambda r:(-r['frozen'],-r['cold'],-r['priority'],r['shuts'])):
        options=[]
        for driver,info in crew.items():
            engine=info['service']
            original=info['stops']
            for pos in range(len(original)+1):
                path=original[:pos]+[drop]+original[pos:]
                candidate=engine.evaluate(path)
                if candidate.conflicts:
                    continue
                cost=(candidate.tardy,candidate.extra,candidate.total-info['route'].total,len(path))
                options.append((cost,driver,path,candidate))
        if not options:
            remains.append({'id':drop['id'],'crates':drop['crates'],'area':drop['area']})
            continue
        _,driver,chosen,run=min(options,key=lambda choice:choice[0])
        crew[driver]['stops']=chosen
        crew[driver]['route']=run
    routes=[]
    for driver,row in crew.items():
        if row['stops']:
            planned=row['service'].improve(row['stops'])
            routes.append({'driver':driver,'van':row['assignment']['van']['id'],
                           'notes':[s.document['id'] for s in planned.visits],**planned.display()})
    return {'day':day,'trips':routes,'unassigned':remains,
            'meters':sum(row['planned_meters'] for row in routes)}
