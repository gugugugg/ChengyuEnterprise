"""卷袋复阅。逐项核对录入本、机内卡、缩印页、总目及现行营业记录。"""

from collections import Counter,defaultdict
import json

from foundation import folio
from infrastructure.runtime import BusinessError,encode
from infrastructure.transport import get,post

from . import exposure,indexer,letterpress,originals,shelf


HEADINGS={
    'frame':'页码与接续','catalog':'机内卡','print':'留存联文字','net':'页脚与卷首',
    'books':'营业记录','central':'总目登记','titles':'题签',
}
STANDARD=['catalog','frame','net','print']


def summary(value):
    if value is None:
        return value
    if isinstance(value,str):
        return value
    return encode(value)


class Survey:
    def __init__(self,ctx,volume):
        self.ctx=ctx
        self.roll=volume
        self.key=volume['id']
        self.counts=Counter()
        self.group=''
        self.items=[]
        self.totals={}
        self.film=exposure.load(ctx,self.key)
        self.cards={image.number:image.fields() for image in folio.read_index(self.film['directory'])}
        self.records={row['serial']:row for row in shelf.records(ctx,self.key)}
        self.pictures={
            row['serial']:row for row in ctx.rows(
                '''SELECT serial,address,length,leaf,span,caption,row_count FROM film_original
                   WHERE volume=? ORDER BY serial''',(self.key,))
        }

    def examine(self,sections):
        for category in sections:
            self.group=category
            measure=getattr(self,'review_'+category)
            measure()
        differences=Counter(r['category'] for r in self.items)
        analysis=[dict(category=k,title=HEADINGS[k],checked=n,differences=differences[k])
                  for k,n in self.counts.items()]
        return dict(groups=analysis,totals=self.totals)

    def compare(self,number,field,recorded,current,ref=None):
        if recorded==current:
            return
        source=self.records.get(number)
        context=ref or (source['reference'] if source else self.key)
        self.items.append(dict(position=len(self.items)+1,serial=number,category=self.group,
                               field=field,reference=context,recorded=summary(recorded),
                               actual=summary(current)))

    def review_catalog(self):
        for n,entry in self.records.items():
            self.counts[self.group]+=1
            card=self.cards.get(n)
            if not card:
                self.compare(n,'card',entry['reference'],None)
                continue
            for field in ('reference','kind','day','currency','amount','tax','qty_milli'):
                self.compare(n,field,entry[field],card[field])
            self.compare(n,'parent',entry['parent'] or '',card['parent'])
            self.compare(n,'store',self.roll['branch'],card['store'])
            self.compare(n,'issue_day',entry['occurred'][:10],card['issue_day'])
            self.compare(n,'clock',entry['occurred'][11:16],card['time'][:5])
            picture=self.pictures[n]
            for loc,key in [('address','offset'),('length','bytes'),('row_count','lines'),('leaf','leaf'),('span','span')]:
                self.compare(n,loc,picture[loc],card[key])

    def review_titles(self):
        for n,picture in self.pictures.items():
            data=self.records[n]
            self.counts[self.group]+=1
            caption=' '.join([str(n).zfill(6),data['day'],data['occurred'][11:16],
                              data['title'],data['reference'],data['subject'] or ''])
            self.compare(n,'caption',caption,picture['caption'])

    def review_print(self):
        content=self.film['body']
        for n,picture in self.pictures.items():
            self.counts[self.group]+=1
            expected=letterpress.render(self.roll,self.records[n])
            offset=picture['address']
            image=content[offset:offset+picture['length']].decode(self.roll['encoding'],'replace')
            actual=image.splitlines()
            self.compare(n,'lines',len(expected),len(actual))
            for index,(written,delivered) in enumerate(zip(expected,actual),1):
                self.compare(n,'line_'+str(index),written,delivered)

    def review_frame(self):
        fields='serial,leaf,lane,start_row,start_line,line_count,resume,next'
        fragments=self.ctx.rows('SELECT '+fields+' FROM film_segment WHERE volume=? ORDER BY frame',(self.key,))
        self.compare(None,'frames',self.roll['frames'],len(fragments))
        grouped=defaultdict(list)
        for row in fragments:
            grouped[row['serial']].append(row)
        for n,picture in self.pictures.items():
            self.counts[self.group]+=1
            parts=grouped[n]
            if not parts:
                self.compare(n,'leaf',picture['leaf'],None)
                continue
            self.compare(n,'start',picture['leaf'],parts[0]['leaf'])
            self.compare(n,'sheets',picture['span'],len({p['leaf'] for p in parts}))
            lineno=1
            for i,p in enumerate(parts):
                self.compare(n,'offset',lineno,p['start_line'])
                self.compare(n,'continued',i!=0,bool(p['resume']))
                self.compare(n,'continues',i+1<len(parts),bool(p['next']))
                lineno+=p['line_count']
            self.compare(n,'extent',picture['row_count'],lineno-1)

    def review_net(self):
        valid=[p for p in self.records.values()
               if p['kind'] in ('sale','refund') and 'cancelled' not in p['marks']]
        amounts=dict(net=sum(p['amount'] for p in valid),tax=sum(p['tax'] for p in valid),
                     refunded=-sum(p['amount'] for p in valid if p['kind']=='refund'),
                     qty_milli=sum(p['qty_milli'] for p in valid))
        pages=self.ctx.one(
            '''SELECT count(*) AS leaves,sum(net) AS net,sum(tax) AS tax,sum(refunded) AS refunded,
                      sum(qty_milli) AS qty_milli,sum(starts) AS starts,sum(ends) AS ends
                 FROM film_page WHERE volume=?''',(self.key,))
        for label in ('net','tax','refunded','qty_milli'):
            self.compare(None,label,amounts[label],pages[label])
        for label in ('net','tax','leaves'):
            self.compare(None,label,self.roll[label],pages[label])
        self.compare(None,'starts',self.roll['originals'],pages['starts'])
        self.compare(None,'ends',self.roll['originals'],pages['ends'])
        self.compare(None,'size',self.roll['payload_bytes'],len(self.film['body']))
        self.compare(None,'cards',self.roll['originals'],len(self.cards))
        self.totals.update(pages=pages,originals=amounts)
        self.counts[self.group]=pages['leaves']
    def review_books(self):
        scope=originals.Period.selection(self.ctx,self.roll['scope'])
        store=shelf.at(self.ctx,self.roll['branch'])
        entries=originals.list_sources(store,scope)
        index={(r['kind'],r['reference']):r for r in entries}
        self.counts[self.group]=len(self.records)
        for n,rec in self.records.items():
            row=index.pop((rec['kind'],rec['reference']),None)
            if row is None:
                self.compare(n,'original',rec['reference'],None)
                continue
            for name in ('currency','status','day','amount','tax','operator'):
                self.compare(n,name,rec[name],row[name])
        for kind,key in index:
            self.compare(None,'new_'+kind,None,key,ref=key)
            self.counts[self.group]+=1

    def review_central(self):
        result=indexer.reconcile(self.ctx,self.key)
        self.counts[self.group]=1
        self.totals['central']=dict(code=result['code'],status=result['status'])
        for change in result['changes']:
            self.compare(None,change['field'],change['local'],change['central'],result['code'])
        params=dict(folder=result['code'],page=1,limit=200)
        count=0
        while True:
            batch=indexer.contact(self.ctx,'search',**params)
            for line in batch['items']:
                n=line['serial_no']
                card=self.cards.get(n)
                count+=1
                if not card:
                    self.compare(None,'serial',None,n,line['reference'])
                    continue
                for home,other in [('reference','reference'),('amount','amount'),('tax','tax'),
                                   ('qty_milli','units'),('kind','kind'),('leaf','first_page'),
                                   ('span','pages'),('day','trading_day'),('bytes','data_length'),
                                   ('offset','address')]:
                    self.compare(n,home,card[home],line[other])
            if count>=batch['total'] or not batch['items']:
                break
            params['page']+=1
        self.compare(None,'originals',len(self.cards),count)
        self.counts[self.group]+=count


