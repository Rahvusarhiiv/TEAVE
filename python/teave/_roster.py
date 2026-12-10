"""Use the printed row boundaries of a surname-first list, not a name lexicon."""
from dataclasses import replace
import re
from ._dates.span_index import SpanIndex

_NAME = r"[^\W\d_]+(?:[-’'][^\W\d_]+)*"
_ROW=re.compile(rf"(?m)^[ \t]*(?P<family>{_NAME}(?:[ \t]+{_NAME})?)[ \t]*,[ \t]+(?P<given>{_NAME}(?:[ \t]+{_NAME})?)[ \t]*\r?$")


def repair_roster_names(text, entities):
    rows=[row for row in _ROW.finditer(text)
          if row['family'][0].isupper() and row['given'][0].isupper()]
    if len(rows)<2 or not entities:
        return tuple(entities)
    index=SpanIndex(entities)
    consumed=set();extra=[]
    for i,row in enumerate(rows):
        neighbours=rows[max(0,i-1):i]+rows[i+1:i+2]
        if not any(row.end()<=other.start() and not text[row.end():other.start()].strip()
                   or other.end()<=row.start() and not text[other.end():row.start()].strip()
                   for other in neighbours):
            continue
        start,end=row.start('family'),row.end('given')
        people=[p for p in index.overlaps(start,end) if p.label=='PERSON']
        if not people:continue
        if any(p.label!='PERSON' for p in index.overlaps(start,end)):continue
        extra.append(replace(people[0],start=start,end=end,raw_label='SOURCE_ROSTER_NAME',
                             score=max(p.score for p in people),canonical_text=None))
        consumed.update(id(p) for p in people)
    return tuple(sorted([*(p for p in entities if id(p) not in consumed),*extra],key=lambda p:(p.start,p.end)))
