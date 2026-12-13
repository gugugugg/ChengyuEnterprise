"""承运商、车辆与当班司机。公司车辆和外包承运商按不同结算标准管理。"""

from __future__ import annotations

from datetime import date,datetime,timedelta,time
from infrastructure.runtime import BusinessError
from infrastructure.transport import get,post

COMPANIES = [
    ('OWN','澄屿自营车队',1,'站内核算','C/F',80),
    ('SR','双榕同城',0,'旬结','C',32),
    ('BZ','北洲冷运',0,'月结','C/F',25),
]

MODELS = [
    ('厢式冷藏车',275000,125000,0,36,210),
    ('两轮配送车',60000,15000,0,8,55),
    ('双温配送车',380000,120000,100000,48,185),
    ('社区电动货车',420000,0,0,42,125),
]


def install(db,store):
    code=store['id']
    region=store['region']
    for i,(suffix,name,own,period,cold,limit) in enumerate(COMPANIES):
        carrier=region+'-'+suffix
        db.execute(
            '''INSERT OR IGNORE INTO delivery_carrier(id,region,name,self_run,phone,settlement,
               temperature,total_limit) VALUES(?,?,?,?,?,?,?,?)''',
            (carrier,region,name,own,'400-601-019'+str(i),period,cold,limit))
        db.execute(
            '''INSERT OR IGNORE INTO delivery_permit(id,carrier_id,store_id,starts,currency,
               trip_fee,stop_fee,distance_fee,tonne_fee,temperature_fee,minimum,
               return_bp,redelivery_bp,late_credit,created_at,actor)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
            (code+'-'+suffix,carrier,code,'2019-01-01',store['currency'],2000+i*900,
             180+i*50,120+i*20,3800+i*500,800+i*200,3200+i*500,5000,7500,120,'2019-01-01','运配部'))
    for i,(vehicle,weight,chill,frozen,boxes,km) in enumerate(MODELS):
        carrier=region+'-'+COMPANIES[(0,1,2,0)[i]][0]
        ref=code+'-V'+str(i+1)
        driver=code+'-DRV'+str(i+1)
        plate='CY-'+code+'-'+str(i+1)
        db.execute(
            '''INSERT OR IGNORE INTO delivery_van(id,carrier_id,station,plate,kind,capacity_grams,
               cold_grams,frozen_grams,boxes,rpm,distance_km,mileage,service_km,revised)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
            (ref,carrier,code,plate,vehicle,weight,chill,frozen,boxes,1400,km,7700+i*2250,16000,'2021-05-01'))
        db.execute(
            '''INSERT OR IGNORE INTO driver(id,carrier_id,station,name,mobile,start_at,end_at,
               maximum_stops,vehicle,commissioned) VALUES(?,?,?,?,?,?,?,?,?,?)''',
            (driver,carrier,code,['于一帆','乔立','高明宇','程云'][i],
             '0520-55560'+str(store['accounting_no']%100)+str(i),
             '07:45','21:45',16+i,ref,'2021-05-01'))


def vehicle(ctx,key):
    return ctx.one('SELECT * FROM delivery_van WHERE id=?',(key,),missing='车辆尚未登记')


def operator(ctx,key):
    return ctx.one('SELECT * FROM driver WHERE id=?',(key,),missing='该承运人没有排班资料')


def company(ctx,key):
    return ctx.one('SELECT * FROM delivery_carrier WHERE id=?',(key,),missing='承运商未登记')


def roster(ctx,key):
    return ctx.one('SELECT * FROM run_roster WHERE id=?',(key,),missing='排班表上没有这个编号')


def duty_assignment(ctx,form):
    if form.get('roster'):
        plan=roster(ctx,form['roster'])
        driver=operator(ctx,plan['driver'])
        van=vehicle(ctx,plan['van'])
        start=plan['starts']
        close=plan['ends']
        day=plan['day']
    else:
        driver=operator(ctx,form.get('driver') or ctx.store_id+'-DRV1')
        van=vehicle(ctx,form.get('van') or driver['vehicle'])
        start=driver['start_at']
        close=driver['end_at']
        day=form.get('day') or ctx.today
    if driver['status'] not in ('available','driving'):
        raise BusinessError('驾驶员当前不能接车')
    if van['state'] not in ('ready','road'):
        raise BusinessError('车辆不在营运状态')
    return {
        'day':day,'driver':driver,'van':van,'starts':start,'ends':close,
        'carrier':company(ctx,driver['carrier_id']),'roster':form.get('roster')
    }