def register(ctx,volume,sections):
    assessment=Survey(ctx,volume)
    result=assessment.examine(sections)
    id_=ctx.serial('FI')
    ctx.db.execute(
        '''INSERT INTO film_assessment(id,volume,observed,clerk,sections,rows,differences,summary,remarks)
           VALUES(?,?,?,?,?,?,?,?,?)''',
        (id_,volume['id'],ctx.now,shelf.clerk(ctx),encode(sections),sum(assessment.counts.values()),
         len(assessment.items),encode(result),ctx.data.get('remarks')))
    ctx.db.executemany(
        '''INSERT INTO film_variance(comparison,position,serial,category,field,reference,recorded,actual)
           VALUES(:comparison,:position,:serial,:category,:field,:reference,:recorded,:actual)''',
        [dict(item,comparison=id_) for item in assessment.items])
    shelf.log(ctx,volume['id'],'assess',reference=id_,notes='%d 项差异'%len(assessment.items))
    return id_


def selected(ctx):
    groups=ctx.data.get('sections') or STANDARD
    if isinstance(groups,str):
        groups=groups.split(',')
    available=list(dict.fromkeys(k for k in groups if k in HEADINGS))
    if not available:
        raise BusinessError('请勾选复阅项目')
    return available


@post('/films/<key>/inspect')
def inspect(ctx,key):
    volume=shelf.volume(ctx,key,'prepared','sealed','shelved','out')
    id_=register(ctx,volume,selected(ctx))
    return detail(ctx,id_)


