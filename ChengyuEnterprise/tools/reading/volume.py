"""离线卷及照相台。"""

from collections import defaultdict
import csv
from io import StringIO
import json
from pathlib import Path
from zipfile import ZipFile

from foundation import folio
from . import druk


def as_number(value):
    return [int(part) for part in value.split(',')] if value else []


def sequence(value):
    if not value:
        return []
    if isinstance(value,list):
        return value
    result=[]
    for part in value.split(','):
        if '-' in part:
            a,b=part.split('-')
            result.extend(range(int(a),int(b)+1))
        else:
            result.append(int(part))
    return list(dict.fromkeys(result))


class Archive:
    def __init__(self,path):
        self.source=Path(path)
        with ZipFile(path) as file:
            self.note=json.loads(file.read('VOLUME.JSON'))
            self.index=file.read('CATALOG.JB')
            self.details=file.read('DETAIL.PRN')
            listing=file.read('INDEX.TXT').decode('utf-8-sig')
        self.title=self.note['label']
        self.number=self.note['id']
        self.machine=self.note['template']
        self.cards=folio.read_index(self.index)
        self.marks={}
        index=csv.reader(StringIO(listing),delimiter='\t',quoting=csv.QUOTE_NONE)
        next(index)
        for row in index:
            self.marks[int(row[0])]=' '.join(row[3:])
        self.parts={card.number:card.fields() for card in self.cards}
        self.rate=self.note['currency']
        self.plates=defaultdict(list)
        for item in self.parts.values():
            for page in range(item['leaf'],item['leaf']+item['span']):
                self.plates[page].append(item['number'])

    def card(self,n):
        values=self.parts[n]
        return dict(values,caption=self.marks.get(n),volume=self.number)

    def lines(self,n):
        values=self.parts[n]
        off=values['offset']
        end=off+values['bytes']
        return self.details[off:end].decode(self.note['encoding'],'replace').splitlines()

    def show(self,n):
        return dict(self.card(n),text=self.lines(n))

    def projector(self):
        options=folio.Format.sheet(**self.note['format'])
        return folio.Reader(self.cards,options)

    def caption(self):
        kinds={}
        for row in self.parts.values():
            kinds.setdefault(row['kind'],0)
            kinds[row['kind']]+=1
        return dict(self.note,families=kinds)

    def adjacent(self,ref):
        with self.projector() as viewer:
            for number in viewer.search(ref):
                row=self.card(number)
                if row['reference']==ref or row['parent']==ref:
                    yield row

    def relatives(self,ref):
        right=[]
        tie=[]
        before=set()
        for item in self.adjacent(ref):
            if item['reference']==ref:
                tie.append(item)
                if item['parent']:
                    before.add(item['parent'])
            else:
                right.append(item)
        prior=[line for key in sorted(before)
               for line in self.adjacent(key) if line['reference']==key]
        return dict(reference=ref,volume=self.number,parents=prior,originals=tie,attached=right)

    def selection(self,criteria):
        if criteria.get('reference'):
            pool=[row['number'] for row in self.adjacent(criteria['reference'])]
        elif criteria.get('leaf'):
            pool=self.plates[int(criteria['leaf'])]
        else:
            pool=list(self.parts)
        permitted=set(sequence(criteria.get('serials')))
        types=criteria.get('kinds') or []
        if isinstance(types,str):
            types=types.split(',')
        words=(criteria.get('contains') or '').casefold()
        paper=criteria.get('body')
        marked=criteria.get('mark')
        dates=criteria.get('period')
        for n in pool:
            if permitted and n not in permitted:
                continue
            item=self.card(n)
            if types and item['kind'] not in types:
                continue
            if dates and not dates[0]<=item['day']<=dates[-1]:
                continue
            if words and words not in item['caption'].casefold():
                continue
            if marked and marked not in item['marks']:
                continue
            if paper and not any(paper.casefold() in row.casefold() for row in self.lines(n)):
                continue
            yield item

    def groups(self,criteria,by):
        selected=list(self.selection(criteria))
        groups=defaultdict(list)
        for row in selected:
            if by=='period':
                group=row['day'][:7]
            elif by=='hour':
                group=row['time'][:2]+':00'
            else:
                group=row[by]
            groups[group].append(row)
        result=[]
        for label,items in sorted(groups.items()):
            numbers={r['number'] for r in items}
            cards=[self.cards[r['number']-1] for r in items]
            exposure=folio.total(cards, label if by=='kind' else '')
            leaves=set()
            for row in items:
                leaves.update(range(row['leaf'],row['leaf']+row['span']))
            result.append(dict(exposure,code=label,documents=len(numbers),
                               printed_sheets=len(leaves),selected_bytes=sum(c.length for c in cards)))
        return dict(items=result,volume=self.number,selection=len(selected),currency=self.rate,by=by)

    def page(self,leaf):
        with self.projector() as viewer:
            result=viewer.page(leaf).describe()
            pieces=[]
            for piece in viewer.contents(leaf):
                description=piece.describe()
                start=piece.line-1
                lines=self.lines(piece.number)
                description.update(text=lines[start:start+piece.count],card=self.card(piece.number))
                pieces.append(description)
        return dict(result,items=pieces,volume=self.number)

    def locate(self,page,column,line):
        with self.projector() as viewer:
            position=viewer.at(page,column,line)
            if not position:
                return None
            item=self.show(position['number'])
            first=position['row']+position['incoming']
            index=position['line']+line-first
            text=item['text'][index-1] if first<=line<first+position['count'] else None
            return dict(frame=position,original=item,at=index if text else None,value=text)

    def continuous(self,clerk,form,printer,selected=None,**options):
        settings=dict(options,form=form,printer=printer)
        if selected:
            settings['serials']=selected
        return druk.compose(self.note,self.index,self.details if form=='slips' else b'',clerk,**settings)

    def proofs(self,other):
        first={(r['kind'],r['reference']):r for r in self.parts.values()}
        second={(r['kind'],r['reference']):r for r in other.parts.values()}
        result=[]
        for pair in dict.fromkeys(list(first)+list(second)):
            left=first.get(pair)
            right=second.get(pair)
            if not left or not right:
                status='left' if left else 'right'
                fields=[]
            else:
                fields=[k for k in ('parent','amount','tax','qty_milli','day','issue_day','time','currency','marks')
                        if left[k]!=right[k]]
                status='values' if fields else 'match'
            result.append(dict(reference=pair[1],kind=pair[0],fields=fields,state=status,
                               first=left['number'] if left else None,second=right['number'] if right else None))
        return result
