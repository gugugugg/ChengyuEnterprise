# -*- coding: utf-8 -*-
"""卡钟联机带和交接软盘共用的记录块。"""

from __future__ import unicode_literals

from datetime import datetime
import struct
import binascii


master = struct.Struct(b'<2sBB12sHHH2s')
normal = struct.Struct(b'<BBH8s6sH4s')
square = struct.Struct(b'<B8sBBH6s8sB')
formats = {4:normal,9:square}
buttons = ('in','out','pause','resume','briefing','return')
keys = {
    4:dict(zip(buttons,[1,2,3,4,7,8])),
    9:dict(zip(buttons,[0,1,4,3,5,6])),
}


class TapeError(ValueError):
    pass


class EndOfBand(Exception):
    pass


class Retake(Exception):
    pass


def field(text, size):
    data = text.encode('ascii')
    if len(data)>size:
        raise TapeError('column overflow')
    return data.ljust(size,b' ')


def number(raw):
    return raw.rstrip(b' \0').decode('ascii')


def bcd(date):
    return binascii.unhexlify(date.strftime('%y%m%d%H%M%S').encode('ascii'))


def wall(raw):
    pattern = binascii.hexlify(raw).decode('ascii')
    return datetime.strptime(pattern,'%y%m%d%H%M%S').isoformat()


def time(value):
    return datetime.strptime(value[:19].replace(' ','T'),'%Y-%m-%dT%H:%M:%S')


def stamp(item, revision):
    key = keys[revision][item['event']]
    badge = field(item['badge'],8)
    moment = bcd(time(item['wall']))
    tail = 1 if item.get('repeated') else 0
    serial = item['seq']
    if revision==4:
        return normal.pack(key,tail,serial,badge,moment,item['reel'],b'\0'*4)
    return square.pack(0x4b,badge,tail,key,serial,moment,field(str(item['reel']),8),0x0d)


def row(record, revision):
    raw = formats[revision].unpack(record)
    if revision==4:
        key,tail,serial,badge,moment,book,unused = raw
        if key==255:
            raise EndOfBand()
    else:
        mark,badge,tail,key,serial,moment,part,lf = raw
        if mark==26:
            raise EndOfBand()
        if mark!=0x4b or lf!=0x0d:
            raise TapeError('record separator')
        book = int(number(part))
    return dict(badge=number(badge),key=key,wall=wall(moment),seq=serial,reel=book,repeated=bool(tail&1))


def leader(label, revision, sheet, count, total):
    width = formats[revision].size
    return master.pack(b'KQ',revision,width,field(label,12),sheet,count,total,b'\r\n')


def open_band(tape):
    if len(tape)<master.size:
        raise TapeError('short lead')
    mark,rev,size,label,page,count,total,end = master.unpack_from(tape)
    if mark!=b'KQ' or rev not in formats or size!=formats[rev].size:
        raise TapeError('unknown header')
    if len(tape)!=master.size+size*(count+1):
        raise TapeError('short page')
    return dict(revision=rev,stride=size,code=number(label),page=page,count=count,total=total)


def punches(tape):
    head = open_band(tape)
    end = head['stride']
    for offset in range(master.size,len(tape),end):
        try:
            yield row(tape[offset:offset+end],head['revision'])
        except EndOfBand:
            return


def make(label, revision, series, limit):
    pages = []
    width = formats[revision].size
    stop = (b'\xff' if revision==4 else b'\x1a') + (b'\0'*(width-1))
    for position in range(0,len(series),limit):
        chunk = series[position:position+limit]
        page = [leader(label,revision,len(pages)+1,len(chunk),len(series))]
        for record in chunk:
            page.append(stamp(record,revision))
        page.append(stop)
        pages.append(b''.join(page))
    return pages


def bands(blob):
    index = 0
    while index<len(blob):
        if index+master.size>len(blob):
            raise TapeError('incomplete cartridge')
        values = master.unpack_from(blob,index)
        length = master.size+values[2]*(values[5]+1)
        part = blob[index:index+length]
        open_band(part)
        yield part
        index += length