def serviceable(ctx,row):
    count=ctx.value(
        """SELECT COUNT(*) FROM delivery_round WHERE van=? AND state IN
           ('scheduled','loading','transit')""",(row['id'],))
    row['assigned']=count
    row['maintenance_due']=row['service_km'] is not None and row['mileage']>=row['service_km']
    return row


@get('/delivery/vans')
def vans(ctx):
    sql='SELECT * FROM delivery_van WHERE station=?'
    args=[ctx.store_id]
    for k in ('carrier_id','state','kind'):
        if ctx.data.get(k):
            sql+=' AND '+k+'=?'
            args.append(ctx.data[k])
    return ctx.page(sql,args,order='plate',convert=lambda row:serviceable(ctx,row))


@post('/delivery/vans')
def new_van(ctx):
    carrier,plate,model,capacity=ctx.fields('carrier_id','plate','kind','capacity_grams')
    company(ctx,carrier)
    key=ctx.serial('VAN')
    ctx.db.execute(
        '''INSERT INTO delivery_van(id,carrier_id,station,plate,kind,capacity_grams,cold_grams,
           frozen_grams,boxes,distance_km,mileage,service_km,revised)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)''',
        (key,carrier,ctx.store_id,plate,model,int(capacity),int(ctx.data.get('cold_grams',0)),
         int(ctx.data.get('frozen_grams',0)),int(ctx.data.get('boxes',20)),int(ctx.data.get('distance_km',100)),
         int(ctx.data.get('mileage',0)),ctx.data.get('service_km'),ctx.now))
    return serviceable(ctx,vehicle(ctx,key))


@get('/delivery/vans/<key>')
def van_details(ctx,key):
    record=serviceable(ctx,vehicle(ctx,key))
    record['log']=ctx.rows('SELECT * FROM van_log WHERE van=? ORDER BY created_at DESC,id DESC',(key,))
    record['trips']=ctx.rows(
        '''SELECT id,day,name,drops,load_grams,planned_meters,actual_meters,state,
                  started,finished FROM delivery_round WHERE van=? ORDER BY day DESC,id DESC LIMIT 30''',
        (key,))
    return record


@post('/delivery/vans/<key>/service')
def service(ctx,key):
    entry=vehicle(ctx,key)
    action,=ctx.fields('action')
    kind={'repair':'service','return':'ready','mark':'ready','retire':'removed','inspect':entry['state']}
    if action not in kind:
        raise BusinessError('可登记进厂、完工、里程、检查或报停')
    current=int(ctx.data.get('odometer',entry['mileage']))
    next_due=entry['service_km']
    if action=='return':
        next_due=current+int(ctx.data.get('interval',5000))
    ctx.db.execute(
        'UPDATE delivery_van SET state=?,mileage=?,service_km=?,revised=? WHERE id=?',
        (kind[action],current,next_due,ctx.now,key))
    ctx.db.execute(
        'INSERT INTO van_log VALUES(?,?,?,?,?,?,?,?,?)',
        (ctx.serial('MA'),key,ctx.store_id,ctx.data.get('driver'),action,current,
         ctx.data.get('temperature'),ctx.data.get('remarks'),ctx.now))
    return van_details(ctx,key)


@get('/delivery/drivers')
def staff(ctx):
    sql='SELECT d.*,v.plate,v.kind FROM driver d LEFT JOIN delivery_van v ON d.vehicle=v.id WHERE d.station=?'
    params=[ctx.store_id]
    for col in ('status','carrier_id','vehicle'):
        if ctx.data.get(col):
            sql+=' AND d.'+col+'=?'
            params.append(ctx.data[col])
    if ctx.data.get('q'):
        sql+=' AND (d.id LIKE ? OR d.name LIKE ? OR d.mobile LIKE ?)'
        params.extend(['%'+ctx.data['q']+'%']*3)
    return ctx.page(sql,params,order='d.id')


@post('/delivery/drivers')
def add_driver(ctx):
    carrier,name,phone=ctx.fields('carrier_id','name','mobile')
    company(ctx,carrier)
    key=ctx.serial('DRV')
    ctx.db.execute(
        '''INSERT INTO driver(id,carrier_id,station,name,mobile,start_at,end_at,
           maximum_stops,vehicle,status,commissioned) VALUES(?,?,?,?,?,?,?,?,?,'available',?)''',
        (key,carrier,ctx.store_id,name,phone,ctx.data.get('start_at','08:00'),
         ctx.data.get('end_at','18:00'),int(ctx.data.get('maximum_stops',16)),ctx.data.get('vehicle'),ctx.today))
    return operator(ctx,key)


