"""网点工作目录、营业时钟与本地数据连接。"""

from __future__ import annotations

import contextlib
import datetime as dt
import json
import os
from pathlib import Path
import sqlite3
import threading
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
VERSION = '9.0'
COMPANY = '澄屿商业集团'
LOCAL_ZONE = ZoneInfo('Asia/Shanghai')
STORE = {
    'id': 'CN01',
    'name': '澄屿百货 · 江湾店',
    'region': 'CN',
    'currency': 'CNY',
    'zone': 'Asia/Shanghai',
    'warehouse_id': 'WH01',
}


class BusinessError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'))


class Clock:
    def __init__(self, anchor=None):
        self.base = dt.datetime.now(dt.timezone.utc)
        self.anchor = dt.datetime.fromisoformat(anchor) if anchor else self.base
        if not self.anchor.tzinfo:
            self.anchor = self.anchor.replace(tzinfo=LOCAL_ZONE)

    def local(self, zone=LOCAL_ZONE):
        instant = dt.datetime.now(dt.timezone.utc) - self.base + self.anchor
        return instant.astimezone(zone)

    def iso(self, zone=LOCAL_ZONE):
        return self.local(zone).isoformat(timespec='milliseconds')

    def date(self, zone=LOCAL_ZONE):
        return self.local(zone).date().isoformat()


def open_database(path):
    con = sqlite3.connect(path, timeout=20, isolation_level=None)
    con.row_factory = sqlite3.Row
    con.execute('PRAGMA foreign_keys=ON')
    return con


def install(conn, filename):
    content = (ROOT / 'database' / filename).read_text('utf-8')
    conn.executescript(content)


class Site:
    """同一营业网络有一个共享商品目录和每台收银机的本地流水。"""

    def __init__(self, directory, profile='sample', clock=None):
        self.directory = Path(directory).resolve()
        self.directory.mkdir(parents=True, exist_ok=True)
        self.profile = profile
        self.clock = clock or Clock()
        from resources.network import retail_sites
        self.stores = retail_sites()
        self.master = self.directory / 'company.db'
        self.cache = self.directory / 'runtime'
        self.cache.mkdir(exist_ok=True)
        self.stop_file = self.cache / 'station.stop'
        self.pid_file = self.cache / 'station.pid'
        self.lock = threading.RLock()
        self.stop_event = threading.Event()
        self.office = None
        self.scheduler = None

    def configure_process(self):
        for k in ['TEMP', 'TMP', 'TMPDIR']:
            os.environ[k] = str(self.cache)

    def local_file(self, store):
        return self.directory / ('till-' + store + '.db')

    def initialize(self):
        from services.retail.catalog import set_up_catalog

        with contextlib.closing(open_database(self.master)) as db:
            db.execute('PRAGMA journal_mode=WAL')
            install(db, 'catalog.sql')
            install(db, 'trade.sql')
            install(db, 'commerce.sql')
            install(db, 'picking.sql')
            install(db, 'transition.sql')
            install(db, 'pilots.sql')
            with db:
                db.execute('BEGIN')
                set_up_catalog(db, self.profile)
        for store in self.stores:
            with contextlib.closing(open_database(self.local_file(store))) as till:
                till.execute('PRAGMA journal_mode=WAL')
                install(till, 'station.sql')
                install(till, 'devices.sql')
                install(till, 'exchange.sql')
                install(till, 'reading.sql')
                install(till, 'placard.sql')
                from services.devices.registry import register
                with till:
                    till.execute('BEGIN')
                    register(till,self.stores[store],self.clock.iso())
        from services.stock import layout
        from services.purchasing import vendors
        layout.initialize(self)
        vendors.initialize(self)
        from services.finance import accounts
        accounts.create(self)
        from services.membership import profiles
        profiles.setup(self)
        from services.replication.station import start_network
        start_network(self)
        from services.work import records
        records.prepare(self)
        from services.delivery import locations
        locations.initialize(self)
        from services.commerce import lockers
        lockers.initialise(self)
        from services.international import rates
        rates.setup(self)
        from services.archives import intake
        intake.open_intake(self)
        from services.planning import rules as procurement
        procurement.setup(self)
        from services.inbound import office as receiving
        receiving.setup(self)
        from services.roster import calendar as work_dates
        work_dates.setup(self)
        from services.merchandise import floor
        floor.setup(self)
        from services.forms import editions
        editions.setup(self)
        from services.concessions import office as concourse
        concourse.setup(self)
        from services.handoff import registry as district
        district.setup(self)
        with contextlib.closing(open_database(self.master)) as db:
            install(db, 'balancing.sql')
            install(db, 'assistance.sql')
            install(db, 'film.sql')
            install(db, 'clocks.sql')

    @contextlib.contextmanager
    def connect(self, store):
        with contextlib.closing(open_database(self.master)) as db:
            db.execute('ATTACH DATABASE ? AS till', (str(self.local_file(store)),))
            db.execute('ATTACH DATABASE ? AS wh', (str(self.warehouse_db),))
            db.execute('ATTACH DATABASE ? AS hub', (str(self.hub_file),))
            if hasattr(self,'mall_db'):
                db.execute('ATTACH DATABASE ? AS mall', (str(self.mall_db),))
            yield db

    def dispatch(self, action, route, data):
        from infrastructure.transport import current_handler
        function, params = current_handler(action, route)
        store = data.get('store_id') or 'CN01'
        if store not in self.stores:
            raise BusinessError('未登记的营业网点', 404)
        with self.connect(store) as db:
            request = Request(self, store, data, db)
            if action == 'POST':
                with self.lock, db:
                    db.execute('BEGIN')
                    result = function(request, **params)
                for notify in request.after_commit:
                    notify()
                return result
            return function(request, **params)

    def open_office(self, group=None, name='chengyu_retail'):
        from infrastructure.regional import Office
        self.office = Office(self, group, name)
        self.office.start()
        from services.archives import transmit
        transmit.on_open(self)

    def open_scheduler(self):
        from services.work.dispatch import Scheduler
        self.scheduler = Scheduler(self)
        self.scheduler.open()

    def close(self):
        self.stop_event.set()
        if self.scheduler:
            self.scheduler.close()
        if self.office:
            self.office.close()


