"""复印室连续纸及取件记录。"""

from infrastructure.runtime import BusinessError
from infrastructure.transport import get,post
from tools.reading import druk

from . import exposure,reader,shelf


@get('/film-press')
def models(ctx):
    return dict(models=druk.PRINTERS,forms=druk.STYLES)


def settings(ctx):
    selected=ctx.data
    form=selected.get('form','index')
    printer=selected.get('printer','DP-132')
    if form not in druk.STYLES or printer not in druk.PRINTERS:
        raise BusinessError('请按复印室已装纸的机型及式样选择')
    options=dict(form=form,printer=printer)
    for key in ('order','leaf','reference','one_each'):
        if selected.get(key):
            options[key]=selected[key]
    if selected.get('kinds'):
        items=selected['kinds']
        options['kinds']=items.split(',') if isinstance(items,str) else items
    if selected.get('serials'):
        options['serials']=reader.numbers(ctx)
    if selected.get('from') and selected.get('to'):
        options['period']=[selected['from'],selected['to']]
    return options


def proof(ctx,key):
    config=settings(ctx)
    image=exposure.load(ctx,key)
    return druk.compose(image['note'],image['directory'],image['body'] if config['form']=='slips' else b'',
                        shelf.clerk(ctx),**config)


@get('/films/<key>/press')
def sample(ctx,key):
    output=proof(ctx,key)
    page=int(ctx.data.get('page',1))
    pages=druk.text(output)
    result=dict(output,page=page,items=pages[page-1] if 0<page<=len(pages) else [])
    del result['output']
    return result


@post('/films/<key>/press')
def issue(ctx,key):
    output=proof(ctx,key)
    name=key+'-'+output['form']+'.prn'
    shelf.log(ctx,key,'duplicate',reference=output['printer'],
              notes='%s  %d 张  %s'%(output['name'],output['pages'],ctx.data.get('memo') or ''))
    return dict(name=name,mime='application/octet-stream',content=output['output'],encoding=output['encoding'],
                summary=output['summary'],receipt=output['receipt'],pages=output['pages'])
