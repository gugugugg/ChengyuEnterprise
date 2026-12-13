"""工作站与营运后台工具选址。"""

import os
from pathlib import Path
import shutil
import subprocess

from infrastructure.runtime import ROOT

TOOLS = Path(os.environ.get('CHENGYU_TOOLS', ROOT.parent / 'Toolchain'))
PYTHON27 = Path(os.environ.get('CY_PYTHON27', TOOLS / 'python27' / 'python.exe'))


def execute(argv, *, cwd=None, encoding='utf-8', env=None):
    result = subprocess.run([str(item) for item in argv],cwd=cwd or ROOT,
                            stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=env,
                            creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    if result.returncode:
        details = result.stderr.decode(encoding,errors='replace')
        raise RuntimeError(details or '批处理工具未完成')
    return result.stdout.decode(encoding)
