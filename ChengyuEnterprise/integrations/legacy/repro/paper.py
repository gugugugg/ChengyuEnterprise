# encoding: utf-8
"""财务室 132 列及营业间 80 列连续纸。"""

from __future__ import unicode_literals
from collections import Counter
from decimal import Decimal
import unicodedata


PRESETS = {
    'DP-132':dict(width=132, height=66, codec='gb18030', left=3, right=3, top=3, bottom=4),
    'DP-80':dict(width=80, height=60, codec='gb18030', left=1, right=1, top=2, bottom=3),
    'DC-104':dict(width=104, height=72, codec='cp932', left=4, right=4, top=2, bottom=2),
}


def cells(text):
    return sum(2 if unicodedata.east_asian_width(ch) in ('F','W') else 1 for ch in text)


def cut(text, width):
    current = 0
    for n,ch in enumerate(text):
        current += cells(ch)
        if current > width:
            return text[:n],text[n:]
    return text,''


def field(value, width, align='left'):
    value = unicode(value) if value is not None else ''
    text,rest = cut(value,width)
    gap = width-cells(text)
    if align == 'right':
        return ' '*gap + text
    if align == 'center':
        return ' '*(gap/2) + text + ' '*(gap-gap/2)
    return text + ' '*gap


def price(value,places):
    return ('%.'+str(places)+'f') % (Decimal(value) / (10**places))


def quantity(value):
    return price(value,3).rstrip('0').rstrip('.')


def columns(line, widths):
    return ' '.join(field(k,abs(w),'right' if w < 0 else 'left')
                    for k,w in zip(line,widths))


class Leaf(object):
    def __init__(self, number, profile, title, code, job):
        self.number = number
        self.profile = profile
        self.title = title
        self.job = job
        self.code = code
        self.height = profile['height']
        self.width = profile['width'] - profile['left'] - profile['right']
        self.usable = self.height - profile['top'] - profile['bottom'] - 5
        self.lines = []
        self.counter = Counter()
        self.note = ''
        self.source = []

    def space(self):
        return self.usable-len(self.lines)

    def add(self, text=''):
        self.lines.append(text)

    def track(self, entry):
        self.source.append(entry.no)
        self.counter[entry.kind] += 1

    def render(self, last):
        page = '第 %3d / %3d 张' % (self.number,last)
        marks = '%s   %s' % (self.code,self.job)
        text = [''] * self.profile['top']
        text.append(field(self.title,self.width,'center'))
        text.append(marks + field(page,self.width-cells(marks),'right'))
        text.append('=' * self.width)
        text.extend(self.lines)
        text.extend(['']*self.space())
        text.append('-' * self.width)
        text.append(self.note or '抄录 _____________________      签收 _____________________')
        text.extend([''] * self.profile['bottom'])
        return [' ' * self.profile['left'] + row.rstrip() if row else '' for row in text]


class Continuous(object):
    def __init__(self, model, roll, name):
        self.machine = model
        self.fmt = PRESETS[model]
        self.number = roll['id']
        self.heading = roll['label']
        self.job = name
        self.leaves = []
        self.leaf = None
        self.header = []

    def advance(self):
        self.leaf = Leaf(len(self.leaves)+1,self.fmt,self.heading,self.number,self.job)
        self.leaves.append(self.leaf)
        for line in self.header:
            self.leaf.add(line)

    @property
    def width(self):
        return self.fmt['width'] - self.fmt['left'] - self.fmt['right']

    def want(self, size):
        if not self.leaf or self.leaf.space() < size:
            self.advance()

    def lines(self, text, left=0):
        while text:
            row,text = cut(text,self.width-left)
            yield ' '*left + row

    def print_line(self, text='', indent=0):
        if not text:
            self.want(1)
            self.leaf.add()
        else:
            for row in self.lines(text,indent):
                self.want(1)
                self.leaf.add(row)

    def block(self, lines, align='left'):
        self.want(len(lines))
        for line in lines:
            self.print_line(field(line,self.width,align))

    def close(self):
        total = len(self.leaves)
        pages = [p.render(total) for p in self.leaves]
        encoded = ['\r\n'.join(rows).encode(self.fmt['codec'],'replace') for rows in pages]
        return b'\f'.join(encoded)

    def delivery(self):
        return [dict(sheet=p.number,documents=p.source,summary=p.counter,used=len(p.lines),
                     unused=p.space(),note=p.note) for p in self.leaves]
