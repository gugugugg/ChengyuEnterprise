"""澄屿主线业务复核。每个经营故事使用独立网点数据，不碰受测者已填写的业务单据。"""

from __future__ import annotations

import argparse
import contextlib
import datetime as dt
from glob import glob
import importlib
import json
import os
from pathlib import Path
import sys
import tempfile
import traceback
import urllib.error
import urllib.parse
import urllib.request
from uuid import uuid4

HERE = Path(__file__).resolve().parent
BASE = HERE.parents[1]
AUTHORED = HERE / 'issues.jsonl'
REPORTS = Path(os.environ.get('CHENGYU_REPLAY_ROOT', BASE / 'Results' / 'core'))


def dump(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(',', ':'), default=str)


class Visit:
    def __init__(self, app, base_url=None):
        self.app = app
        self.url = base_url
        self.store = 'CN01'

    def invoke(self, action, path, body):
        if self.url:
            url = self.url.rstrip('/') + '/api' + path
            data = None
            if action == 'GET' and body:
                url += '?' + urllib.parse.urlencode(body)
            if action == 'POST':
                data = dump(body).encode('utf-8')
            request = urllib.request.Request(url, data=data, method=action)
            request.add_header('Content-Type', 'application/json')
            try:
                with urllib.request.urlopen(request, timeout=45) as response:
                    return json.load(response)['data']
            except urllib.error.HTTPError as err:
                raise RuntimeError(json.load(err).get('error')) from err
        return self.app.dispatch(action, path, body)

    def get(self, path, **data):
        data.setdefault('store_id', self.store)
        return self.invoke('GET', path, data)

    def post(self, path, **data):
        data.setdefault('store_id', self.store)
        return self.invoke('POST', path, data)

    def response(self, path, **data):
        try:
            return self.post(path, **data)
        except Exception as ex:
            return {'error': str(ex)}

    def selling(self, opening=5000, operator='唐青'):
        return self.get('/shift') or self.post('/shift/open', operator=operator, opening=opening)

    def order(self, *rows, method='card', **opts):
        lines = []
        for source in rows:
            if isinstance(source, str):
                source = (source, 1000)
            if isinstance(source, tuple):
                source = {'sku': source[0], 'qty_milli': source[1]}
            lines.append(source)
        opts['lines'] = lines
        q = self.post('/quote', **opts)
        opts.setdefault('payments', [dict(method=method, amount=q['net'])])
        return self.post('/orders', **opts)


