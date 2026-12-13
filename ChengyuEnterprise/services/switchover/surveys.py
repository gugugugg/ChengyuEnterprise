"""开门前对照门店在用资料和新册页。"""

from collections import Counter
from dataclasses import dataclass
import json

from infrastructure.runtime import BusinessError,encode
from infrastructure.transport import get, post
from services.switchover import pilots,reading,inbox
from services.transition.extraction import Listing,section


@dataclass(frozen=True)
class Grid:
    section: str
    fields: tuple
    commercial: tuple
    nested: tuple=()


GRIDS={
    'item':Grid('category',
        ('sku','name','barcode','brand','size','unit','weighted','active','tax_bp','price',
         'list_price','cost','sale_pack','currency','supplier','origin','shelf_days','category'),
        ('price','cost','currency','tax_bp','sale_pack','weighted','unit','active'),
        (('codes','code',('ratio',)),('scheduled','effective',('price',)))),
    'member':Grid('tier',
        ('id','name','phone','region','tier','birthday','joined_at','currency','store_id',
         'status','opt_in','email','favorite_store','merged_into'),
        ('currency','tier','status','merged_into'),
        (('cards','number',('status','successor')),('groups','group_id',('relation','owner_id')))),
    'vendor':Grid('region',
        ('id','name','contact','phone','address','tax_no','grade','status','lead_days','terms',
         'minimum_order','freight_threshold','region','currency'),
        ('status','terms','currency','minimum_order','freight_threshold'),
        (('agreements','sku',('price','pack','start','end','delivery_days')),)),
    'campaign':Grid('kind',
        ('id','name','store_id','kind','status','starts','ends','threshold','rate_bp','amount',
         'category','sku','tier','stackable','priority','days','clock_from','clock_to',
         'budget','quota','max_per_member','rule','shops'),
        ('threshold','rate_bp','amount','stackable','status','starts','ends','budget'),
        (('goods','sku',('relation','qty_milli')),))
}


def normalized(value):
    if isinstance(value,str):
        return value.strip()
    if isinstance(value,list):
        return sorted(value,key=lambda v:str(v))
    return value


def compare(before,after,grid,selected=None):
    fields=selected or grid.fields
    for field in fields:
        left=normalized(before.get(field))
        right=normalized(after.get(field))
        if left!=right:
            yield field,left,right,'value' if field in grid.commercial else 'form'
    for field,key,parts in grid.nested:
        if selected and field not in selected:
            continue
        left={row[key]:row for row in before.get(field,[])}
        right={row[key]:row for row in after.get(field,[])}
        for number in sorted(set(left)|set(right)):
            name='%s[%s]'%(field,number)
            if number not in left or number not in right:
                yield name,left.get(number),right.get(number),'relation'
                continue
            for column in parts:
                x=left[number].get(column)
                y=right[number].get(column)
                if x!=y:
                    yield name+'.'+column,x,y,'relation'


def source(ctx,family,filters,day):
    series=Listing(ctx,family,filters,day)
    index=section(family).number
    for row in series.generate():
        yield row[index],row


def accepted(ctx,desk,family,filters,day):
    sql,args=reading.issued(ctx,desk,family,day,filters.get('numbers'))
    for value in ctx.db.execute(sql,args):
        row=reading.as_day(dict(value),day)
        entry=row['body']
        local=row['local_no']
        if filters.get('first') and local<filters['first']:
            continue
        if filters.get('last') and local>filters['last']:
            continue
        if any(filters.get(k) not in (None,'') and entry.get(k)!=filters[k]
               for k in section(family).filters):
            continue
        yield local,entry


