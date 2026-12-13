# -*- coding: utf-8 -*-
"""班长抄盘台。"""

from __future__ import unicode_literals

import sys
import json
import csv
import base64
from cStringIO import StringIO

import reel


def write(request):
    pages=reel.make(request['code'],request['revision'],request['items'],request['rows'])
    stream=b''.join(pages)
    return {
        'blocks':len(pages),'count':len(request['items']),'bytes':len(stream),
        'content':base64.b64encode(stream),
    }


def columns(request):
    stream=base64.b64decode(request['content'])
    workbook=StringIO()
    output=csv.writer(workbook)
    output.writerow([key.encode('gb18030') for key in
                     ('设备','牌号','时间','动作','按键','册','流水','抄带页')])
    total=0
    for block in reel.bands(stream):
        head=reel.open_band(block)
        actions=dict((v,k) for k,v in reel.keys[head['revision']].items())
        for entry in reel.punches(block):
            output.writerow([head['code'],entry['badge'],entry['wall'],actions[entry['key']],
                             entry['key'],entry['reel'],'%04d'%entry['seq'],head['page']])
            total+=1
    return {'content':base64.b64encode(workbook.getvalue()),'count':total}


if __name__=='__main__':
    source=json.loads(sys.stdin.read())
    if source.get('mode')=='columns':
        result=columns(source)
    else:
        result=write(source)
    print json.dumps(result,ensure_ascii=True)