@post('/delivery/drivers/<key>/duty')
def driver_state(ctx,key):
    current=operator(ctx,key)
    patch={name:ctx.data.get(name,current[name]) for name in
           ('status','vehicle','maximum_stops','start_at','end_at','mobile','carrier_id')}
    ctx.db.execute(
        '''UPDATE driver SET status=:status,vehicle=:vehicle,maximum_stops=:maximum_stops,
           start_at=:start_at,end_at=:end_at,mobile=:mobile,carrier_id=:carrier_id,
           revision=revision+1 WHERE id=:id''',{**patch,'id':key})
    return operator(ctx,key)


@get('/delivery/carriers')
def companies(ctx):
    return ctx.page('SELECT * FROM delivery_carrier WHERE region=?',(ctx.store['region'],),
                    order='self_run DESC,name')


@post('/delivery/carriers')
def enroll(ctx):
    name,phone=ctx.fields('name','phone')
    key=ctx.serial('MOT')
    ctx.db.execute(
        '''INSERT INTO delivery_carrier(id,region,name,self_run,phone,settlement,supplier,
           cutoff_day,temperature,total_limit) VALUES(?,?,?,?,?,?,?,?,?,?)''',
        (key,ctx.store['region'],name,int(ctx.data.get('self_run',False)),phone,
         ctx.data.get('settlement','月结'),ctx.data.get('supplier'),ctx.data.get('cutoff_day'),
         ctx.data.get('temperature'),ctx.data.get('total_limit')))
    return company(ctx,key)


def work_span(day,starts,ends):
    first=datetime.fromisoformat(day+'T'+starts)
    last=datetime.fromisoformat(day+'T'+ends)
    if last<=first:
        last+=timedelta(days=1)
    return first,last


def clashes(ctx,driver,van,day,starts,ends):
    start,end=work_span(day,starts,ends)
    bookings=ctx.rows(
        '''SELECT * FROM run_roster WHERE day=? AND (driver=? OR van=?) AND status='scheduled' ''',
        (day,driver,van))
    matches=[]
    for other in bookings:
        before,after=work_span(day,other['starts'],other['ends'])
        if start<after and end>before:
            matches.append(other)
    return matches


@post('/delivery/roster')
def assign(ctx):
    driver,day=ctx.fields('driver','day')
    person=operator(ctx,driver)
    van=ctx.data.get('van') or person['vehicle']
    machine=vehicle(ctx,van)
    if machine['state']=='service':
        raise BusinessError('车辆正在保养')
    starts=ctx.data.get('starts',person['start_at'])
    ends=ctx.data.get('ends',person['end_at'])
    conflicts=clashes(ctx,driver,van,day,starts,ends)
    if conflicts:
        raise BusinessError('司机或车辆已有排班 '+conflicts[0]['id'])
    key=ctx.serial('RST')
    ctx.db.execute(
        '''INSERT INTO run_roster VALUES(?,?,?,?,?,?,?,?,?,'scheduled',?)''',
        (key,driver,van,ctx.store_id,day,starts,ends,date.fromisoformat(day).isoweekday(),
         ctx.data.get('note'),ctx.data.get('operator','车队调度')))
    return roster(ctx,key)


@post('/delivery/roster/<key>/cancel')
def withdraw(ctx,key):
    entry=roster(ctx,key)
    if ctx.value(
            "SELECT count(*) FROM delivery_round WHERE roster=? AND state='transit'",(key,)):
        raise BusinessError('该班次车辆已经发车')
    ctx.db.execute("UPDATE run_roster SET status='cancelled',note=? WHERE id=?",
                   (ctx.data.get('reason','临时调整'),key))
    return roster(ctx,key)


@get('/delivery/roster')
def calendar(ctx):
    sql='''SELECT r.*,d.name,v.plate,v.kind FROM run_roster r JOIN driver d ON r.driver=d.id
           JOIN delivery_van v ON r.van=v.id WHERE r.store_id=?'''
    values=[ctx.store_id]
    for col in ('driver','day','van','status'):
        if ctx.data.get(col):
            sql+=' AND r.'+col+'=?'
            values.append(ctx.data[col])
    if ctx.data.get('from'):
        sql+=' AND r.day>=?'
        values.append(ctx.data['from'])
    if ctx.data.get('to'):
        sql+=' AND r.day<=?'
        values.append(ctx.data['to'])
    return ctx.page(sql,values,order='r.day,r.starts,v.plate')