class Survey:
    def __init__(self,ctx,plan):
        self.ctx=ctx
        self.plan=plan
        self.key=ctx.serial('SV')
        self.family=ctx.data.get('family','item')
        self.desk=plan['desk']
        self.criteria=ctx.data.get('criteria') or {}
        self.day=ctx.data.get('as_of',ctx.today)
        self.fields=ctx.data.get('fields')
        self.subject=ctx.data.get('scope','installed')
        self.summary=Counter()
        self.count=0

    def compare(self):
        grid=GRIDS[self.family]
        src=dict(source(self.ctx,self.family,self.criteria,self.day))
        target=dict(accepted(self.ctx,self.desk,self.family,self.criteria,self.day))
        candidates=set(target)
        if self.subject=='catalogue':
            candidates=set(src)
        if self.subject=='all':
            candidates.update(src)
        for code in sorted(candidates):
            before=src.get(code)
            after=target.get(code)
            base=before or after
            info=code,base.get('name'),base.get(grid.section)
            self.count+=1
            if not before:
                self.summary['added']+=1
                yield self.question(*info,'added','*',None,after,'coverage')
                continue
            if not after:
                self.summary['absent']+=1
                yield self.question(*info,'absent','*',before,None,'coverage')
                continue
            differences=list(compare(before,after,grid,self.fields))
            if differences:
                self.summary['changed']+=1
                for field,old,new,impact in differences:
                    yield self.question(*info,'changed',field,old,new,impact)
            else:
                self.summary['agreed']+=1

    def question(self,code,title,category,outcome,field,original,amended,impact):
        self.summary['positions']+=1
        return (self.key,self.summary['positions'],code,title,category,outcome,
                field,encode(original),encode(amended),impact,'open')

    def save(self):
        current=inbox.subscription(self.ctx,self.desk,self.family)
        self.ctx.db.execute(
            '''INSERT INTO trial_survey(id,trial,family,operation,as_of,created_at,clerk,
               criteria,last_release) VALUES(?,?,?,?,?,?,?,?,?)''',
            (self.key,self.plan['id'],self.family,self.subject,self.day,self.ctx.now,
             inbox.user(self.ctx),encode(self.criteria),current['last_release']))
        self.ctx.db.executemany(
            '''INSERT INTO trial_question(survey,position,local_no,title,category,outcome,field,
               source,proposal,impact,resolution) VALUES(?,?,?,?,?,?,?,?,?,?,?)''',self.compare())
        self.ctx.db.execute(
            '''UPDATE trial_survey SET inspected=?,agreed=?,absent=?,added=?,changed=? WHERE id=?''',
            (self.count,self.summary['agreed'],self.summary['absent'],self.summary['added'],
             self.summary['changed'],self.key))
        return detail(self.ctx,self.key)


def sheet(ctx,key):
    row=ctx.one(
        '''SELECT q.*,t.name,t.desk FROM trial_survey q JOIN counter_trial t ON q.trial=t.id
           WHERE q.id=? AND t.store_id=?''',(key,ctx.store_id),missing='未查到这张核对表')
    row['criteria']=json.loads(row['criteria'])
    return row


def expand(row):
    row['source']=json.loads(row['source'])
    row['proposal']=json.loads(row['proposal'])
    return row


def question(ctx,key,n):
    row=ctx.one('SELECT * FROM trial_question WHERE survey=? AND position=?',(key,n),missing='本表没有这行记录')
    return expand(row)


@post('/pilots/<key>/surveys')
def inspect(ctx,key):
    return Survey(ctx,pilots.trial(ctx,key)).save()


@get('/surveys')
def list_surveys(ctx):
    sql='''SELECT q.*,t.name,t.desk FROM trial_survey q JOIN counter_trial t ON q.trial=t.id
           WHERE t.store_id=?'''
    params=[ctx.store_id]
    for field in ('trial','family','as_of','operation'):
        if ctx.data.get(field):
            sql+=' AND q.'+field+'=?'
            params.append(ctx.data[field])
    return ctx.page(sql,params,order='q.created_at DESC,q.id DESC')


@get('/surveys/<key>')
def detail(ctx,key):
    row=sheet(ctx,key)
    row['review']=ctx.rows(
        '''SELECT resolution,impact,count(*) AS entries,count(distinct local_no) AS subjects
           FROM trial_question WHERE survey=? GROUP BY resolution,impact ORDER BY resolution,impact''',(key,))
    row['questions']=sum(r['entries'] for r in row['review'])
    row['pending']=sum(r['entries'] for r in row['review'] if r['resolution'] in ('open','assigned'))
    return row


@get('/surveys/<key>/questions')
def list_questions(ctx,key):
    sheet(ctx,key)
    sql='SELECT * FROM trial_question WHERE survey=?'
    fields=[key]
    for field in ('local_no','category','outcome','field','impact','resolution','responsible'):
        if ctx.data.get(field):
            sql+=' AND '+field+'=?'
            fields.append(ctx.data[field])
    if ctx.data.get('q'):
        term='%'+ctx.data['q']+'%'
        sql+=' AND (local_no LIKE ? OR title LIKE ?)'
        fields.extend([term,term])
    return ctx.page(sql,fields,order='position',convert=expand)


@get('/surveys/<key>/questions/<n>')
def read(ctx,key,n):
    header=sheet(ctx,key)
    row=question(ctx,key,n)
    row['corrections']=ctx.rows(
        'SELECT * FROM trial_correction WHERE survey=? AND position=? ORDER BY created_at,id',(key,n))
    grid=GRIDS[header['family']]
    token=row['local_no']
    filters={'numbers':[token],'area':'network','past':True}
    old=dict(source(ctx,header['family'],filters,ctx.today)).get(token)
    new=dict(accepted(ctx,header['desk'],header['family'],filters,ctx.today)).get(token)
    row['current']=dict(local=old,desk=new)
    row['outstanding']=list(compare(old,new,grid)) if old and new else None
    return row