class Recorder:
    def __init__(self, args):
        self.args = args
        self.rows = []
        self.records = {}
        self.exceptions = []
        self.generation = 0
        self.group = None
        self.next_account = 1
        self.anchor = args.clock

    def note(self, number, module, category, title, location, cause,
             steps, expected, actual, weight='233', related=None, origin='seeded', notes=None):
        key = 'CORE-%03d' % number
        passed = actual == expected
        scene = self.story
        self.rows.append(dict(
            id=key, status='pass' if passed else 'fail',
            scenario=scene, expected=expected, actual=actual
        ))
        rec = {
            'id': key, 'gen': self.generation, 'module': module, 'category': category,
            'title': title, 'where': location, 'cause': cause, 'steps': steps,
            'expected': dump(expected), 'actual': dump(actual),
            'severity': 'P' + weight[0], 'discovery': 'D' + weight[1], 'repair': 'F' + weight[2],
            'origin': origin, 'scenario': scene, 'evidence': 'Examiner/core/' + self.module + '.py',
            'status': 'retired' if passed else 'active'
        }
        if related:
            rec['related'] = ['CORE-%03d' % n if isinstance(n, int) else n for n in related]
        if notes:
            rec['notes'] = notes
        if key in self.records:
            raise ValueError('重复台账号 ' + key)
        self.records[key] = rec

    def branch(self, key):
        if self.args.keep_data:
            return self.directory / key
        return Path(self.context.enter_context(tempfile.TemporaryDirectory(
            dir=self.directory,prefix=key+'-')))

    def attach(self, site):
        if self.group is None:
            from infrastructure.regional import GroupStore
            self.group = GroupStore(self.branch('region'))
            self.context.callback(self.group.close)
            self.group.start()
        site.open_office(self.group,'shop_%03d'%self.next_account)
        self.next_account += 1

    def replay(self, source, scene, action):
        self.module = source.stem
        self.story = self.module + '/' + scene
        if self.args.story and self.args.story not in self.story:
            return
        start = len(self.rows)
        print(self.story, end=' ', flush=True)
        try:
            from infrastructure.runtime import Site, Clock
            if self.args.base_url:
                action(Visit(None, self.args.base_url), self)
            else:
                folder = self.branch(self.story.replace('/', '-'))
                site = Site(folder, 'sample', Clock(self.anchor))
                site.configure_process()
                try:
                    site.initialize()
                    suite = sys.modules[self.module]
                    if getattr(suite,'requires_office',False):
                        self.attach(site)
                    if getattr(suite,'uses_scheduler',False):
                        site.open_scheduler()
                    action(Visit(site), self)
                finally:
                    site.close()
        except Exception as error:
            traceback.print_exc()
            self.exceptions.append((self.story, str(error)))
            self.rows.append({
                'id': self.story, 'status': 'error', 'scenario': self.story,
                'expected': '完整执行场景', 'actual': str(error)
            })
        print(' '.join(v['id'] + ('+' if v['status'] == 'pass' else '-' if v['status'] == 'fail' else '?')
                       for v in self.rows[start:]))

    def capture(self):
        entries = {}
        if AUTHORED.exists():
            for line in AUTHORED.read_text(encoding='utf-8').splitlines():
                item = json.loads(line)
                entries[item['id']] = item
        for key, record in self.records.items():
            if key in entries and record['status'] == 'retired':
                record = dict(entries[key], status='retired')
            entries[key] = record
        with AUTHORED.open('w', encoding='utf-8') as output:
            for key in sorted(entries):
                print(dump(entries[key]), file=output)

    def run(self):
        REPORTS.mkdir(parents=True, exist_ok=True)
        self.directory = REPORTS / ('run-' + uuid4().hex[:10])
        self.directory.mkdir()
        tempfile.tempdir = str(self.directory.resolve())
        sys.path.insert(0, str(self.args.project.resolve()))
        from infrastructure.transport import load_services
        load_services()
        with contextlib.ExitStack() as stack:
            self.context = stack
            for script in sorted(HERE.glob('g[0-9][0-9]*.py')):
                self.generation = int(script.stem[1:3])
                if self.args.gen and self.args.gen != self.generation:
                    continue
                module = importlib.import_module(script.stem)
                for task in module.scenarios:
                    self.replay(script, task.__name__, task)
        if self.args.capture and not self.exceptions:
            self.capture()
        outfile = self.args.jsonl or self.directory / 'observations.jsonl'
        outfile.parent.mkdir(parents=True, exist_ok=True)
        with outfile.open('w', encoding='utf-8') as file:
            for result in self.rows:
                print(dump(result), file=file)
        print('证据', outfile)
        print('总记录', len(self.rows), '复现', sum(v['status']=='fail' for v in self.rows),
              '通过', sum(v['status']=='pass' for v in self.rows), '场景异常', len(self.exceptions))
        return int(bool(self.exceptions))


if __name__ == '__main__':
    args = argparse.ArgumentParser()
    args.add_argument('--project', type=Path, default=BASE / 'ChengyuEnterprise')
    args.add_argument('--jsonl', type=Path)
    args.add_argument('--base-url')
    args.add_argument('--clock', default='2026-12-12T10:00:00+08:00')
    args.add_argument('--story')
    args.add_argument('--gen', type=int)
    args.add_argument('--capture', action='store_true')
    args.add_argument('--keep-data', action='store_true',help='保留每个经营场景账套')
    sys.exit(Recorder(args.parse_args()).run())
