"""按分发包实际源码逐文件统计。使用 --out 留下各路径和语言分布，便于复核。"""
import argparse
import ast
import csv
from collections import Counter
import io
import json
from pathlib import Path
import re
import tokenize

ROOT = Path(__file__).resolve().parent.parent
LANG = {
    '.py':'Python', '.c':'C', '.cpp':'C++', '.h':'C/C++ header', '.hpp':'C/C++ header',
    '.s':'Assembly', '.f':'Fortran', '.java':'Java', '.cs':'C#', '.vue':'Vue',
    '.ts':'TypeScript', '.js':'JavaScript', '.css':'CSS', '.html':'HTML',
    '.sql':'SQL', '.lua':'Lua', '.ps1':'PowerShell', '.cmd':'Command',
}
OMIT = {'node_modules','out','dist','vendor','build','external','generated','third_party',
        'third-party','examples','fixtures','tests','test','__pycache__','.cache','var','var-full',
        'published','sample','samples','documentation','coverage','target','_deps'}
PY_BLANK = {tokenize.ENCODING,tokenize.COMMENT,tokenize.INDENT,tokenize.DEDENT,
            tokenize.ENDMARKER,tokenize.NEWLINE,tokenize.NL}
PUNCT = re.compile(r'^[\s,;:.()[\]{}]+$')


def python_lines(text):
    docs = set()
    try:
        for block in ast.walk(ast.parse(text)):
            if not isinstance(block, (ast.Module,ast.ClassDef,ast.AsyncFunctionDef,ast.FunctionDef)):
                continue
            if ast.get_docstring(block) is not None:
                exp = block.body[0]
                docs.update(range(exp.lineno,exp.end_lineno+1))
    except SyntaxError:
        # Python 2.7 下的专用工具。只略去文件头的说明段。
        head = re.match(r'''(?s)\s*(?:\#.*?\n\s*)*(?:[ru]+)?(?P<mark>"""|'''+r"""'''"""+r''').*?(?P=mark)''',text)
        if head:
            docs.update(range(1,head.group().count('\n')+2))
    keep = set()
    for part in tokenize.generate_tokens(io.StringIO(text).readline):
        if part.type not in PY_BLANK and part.string.strip():
            keep.update(range(part.start[0],part.end[0]+1))
    return (s for i,s in enumerate(text.splitlines(),1) if i in keep and i not in docs)


def other_lines(text, ext):
    if ext in {'.html','.vue'}:
        text = re.sub(r'<!--.*?-->', lambda m:'\n'*m.group().count('\n'), text, flags=re.S)
    if ext in {'.c','.cpp','.h','.hpp','.s','.sql','.cs','.java','.vue','.css','.js','.ts'}:
        text = re.sub(r'/\*.*?\*/', lambda m:'\n'*m.group().count('\n'), text, flags=re.S)
    prefixes = {'.sql':('--',),'.ps1':('#',),'.cmd':('rem ','::'),'.lua':('--',),'.s':('#',)}
    for line in text.splitlines():
        if ext == '.f' and line[:1] in ('c','C','*','!'):
            continue
        if not line.lstrip().lower().startswith(prefixes.get(ext,('//',))):
            yield line


def measure(base):
    for path in sorted(base.rglob('*')):
        ext = path.suffix.lower()
        if ext not in LANG or not path.is_file():
            continue
        rel = path.relative_to(base)
        if OMIT.intersection(rel.parts[:-1]) or rel.name.endswith('.d.ts'):
            continue
        text = path.read_text(encoding='utf-8-sig')
        source = python_lines(text) if ext == '.py' else other_lines(text,ext)
        kept = [s.strip() for s in source if s.strip()]
        yield dict(path=rel.as_posix(),section=rel.parts[0] if len(rel.parts)>1 else 'launcher',
                   language=LANG[ext],physical=len(text.splitlines()),code=len(kept),
                   substantive=sum(not PUNCT.fullmatch(s) for s in kept))


def summary(rows,attribute):
    keys = Counter(r[attribute] for r in rows)
    data = {}
    for key in keys:
        part = [r for r in rows if r[attribute]==key]
        data[key] = dict(files=keys[key],**{f:sum(r[f] for r in part)
                         for f in ('physical','code','substantive')})
    return dict(sorted(data.items(),key=lambda p:-p[1]['code']))


def run():
    ap = argparse.ArgumentParser()
    ap.add_argument('base',nargs='?',type=Path,default=ROOT/'ChengyuEnterprise')
    ap.add_argument('--out',type=Path)
    args = ap.parse_args()
    rows = list(measure(args.base))
    report = {
        'totals':summary([dict(r,scope='all') for r in rows],'scope')['all'],
        'sections':summary(rows,'section'),
        'languages':summary(rows,'language'),
    }
    if args.out:
        args.out.mkdir(parents=True,exist_ok=True)
        with (args.out/'files.csv').open('w',encoding='utf-8-sig',newline='') as stream:
            writer = csv.DictWriter(stream,fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        (args.out/'inventory.json').write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n','utf-8')
    print(report['totals'])
    for key,row in report['sections'].items():
        print(f"{key:20s} {row['files']:4d} {row['code']:6d} {row['substantive']:6d}")


if __name__=='__main__':
    run()
