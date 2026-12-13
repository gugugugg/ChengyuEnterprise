# coding: utf-8
"""柜组制卡。读门店交换表，打印领签单。"""

from __future__ import unicode_literals

import csv
import base64
import json
import sys
import datetime
from cStringIO import StringIO
from collections import defaultdict

from sgcard import dump,load,minor,major,figures


columns = (
    ('address','签位'),('sku','货号'),('title','印字'),('face','型号'),('unit','单位'),
    ('currency','币种'),('price','正常价'),('reference','参考价'),('additional','活动价'),
    ('flags','属性'),('tail','附注'),('package_milli','包装量'),('first_day','首日'),('last_day','末日')
)
labels = {'piece':'件','pack':'组','kg':'千克','jin':'500克','100g':'100克'}
reverse = dict((val,key) for key,val in labels.items())


def columns_in(raw,encoding):
    reader=csv.reader(StringIO(raw))
    keys=dict((title,key) for key,title in columns)
    headings=[keys.get(x.decode(encoding).strip(),x.decode(encoding).strip()) for x in reader.next()]
    for row in reader:
        if not row:
            continue
        values=[x.decode(encoding).strip() for x in row]
        yield dict(zip(headings,values))


def sales(data,encoding):
    result=[]
    for row in columns_in(data,encoding):
        if not row.get('sku'):
            continue
        row['address']=int(row['address'].replace('-',''))
        row['face']=row.get('face') or 'paper'
        meaning=row.get('unit') or 'piece'
        row['unit']=reverse.get(meaning,meaning)
        row['currency']=row.get('currency') or 'CNY'
        row['flags']=(row.get('flags') or '').split()
        for k in ('price','reference','additional'):
            row[k]=minor(row.get(k),row['currency'])
        result.append(row)
    return result


def export(records,encoding):
    values=StringIO()
    writer=csv.writer(values,lineterminator=b'\r\n')
    writer.writerow([label.encode(encoding) for key,label in columns])
    for item in records:
        row=dict(item)
        for name in ('price','reference','additional'):
            row[name]=major(row[name],row['currency'])
        row['unit']=labels[row['unit']]
        row['flags']=' '.join(row['flags'])
        writer.writerow([unicode(row.get(key,'')).encode(encoding,'replace') for key,label in columns])
    return values.getvalue()


def pad(word,maximum):
    n=len(word.encode('gbk','replace'))
    return word+(' '*max(0,maximum-n))


class Roll(object):
    def __init__(self,state):
        self.state=state
        self.group=defaultdict(list)
        self.tokens=[]

    def attach(self,item):
        visible,price,other=figures(item,self.state['day'])
        rack,position=divmod(item['address'],100)
        stamp='%03d-%02d'%(rack,position)
        symbol=labels[item['unit']]
        signed='待售' if visible else '摘下'
        if price is not None:
            signed=major(price,item['currency'])
        side=major(other,item['currency']) if other is not None else ''
        text=pad(stamp,9)+pad(item['sku'],18)+pad(item['title'],26)
        text+=pad(signed,11)+pad(symbol,8)+pad(side,10)+item['tail']
        self.group[rack].append(text)
        self.tokens.append({
            'address':item['address'],'sku':item['sku'],'amount':price,'second':other,
            'price':item['price'],'currency':item['currency'],'visible':visible,
            'title':item['title'],'unit':symbol,'tail':item['tail'],
        })

    def render(self):
        sheets=[]
        for rack in sorted(self.group):
            rows=self.group[rack]
            while rows:
                number=len(sheets)+1
                title='海鸥制卡室    第%03d架    '%rack+self.state['day']+'    %3d'%number
                output=[title,'-'*94,'签位     货号              品名                      售价       单位    副栏      备注']
                output.extend(rows[:24])
                output.extend(['-'*94,'领签人 __________  装牌人 __________  验价人 __________'])
                sheets.append('\r\n'.join(output))
                rows=rows[24:]
        return '\f'.join(sheets).encode(self.state['encoding'],'replace'),len(sheets)


def transfer(order):
    encoding=order.get('encoding','gb18030')
    operation=order['operation']
    raw=base64.b64decode(order['content'])
    if operation=='file':
        products=sales(raw,encoding)
        data=dump(products)
        products=list(load(data))
        suffix='sgd'
    else:
        products=list(load(raw))
        data=export(products,encoding)
        suffix='csv'
    machine=Roll(order)
    for item in products:
        machine.attach(item)
    paper,pages=machine.render()
    if operation=='paper':
        data=paper
        suffix='prn'
    return dict(suffix=suffix,bytes=len(data),content=base64.b64encode(data),
                count=len(products),items=machine.tokens,pages=pages)


if __name__=='__main__':
    request=json.loads(sys.stdin.read())
    request.setdefault('day',datetime.date.today().isoformat())
    request.setdefault('encoding','gb18030')
    result=transfer(request)
    print json.dumps(result,ensure_ascii=True)
