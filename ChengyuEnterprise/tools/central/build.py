"""异代中心程序发布。专柜连接器仍在旧操作台使用 Java 8 接口。"""

import argparse
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from infrastructure.toolchain import jdk_home, library_files, archives, class_path

SRC = ROOT / 'central'
OUT = SRC / 'out'
PARTS = [
    ('link', 17, 8),
    ('commerce', 17, 17),
    ('office', 21, 21),
]


def execute(tool, arguments, cwd):
    subprocess.run([str(tool), *map(str, arguments)], cwd=cwd, check=True)


def compile_tree(part, sdk, target, libraries, out, *, incremental=True):
    home = jdk_home(sdk)
    classes = OUT / part
    classes.mkdir(parents=True, exist_ok=True)
    sources = sorted((SRC / part).rglob('*.java'))
    if incremental and out.is_file():
        changed = max(path.stat().st_mtime for path in sources)
        if changed <= out.stat().st_mtime:
            print(part, '沿用当前发布包')
            return
    arguments = ['--release', str(target), '-encoding', 'UTF-8', '-g', '-d', classes]
    if libraries:
        arguments.extend(['-classpath', class_path(libraries)])
    units = OUT / (part + '.files')
    units.write_text('\n'.join(
        '"%s"' % path.relative_to(SRC).as_posix() for path in sources
    ), encoding='utf-8')
    arguments.append('@' + str(units.relative_to(SRC)))
    print('编译 %s · JDK %d · Java %d · %d 个单元' % (part, sdk, target, len(sources)), flush=True)
    execute(home / 'bin' / 'javac.exe', arguments, SRC)
    archive = ['--create', '--file', out, '-C', classes, '.']
    resources = SRC / part / 'resources'
    if resources.is_dir():
        archive.extend(['-C', resources, '.'])
    execute(home / 'bin' / 'jar.exe', archive, SRC)


def build(all_sources=False):
    OUT.mkdir(exist_ok=True)
    working = OUT / 'working'
    working.mkdir(exist_ok=True)
    for key in ('TEMP','TMP','TMPDIR'):
        os.environ[key] = str(working)
    libraries = library_files()
    for (part,sdk,target),out in zip(PARTS,archives()):
        compile_tree(part,sdk,target,libraries,out,incremental=not all_sources)
        libraries.append(out)


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description='澄屿中心发布包')
    parser.add_argument('--all', action='store_true', help='编译全部源码')
    build(parser.parse_args().all)
