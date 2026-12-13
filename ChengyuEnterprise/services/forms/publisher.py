"""报表交换。沿用信息中心的桌面报表组件和 UTF-8 计算表。"""

from datetime import datetime
import json
from pathlib import Path
import subprocess

from infrastructure.runtime import BusinessError, ROOT, COMPANY, encode


PROGRAM = ROOT / 'reporting' / 'out' / 'Chengyu.Publisher.exe'
TYPES = {
    'html':'text/html; charset=utf-8','csv':'text/csv; charset=utf-8',
    'xlsx':'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    'preview':'application/json'
}


def produce(manuscript, fmt='preview'):
    if fmt not in TYPES:
        raise BusinessError('发布格式请选择网页、CSV 或 Excel')
    try:
        result = subprocess.run(
            [str(PROGRAM),fmt],input=encode(manuscript).encode('utf-8'),
            capture_output=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    except FileNotFoundError as error:
        raise BusinessError('请先安装报表发布器') from error
    if result.returncode:
        raise BusinessError(result.stderr.decode('utf-8','replace').strip() or '发布失败')
    if fmt=='preview':
        return json.loads(result.stdout)
    return result.stdout


def book(ctx, title, span, pages, editor, remarks=None):
    return {
        'title':title,'company':COMPANY,'period':span.start+' 至 '+span.end,'sheets':pages,
        'currency':ctx.store['currency'],'at':ctx.now[:16].replace('T',' '),
        'publisher':editor,'footnote':remarks
    }
