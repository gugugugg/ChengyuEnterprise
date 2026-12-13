# coding: utf-8
"""Compile the membership desk workbook. Run from the foundation directory."""
import csv
import json
import os
import sys
from decimal import Decimal, ROUND_HALF_UP


def load_tiers(name):
    by_rank = {}
    with open(name, 'rb') as source:
        for row in csv.DictReader(source):
            level = int(row.pop('rank'))
            rate = Decimal(row.pop('discount')) * 100
            record = {'discount': int(rate.quantize(Decimal(1), rounding=ROUND_HALF_UP))}
            for key, value in row.iteritems():
                record[key] = value if key == 'code' else int(value)
            by_rank[level] = record
    return by_rank


def fields(record):
    for key in sorted(record.keys()):
        yield '%s=%s' % (key, json.dumps(record[key]))


def tier_source(rows):
    yield 'grade_table = {'
    for index in sorted(rows.keys()):
        yield '    [%d] = {%s},' % (index, ', '.join(fields(rows[index])))
    yield '}'


def compile_book():
    tiers = load_tiers('rules/tiers.csv')
    components = list(tier_source(tiers))
    with open('rules/retail.lua', 'rb') as stream:
        components.extend(stream.read().splitlines())
    return components


def emit_header(rows):
    if not os.path.isdir('generated'):
        os.makedirs('generated')
    path = 'generated/retail_book.h'
    lines = [
        '/* Compiled membership desk book. */',
        'static const char cy_offer_code[] =',
    ]
    for row in rows:
        lines.append('    ' + json.dumps(row + '\n'))
    lines.append('    ;')
    body = '\n'.join(lines) + '\n'
    if os.path.isfile(path):
        with open(path, 'rb') as previous:
            if previous.read() == body:
                return False
    with open(path, 'wb') as target:
        target.write(body)
    return True


if __name__ == '__main__':
    rows = compile_book()
    changed = emit_header(rows)
    print '  Python %s  membership book (%d rows, %s)' % (
        sys.version.split()[0], len(rows), 'updated' if changed else 'current'
    )
