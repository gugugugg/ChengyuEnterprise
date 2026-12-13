"""将同一份定稿的程序和运行介质置于并列目录，供本地装机和分题。"""
from pathlib import Path
from shutil import copy2, copytree
import argparse

ROOT = Path(__file__).resolve().parents[1]
PRODUCT = 'ChengyuEnterprise'
MEDIA = 'Toolchain'


def exclude(folder, entries):
    location = Path(folder)
    ignored = {'node_modules', '__pycache__', '.git', '.cache', '.vite', 'var', 'var-full'}
    if location.parent == ROOT / PRODUCT:
        if location.name == 'applications':
            ignored.add('dist')
        if location.name in ('central','foundation','reporting'):
            ignored.add('out')
    return [e for e in entries if e in ignored or e.endswith(('.pyc','.pyo','.log'))]


def runtime(destination):
    tools = ROOT / MEDIA
    if not (tools / "python27").exists():
        tools = ROOT / "Distribution" / MEDIA
    vendor = destination / MEDIA
    python = vendor / 'python27'
    python.mkdir(parents=True)
    for name in ('LICENSE.txt','python.exe','python27.dll','README.txt'):
        copy2(tools / 'python27' / name, python / name)
    for folder in ('DLLs','Lib'):
        copytree(tools / 'python27' / folder,python / folder,ignore=exclude)
    (vendor / 'packages').mkdir()
    for name in ('mysql-connector-j-8.4.0.jar','gson-2.11.0.jar'):
        copy2(tools / 'packages' / name,vendor / 'packages' / name)
    cache = tools / 'frontend/production/npm/_cacache'
    copytree(cache if cache.is_dir() else tools / 'frontend/npm/_cacache', vendor / 'frontend/npm/_cacache')


def publish(destination):
    project = destination / PRODUCT
    copytree(ROOT / PRODUCT,project,ignore=exclude)
    runtime(destination)
    for folder in (project,destination / MEDIA):
        files = [p for p in folder.rglob('*') if p.is_file()]
        print(folder,len(files),sum(p.stat().st_size for p in files))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('destination',nargs='?',type=Path,default=ROOT/'Distribution')
    publish(parser.parse_args().destination.resolve())
