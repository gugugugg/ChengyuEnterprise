"""JB 卷卡、微缩页布局和照相台观察窗。"""

from __future__ import annotations

import ctypes as ct
from contextlib import contextmanager
from datetime import datetime
from typing import Iterable

from .abi import Amount, Quantity, Record, Status, RegisterError, entry, check


Byte = ct.c_uint8
Word = ct.c_uint16
Counter = ct.c_uint32
Ref = ct.c_char * 29
Handle = ct.c_void_p
Image = Byte * 128
Pointer = ct.POINTER
MARKS = {
    'reversed': 1, 'client': 2, 'cross': 4, 'online': 8, 'adjustment': 16,
    'cancelled': 32, 'contains_tax': 64, 'prior_day': 128, 'shift_end': 256,
}
SERIES = {
    'sale': 'S', 'refund': 'R', 'voucher': 'J', 'invoice': 'I', 'movement': 'W', 'shift': 'C',
}
BY_LETTER = {value: name for name, value in SERIES.items()}


def numeric_day(value):
    return int(str(value)[:10].replace('-', '')) if value else 0


def date_label(day):
    return '%04d-%02d-%02d' % (day // 10000, day // 100 % 100, day % 100) if day else None


def civil_time(when):
    hour, rest = divmod(when, 3600)
    minute, second = divmod(rest, 60)
    return '%02d:%02d:%02d' % (hour, minute, second)


def clock_code(when):
    return entry('cy_film_clock', ct.c_int16, Counter)(when)


def time_on_label(when):
    tick = clock_code(when)
    return '%02d:%02d' % (tick >> 11, (tick >> 5) & 63)


def mark_list(mask):
    return [key for key, bit in MARKS.items() if mask & bit]


def literal(data, length):
    return str(data or '').encode('ascii', 'replace')[:length]


class Card(Record):
    _fields_ = [
        ('amount', Amount),
        ('tax', Amount),
        ('units', Quantity),
        ('trading_day', Counter),
        ('calendar_day', Counter),
        ('second', Counter),
        ('number', Counter),
        ('offset', Counter),
        ('length', Counter),
        ('lines', Counter),
        ('first', Counter),
        ('span', Counter),
        ('marks', Word),
        ('series', Byte),
        ('decimals', Byte),
        ('money', ct.c_char * 4),
        ('store', ct.c_char * 8),
        ('reference', Ref),
        ('parent', Ref),
    ]

    @classmethod
    def document(cls, data, rank, offset, size, lines):
        moment = datetime.fromisoformat(data['occurred'])
        flags = {name for name in data.get('marks', ()) if name in MARKS}
        if moment.date().isoformat() != data['day']:
            flags.add('prior_day')
        if data.get('tax'):
            flags.add('contains_tax')
        return cls(
            data['amount'], data.get('tax', 0), data.get('qty_milli', 0),
            numeric_day(data['day']), numeric_day(moment.date()),
            moment.hour * 3600 + moment.minute * 60 + moment.second,
            rank, offset, size, lines, 0, 0, sum(MARKS[k] for k in flags),
            ord(SERIES[data['kind']]), 0 if data['currency'] == 'JPY' else 2,
            literal(data['currency'], 3), literal(data['store'], 7),
            literal(data['reference'], 28), literal(data.get('parent'), 28),
        )

    def fields(self):
        return {
            'number': self.number, 'amount': self.amount, 'tax': self.tax,
            'qty_milli': self.units, 'day': date_label(self.trading_day),
            'issue_day': date_label(self.calendar_day), 'time': civil_time(self.second),
            'kind': BY_LETTER[chr(self.series)], 'marks': mark_list(self.marks),
            'reference': self.reference.decode('ascii'), 'parent': self.parent.decode('ascii'),
            'store': self.store.decode('ascii'), 'currency': self.money.decode('ascii'),
            'decimals': self.decimals, 'bytes': self.length, 'offset': self.offset,
            'leaf': self.first, 'span': self.span, 'lines': self.lines,
        }

    def pack(self, edition=3):
        target = Image()
        fn = entry('cy_film_pack', Status, Pointer(Card), Counter, Pointer(Byte))
        check(fn(ct.byref(self), edition, target))
        return bytes(target)

    @classmethod
    def read(cls, data, offset=0):
        body = Image.from_buffer_copy(data, offset)
        target = cls()
        fn = entry('cy_film_read', Status, Pointer(Byte), Pointer(Card))
        check(fn(body, ct.byref(target)))
        return target


class Format(Record):
    _fields_ = [
        ('height', Counter),
        ('columns', Counter),
        ('gutter', Counter),
        ('top', Counter),
        ('bottom', Counter),
        ('first_lines', Counter),
        ('last_lines', Counter),
        ('resume', Counter),
        ('captions', Counter),
        ('separate_day', Counter),
        ('separate_series', Counter),
    ]

    @classmethod
    def sheet(cls, height=66, columns=2, separate_day=True, separate_series=False,
              gutter=2, top=3, bottom=3, first_lines=4, last_lines=3, resume=1, captions=1):
        return cls(height, columns, gutter, top, bottom, first_lines, last_lines,
                   resume, captions, bool(separate_day), bool(separate_series))


class Frame(Record):
    _fields_ = [
        ('leaf', Counter), ('column', Counter), ('row', Counter),
        ('number', Counter), ('line', Counter), ('count', Counter),
        ('incoming', Counter), ('outgoing', Counter),
    ]

    def describe(self):
        position = self.as_dict()
        position['end'] = self.row + self.incoming + self.count + self.outgoing - 1
        position['last_line'] = self.line + self.count - 1
        return position


class Page(Record):
    _fields_ = [
        ('leaf', Counter), ('columns', Counter), ('documents', Counter),
        ('starts', Counter), ('ends', Counter), ('continuations', Counter),
        ('used', Counter), ('free_lines', Counter), ('first_day', Counter), ('last_day', Counter),
        ('turnover', Amount), ('taxable', Amount), ('cash_returned', Amount), ('units', Quantity),
    ]

    def describe(self):
        result = self.as_dict()
        for day in ('first_day', 'last_day'):
            result[day] = date_label(result[day])
        return result


class Slide(Record):
    _fields_ = [
        ('slot', Counter), ('visit', Counter), ('number', Counter),
        ('leaf', Counter), ('column', Counter), ('row', Counter), ('segment', Counter),
        ('address', Word), ('reel', Word), ('length', Counter), ('marks', Counter),
        ('amount', Amount), ('tax', Amount), ('units', Quantity), ('reference', Ref),
    ]

    def caption(self):
        data = self.as_dict()
        data['reference'] = self.reference.decode('ascii')
        data['marks'] = mark_list(self.marks)
        return data


def total(cards: Iterable[Card], kind='', first=None, last=None):
    items = list(cards)
    src = (Card * len(items))(*items)
    result = Card()
    perform = entry('cy_film_totals', Status, Pointer(Card), ct.c_size_t, Byte,
                    Counter, Counter, Pointer(Card))
    check(perform(src, len(src), ord(SERIES[kind]) if kind else 0,
                  numeric_day(first), numeric_day(last), ct.byref(result)))
    return {
        'kind': kind or 'turnover', 'count': result.number, 'lines': result.lines,
        'first': result.first, 'pages': result.span, 'bytes': result.length,
        'amount': result.amount, 'tax': result.tax, 'qty_milli': result.units,
        'marks': mark_list(result.marks),
    }


def read_index(data):
    stride = ct.sizeof(Image)
    return [Card.read(data, pos) for pos in range(0, len(data), stride)]


class Reader:
    def __init__(self, rows: list[Card], sheet: Format):
        self._reader = Handle()
        self._format = sheet
        self.rows = len(rows)
        records = (Card * len(rows))(*rows)
        open_file = entry('cy_film_open', Status, Pointer(Format), Pointer(Card),
                          ct.c_size_t, Pointer(Handle))
        check(open_file(ct.byref(sheet), records, len(rows), ct.byref(self._reader)))
        self.leaves = entry('cy_film_leaves', Counter, Handle)(self._reader)
        self.frames = entry('cy_film_frames', Counter, Handle)(self._reader)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()

    def close(self):
        if self._reader:
            entry('cy_film_close', None, Handle)(self._reader)
            self._reader = Handle()

    def sheet(self):
        return self._format.as_dict()

    def _number(self, routine, target, item):
        result = target()
        fn = entry('cy_film_' + routine, Status, Handle, Counter, Pointer(target))
        check(fn(self._reader, item, ct.byref(result)))
        return result

    def card(self, number):
        return self._number('assign', Card, number)

    def cards(self):
        return [self.card(number) for number in range(1, self.rows + 1)]

    def frame(self, frame):
        return self._number('frame', Frame, frame)

    def page(self, leaf):
        return self._number('page', Page, leaf)

    def contents(self, leaf):
        first = Counter()
        count = Counter()
        fn = entry('cy_film_range', Status, Handle, Counter, Pointer(Counter), Pointer(Counter))
        check(fn(self._reader, leaf, ct.byref(first), ct.byref(count)))
        for index in range(first.value, first.value + count.value):
            yield self.frame(index)

    def at(self, leaf, column, row):
        hit = Frame()
        fn = entry('cy_film_resolve', Status, Handle, Counter, Counter, Counter, Pointer(Frame))
        code = fn(self._reader, leaf, column, row, ct.byref(hit))
        if code == 2:
            return None
        check(code)
        return hit.describe()

    def search(self, key):
        number = Counter()
        fn = entry('cy_film_find', Status, Handle, ct.c_char_p, Counter, Pointer(Counter))
        begin = 1
        while begin <= self.rows:
            code = fn(self._reader, literal(key, 28), begin, ct.byref(number))
            if code == 2:
                break
            check(code)
            yield number.value
            begin = number.value + 1

    @contextmanager
    def focus(self, number):
        view = Pointer(Slide)()
        acquire = entry('cy_film_project', Status, Handle, Counter, Pointer(Pointer(Slide)))
        release = entry('cy_film_return', Status, Handle, Counter, Counter)
        check(acquire(self._reader, number, ct.byref(view)))
        try:
            yield view.contents
        finally:
            check(release(self._reader, view.contents.slot, view.contents.visit))

    def spread(self, selected):
        """按调阅单顺序取各观察窗的题签，统一送校样机。"""
        slides = []
        for number in selected:
            with self.focus(number) as slide:
                slides.append(slide)
        return [s.caption() for s in slides]

    def position(self, number):
        with self.focus(number) as slide:
            return slide.caption()

    def meter(self):
        visits, busy = Counter(), Counter()
        check(entry('cy_film_usage', Status, Handle, Pointer(Counter), Pointer(Counter))(
            self._reader, ct.byref(busy), ct.byref(visits)))
        return {'visits': visits.value, 'busy': busy.value}
