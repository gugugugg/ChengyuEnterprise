"""温层记录仪。支持在途单点读数和回场后的分箱曲线导入。"""

from __future__ import annotations

from collections import defaultdict
import csv
from datetime import datetime,timedelta
from decimal import Decimal,ROUND_HALF_UP
import io

from infrastructure.runtime import BusinessError
from infrastructure.transport import get,post
from services.delivery import rounds,driver,waybills

RANGES={
    'C':(Decimal('0'),Decimal('8')),
    'F':(Decimal('-25'),Decimal('-16')),
    'N':(Decimal('1'),Decimal('32')),
}


def convert(raw,unit):
    reading=Decimal(str(raw))
    if unit=='F':
        reading=(reading-32)*5/9
    if unit=='tenths':
        reading/=10
    return reading.quantize(Decimal('.1'),rounding=ROUND_HALF_UP)


def verdict(kind,measured):
    low,high=RANGES[kind]
    if measured<low:
        return 'below'
    if measured>high:
        return 'above'
    return 'normal'


def write(ctx,trip,data):
    probe=data.get('sensor','TC-1')
    target=data.get('compartment','C')
    if target not in RANGES:
        raise BusinessError('请选择车辆温层')
    when=data.get('captured_at',ctx.now)
    moment=driver.local(ctx,when)
    start=driver.local(ctx,trip['started'] or trip['start_at'])
    age=int((moment-start).total_seconds()//60)
    current=convert(data['degrees'],data.get('unit','C'))
    key=ctx.serial('TEMP')
    status=verdict(target,current)
    ctx.db.execute(
        '''INSERT INTO temperature_point VALUES(?,?,?,?,?,?,?,?,?,?,?,?)''',
        (key,trip['id'],trip['van'],probe,target,str(current),when,ctx.now,
         data.get('source','终端'),age,status,data.get('comment')))
    if status!='normal':
        waybills.log(ctx,'temperature',trip=trip['id'],driver=trip['driver'],when=when,
                     outcome=status,details={'sensor':probe,'degrees':str(current),'compartment':target})
    return ctx.one('SELECT * FROM temperature_point WHERE id=?',(key,))


@post('/delivery/rounds/<key>/temperature')
def point(ctx,key):
    trip=rounds.header(ctx,key)
    ctx.fields('degrees')
    return write(ctx,trip,ctx.data)


@post('/delivery/rounds/<key>/temperature/import')
def import_log(ctx,key):
    trip=rounds.header(ctx,key)
    raw,=ctx.fields('text')
    data=csv.DictReader(io.StringIO(raw))
    added=[]
    omissions=[]
    invalid=[]
    for number,line in enumerate(data,2):
        try:
            when=line['时间']
            sensor=line.get('探头') or 'TC-1'
            duplicate=ctx.one(
                'SELECT id FROM temperature_point WHERE round_id=? AND captured_at=? AND sensor=?',
                (key,when,sensor))
            if duplicate:
                omissions.append(number)
                continue
            point=write(ctx,trip,{'sensor':sensor,'captured_at':when,'degrees':line['读数'],
                                  'compartment':line.get('温区','C'),'unit':line.get('单位','C'),
                                  'source':'车载','comment':line.get('备注')})
            added.append(point['id'])
        except (KeyError,ValueError,ArithmeticError,BusinessError) as exc:
            invalid.append({'line':number,'reason':str(exc)})
    return {'received':len(added),'added':added,'duplicates':omissions,'rejected':invalid}


def histogram(ctx,records):
    ordered=sorted(records,key=lambda r:driver.local(ctx,r['captured_at']))
    temperature=[Decimal(row['degrees']) for row in ordered]
    extremes={'above':0,'below':0}
    missing=[]
    intervals=[]
    for before,current in zip(ordered,ordered[1:]):
        span=current['trip_minutes']-before['trip_minutes']
        if span>15:
            missing.append({'from':before['captured_at'],'to':current['captured_at'],'minutes':span})
        if current['verdict']!='normal':
            extremes[current['verdict']]+=span
            intervals.append({'from':before['captured_at'],'to':current['captured_at'],
                              'verdict':current['verdict'],'minutes':span})
    mean=sum(temperature)/len(temperature)
    return {
        'sensor':ordered[0]['sensor'],'compartment':ordered[0]['compartment'],
        'count':len(ordered),'min':str(min(temperature)),'max':str(max(temperature)),
        'mean':format(mean,'.1f'),'start':ordered[0]['captured_at'],'end':ordered[-1]['captured_at'],
        'above_minutes':extremes['above'],'below_minutes':extremes['below'],
        'exceptions':intervals,'missing':missing,'points':ordered
    }


@get('/delivery/rounds/<key>/temperature')
def summary(ctx,key):
    trip=rounds.header(ctx,key)
    rows=ctx.rows(
        'SELECT * FROM temperature_point WHERE round_id=? ORDER BY captured_at,id',(key,))
    curves=defaultdict(list)
    for row in rows:
        curves[(row['compartment'],row['sensor'])].append(row)
    reports=[histogram(ctx,sequence) for sequence in curves.values()]
    needed=[]
    if trip['cold_grams']:
        needed.append('C')
    if trip['frozen_grams']:
        needed.append('F')
    missing=[code for code in needed if not any(x['compartment']==code for x in reports)]
    return {'id':key,'van':trip['van'],'curves':reports,'missing':missing,
            'events':sum(row['verdict']!='normal' for row in rows),'points':len(rows)}


@get('/delivery/rounds/<key>/condition')
def exposure(ctx,key):
    data=summary(ctx,key)
    cartons=rounds.boxes(ctx,key)
    by_bin=defaultdict(list)
    for box in cartons:
        target={'冷藏':'C','冷冻':'F','普通':'N','易碎':'N'}.get(box['class'])
        if target:
            by_bin[target].append(box)
    observations={}
    for curve in data['curves']:
        target=curve['compartment']
        for crate in by_bin[target]:
            start=crate['loaded']
            if not start:
                continue
            end=crate['unloaded'] or ctx.now
            readings=[p for p in curve['points'] if start<=p['captured_at']<=end]
            info=observations.setdefault(crate['id'],{
                'box':crate['id'],'note':crate['note'],'compartment':target,
                'loaded':start,'unloaded':end,'points':0,'alerts':0,'sensors':[]})
            info['points']+=len(readings)
            info['sensors'].append(curve['sensor'])
            info['alerts']+=sum(r['verdict']!='normal' for r in readings)
    return {'id':key,'crates':list(observations.values()),'missing':data['missing']}
