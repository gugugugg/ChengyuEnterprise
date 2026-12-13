"""工作站与中心共用的安装位置。"""

from __future__ import annotations

import os
from pathlib import Path
import shutil

PROJECT = Path(__file__).resolve().parents[1]


def depot():
    configured = os.environ.get('CHENGYU_TOOLS')
    if configured:
        return Path(configured).resolve()
    for base in PROJECT.parents:
        tools = base / 'Toolchain'
        if tools.is_dir():
            return tools
    return PROJECT.parent / 'Toolchain'


def windows_home():
    return Path(os.environ.get('ProgramFiles', 'C:/Program Files'))


def jdk_home(feature):
    name = 'JDK%d_HOME' % feature
    if os.environ.get(name):
        return Path(os.environ[name])
    roots = [windows_home() / 'Eclipse Adoptium', windows_home() / 'Java', depot() / 'java']
    for root in roots:
        for bundle in sorted(root.glob('jdk-%d*' % feature), reverse=True):
            if (bundle / 'bin' / 'javac.exe').is_file():
                return bundle
    if os.environ.get('JAVA_HOME'):
        return Path(os.environ['JAVA_HOME'])
    command = shutil.which('javac')
    if command:
        return Path(command).parent.parent
    raise OSError('请指定 %s' % name)


def mysql_bin():
    if os.environ.get('MYSQL_HOME'):
        return Path(os.environ['MYSQL_HOME']) / 'bin'
    base = windows_home() / 'MySQL' / 'MySQL Server 8.4' / 'bin'
    if (base / 'mysqld.exe').is_file():
        return base
    command = shutil.which('mysqld')
    if command:
        return Path(command).parent
    return depot() / 'mysql' / 'bin'


def library_files():
    cache = depot() / 'packages'
    return [
        cache / 'mysql-connector-j-8.4.0.jar',
        cache / 'gson-2.11.0.jar',
    ]


def archives():
    out = PROJECT / 'central' / 'out'
    return [out / 'cashier-link.jar', out / 'commerce.jar', out / 'head-office.jar']


def class_path(files):
    return os.pathsep.join(str(path) for path in files)