class Request:
    def __init__(self, site, store_id, data, db):
        self.site = site
        self.store_id = store_id
        self.store = site.stores[store_id]
        self.data = data
        self.db = db
        self.zone = ZoneInfo(self.store['zone'])
        self.now = site.clock.iso(self.zone)
        self.today = self.now[:10]
        self.after_commit = []

    def serial(self, prefix):
        """各单据类型使用独立的日序列。"""
        stem = prefix + self.store_id + self.today.replace('-', '')[2:]
        row = self.db.execute(
            '''INSERT INTO sequences(stem, number) VALUES (?, 1)
               ON CONFLICT(stem) DO UPDATE SET number = number + 1
               RETURNING number''', (stem,)
        ).fetchone()
        return '%s%05d' % (stem, row[0])

    def rows(self, sql, params=()):
        return [dict(r) for r in self.db.execute(sql, params)]

    def one(self, sql, params=(), *, missing=None):
        row = self.db.execute(sql, params).fetchone()
        if row is None:
            if missing:
                raise BusinessError(missing, 404)
            return None
        return dict(row)

    def value(self, sql, params=(), default=None):
        row = self.db.execute(sql, params).fetchone()
        return row[0] if row and row[0] is not None else default

    def page(self, sql, args=(), *, order, convert=None):
        page = max(1, int(self.data.get('page') or 1))
        limit = max(1, int(self.data.get('limit') or 40))
        total = self.value('SELECT count(*) FROM (' + sql + ') _page', args)
        query = sql + ' ORDER BY ' + order + ' LIMIT ? OFFSET ?'
        items = self.rows(query, (*args, limit, (page - 1) * limit))
        if convert:
            items = [convert(item) for item in items]
        return {'items': items, 'total': total, 'page': page, 'limit': limit}

    def fields(self, *keys):
        for key in keys:
            if key not in self.data or self.data[key] in (None, '', []):
                raise BusinessError('请填写 ' + key)
        return tuple(self.data[key] for key in keys)
