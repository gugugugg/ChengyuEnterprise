"""资料柜离线读片。"""

import argparse
from collections import Counter
import csv
import io
import json
from pathlib import Path
import sys

from foundation import folio
from . import druk
from .volume import Archive,sequence


def selection(parser):
    terms=parser.add_argument_group('选单')
    terms.add_argument('--reference',help='原业务号或卷内单号')
    terms.add_argument('--serials',help='卷内编号，分隔符为逗号，可填范围')
    terms.add_argument('--kinds',help='单据类别，分隔符为逗号')
    terms.add_argument('--leaf',type=int,help='所在页')
    terms.add_argument('--period',nargs=2,metavar=('START','END'),help='营业日范围')
    terms.add_argument('--contains',help='题签含有')
    terms.add_argument('--body',help='票面含有')
    terms.add_argument('--mark',choices=sorted(folio.MARKS),help='加记符号')


def command():
    p=argparse.ArgumentParser(description='营业资料卷阅读室')
    p.add_argument('volume',type=Path,help='由门店营业档案导出的 ZIP 文件')
    p.add_argument('--save',type=Path,help='结果文本另存')
    p.add_argument('--json',action='store_true',help='完整结构化结果')
    modes=p.add_subparsers(dest='mode')
    modes.add_parser('info',help='封面')
    locate=modes.add_parser('find',help='按原号、页码、题签及正文查找')
    selection(locate)
    locate.add_argument('--take',type=int)
    locate.add_argument('--skip',type=int,default=0)
    slips=modes.add_parser('show',help='调单')
    slips.add_argument('numbers',help='如 1,3-5')
    leaf=modes.add_parser('page',help='查整页')
    leaf.add_argument('number',type=int)
    mark=modes.add_parser('at',help='按栏定位')
    mark.add_argument('position',type=int,nargs=3,metavar=('PAGE','COLUMN','ROW'))
    family=modes.add_parser('links',help='查原凭单与跟单')
    family.add_argument('code')
    group=modes.add_parser('summary',help='按期间或类别统计')
    selection(group)
    group.add_argument('--by',choices=['day','kind','issue_day','period','hour','store'],default='kind')
    issue=modes.add_parser('print',help='制作打印文件及清单')
    issue.add_argument('destination',type=Path)
    selection(issue)
    issue.add_argument('--form',choices=sorted(druk.STYLES),default='index')
    issue.add_argument('--printer',choices=sorted(druk.PRINTERS),default='DP-132')
    issue.add_argument('--clerk',default='资料室')
    issue.add_argument('--separate',action='store_true',help='调阅件每单另起一张')
    issue.add_argument('--order',choices=['operator','pair','paper'])
    report=modes.add_parser('compare',help='比较另一个已归档的业务联次')
    report.add_argument('second',type=Path)
    report.add_argument('--all',action='store_true',help='含相符单据')
    return p


def run(archive,args):
    mode=args.mode
    if not mode or mode=='info':
        return archive.caption()
    if mode=='show':
        return [archive.show(n) for n in sequence(args.numbers)]
    if mode=='page':
        return archive.page(args.number)
    if mode=='at':
        return archive.locate(*args.position)
    if mode=='links':
        return archive.relatives(args.code)
    if mode=='summary':
        return archive.groups(vars(args),args.by)
    if mode=='compare':
        other=Archive(args.second)
        records=archive.proofs(other)
        totals=Counter(r['state'] for r in records)
        items=[rec for rec in records if args.all or rec['state']!='match']
        return dict(volume=archive.number,other=other.number,totals=totals,items=items)
    if mode=='find':
        items=list(archive.selection(vars(args)))
        end=None if not args.take else args.skip+args.take
        return dict(total=len(items),volume=archive.number,items=items[args.skip:end])
    if mode=='print':
        found=list(archive.selection(vars(args)))
        if not found:
            raise ValueError('没有选中的凭单')
        copies=archive.continuous(args.clerk,args.form,args.printer,
                                   [n['number'] for n in found],one_each=args.separate,order=args.order)
        return druk.spool(args.destination,copies)


def tabulate(rows,keys):
    buffer=io.StringIO()
    output=csv.writer(buffer,delimiter='\t',lineterminator='\n')
    output.writerow(keys)
    for row in rows:
        output.writerow([row.get(k) for k in keys])
    return buffer.getvalue()


def formatted(result,command):
    if command=='show':
        parts=[]
        for page in result:
            parts.append(page['caption'])
            parts.extend(page['text'])
            parts.append('')
        return '\n'.join(parts)
    if command=='find':
        columns=['number','day','time','reference','kind','amount','tax','leaf','span','parent']
        return str(result['total'])+' 份\n'+tabulate(result['items'],columns)
    if command=='page':
        blocks=[]
        for frame in result['items']:
            blocks.append('第 %s 栏　第 %s 行　%s'%(frame['column'],frame['row'],frame['card']['reference']))
            blocks.extend(frame['text'])
            blocks.append('')
        return '\n'.join(blocks)
    if command=='summary':
        keys=['code','documents','printed_sheets','count','qty_milli','amount','tax','selected_bytes']
        return result['currency']+'\n'+tabulate(result['items'],keys)
    if command=='compare':
        return str(dict(result['totals']))+'\n'+tabulate(result['items'],['reference','kind','first','second','state','fields'])
    if command=='print':
        return '%s\t%s\t%d 张\t%d 字节'%(result['name'],result['printer'],result['pages'],result['bytes'])
    return json.dumps(result,ensure_ascii=False,indent=2)


def main():
    parser=command()
    args=parser.parse_args()
    archive=Archive(args.volume)
    try:
        result=run(archive,args)
    except KeyError as error:
        parser.error('未找到单据 %s'%error)
    except (folio.RegisterError,ValueError) as error:
        parser.error(str(error))
    text=json.dumps(result,ensure_ascii=False,indent=2) if args.json else formatted(result,args.mode)
    if args.save:
        args.save.write_text(text,encoding='utf-8-sig')
    else:
        print(text)


if __name__=='__main__':
    main()
