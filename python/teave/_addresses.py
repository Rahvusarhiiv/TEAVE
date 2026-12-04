"""Reassemble short, source-backed postal blocks around existing place tags."""

import re
from collections.abc import Sequence

from ._ner import EntitySpan
from ._dates.schemas import DateSpan
from ._dates.span_index import SpanIndex

_NAME = r"[^\W\d_][^\W_]*(?:[-’'][^\W_]+)*"
_NUMBER = r"[0-9]{1,6}(?:[ ]?[A-Za-z](?!\w))?(?:[ \t]*[-–][ \t]*[0-9]{1,5}[A-Za-z]?)?"
_STREET_ENDING = (
    r"(?:gatan|gat\.|g\.|vägen|str\.?|straße|strasse|st\.|ave\.|avenue|street|rd\.|road"
    r"|tn\.?|tänav|tee|plats|pst\.?|katu|tie|iela|улица|ул\.)"
)
_BOX = r"(?:P\.?[ \t]*O\.?[ \t]*BOX|Post[ \t]*Office[ \t]*Box)[ \t]+[0-9]{1,6}[A-Za-z]?"
_UNIT = r"(?:[.]?[ \t]+(?:[A-Z][ \t]+)?(?:[IVX]{1,5}|[0-9]{1,2}\.[IVX]{1,5})(?!\w))?"
_STREET = re.compile(
    rf"(?<!\w)(?:{_BOX}"
    # Number-first addresses (English or French), including the explicit OCR
    # pattern 'number. Name, et.,' only when a country tail corroborates it.
    rf"|{_NUMBER}\.?[ \t]+(?:(?:rue|rte\.|avenue|boulevard)[ \t]+{_NAME}(?:[ \t]+{_NAME}){{0,3}}"
    rf"|(?:{_NAME}[ \t]+){{0,5}}(?:Ave\.|Avenue|St\.|Street|Rd\.|Road)"
    rf"|(?P<ocr>{_NAME}[ \t]*,[ \t]*(?:[a-z]t|s[a-z])\.))"
    # Street-first addresses with attached or separate designators.
    rf"|(?:{_NAME}[ \t]+){{0,3}}(?:[^\W\d_]{{2,45}}{_STREET_ENDING}|{_NAME}[ \t]+{_STREET_ENDING})"
    rf"[ \t]+{_NUMBER}{_UNIT})(?!\w)", re.I,
)
_BARE_STREET = re.compile(rf"^[ \t]*(?P<street>{_NAME}[ \t]+{_NUMBER})[ \t]*,[ \t]+")
_LINE = re.compile(r"[^\r\n]+")
_TOKEN = re.compile(r"[\w’'-]+")
_LOCALITY_PUNCT = re.compile(r"[\w\s.,/()'’\-–]+")
_COUNTRY = re.compile(
    r"(?i)(?:\bU\.?[ \t]*S\.?[ \t]*A\.?|\bU\.[ \t]*S\.|\b(?:USA|Sweden|Sverige|France|Germany|Estonia|Finland|Canada))\s*$"
)
_DATED_FIELD = re.compile(r"\b(?:1[789]|20)\d{2}\b|\d{1,2}[./]\d{1,2}[./]\d{2,4}")


def _locality(value: str) -> bool:
    value = value.strip(" \t,;.")
    if (not value or len(value) > 76 or not _LOCALITY_PUNCT.fullmatch(value)
            or _DATED_FIELD.search(value) or _STREET.search(value)):
        return False
    words = _TOKEN.findall(value)
    if not 1 <= len(words) <= 11 or not any(word[0].isupper() for word in words):
        return False
    return all(word[0].isupper() or re.fullmatch(r"\d{1,5}[a-zA-Z]?", word) or
               word in {"de", "du", "des", "la", "le", "der", "am", "bei", "van", "von"}
               for word in words)


