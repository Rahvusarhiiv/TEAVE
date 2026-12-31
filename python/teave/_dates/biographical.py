"""Calendar notation directly attached to a recognised person."""
from dataclasses import dataclass, replace
from datetime import date
import re

from .._spacing import matching_text
from .era_dates import era_dates
from .schemas import DateSpan
from .span_index import SpanIndex

_VALUE = r"(?:\d{4}-\d{2}-\d{2}|\d{1,2}\.\d{1,2}\.\d{4}|[1-9]\d{3})"
_FOOTNOTE = r"[ \t\r\n]{0,12}(?:\[\d{1,3}\.?\]\s*)?"
_ANNOTATION = re.compile(
    rf"{_FOOTNOTE}\(\s*(?P<birth>{_VALUE})(?:\s*[-–—]\s*(?P<death>{_VALUE}))?\s*\)"
)
_ANCIENT = re.compile(rf"{_FOOTNOTE}\(([^()]{{1,60}})\)")
_ESTONIAN_SUFFIX = re.compile(r"['’ʼ](?:ga|le|lt|st|ni|ks|na|ta|s|l)(?!\w)", re.I)


@dataclass(frozen=True)
class PersonLife:
    person_start: int
    person_end: int
    date: DateSpan


def _iso(value):
    if '.' in value:
        day, month, year = map(int, value.split('.'))
        value = date(year, month, day).isoformat()
    elif '-' in value:
        value = date.fromisoformat(value).isoformat()
    if not 1000 <= int(value[:4]) <= date.today().year:
        raise ValueError("Not a plausible biographical year")
    return value


def person_life_annotations(text, entities):
    """Require a person span and complete parentheses, without absorbing case endings."""
    if not entities:
        return ()
    original = text
    text = matching_text(text)
    annotations = {}
    for entity in entities:
        if (entity.label != 'PERSON' or getattr(entity, 'grouping_suppressed', False)
                or not 0 <= entity.start < entity.end <= len(text)
                or (entity.end < len(text) and text[entity.end].isalnum())):
            continue
        end_of_name = entity.end
        if suffix := _ESTONIAN_SUFFIX.match(text, end_of_name):
            end_of_name = suffix.end()
        match = _ANNOTATION.match(text, end_of_name)
        if match:
            try:
                birth, death = _iso(match['birth']), _iso(match['death']) if match['death'] else None
            except ValueError:
                continue
            if death and (int(death[:4])-int(birth[:4]) not in range(126)
                          or len(birth) == len(death) and death < birth):
                continue
            start, end = match.start('birth'), match.end('death' if death else 'birth')
            span = DateSpan(text[start:end], birth, 'day' if len(birth) > 4 else 'year',
                            start, end, 'person-lifespan' if death else 'person-birth', range_end=death)
        elif ancient := _ANCIENT.match(text, end_of_name):
            eras = era_dates(ancient[1])
            if len(eras) != 1 or eras[0].start or eras[0].end != len(ancient[1]):
                continue
            span = eras[0]
            if span.range_end and int(span.range_end)-int(span.normalized) > 125:
                continue
            start, end = ancient.span(1)
            span = replace(span, start=start, end=end,
                           pattern='person-lifespan' if span.range_end else 'person-birth')
        else:
            continue
        if (previous := annotations.get((start, end))) is not None and previous.person_start <= entity.start:
            continue
        span = replace(span, text=original[start:end],
                       event_category='Life span' if span.range_end else 'Birth',
                       event_emoji='⏳' if span.range_end else '🎂',
                       category_sources=('Biographical name notation',))
        annotations[(start, end)] = PersonLife(entity.start, entity.end, span)
    return tuple(annotations.values())


def add_biographical_dates(text, dates, entities):
    spans = tuple(a.date for a in person_life_annotations(text, entities))
    if not spans:
        return tuple(dates)
    claimed = SpanIndex(spans)
    return tuple(sorted((*[d for d in dates if not claimed.any_overlap(d.start, d.end)], *spans),
                        key=lambda d: (d.start, d.end)))
