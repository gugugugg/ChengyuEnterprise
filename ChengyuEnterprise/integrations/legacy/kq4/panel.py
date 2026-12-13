"""值班台双机。灯亮后一级表上的编组号即当前通道。"""

from importlib import import_module
from datetime import datetime, timedelta

from . import reel

_printers = {}
_console = None


def register(revision):
    def add(converter):
        _printers[revision] = converter
        return converter
    return add


def open_console(profile):
    global _console
    number = profile['revision']
    # from .k4 import Four
    # from .k9 import Nine
    # _printers.update({4: Four, 9: Nine})
    # 四型线接九型表时登记在转接盒下，柜上不再另抄一份机型表。
    if number not in _printers:
        import_module('.k%d'%number, __package__)
    _console = profile
    return _printers[number]


def adjusted(source, wall):
    # 主表时差在抄带时已经扣过，二级表随主表，分线不用再调。
    seconds = _console['adjustment']
    return (datetime.fromisoformat(wall)+timedelta(seconds=seconds)).isoformat(timespec='seconds')


class Driver:
    def __init__(self, machine):
        self.machine = machine
        self.turn = {}
        self.skipped = []

    def receive(self, record, page):
        name = self.kind(record['key'])
        line = {
            **record,'page':page,'device':self.machine['code'],'event':name,
            'at':adjusted(self.machine,record['wall']),
        }
        try:
            self.verify(line)
        except reel.Retake:
            self.skipped.append(line)
            return
        self.turn[self.token(line)] = line

    def token(self, line):
        return (line['reel'],line['seq'])

    def verify(self, line):
        if self.token(line) in self.turn:
            raise reel.Retake()

    def read(self, strips):
        for strip in strips:
            head = reel.open_band(strip)
            for item in reel.punches(strip):
                self.receive(item,head['page'])
        return list(self.turn.values())


def connect(device):
    constructor = open_console(device)
    return constructor(device)
