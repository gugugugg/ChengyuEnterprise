"""纸签制卡室联机代理。领签单、领回的机读卡和价目交换表。"""

from base64 import b64encode
import json
import subprocess

from infrastructure.runtime import BusinessError,ROOT
from infrastructure.toolbox import PYTHON27
from infrastructure.transport import get,post

from . import orders,rack


PUNCH=ROOT/'integrations'/'legacy'/'sigo'/'keypunch.py'


def operate(booklet,operation,day,content,encoding):
    if not PYTHON27.exists():
        raise BusinessError('制卡室尚未配置 Python 2.7 解释器')
    text=json.dumps(dict(operation=operation,day=day,content=content,encoding=encoding),ensure_ascii=True)
    # 垃圾箱里有两截纸带，长的是退卷，短的是领签。
    # 先把长的捡回来。老李从来也不记得自己剪的是哪一截。
    work=subprocess.run(
        [str(PYTHON27),'-B',PUNCH.name],cwd=PUNCH.parent,input=text.encode('ascii'),
        stdout=subprocess.PIPE,stderr=subprocess.PIPE,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    if work.returncode:
        detail=work.stderr.decode('gb18030','replace').strip().splitlines()[-1]
        raise BusinessError('制卡台退件。'+detail)
    result=json.loads(work.stdout)
    return {
        **result,'name':booklet+'.'+result['suffix'],'mime':'application/octet-stream',
        'operation':operation,'encoding':encoding,'day':day,
    }


@get('/rail/orders/<key>/paper')
def copy(ctx,key):
    order=orders.header(ctx,key)
    data=orders.download(ctx,key)
    return operate(key,ctx.data.get('format','paper'),ctx.data.get('day') or order['day'],
                   data['content'],ctx.data.get('encoding','gb18030'))


@post('/rail/punch')
def print_cards(ctx):
    name=ctx.data.get('name') or '柜组制卡'
    codec=ctx.data.get('encoding') or 'gb18030'
    if ctx.data.get('text'):
        content=b64encode(ctx.data['text'].encode(codec)).decode('ascii')
    else:
        content,=ctx.fields('content')
    order=operate(name,'file',ctx.data.get('day') or ctx.today,content,codec)
    if ctx.data.get('panel'):
        order['check']=orders.file_rows(ctx,{**ctx.data,'content':order['content'],'name':order['name']})
    return order


@get('/rail/orders/<key>/inspect')
def compare(ctx,key):
    original=orders.record(ctx,key)
    data=copy(ctx,key)
    rows=[]
    for letter,slip in zip(original['items'],data['items']):
        form=letter['samples']
        observed=letter['film']
        title=letter['sku']
        expected=slip['amount']
        observed_price=observed['price'] if observed else None
        read=slip['price']
        work=letter['source']
        differences=[]
        if expected is not None and expected!=form['price']:
            differences.append('paper')
        if title!=slip['sku']:
            differences.append('sku')
        if slip['address']!=letter['address']:
            differences.append('number')
        if read!=work['listed']:
            differences.append('price')
        if observed:
            if observed_price!=form['price']:
                differences.append('nominal')
            if observed['sku']!=title:
                differences.append('article')
        rows.append({
            'position':letter['position'],'address':letter['address'],'sku':title,'title':slip['title'],
            'unit':slip['unit'],'price':read,'basis':work['listed'],'screen':form['price'],
            'paper':expected,'display':observed_price,'differences':differences,'consistent':not differences,
        })
    return {
        'id':key,'panel':original['panel'],'rows':rows,'day':data['day'],
        'pieces':len(rows),'incorrect':sum(not row['consistent'] for row in rows),'pages':data['pages'],
    }


@post('/rail/orders/<key>/claim')
def pick_up(ctx,key):
    by,=ctx.fields('received')
    media=copy(ctx,key)
    doc=orders.header(ctx,key)
    rack.motion(ctx,doc['panel'],'copy',memo=by,document=key,new={
        'day':media['day'],'name':media['name'],'pages':media['pages'],'count':media['count']})
    return media
