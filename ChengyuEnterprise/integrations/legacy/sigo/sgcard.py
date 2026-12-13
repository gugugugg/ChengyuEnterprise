# coding: utf-8
"""海鸥机读卡。柜位可在编印前更换，柜价含税。"""

from __future__ import unicode_literals

from binascii import unhexlify,hexlify
import struct
from decimal import Decimal, ROUND_HALF_UP


record = struct.Struct(b'<2sBBHHIIIIIBB5s5s5s4s16s40s23s')
units = ('piece','kg','jin','100g','pack')
faces = ('','paper','shelf','double')
indicators = (
    'special','member','prior','clear','outside','paused','right','confirm','memory'
)
texts = ('title','tail','currency','sku')
JAPAN = 'JPY'


def amount(raw):
    data = hexlify(raw)
    if not data.isdigit():
        raise ValueError('BCD')
    return long(data)


def bcd(value):
    number = '%010d' % long(value)
    if len(number)>10 or not number.isdigit():
        raise ValueError('amount')
    return unhexlify(number.encode('ascii'))


def characters(blob):
    return blob.split(b'\x00')[0].decode('gb18030','replace').strip()


def fixed(word,size):
    pieces = []
    room = size-1
    for symbol in word:
        issued = symbol.encode('gb18030','replace')
        if room < len(issued):
            break
        pieces.append(issued)
        room -= len(issued)
    return b''.join(pieces)


def minor(value,code):
    coins = 1 if code==JAPAN else 100
    return long((Decimal(value or '0')*coins).quantize(Decimal(1),rounding=ROUND_HALF_UP))


def major(value,code):
    if code==JAPAN:
        return unicode(value)
    return '%d.%02d' % divmod(value,100)


def calendar(day):
    if not day:
        return ''
    return '%04d-%02d-%02d' % (day/10000,day/100%100,day%100)


def adjust(value,unit,count):
    if unit=='jin':
        return (value+1)/2
    if unit=='100g':
        return (value+5)/10
    if unit=='pack':
        return (value*count+500)/1000
    return value


def fields(row):
    code = row.get('currency') or 'CNY'
    flags = sum(1<<i for i,key in enumerate(indicators) if key in row.get('flags',[]))
    return (
        b'SG', faces.index(row['face']), units.index(row['unit']), int(row['address']), flags,
        int(row.get('printing') or 1), int(row.get('item_number') or 0),
        int((row.get('first_day') or '0').replace('-','')),
        int((row.get('last_day') or '0').replace('-','')), int(row.get('package_milli') or 1000),
        0 if code==JAPAN else 2, int(row.get('tint') or 0), bcd(row['price']),
        bcd(row.get('reference') or 0), bcd(row.get('additional') or 0),
        fixed(code,4), fixed(row['sku'],16),
        fixed(row.get('title') or '',40),fixed(row.get('tail') or '',23)
    )


def dump(rows):
    blocks = []
    for entry in rows:
        blocks.append(record.pack(*fields(entry)))
    return b''.join(blocks)


def load(packet):
    if len(packet)%record.size:
        raise ValueError('truncated')
    for index in xrange(len(packet)/record.size):
        row = record.unpack_from(packet,index*record.size)
        if row[0]!=b'SG':
            raise ValueError('label')
        yield dict(
            address=row[3],face=faces[row[1]],unit=units[row[2]],
            flags=[key for i,key in enumerate(indicators) if row[4] & (1<<i)],
            printing=row[5],item_number=row[6],first_day=calendar(row[7]),last_day=calendar(row[8]),
            package_milli=row[9],decimals=row[10],tint=row[11],
            price=amount(row[12]),reference=amount(row[13]),additional=amount(row[14]),
            currency=characters(row[15]),sku=characters(row[16]),title=characters(row[17]),tail=characters(row[18])
        )


def figures(entry,on):
    flags=entry.get('flags',())
    visible='clear' not in flags
    effect=visible and 'paused' not in flags
    if not effect:
        return (visible,None,None)
    current=adjust(entry['price'],entry['unit'],entry['package_milli'])
    other=None
    if (not entry['first_day'] or entry['first_day']<=on) and (not entry['last_day'] or on<=entry['last_day']):
        offer=adjust(entry['additional'],entry['unit'],entry['package_milli'])
        if 'special' in flags:
            current,other=offer,current
        elif 'member' in flags:
            other=offer
    if other is None and 'prior' in flags:
        other=adjust(entry['reference'],entry['unit'],entry['package_milli'])
    return (visible,current,other)
