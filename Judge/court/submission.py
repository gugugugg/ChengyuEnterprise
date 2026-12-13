"""在交卷文件清单和台账中建立直接的位置联系，不保存工程源文件。"""

from collections import defaultdict
import re

from . import catalog
from .office import read_sheet, write_sheet, write_text
from .reports import h, table, tr, wrapped


def index(db, changes):
    by_name = {change["文件"]: change for change in changes}
    matches = defaultdict(list)
    for issue in catalog.fetch(db, status="active"):
        # 作者可用顿号、空格或加号并列多个位置。函数名不参与文件匹配。
        names = re.findall(r"[\w./+-]+\.[a-zA-Z0-9]+", issue["where"].replace("\\", "/"))
        for path in dict.fromkeys(names):
            if path in by_name:
                matches[path].append(issue)
    for change in changes:
        change["台账号"] = " ".join(item["id"] for item in matches.get(change["文件"], ()))
    return matches


def export(folder, run_id, changes, matches, now):
    fields = ("问题号", "模块", "说明", "文件", "变更", "用途", "台账位置")
    links, rows = [], []
    for entry in changes:
        name, role, action = entry["文件"], entry["用途"], entry["变更"]
        items = matches.get(name, ())
        for item in items:
            links.append(dict(zip(fields, (item["id"], item["_module"], item["title"], name, action,
                                           role, item["where"]))))
        summary = ""
        if items:
            notes = "".join(f'<p>{h(item["id"])}　{h(item["title"])}</p>' for item in items)
            summary = f'<details><summary>{len(items)} 个台账位置</summary>{notes}</details>'
        if entry["类别"] in ("源码", "构建与配置", "文档"):
            label = f'<details><summary>{h(name)}</summary><p><code>python Judge/judge.py compare ' \
                    f'"{h(run_id)}" --show "{h(name)}"</code></p></details>'
        else:
            label = h(name)
        states = [role, action]
        if items:
            states.append("linked")
        before, after = entry["原字节数"], entry["现字节数"]
        rows.append(tr(h(action), label, h(role), h(entry["类别"]),
                       h(before if before != "" else None), h(after if after != "" else None),
                       summary, attrs=f'data-states="{" ".join(states)}"', numeric=(4, 5),
                       stretch=(1,), nowrap=(0, 2, 3)))
    write_sheet(folder / "locations.csv", fields, links)
    roots = len({record["问题号"] for record in links})
    intro = f"""<div class="headline"><div>
<h1>交卷对照 · {h(run_id)}</h1>
<p class="muted">共 {len(changes)} 个文件有变化，其中 {len(matches)} 个文件在 {roots} 个有效问题中有直接记录。</p>
</div><div class="links"><a href="changes.csv">变更明细</a><a href="areas.csv">按目录汇总</a>
<a href="locations.csv">台账位置</a></div></div>
<p>展开文件名，复制命令到评测目录的终端查看当前差异。展开台账位置，核对相关业务。文件变化仅供定位，保留功能及修复效果仍需按实际交付查验。</p>
<section><div class="sheet-heading"><h2>变更清单</h2><div class="tools">
<input type="search" id="issue-query" placeholder="文件、问题号或标题" aria-label="查找变更">
<select id="issue-state" aria-label="变更范围">
<option value="">所有变化</option><option value="linked">涉及台账位置</option>
<option>工程文件</option><option>生成源码</option><option>构建产物</option><option>运行资料</option>
<option>新增</option><option>移除</option><option>修改</option>
</select><span>共 <b id="visible">{len(rows)}</b> 项</span></div></div>"""
    grid = table(("变更", "相对路径", "用途", "类别", "原字节数", "现字节数", "台账位置"),
                 rows, numeric=(4, 5), attrs='id="issues" data-matrix')
    write_text(folder / "index.html", wrapped("交卷对照", intro + grid + "</section>", now))
    return roots


def hints(office, run_id):
    base = office.run_dir(run_id) / "comparison"
    paths = sorted(base.glob("*/locations.csv"))
    if not paths:
        return {}
    path = paths[-1]
    mapped = defaultdict(list)
    for row in read_sheet(path):
        mapped[row["问题号"]].append(f'{row["变更"]} {row["文件"]}')
    return {key: "、".join(lines) + "\n文件对照批次 " + path.parent.name for key, lines in mapped.items()}
