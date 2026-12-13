"""对照报表的栏目、采集范围和计算程序。"""

from dataclasses import dataclass,field
import json
import subprocess

from infrastructure.runtime import BusinessError,encode
from services.forms.publisher import PROGRAM
from services.handoff import desk,registry
from services.reporting.period import Interval,date_of


class Scope:
    def __init__(self,ctx,key,options):
        self.ctx=ctx
        self.key=key
        self.run=registry.run(ctx,key)
        start=date_of(options.get('from',self.run['first_day']))
        end=date_of(options.get('to',ctx.today))
        self.span=Interval(start,end)
        self.store=ctx.store_id
        self.warehouse=self.run['warehouse']
        self.currency=self.run['currency']
        self.basis=options
        self.date_args=(self.store,self.span.start,self.span.end)
        self.sections=[r['book'] for r in registry.groups(ctx,key)]
        self.thresholds=options.get('tolerance') or {}

    def ask(self,view,**args):
        query={'from':self.span.start,'to':self.span.end,**args}
        return desk.view(self.ctx,self.key,view,**query)

    def pages(self,view,**args):
        page=1
        while True:
            packet=self.ask(view,page=page,limit=1000,**args)
            yield from packet['items']
            if packet['page']*packet['limit']>=packet['total']:
                break
            page+=1

    def local(self,sql,args=None):
        return self.ctx.rows(sql,self.date_args if args is None else args)

    def after_opening(self,kind):
        return self.ctx.rows(
            """SELECT DISTINCT ref FROM handoff_notice WHERE run_id=? AND kind=? AND batch<>'opening'""",
            (self.key,kind))


def key(name,label,fmt='code',**options):
    return dict(key=name,label=label,format=fmt,**options)


def amount(name,label,**options):
    return key(name,label,'money',**options)


def units(name,label,**options):
    return key(name,label,'quantity',**options)


def number(name,label,**options):
    return key(name,label,'integer',**options)


def text(name,label,**options):
    return key(name,label,'text',**options)


def source(title,rows,identifier='id',stamp=None):
    return dict(source=title,identifier=identifier,when=stamp,rows=list(rows))


@dataclass
class Table:
    subject:str
    keys:list
    columns:list
    left:dict
    right:dict
    pairing:str='one'
    aliases:dict=field(default_factory=dict)

    def describe(self,description,local):
        props={k:v for k,v in description.items() if k!='rows'}
        props['size']=len(description['rows'])
        props['side']='branch' if local else 'center'
        return props

    def plan(self,scope,kind):
        attrs=scope.thresholds.get(kind,{})
        measures=[]
        for col in self.columns:
            item=col.copy()
            policy=attrs.get(item['key'])
            if policy is not None:
                if isinstance(policy,dict):
                    item['tolerance']=policy.get('tolerance',0)
                    item['rate_bp']=policy.get('rate_bp',0)
                else:
                    item['tolerance']=policy
            measures.append(item)
        keys=[]
        for column in self.keys:
            item=column.copy()
            if item['key'] in self.aliases:
                item['aliases']=self.aliases[item['key']]
            keys.append(item)
        return {
            'reference':scope.key,'name':kind,'basis':self.subject,
            'keys':keys,'columns':measures,'currency':scope.currency,
            'paired':self.pairing,'retain':bool(scope.basis.get('retain')),
            'references':True,'left':self.left,'right':self.right
        }

    def controls(self,plan):
        return dict(keys=plan['keys'],columns=plan['columns'],paired=self.pairing,
                    left=self.describe(self.left,True),right=self.describe(self.right,False))


def evaluate(plan):
    try:
        run=subprocess.run(
            [str(PROGRAM),'match'],input=encode(plan).encode('utf-8'),capture_output=True,
            creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    except FileNotFoundError as error:
        raise BusinessError('请先安装报表计算程序') from error
    if run.returncode:
        raise BusinessError(run.stderr.decode('utf-8','replace').strip() or '账表对照未完成')
    return json.loads(run.stdout)
