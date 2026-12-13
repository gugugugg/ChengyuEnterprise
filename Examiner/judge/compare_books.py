"""将同稿、同一组经营场景在样本和历史账簿下的观察并排展示。"""
from collections import Counter
from pathlib import Path
import argparse
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'Judge'))
from court.office import encode, moment, read_lines, write_sheet, write_text, write_json
from court.reports import h, tr, table, wrapped

STATUS = {'pass':'符合','fail':'偏差','error':'中断','skip':'跳过',None:'缺项'}
STEPS = ('profile','initial','clock','start','end','counts','unique_issues','observations','startups')


def read(folder):
    source = json.loads((folder / 'batch.json').read_text(encoding='utf-8'))
    meta = {k:source.get(k) for k in STEPS}
    meta['batch'] = folder.name
    meta['scenarios'] = len(source['scenarios'])
    seq, values = Counter(), {}
    for _,row in read_lines(folder / 'results.jsonl'):
        key = row['scenario'],row.get('check','')
        seq[key] += 1
        values[(*key,seq[key])] = row
    return meta,source['scenarios'],values


def value(row,key):
    if key not in row:
        return ''
    v = row[key]
    return v if isinstance(v,str) else encode(v)


def align(sample,full):
    for scenario,check,num in dict.fromkeys((*sample,*full)):
        key = scenario,check,num
        a,b = sample.get(key,{}),full.get(key,{})
        pair = dict(问题号=a.get('id') or b.get('id',''),场景=scenario,
                    业务=(a or b).get('title',''),观察点=check,同名观察序号=num)
        for name,source in (('样本',a),('全量',b)):
            pair[name] = STATUS[source.get('status')]
            pair[name+'应有'] = value(source,'expected')
            pair[name+'实测'] = value(source,'actual')
            pair[name+'详情'] = source.get('detail','')
        pair['状态差异'] = pair['样本'] != pair['全量']
        pair['归因差异'] = a.get('id','') != b.get('id','')
        pair['全量问题号'] = b.get('id','')
        pair['样本问题号'] = a.get('id','')
        yield pair


def badges(status):
    tone = {'符合':'','偏差':'bad'}.get(status,'pending')
    return f'<span class="state {tone}">{h(status)}</span>'


def line(row):
    flags = []
    if row['状态差异'] or row['归因差异']:
        flags.append('different')
    if row['样本'] == row['全量'] == '偏差':
        flags.append('both')
    if row['样本'] == row['全量'] == '符合':
        flags.append('pass')
    if any(row[s] in ('缺项','中断','跳过') for s in ('样本','全量')):
        flags.append('incomplete')
    facts = []
    for side in ('样本','全量'):
        note = row[side+"详情"]
        hint = '<br>'+h(note) if note else ''
        code = h(row[side+"问题号"]) if row["归因差异"] else ""
        facts.append(f'<p><b>{side}</b> {code}　应有 {h(row[side+"应有"])}'
                     f'　实测 {h(row[side+"实测"])}{hint}</p>')
    content = '<details><summary>'+h(row['观察点'] or '执行状态')+'</summary>'+''.join(facts)+'</details>'
    return tr(h(row['问题号']),h(row['业务'])+'<small>'+h(row['场景'])+'</small>',content,
              badges(row['样本']),badges(row['全量']),nowrap=(0,3,4),stretch=(2,),
              attrs='data-states="'+' '.join(flags)+'"')


def report(folder,sample,full):
    a,scenes,left = read(sample)
    b,other,right = read(full)
    rows = list(align(left,right))
    stats = {'created':moment(),'资料':{'样本':a,'全量':b},'时钟相同':a['clock']==b['clock'],
             '顺序相同':scenes==other,'状态差异':sum(r['状态差异'] for r in rows),
             '归因差异':sum(r['归因差异'] for r in rows),'观察点':len(rows)}
    write_json(folder / 'summary.json',stats)
    write_sheet(folder / 'observations.csv',rows[0].keys(),rows)
    metrics = ''
    for key,meta in stats['资料'].items():
        c = meta['counts']
        business_time = meta['clock'].replace('T',' ',1)
        metrics += tr(key, h(meta['initial']['version']), h(business_time),meta['scenarios'],
                      c.get('pass',0),c.get('fail',0),c.get('skip',0)+c.get('error',0),
                      meta['unique_issues'],meta['startups'][0]['seconds'],numeric=range(3,9))
    heading = '样本与全量历史账套核对'
    totals = table(['账套','工作台','业务时钟','场景','符合','偏差','跳过或中断','涉及根因','首开秒数'],
                   [metrics],numeric=range(3,9))
    conditions = '相同' if stats['时钟相同'] and stats['顺序相同'] else '有差异'
    matrix = table(['根因','业务','观察点及结果','样本','全量'],map(line,rows),attrs='id="issues"')
    body = f"""<div class="headline"><div><h1>{heading}</h1>
<p class="muted">场景顺序与业务时钟{conditions}　·　{len(rows):,} 个观察点　·　状态差异 {stats['状态差异']}　·　归因差异 {stats['归因差异']}</p></div>
<a href="../../index.html">返回评测工作台</a></div>{totals}
<section><div class="sheet-heading"><h2>经营流程对照</h2><a href="observations.csv">下载逐点明细</a></div>
<p style="max-width:none">按场景、观察点和出现次序配对。展开可核对原始值。首次开站包含本地资料准备和区域服务启动。</p>
<p style="max-width:none" class="muted">样本批次 {h(sample.name)}　·　全量批次 {h(full.name)}</p>
<div class="tools" style="margin:18px 0 12px"><input id="issue-query" aria-label="查观察点" placeholder="查业务、观察点或台账号">
<select id="issue-state" aria-label="筛选"><option value="">全部观察</option>
<option value="different">状态或归因不同</option><option value="both">两边均偏差</option>
<option value="pass">两边均符合</option><option value="incomplete">未完整执行</option></select>
<span>当前 <b id="visible">{len(rows)}</b> 项</span></div>{matrix}</section>"""
    write_text(folder / 'index.html',wrapped(heading,body,stats['created']))
    print(folder / 'index.html')
    print({k:v for k,v in stats.items() if k!='资料'})


if __name__ == '__main__':
    cmd = argparse.ArgumentParser(description=__doc__)
    cmd.add_argument('sample',type=Path)
    cmd.add_argument('full',type=Path)
    cmd.add_argument('--out',type=Path,default=ROOT/'Results/judge/lab/全量账套核对')
    args = cmd.parse_args()
    report(args.out,args.sample,args.full)
