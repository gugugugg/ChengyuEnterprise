"""驻店的一体机也能承载区域订货中心和集团账簿。"""

from __future__ import annotations

import contextlib
import http.client
import json
import logging
import os
from pathlib import Path
import secrets
import shutil
import socket
import tempfile
import subprocess
import sys
import time
from threading import Event, Thread

from infrastructure.runtime import BusinessError, ROOT, encode
from infrastructure.toolchain import mysql_bin, jdk_home, library_files, archives, class_path


log = logging.getLogger('central')
NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


def local_port():
    with socket.socket(socket.AF_INET) as channel:
        channel.bind(('127.0.0.1',0))
        return channel.getsockname()[1]


def message_tail(path, count=15):
    if not path.exists():
        return ''
    text=path.read_text(encoding='utf-8', errors='replace')
    return '\n'.join(text.splitlines()[-count:])


class GroupStore:
    """为独立营业目录启动一个 MySQL 进程。数据保存在该目录的 regional 子目录中。"""

    def __init__(self, root):
        self.root=Path(root).resolve()
        self.root.mkdir(exist_ok=True,parents=True)
        self.base=self.root/'regional'
        self.client=self.root/'cashier.ini'
        self.port=local_port()
        self.output=self.root/'database.log'
        self.bin=mysql_bin()
        self.process=None
        self.opened=False

    def options(self):
        return [
            str(self.bin/'mysqld.exe'),'--no-defaults','--console',
            '--datadir=./regional','--mysqlx=OFF','--skip-log-bin',
            '--innodb-buffer-pool-size=96M','--innodb-redo-log-capacity=48M',
            '--bind-address=127.0.0.1','--mysql-native-password=OFF',
        ]

    def initialize(self):
        if not (self.base/'mysql.ibd').is_file():
            log.info('安装区域账簿 %s',self.root)
            with self.output.open('wb') as recorded:
                started=subprocess.run(
                    [*self.options(),'--initialize-insecure'],cwd=self.root,
                    stdout=recorded,stderr=subprocess.STDOUT,creationflags=NO_WINDOW)
            if started.returncode:
                raise OSError(message_tail(self.output))
        if not self.client.exists():
            password=secrets.token_hex(22)
            self.client.write_text(
                '[client]\nuser=root\npassword='+password+'\n',encoding='ascii')
        else:
            pairs=[s.partition('=') for s in self.client.read_text('ascii').splitlines()]
            password=next(v for k,marker,v in pairs if k=='password')
        self.password=password
        if not (self.root/'installed').exists():
            (self.base/'first.sql').write_text(
                "ALTER USER 'root'@'localhost' IDENTIFIED BY '"+password+"';\n",
                encoding='ascii')

    def start(self):
        self.initialize()
        command=[*self.options(),'--port='+str(self.port),'--pid-file=central.pid']
        first=self.base/'first.sql'
        if first.exists():
            command.append('--init-file=first.sql')
        with self.output.open('wb') as destination:
            self.process=subprocess.Popen(
                command,cwd=self.root,stdin=subprocess.DEVNULL,
                stdout=destination,stderr=subprocess.STDOUT,creationflags=NO_WINDOW)
        while self.process.poll() is None:
            status=message_tail(self.output)
            if 'ready for connections' in status:
                self.opened=True
                self.sql('SELECT VERSION()')
                first.unlink(missing_ok=True)
                (self.root/'installed').touch()
                log.info('区域服务数据 %s 端口 %d',self.base,self.port)
                return self
            time.sleep(.08)
        raise OSError(message_tail(self.output))

    def call(self, command, arguments, data=None):
        invoked=subprocess.run(
            [str(self.bin/command),'--defaults-file=cashier.ini','--protocol=TCP',
             '--host=127.0.0.1','--port='+str(self.port),*arguments],
            input=data,cwd=self.root,capture_output=True,creationflags=NO_WINDOW)
        if invoked.returncode:
            raise OSError(invoked.stderr.decode('utf-8',errors='replace'))
        return invoked.stdout.decode('utf-8',errors='replace')

    def sql(self,text):
        return self.call('mysql.exe',['--default-character-set=utf8mb4','--batch','--skip-column-names'],
                         text.encode('utf-8'))

    def close(self):
        if self.process is None or self.process.poll() is not None:
            return
        if self.opened:
            try:
                self.call('mysqladmin.exe',['shutdown'])
            except OSError as err:
                log.warning('区域数据服务未正常停机 %s',err)
        if self.process.poll() is None:
            try:
                self.process.wait(timeout=12)
            except subprocess.TimeoutExpired:
                self.process.terminate()
                self.process.wait()
        self.opened=False


