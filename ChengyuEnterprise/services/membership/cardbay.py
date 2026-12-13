"""发卡岗交换站。名册外发、制卡厂复核、补发批次依次留痕。"""

import base64
from datetime import date
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from infrastructure.runtime import ROOT, BusinessError, encode
from infrastructure.toolbox import execute, PYTHON27
from infrastructure.transport import get, post
from services.membership import profiles, points, wallet
from resources.club import TIERS


def read_records(ctx, raw, extension):
    with TemporaryDirectory(prefix='club-',dir=ctx.site.cache) as work:
        filename = 'delivery.' + extension
        script = ROOT / 'tools' / 'club' / 'cardlink.py'
        (Path(work) / filename).write_bytes(raw)
        return json.loads(execute([PYTHON27,'-B',script,'read',filename],cwd=work))


def pack_cards(ctx, items):
    with TemporaryDirectory(prefix='club-',dir=ctx.site.cache) as work:
        script=ROOT / 'tools' / 'club' / 'cardlink.py'
        (Path(work) / 'orders.json').write_text(encode(items),encoding='utf-8')
        result=json.loads(execute(
            [PYTHON27,'-B',script,'pack','orders.json','--out','batch.dat'],cwd=work))
        result['content']=base64.b64encode((Path(work)/'batch.dat').read_bytes()).decode('ascii')
        return result


def registry_row(ctx, member_id):
    who=profiles.member(ctx,member_id,active=True)
    plastic=ctx.one(
        """SELECT * FROM identity_card WHERE member_id=? AND status='active'
           ORDER BY kind='plastic' DESC,opened LIMIT 1""",(member_id,))
    if not plastic:
        raise BusinessError('会员尚未申请卡片')
    return {**who,'number':plastic['number']}


@post('/club/cards/export')
def export(ctx):
    chosen,=ctx.fields('members')
    rows=[registry_row(ctx,key) for key in chosen]
    result=pack_cards(ctx,rows)
    result['name']=ctx.store_id+'-'+ctx.today+'-MC32.dat'
    return result


@post('/club/cards/preview')
def preview(ctx):
    if 'csv' in ctx.data:
        payload=ctx.data['csv'].encode('gbk')
        extension='csv'
    else:
        content,=ctx.fields('content')
        payload=base64.b64decode(content)
        extension='dat'
    report = read_records(ctx,payload,extension)
    for row in report['accepted']:
        existing = ctx.one(
            'SELECT member_id,status FROM identity_card WHERE number=?',(row['number'],))
        row['current_id']=existing['member_id'] if existing else None
        row['current_state']=existing['status'] if existing else None
        row['change']='compare' if existing else 'new'
        if existing:
            archive=profiles.member(ctx,existing['member_id'])
            row['diff'] = {
                field:{'account':archive.get(field),'card':row.get(field)}
                for field in ('tier','balance','phone','points','name')
                if (row.get(field) or '')!=(archive.get(field) or '')
            }
    return report


@post('/club/cards/import')
def intake(ctx):
    report = preview(ctx)
    batch = ctx.serial('CB')
    fresh = []
    confirmed = []
    changed = []
    scope = ctx.data.get('mode','new')
    for row in report['accepted']:
        current=row['current_id']
        if current:
            if not row['diff']:
                confirmed.append(current)
            else:
                changed.append(current)
            if scope=='contact':
                old=ctx.data
                try:
                    ctx.data={name:row[name] for name in ('name','phone') if row.get(name)}
                    ctx.data['reason']=batch
                    profiles.edit(ctx,current)
                finally:
                    ctx.data=old
            continue
        source=ctx.data
        try:
            ctx.data={
                'name':row['name'],'phone':row['phone'],'birthday':row.get('birthday'),
                'source':'legacy','card_number':row['number'],'operator':ctx.data.get('operator','发卡员')
            }
            person=profiles.enroll(ctx)
            key=person['id']
            if row.get('points'):
                points.award(ctx,key,int(row['points']),'opening',batch,'接收历史卡表积分')
            if row.get('balance'):
                wallet.move(ctx,key,int(row['balance']),'opening','接收历史卡表储值',batch,'transfer')
            if row.get('tier') in TIERS:
                ctx.db.execute('UPDATE customer SET tier=? WHERE id=?',(row['tier'],key))
            fresh.append(key)
        finally:
            ctx.data=source
    ctx.db.execute(
        '''INSERT INTO transfer_book(id,store_id,created_at,source,entries,added,changed,
           matched,rejected,details) VALUES(?,?,?,?,?,?,?,?,?,?)''',
        (batch,ctx.store_id,ctx.now,ctx.data.get('source','MC32'),len(report['accepted']),
         len(fresh),len(changed),len(confirmed),len(report['errors']),
         encode({'new':fresh,'different':changed,'matched':confirmed,'errors':report['errors']}))
    )
    return import_detail(ctx,batch)


@get('/club/cards/imports')
def imports(ctx):
    return ctx.page(
        '''SELECT id,store_id,created_at,source,entries,added,changed,matched,rejected
           FROM transfer_book WHERE store_id=?''',(ctx.store_id,),order='created_at DESC,id DESC')


@get('/club/cards/imports/<key>')
def import_detail(ctx,key):
    row=ctx.one('SELECT * FROM transfer_book WHERE id=?',(key,),missing='卡表批号不存在')
    row['details']=json.loads(row['details'])
    return row
