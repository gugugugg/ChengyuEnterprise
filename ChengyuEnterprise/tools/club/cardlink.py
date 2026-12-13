# -*- coding: utf-8 -*-
"""江湾柜面会员卡资料交换，配合会籍工作站批次软件 v3 使用。

卡号是固定宽度的 ASCII。中文姓名和印字行按机内码宽度排版。
输出文件由发卡岗装入桌面写卡器，回单分开读取。
"""

from __future__ import division
import argparse
import csv
import datetime
import json
import os
import struct
import sys

LAYOUT = struct.Struct('<2s14s12s20s16sIIB8s16s')
VERSION = '32'
GRADE = [u'普通', u'银卡', u'金卡', u'铂金']
DATE = '%Y%m%d'


class FormatError(ValueError):
    pass


def trim(value):
    return value.rstrip(' \x00').decode('gbk', 'replace')


def pad(value, width):
    if value is None:
        return ' ' * width
    if not isinstance(value, unicode):
        value = unicode(value)
    text = value.encode('gbk', 'replace')
    if len(text) > width:
        text = text[:width].decode('gbk', 'ignore').encode('gbk')
    return text.ljust(width)


def daily(value):
    if not value:
        return '00000000'
    return datetime.datetime.strptime(value[:10], '%Y-%m-%d').strftime(DATE)


def write_row(data):
    grade = GRADE.index(data.get('tier', GRADE[0]))
    price = int(data.get('balance', 0))
    n = long(data.get('points', 0))
    body = LAYOUT.pack(VERSION, pad(data['number'],14),pad(data['store_id'],12),
                       pad(data['name'],20),pad(data.get('phone'),16),
                       n,price,grade,daily(data.get('birthday')),pad(data.get('id'),16))
    return body


def decode_row(fields):
    version, number, store, name, phone, points, cash, level, birthday, account = fields
    if version != VERSION:
        raise FormatError(u'卡表版本应为 3.2')
    if not trim(number):
        raise FormatError(u'发卡号为空')
    if birthday != '00000000':
        born = datetime.datetime.strptime(birthday, DATE).date().isoformat()
    else:
        born = None
    return {
        'version':version,
        'number':trim(number),
        'store_id':trim(store),
        'name':trim(name),
        'phone':trim(phone),
        'points':int(points),
        'balance':int(cash),
        'tier':GRADE[level],
        'birthday':born,
        'id':trim(account),
    }


def read_book(path):
    rows, skipped = [], []
    with open(path, 'rb') as source:
        first = source.read(4)
        if first!='MC32':
            raise FormatError(u'只能装入会籍卡表')
        n, = struct.unpack('<I', source.read(4))
        for pos in xrange(1, n+1):
            body = source.read(LAYOUT.size)
            if not body:
                raise FormatError(u'提前遇到文件末尾')
            try:
                row = decode_row(LAYOUT.unpack(body))
            except (ValueError, IndexError,struct.error), err:
                skipped.append({'position':pos,'reason':unicode(err)})
            else:
                row['position'] = pos
                rows.append(row)
    return rows, skipped


def make_book(rows, path):
    with open(path, 'wb') as output:
        output.write('MC32')
        output.write(struct.pack('<I',len(rows)))
        for rec in rows:
            output.write(write_row(rec))
    return os.stat(path).st_size


def read_list(path):
    rows, rejected = [],[]
    with open(path,'rb') as source:
        reader = csv.reader(source)
        titles = next(reader)
        for pos, raw in enumerate(reader,2):
            fields = dict(zip(titles, [text.decode('gbk') for text in raw]))
            try:
                fields['number'] = str(long(fields['number']))
                fields['points'] = long(fields.get('points') or 0)
                fields['balance'] = int(float(fields.get('yuan') or '0') * 100)
                if not fields.get('tier'):
                    fields['tier'] = GRADE[0]
                if fields['tier'] not in GRADE:
                    raise FormatError(u'卡级代码不存在')
                fields['position'] = pos
                rows.append(fields)
            except (KeyError, ValueError), err:
                rejected.append({'position':pos,'reason':unicode(err)})
    return rows, rejected


def import_set(path):
    if path.lower().endswith('.csv'):
        return read_list(path)
    return read_book(path)


def inspect(source):
    rows, skipped = import_set(source)
    totals = {'count':len(rows),'points':0,'cash':0,'duplicates':[]}
    copies = {}
    for entry in rows:
        code = entry['number']
        if code in copies:
            totals['duplicates'].append([copies[code],entry['position']])
        else:
            copies[code] = entry['position']
        totals['points'] += entry['points']
        totals['cash'] += entry['balance']
    return {'totals':totals,'accepted':rows,'errors':skipped}


def write_list(entries, dest):
    with open(dest,'wb') as fp:
        out = csv.writer(fp, lineterminator='\r\n')
        keys = ('number','store_id','name','phone','tier','points','yuan','birthday','id')
        out.writerow(keys)
        for rec in entries:
            row = dict(rec)
            row['yuan'] = '%.2f' % (row['balance']/100)
            values = []
            for field in keys:
                value=row.get(field)
                label=u'' if value is None else unicode(value)
                values.append(label.encode('gbk','replace'))
            out.writerow(values)


def run():
    parser=argparse.ArgumentParser(description='Chengyu counter card transfers')
    parser.add_argument('command',choices=['read','pack','csv','verify'])
    parser.add_argument('file')
    parser.add_argument('--out')
    opts=parser.parse_args()
    if opts.command=='read':
        record=inspect(opts.file)
    elif opts.command=='pack':
        with open(opts.file,'rb') as src:
            data=json.load(src)
        size=make_book(data,opts.out)
        record={'bytes':size,'count':len(data),'record_size':LAYOUT.size}
    elif opts.command=='csv':
        rows,rejected=read_book(opts.file)
        write_list(rows,opts.out)
        record={'written':len(rows),'errors':rejected}
    else:
        report=inspect(opts.file)
        record={'totals':report['totals'],'errors':report['errors']}
    print json.dumps(record, ensure_ascii=True, separators=(',',':'))


if __name__=='__main__':
    run()
