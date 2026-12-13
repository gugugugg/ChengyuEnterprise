# encoding: utf-8
"""Reader for the interchangeable jacket with one punched address per sheet."""

from __future__ import unicode_literals
import struct
from collections import defaultdict


TYPES = {'S':'sale','R':'refund','J':'voucher','I':'invoice','W':'movement','C':'shift'}
NAME = {'S':'收银','R':'退货','J':'凭证','I':'发票','W':'收发','C':'交班'}
HIDE = 32


def packed(raw, signed=1):
    value = 0L
    for ch in raw[:-1]:
        value = value * 100 + (ord(ch) >> 4) * 10 + (ord(ch) & 15)
    end = ord(raw[-1:])
    value = value * 10 + (end >> 4)
    if end & 15 == 13:
        return -value
    if end & 15 == 15:
        return value * signed
    return value


def moment(clock):
    return '%02d:%02d:%02d' % (clock >> 11, (clock >> 5) & 63, (clock & 31) * 2)


def date(raw):
    day = raw.encode(b'hex')
    return '%s-%s-%s' % (day[:4], day[4:6], day[6:])


def literal(raw):
    return raw.decode('ascii').rstrip()


class Entry(object):
    def __init__(self, card):
        title, model, kind, flags, packed_time = struct.unpack(b'<2sBcHH',card[:8])
        if title != b'JB':
            raise ValueError('请换本柜的双面卡')
        self.edition = model
        self.code = kind.decode('ascii')
        self.flags = flags
        self.kind = TYPES[self.code]
        self.time = moment(packed_time)
        self.day = date(card[8:12])
        self.posted = date(card[12:16])
        numbers = struct.unpack(b'<IIIIII',card[16:40])
        self.no, self.start, self.size, self.lines, self.first, self.span = numbers
        self.last = self.first + self.span - 1
        self.amount = packed(card[40:48], -1 if self.code == 'R' else 1)
        self.tax = packed(card[48:54])
        self.units = packed(card[54:61])
        self.places = ord(card[61])
        self.currency = literal(card[62:65])
        self.branch = literal(card[65:72])
        self.ref = literal(card[72:100])
        self.debit = literal(card[100:128])

    def caption(self):
        return NAME[self.code]

    def category(self):
        if self.flags & HIDE:
            return '注销'
        if self.flags & 4:
            return '异地'
        if self.flags & 8:
            return '网上'
        if self.flags & 2:
            return '会籍'
        return '本店'

    def on(self, sheet):
        return self.first <= sheet <= self.last

    def contains(self, ref):
        return ref in (self.ref,self.debit)

    def slice(self, data, codec):
        return data[self.start:self.start+self.size].decode(codec,'replace').splitlines()

    def eligible(self, selectors):
        accepted = selectors.get('kinds')
        if accepted and self.kind not in accepted:
            return False
        days = selectors.get('period') or ()
        if days and not days[0] <= self.day <= days[-1]:
            return False
        dates = selectors.get('actual') or ()
        if dates and not dates[0] <= self.posted <= dates[-1]:
            return False
        serials = selectors.get('serials') or ()
        if serials and self.no not in serials:
            return False
        index = selectors.get('leaf')
        if index and not self.on(int(index)):
            return False
        ref = selectors.get('reference')
        if ref and not self.contains(ref):
            return False
        return True


class Directory(object):
    def __init__(self, binary):
        self.cards = []
        self.by_ref = defaultdict(list)
        self.by_leaf = defaultdict(list)
        for i in xrange(0, len(binary), 128):
            entry = Entry(binary[i:i+128])
            self.cards.append(entry)
            self.by_ref[entry.ref].append(entry)
            if entry.debit:
                self.by_ref[entry.debit].append(entry)
            for n in xrange(entry.first, entry.last+1):
                self.by_leaf[n].append(entry)

    def choose(self, selectors):
        if selectors.get('reference'):
            together = self.by_ref[selectors['reference']]
        elif selectors.get('leaf'):
            together = self.by_leaf[int(selectors['leaf'])]
        else:
            together = self.cards
        found = [r for r in together if r.eligible(selectors)]
        if selectors.get('order') == 'paper':
            found.sort(key=lambda r:(r.posted,r.time,r.no))
        if selectors.get('order') == 'pair':
            found.sort(key=lambda r: (r.debit if r.code == 'R' else r.ref, r.no))
        if selectors.get('order') == 'operator':
            found.sort(key=lambda r: (r.category(), r.no))
        return found


class Journal(object):
    def __init__(self):
        self.start = None
        self.through = None
        self.sheets = set()
        self.books = defaultdict(long)
        self.copies = defaultdict(int)
        self.settlements = 0L
        self.tax = 0L
        self.units = 0L
        self.count = 0
        self.revoked = 0
        self.lines = 0

    def include(self, row):
        self.count += 1
        self.lines += row.lines
        self.sheets.update(xrange(row.first, row.last+1))
        if not self.start or row.day < self.start:
            self.start = row.day
        if not self.through or row.day > self.through:
            self.through = row.day
        if row.flags & HIDE:
            self.revoked += 1
            return
        self.books[row.kind] += row.amount
        self.copies[row.kind] += 1
        if row.code in ('S','R'):
            self.settlements += row.amount
            self.tax += row.tax
            self.units += row.units

    def summary(self):
        return dict(start=self.start,through=self.through,amount=self.settlements,
                    tax=self.tax,units=self.units,notes=dict(self.copies),
                    secondary=dict(self.books),void=self.revoked,count=self.count,
                    pages=len(self.sheets),lines=self.lines)


def combine(rows):
    whole = Journal()
    daily = defaultdict(Journal)
    for entry in rows:
        whole.include(entry)
        daily[entry.day].include(entry)
    return whole,daily