class Office:
    """本机 Java 应用，区域门店按营业网络共用订单。"""

    def __init__(self, site, store=None, name='chengyu_retail'):
        self.site=site
        self.external=store is not None
        self.root=site.directory/'central'
        self.root.mkdir(exist_ok=True)
        self.store=store or GroupStore(self.root)
        self.name=name
        self.process=None
        self.output=self.root/'service.log'
        self.port=None
        self.deployment=None

    def deploy(self):
        self.deployment=tempfile.TemporaryDirectory(prefix='office-',dir=self.site.cache)
        return [Path(shutil.copyfile(source,Path(self.deployment.name)/source.name)) for source in archives()]

    def start(self):
        if not all(path.is_file() for path in archives()):
            subprocess.run([sys.executable,'tools/central/build.py','--all'],check=True,cwd=ROOT)
        if not self.external:
            self.store.start()
        command=[
            str(jdk_home(21)/'bin/java.exe'),'-Dfile.encoding=UTF-8','-Duser.timezone=UTC',
            '-Dstdout.encoding=UTF-8','-Dstderr.encoding=UTF-8',
            '-Djava.io.tmpdir='+str(self.site.cache),'-Xms32m','-Xmx384m',
            '-cp',class_path([*self.deploy(),*library_files()]),'cn.chengyu.office.HeadOffice'
        ]
        with self.output.open('wb') as logfile:
            self.process=subprocess.Popen(
                command,cwd=self.root,stdin=subprocess.PIPE,
                stdout=logfile,stderr=subprocess.STDOUT,creationflags=NO_WINDOW)
        options={
            'server':self.store.port,'user':'root','key':self.store.password,
            'schema':self.name,'shops':list(self.site.stores.values()),
            'today':self.site.clock.date(),'clock':self.site.clock.iso()
        }
        self.process.stdin.write((encode(options)+'\n').encode('utf-8'))
        self.process.stdin.flush()
        while self.process.poll() is None:
            for line in message_tail(self.output).splitlines():
                if line.startswith('LISTEN '):
                    self.port=int(line.split(' ')[1])
                    log.info('订单服务 127.0.0.1:%d',self.port)
                    return self
            time.sleep(.06)
        raise OSError(message_tail(self.output))

    def request(self, resource, payload):
        body=encode(payload).encode('utf-8')
        with contextlib.closing(http.client.HTTPConnection('127.0.0.1',self.port,timeout=60)) as channel:
            channel.request('POST','/'+resource,body,{'Content-Type':'application/json; charset=utf-8'})
            response=channel.getresponse()
            data=json.loads(response.read().decode('utf-8'))
            if response.status>=400:
                raise BusinessError(data.get('error','中心未接收本次委托'),response.status)
            return data.get('data')

    def close(self):
        if self.process and self.process.poll() is None:
            self.process.stdin.close()
            try:
                self.process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                self.process.terminate()
                self.process.wait()
        if self.deployment:
            self.deployment.cleanup()
            self.deployment=None
        if not self.external:
            self.store.close()


def office(ctx, resource, **args):
    if not getattr(ctx.site,'office',None):
        raise BusinessError('当前工作站未连接订货中心',503)
    return ctx.site.office.request(resource, {
        'store_id':ctx.store_id,'currency':ctx.store['currency'],'zone':ctx.store['zone'],
        'operator':ctx.data.get('operator') or '客服中心','today':ctx.today,
        'now':ctx.now,**args
    })