def decode(row):
    row['sections']=json.loads(row['sections'])
    row['summary']=json.loads(row['summary'])
    return row


@get('/film-inspections')
def history(ctx):
    sql="""SELECT r.*,v.branch,v.label,v.template,v.box,v.box_slot
           FROM film_assessment r JOIN film_volume v ON r.volume=v.id WHERE 1=1"""
    args=[]
    if not ctx.data.get('network'):
        sql+=' AND v.branch=?'
        args.append(ctx.store_id)
    for name in ('volume','clerk'):
        if ctx.data.get(name):
            sql+=' AND r.'+name+'=?'
            args.append(ctx.data[name])
    if ctx.data.get('open'):
        sql+=' AND r.differences>0'
    return ctx.page(sql,args,order='r.observed DESC,r.id DESC',convert=decode)


@get('/film-inspections/<id_>')
def detail(ctx,id_):
    sql="""SELECT a.*,v.label,v.branch,v.currency,v.start_date,v.end_date
           FROM film_assessment a JOIN film_volume v ON v.id=a.volume WHERE a.id=?"""
    result=decode(ctx.one(sql,(id_,),missing='无此复阅单'))
    result['terms']=HEADINGS
    result['records']=differences(ctx,id_)
    return result


@get('/film-inspections/<id_>/items')
def differences(ctx,id_):
    sql='SELECT * FROM film_variance WHERE comparison=?'
    params=[id_]
    for field in ('category','field','serial','reference'):
        if ctx.data.get(field):
            sql+=' AND '+field+'=?'
            params.append(ctx.data[field])
    return ctx.page(sql,params,order='position')


@get('/film-inspections/<id_>/repeat')
def matched(ctx,id_):
    assessment=detail(ctx,id_)
    other,=ctx.fields('with')
    prior=detail(ctx,other)
    if assessment['volume']!=prior['volume']:
        raise BusinessError('请选择同一营业卷的两份复阅结果')
    overlap=set(assessment['sections'])&set(prior['sections'])
    def result_map(key):
        return {(r['category'],r['serial'],r['field'],r['reference']):r
                for r in ctx.rows('SELECT * FROM film_variance WHERE comparison=?',(key,))
                if r['category'] in overlap}
    present=result_map(id_)
    old=result_map(other)
    joined=list(dict.fromkeys(list(old)+list(present)))
    rows=[]
    for item in joined:
        before=old.get(item)
        now=present.get(item)
        state='pending' if before and now else 'closed' if before else 'new'
        if before and now and (before['recorded'],before['actual'])!=(now['recorded'],now['actual']):
            state='changed'
        rows.append(dict(state=state,before=before,now=now))
    return dict(observed=id_,previous=other,sections=sorted(overlap),items=rows,
                totals=dict(Counter(r['state'] for r in rows)))