def combine_address_spans(text: str, entities: Sequence[EntitySpan], *,
                          dates: Sequence[DateSpan] = ()) -> tuple[EntitySpan, ...]:
    """Combine source-backed postal components around existing LOCATION spans.

    The result keeps half-open Unicode offsets; the optional canonical text
    provides a lookup form without asserting that the address is verified.
    Recognized dates and any competing PERSON/ORGANIZATION span block a join.
    """
    spans = tuple(entities)
    places = [item for item in spans
              if item.label == "LOCATION" and item.raw_label != "ADDRESS_RECONSTRUCTION"]
    if not places:
        return spans
    index = SpanIndex(spans)
    location_index = SpanIndex(places)
    date_index = SpanIndex(dates)
    lines = list(_LINE.finditer(text))
    added, consumed = [], set()

    def adjacent(left, right):
        return bool(re.fullmatch(r"[ \t]*\r?\n[ \t]*", text[left.end():right.start()]))

    def permitted(start,end):
        if date_index.any_overlap(start,end):
            return False
        rows = index.overlaps(start,end)
        # A long competing tag or a tag crossing the candidate boundary is
        # not a place merely because it appears beside a house number.
        return all(item.label == "LOCATION" and item.raw_label != "ADDRESS_RECONSTRUCTION"
                   and start <= item.start and item.end <= end
                   and id(item) not in consumed for item in rows)

    for i, line in enumerate(lines):
        value = line[0]
        if len(value)>175 or not any(char.isascii() and char.isdigit() for char in value):
            continue
        if not location_index.any_overlap(lines[max(0,i-1)].start(),lines[min(len(lines)-1,i+2)].end()):
            continue
        match = _STREET.search(value)
        bare = _BARE_STREET.match(value) if not match else None
        if not (match or bare):
            continue
        a,b = match.span() if match else bare.span("street")
        before, tail = value[:a].strip(" \t,;"), value[b:].strip(" \t,;.")
        if (before and (not _locality(before) or not re.search(r"[,;][ \t]*$",value[:a]))) or (tail and not _locality(tail)):
            continue
        # A suffixless word+number is only an address if the same line also
        # has an independently tagged locality after a comma.
        if bare and not location_index.any_overlap(line.start()+b,line.end()):
            continue
        left, right = line.start()+(len(value)-len(value.lstrip())), line.end()
        parts = [piece for piece in (before, value[a:b].strip(" \t,"), tail) if piece]
        if i and not before and adjacent(lines[i-1],line):
            previous = lines[i-1]
            local = previous[0].strip(" \t,.")
            if _locality(local) and permitted(*previous.span()) and location_index.any_overlap(*previous.span()):
                left=previous.start()+(len(previous[0])-len(previous[0].lstrip()))
                parts.insert(0,local)
        foreign_country = bool(_COUNTRY.search(tail))
        following=line
        for next_line in lines[i+1:i+3]:
            if foreign_country or not adjacent(following,next_line) or not _locality(next_line[0]) or not permitted(*next_line.span()):
                break
            row=next_line[0].strip(" \t,.")
            location=location_index.any_overlap(*next_line.span())
            if not (location or _COUNTRY.search(row) or (following is line and ',' in row)):
                break
            parts.append(row)
            right=next_line.end()
            foreign_country=bool(_COUNTRY.search(row))
            following=next_line
        if (match and match['ocr'] and not foreign_country) or len(parts)<2 or not permitted(left,right):
            continue
        members=location_index.overlaps(left,right)
        if not members:
            continue
        # A city can be repeated on adjacent lines. Keep both in the
        # highlighted source but only once in the canonical query.
        unique={}
        for part in parts:
            unique.setdefault(part.casefold().rstrip('.'),part)
        added.append(EntitySpan(left,right,"LOCATION",max(item.score for item in members),
                                "ADDRESS_RECONSTRUCTION",canonical_text=", ".join(unique.values())))
        consumed.update(map(id,members))
    if not added:
        return spans
    return tuple(sorted([item for item in spans if id(item) not in consumed]+added,
                        key=lambda item: (item.start,item.end,item.label)))
