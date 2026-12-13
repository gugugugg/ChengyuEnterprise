# encoding: utf-8
"""营业管理处复印交接簿。"""

from __future__ import unicode_literals
import base64
import json
import sys

from cards import Directory,combine,NAME
from paper import Continuous,columns,field,price,quantity


STYLES = {
    'day':'营业结计单','slips':'柜面调阅复印','index':'随卷序号表',
    'location':'档案抽取单','tax':'营业税额交接','tabs':'卷内夹签',
}


class Binder(object):
    def __init__(self, args):
        self.directory = Directory(base64.b64decode(args['directory']))
        self.body = base64.b64decode(args['body'])
        self.volume = args['volume']
        self.options = args['options']
        self.clerk = args['clerk']
        self.entries = self.directory.choose(self.options)
        self.code = self.options.get('form','index')
        self.unit = self.options.get('printer','DP-132')
        self.paper = Continuous(self.unit,self.volume,STYLES[self.code])
        self.whole,self.daily = combine(self.entries)
        self.extended = self.paper.width >= 118
        self.places = 0 if self.volume['currency'] == 'JPY' else 2

    def amount(self, value):
        return price(value, self.places)

    def rule(self):
        return '-'*self.paper.width

    def row(self, widths, *items):
        return columns(items,widths)

    def table(self, widths, labels):
        self.widths = widths
        self.paper.header = [columns(labels,widths),self.rule()]

    def append(self, *cells):
        self.paper.print_line(columns(cells,self.widths))

    def dates(self):
        if self.whole.count:
            return self.whole.start+' 至 '+self.whole.through
        return self.volume['start']+' 至 '+self.volume['through']

    def finish(self):
        self.paper.want(4)
        self.paper.print_line(self.rule())
        self.paper.print_line('抄录 %s   底片 %d 页   入选 %d 单   其中作废 %d 单' %
                              (self.clerk,len(self.whole.sheets),self.whole.count,self.whole.revoked))
        self.paper.print_line('营业口径 %s %s    税额 %s    数量 %s' % (
            self.amount(self.whole.settlements),self.volume['currency'],
            self.amount(self.whole.tax),quantity(self.whole.units)))
        self.paper.print_line('期间 '+self.dates())

    def index(self):
        if self.extended:
            self.table([-6,10,8,5,26,27,-5,-5,-12,-10],
                       ['序号','营业日','时刻','单类','原号','参照','始页','止页','票面金额','含税'])
        else:
            self.table([-5,10,5,5,24,-5,-5,-11],
                       ['序号','营业日','时刻','单类','原号','始页','止页','票面金额'])
        for row in self.entries:
            self.paper.want(1)
            self.paper.leaf.track(row)
            value = self.amount(row.amount)
            if self.extended:
                self.append(row.no,row.day,row.time,row.caption(),row.ref,row.debit,
                            row.first,row.last,value,self.amount(row.tax))
            else:
                self.append(row.no,row.day,row.time,row.caption(),row.ref,row.first,row.last,value)
        self.finish()

    def day(self):
        self.table([10,-6,-6,-6,-10,-11,-10,-10],
                   ['营业日','小票','退单','片数','实销数','营业额','退回款','税额'])
        for day in sorted(self.daily):
            part = self.daily[day]
            self.append(day,part.copies['sale'],part.copies['refund'],len(part.sheets),quantity(part.units),
                        self.amount(part.settlements),self.amount(-part.books['refund']),self.amount(part.tax))
        self.finish()

    def tax(self):
        self.table([-6,10,22,-11,-10,-11],
                   ['序号','营业日','原号','未税金额','销项税','含税金额'])
        for row in self.entries:
            if row.code not in ('S','R') or row.flags & 32:
                continue
            self.paper.want(1)
            self.paper.leaf.track(row)
            self.append(row.no,row.day,row.ref,self.amount(row.amount-row.tax),
                        self.amount(row.tax),self.amount(row.amount))
        self.finish()

    def location(self):
        self.table([-5,-5,22,5,10,8,6,-6],
                   ['页码','序号','原号','单类','营业日','时刻','来源','行数'])
        selected = set(row.no for row in self.entries)
        for page in sorted(self.whole.sheets):
            for row in self.directory.by_leaf[page]:
                if row.no in selected:
                    self.paper.want(1)
                    self.paper.leaf.track(row)
                    self.append(page,row.no,row.ref,row.caption(),row.day,row.time,row.category(),row.lines)
            self.paper.print_line()
        self.finish()

    def tabs(self):
        for row in self.entries:
            first = '%s   %06d  %s   %s  %s' % (self.volume['id'],row.no,row.ref,row.day,row.time)
            second = '%s   第 %d 至 %d 页   %s %s' % (row.caption(),row.first,row.last,
                                                         row.currency,self.amount(row.amount))
            self.paper.want(5)
            self.paper.leaf.track(row)
            self.paper.block([self.rule(),first,second,self.rule(),''],'center')

    def slips(self):
        for row in self.entries:
            lines = row.slice(self.body,self.volume['encoding'])
            if self.options.get('one_each') or not self.paper.leaf:
                self.paper.advance()
            else:
                self.paper.want(min(len(lines),8)+5)
            title = '%06d   %s   原页 %d   %s'%(row.no,row.ref,row.first,self.clerk)
            self.paper.leaf.track(row)
            self.paper.block([self.rule(),title,''],'center')
            left = max(0,(self.paper.width-self.volume['width'])/2)
            for number,line in enumerate(lines,1):
                if not self.paper.leaf.space():
                    self.paper.advance()
                    self.paper.leaf.track(row)
                    self.paper.print_line('%s  续  %d' % (row.ref,number))
                self.paper.print_line(line,left)
            self.paper.print_line()

    def run(self):
        getattr(self,self.code)()
        raw = self.paper.close()
        return dict(bytes=len(raw),encoding=self.paper.fmt['codec'],name=STYLES[self.code],
                    form=self.code,printer=self.unit,layout=self.paper.fmt,receipt=self.paper.delivery(),
                    output=base64.b64encode(raw),summary=self.whole.summary())


if __name__ == '__main__':
    job = Binder(json.load(sys.stdin))
    print json.dumps(job.run(),ensure_ascii=True)
