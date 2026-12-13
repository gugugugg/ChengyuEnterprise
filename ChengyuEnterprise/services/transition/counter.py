"""中心资料查询与门店会签。"""

from infrastructure.regional import office
from infrastructure.transport import get, post
from services.transition.booklets import note, read, phase


def inquiry(ctx,route,**params):
    return office(ctx,'register/'+route,**{**ctx.data,**params})


@get('/register')
def summary(ctx):
    return inquiry(ctx,'catalogue')


@get('/register/batches')
def front(ctx):
    return inquiry(ctx,'batches')


@get('/register/booklets/<key>/review')
def findings(ctx,key):
    return inquiry(ctx,'entries',id=key)


@get('/register/booklets/<key>/review/<line>')
def draft(ctx,key,line):
    return inquiry(ctx,'entry',id=key,line=line)


@post('/register/booklets/<key>/review/<line>')
def decide(ctx,key,line):
    phase(read(ctx,key),'checking')
    answer=inquiry(ctx,'review',id=key,line=line)
    note(ctx,key,answer['outcome'],line,ctx.data['memo'])
    return answer


@post('/register/booklets/<key>/assent')
def assent(ctx,key):
    phase(read(ctx,key),'checking')
    answer=inquiry(ctx,'assent',id=key)
    note(ctx,key,'assent',description=ctx.data['memo'])
    return answer


@get('/register/objects')
def objects(ctx):
    return inquiry(ctx,'search')


@get('/register/objects/<object_id>')
def dossier(ctx,object_id):
    return inquiry(ctx,'dossier',object_id=object_id)


@get('/register/objects/<object_id>/history')
def history(ctx,object_id):
    return inquiry(ctx,'history',object_id=object_id)


@get('/register/associations')
def associations(ctx):
    return inquiry(ctx,'associations')


@get('/register/aliases')
def aliases(ctx):
    return inquiry(ctx,'aliases')


@post('/register/objects/<object_id>/aliases')
def add_alias(ctx,object_id):
    return inquiry(ctx,'alias',object_id=object_id)


@post('/register/aliases/<assignment>/end')
def end(ctx,assignment):
    return inquiry(ctx,'end-alias',assignment=assignment)


@get('/register/resolve')
def resolve(ctx):
    return inquiry(ctx,'resolve')


@post('/register/resolve')
def resolve_list(ctx):
    return inquiry(ctx,'resolve')


@get('/register/releases')
def published(ctx):
    return inquiry(ctx,'release')


@get('/register/roll')
def active(ctx):
    return inquiry(ctx,'roll')
