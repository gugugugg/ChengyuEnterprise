"""营业工作站的日常操作与独立样本进程。"""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import traceback
import urllib.error
import urllib.request
from contextlib import contextmanager
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from playwright.sync_api import expect

CLOCK = '2026-12-12T10:30:00+08:00'
CASES = {}


@dataclass(frozen=True)
class Check:
    id: str
    gen: int
    name: str
    title: str
    callback: object


def case(number, gen, name, title):
    key = f'APP-{number:03d}'

    def register(fn):
        CASES[key] = Check(key,gen,name,title,fn)
        return fn
    return register


def button(view, name):
    return view.get_by_role('button', name=name, exact=True)


def text(view, label):
    return view.get_by_text(label, exact=True)


def field(view, label):
    return view.get_by_label(label, exact=True)


def row(view, value):
    return view.get_by_role('row').filter(has_text=value).first


def cents(value):
    return int(Decimal(str(value).replace('¥','').replace('$','').replace(',','').strip()) * 100)


def quantity(value):
    return int(Decimal(str(value).replace(',','').strip()) * 1000)


def select_stock(panel, sku):
    area = panel.get_by_placeholder('搜索货号、品名或扫描条码')
    area.fill(sku)
    panel.locator('.options button').filter(has_text=sku).first.click()


def choose_vendor(panel, name):
    area = panel.get_by_placeholder('供应商名称、编码、联系人或电话')
    area.fill(name)
    panel.locator('.options button').filter(has_text=name).first.click()


class Visit:
    def __init__(self, browser, url, output, check, folder):
        self.page = browser.new_page(viewport={'width':1440,'height':960},locale='zh-CN')
        self.page.set_default_timeout(8000)
        self.page.on('pageerror',lambda e: print('界面异常',check.id,e))
        self.check = check
        self.path = folder
        self.stream = output
        self.url = url
        self.d = self.page.get_by_role('dialog').last
        self.count = 0

    def goto(self, path):
        self.page.goto(self.url + '/' + path.lstrip('/'))

    def get(self, path, **query):
        response = self.page.request.get(self.url+'/api/'+path,params=query)
        return self.result(response)

    def post(self, path, **params):
        response = self.page.request.post(self.url+'/api/'+path,data=params)
        return self.result(response)

    @staticmethod
    def result(response):
        reply = response.json()
        if not response.ok:
            raise RuntimeError(f'{response.url} {response.status} {reply.get("error")}')
        return reply['data']

    def open_shift(self):
        shift = self.get('shift')
        return shift or self.post('shift/open',store_id='CN01',operator='田晗',opening=20000)

    def cashier(self):
        self.goto('legacy/index.html')
        row(self.page,'P000001').wait_for()

    def save(self, status, expected, actual, detail='', check=None):
        self.count += 1
        record = self.check
        screenshot = self.path / f'{record.id}-{self.count}.png'
        try:
            self.page.screenshot(path=screenshot,timeout=4500,animations="disabled")
            detail = (detail+'　'+self.path.name+'/'+screenshot.name).strip()
        except Exception as e:
            print('无法生成截图',str(e))
        row_data = {
            'id':record.id,'scenario':record.name,'check':check or record.title,
            'status':status,'expected':str(expected),'actual':str(actual),'detail':detail,
        }
        self.stream.write(json.dumps(row_data,ensure_ascii=False)+'\n')
        self.stream.flush()
        print(record.id,status,record.name,actual,flush=True)

    def compare(self, expected, actual, detail='', check=None):
        return self.save('pass' if expected==actual else 'fail',expected,actual,detail,check)

    def truth(self, valid, expected, actual, detail='', check=None):
        return self.save('pass' if valid else 'fail',expected,actual,detail,check)


def available_port():
    with socket.socket() as listener:
        listener.bind(('127.0.0.1',0))
        return listener.getsockname()[1]


def new_workspace():
    root = os.environ.get('CHENGYU_REPLAY_ROOT')
    base = Path(root) if root else Path(__file__).parent / 'sessions'
    base.mkdir(parents=True,exist_ok=True)
    return Path(tempfile.mkdtemp(dir=base,prefix='ui-'))


@contextmanager
def server(project, folder, regional):
    port = available_port()
    url = f'http://127.0.0.1:{port}'
    base = [sys.executable,'-B',str(project/'run.py'),'--data-dir',str(folder/'station')]
    command = [*base,'--profile','sample','--clock',CLOCK,'--port',str(port)]
    if not regional:
        command.append('--local-only')
    with (folder/'station-output.log').open('wb') as output:
        proc = subprocess.Popen(command,cwd=project,stdout=output,stderr=subprocess.STDOUT)
        try:
            start = time.monotonic()
            while proc.poll() is None:
                try:
                    with urllib.request.urlopen(url+'/api/status',timeout=2) as reply:
                        if json.load(reply).get('data'):
                            break
                except (OSError,urllib.error.URLError):
                    pass
                if time.monotonic()-start > 180:
                    raise RuntimeError('样本工作站仍未就绪，请查看 '+str(folder/'station-output.log'))
                time.sleep(.18)
            if proc.poll() is not None:
                raise RuntimeError('样本工作站未启动，详见 '+str(folder/'station-output.log'))
            yield url
        finally:
            if proc.poll() is None:
                subprocess.run([*base,'--stop'],cwd=project,stdout=output,stderr=subprocess.STDOUT)
                proc.wait(timeout=90)


def run_case(browser,url,stream,check,folder):
    session = Visit(browser,url,stream,check,folder)
    try:
        check.callback(session)
        if not session.count:
            session.save('error',check.title,'未采集到证据')
    except Exception as error:
        traceback.print_exc()
        session.save('error',check.title,str(error)[:900])
    finally:
        session.page.close()
