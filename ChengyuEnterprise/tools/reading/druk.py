"""复印室交接。通过成套针式打印机的编排程序产生连续纸。"""

from base64 import b64encode,b64decode
import json
import os
from pathlib import Path
import subprocess

from infrastructure.toolchain import depot,PROJECT


PRINTERS={
    'DP-80':'短车 80 列','DP-132':'长车 132 列','DC-104':'东湾 104 列',
}
STYLES={
    'day':'营业结计单','slips':'柜面调阅复印','index':'随卷序号表',
    'location':'档案抽取单','tax':'营业税额交接','tabs':'卷内夹签',
}


def encode(data):
    return b64encode(data).decode('ascii')


def compose(note,directory,body,clerk,**options):
    station=PROJECT/'integrations'/'legacy'/'repro'
    program=os.environ.get('CY_PYTHON27') or depot()/'python27'/'python.exe'
    job=dict(volume=note,directory=encode(directory),body=encode(body),clerk=clerk,options=options)
    reply=subprocess.run([str(program),'-B','spool.py'],cwd=station,input=json.dumps(job).encode('ascii'),
                         capture_output=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    if reply.returncode:
        raise OSError(reply.stderr.decode('utf-8','replace'))
    record=json.loads(reply.stdout)
    record['volume']=note['id']
    record['pages']=len(record['receipt'])
    return record


def paper(record):
    return b64decode(record['output'])


def text(record):
    lines=paper(record).decode(record['encoding']).split('\f')
    return [page.splitlines() for page in lines]


def spool(path,record):
    file=Path(path)
    file.write_bytes(paper(record))
    info={k:v for k,v in record.items() if k!='output'}
    file.with_suffix('.lst.json').write_text(json.dumps(info,indent=2,ensure_ascii=False),encoding='utf8')
    return info
