"""Reassemble short, source-backed postal blocks around existing place tags."""

import re
from collections.abc import Sequence
from dataclasses import replace

from ._ner import EntitySpan
from ._spacing import matching_text
from ._dates.schemas import DateSpan
from ._dates.span_index import SpanIndex

_NAME = r"[^\W\d_][^\W_]*(?:[-’'][^\W_]+)*"
_ENGLISH_STREET_WORD = rf"(?:{_NAME}|\d{{1,5}}(?:st|nd|rd|th))"
_NUMBER = r"[0-9]{1,6}(?:[ ]?[A-Za-z](?!\w))?(?:[ \t]*[-–][ \t]*[0-9]{1,5}[A-Za-z]?)?"
_STREET_ENDING = (
    r"(?:gatan|gat\.|g\.|vägen|torget|allee|str\.?|straße|strasse|st\.|ave\.|avenue|street|rd\.|road"
    r"|esplanaden|tn\.?|tänav|tee|mnt\.?|maantee|plats|pst\.?|katu|tie|iel[āa]|улица|ул\.)"
)
_BOX = r"(?:P\.?[ \t]*O\.?[ \t]*BOX|Post[ \t]*Office[ \t]*Box|Box)[ \t]+[0-9]{1,6}(?:-?[A-Za-z](?!\w))?"
_UNIT = r"(?:[.]?[ \t]+(?:[A-Z][ \t]+)?(?:[IVX]{1,5}|[0-9]{1,2}\.[IVX]{1,5})(?!\w)|\.[a-z]\.(?!\w))?"
_ADDRESS_HEAD = re.compile(r"(?i)^[ \t]*(?:aadr\.|aadress?|adress|address)[:. \t]+")
_STREET = re.compile(
    rf"(?<!\w)(?:{_BOX}"
    # Number-first addresses (English or French), including the explicit OCR
    # pattern 'number. Name, et.,' only when a country tail corroborates it.
    rf"|{_NUMBER}\.?[ \t]+(?:(?:rue|rte\.|avenue|boulevard)[ \t]+{_NAME}(?:[ \t]+{_NAME}){{0,3}}"
    rf"|(?:{_ENGLISH_STREET_WORD}[ \t]+){{0,5}}(?:Ave\.|Avenue|St\.|Street|Rd\.|Road)"
    rf"|(?P<ocr>{_NAME}[ \t]*,[ \t]*(?:[a-z]t|s[a-z])\.))"
    # Street-first addresses with attached or separate designators.
    rf"|(?:(?:{_NAME}[ \t]+){{0,3}}(?:[^\W\d_]{{2,45}}{_STREET_ENDING}|{_NAME}[ \t]+{_STREET_ENDING})"
    rf"|(?:Rua|Avenida)[ \t]+(?:{_NAME}[ \t]+){{0,3}}{_NAME})"
    rf"[ \t]+{_NUMBER}{_UNIT})(?!\w)", re.I,
)
_BARE_STREET = re.compile(rf"^[ \t]*(?P<street>{_NAME}[ \t]+{_NUMBER})(?=[ \t]*(?:[,;.]|$))")
_UNNUMBERED_ROAD = re.compile(
    rf"^[ \t]*(?:{_NAME}[ \t]+){{1,5}}(?:Rd\.|Road|St\.|Street|Ave\.|Avenue)[ \t]*,?$", re.I
)
_NUMBER_LINE = re.compile(rf"[ \t]*{_NUMBER}[ \t]*\.?[ \t]*")
_POSTAL_PREFIX = re.compile(r"\d{1,3}[a-z]", re.I)
_LEADING_NUMBER = re.compile(r"^[ \t]*\d")
_POSTAL_NOTE = re.compile(
    r"(?i)\b(?:Besatzungszone|occupation[ \t]+zone|"
    r"(?:[A-Z]\.?[ \t]*){1,4}[ \t]+zone|D\.?[ \t]*P\.?[ \t]*camp)\.?[ \t]*$"
)
_POSTAL_CONTINUATION = re.compile(r"(?i)^\s*(?:asuk\.\s+[^\W\d_]+|N\s+\d{1,3}\s+[A-Z])\.?$")
_NAMED_PROPERTY = re.compile(r"(?i)^\s*[^\W\d_]{2,}(?:gården|gärden)\.\s*$")
_NAMED_SITE = re.compile(rf"^[ \t]*{_NAME}[ \t]+{_NAME}[ \t]+(?:site|side)\b", re.I)
_LINE = re.compile(r"[^\r\n]+")
# A local postal suffix with explicit street and apartment markers. NFKC
# expands № to No, so accept both without modifying source coordinates.
_LATVIAN_NUMBERED_STREET = re.compile(
    rf"(?<!\w)(?P<street>{_NAME}[ \t]*(?:\r?\n[ \t]*)?iel[āa])[ \t]*(?:\r?\n[ \t]*)?"
    r"(?:№|N[ore]\.?|N[º°])[ \t]*(?P<number>\d{1,5})(?:[ \t]*,[ \t]*(?:dz|dzīv)\.[ \t]*\d{1,5})?",
    re.I,
)
_ESTONIAN_NUMBERED_STREET = re.compile(
    rf"(?<!\w)(?P<name>{_NAME})[ \t]+(?P<kind>uul\.?|uulitsa(?:l)?|tn\.?|tän(?:a[vw](?:asse|al)?|\.)?|t\.|tee)[ \t]+"
    r"(?:(?P<marker>№|N(?:o|r)?\.?)[ \t]*)?(?P<number>\d{1,5}[a-z]?(?:-\d{1,5}[a-z]?)?)(?!\w)"
    r"(?:[ \t]*,?[ \t]+(?:k|kr|k[õo]rt)\.[ \t]*(?P<flat>\d{1,4}(?:-?[a-z])?)(?!\w))?",
    re.I,
)
_TOKEN = re.compile(r"[\w’'-]+")
_LOCALITY_PUNCT = re.compile(r"[\w\s.,/()'’\-–]+")
_COUNTRY = re.compile(
    r"(?i)(?:\bU\.?[ \t]*S\.?[ \t]*A\.?|\bU\.[ \t]*S\.|"
    r"\b(?:Sweden|Sverige|France|Germany|Deutschland|Estonia|Finland|Canada|England|New Zealand|"
    r"United Kingdom|United States))\.?\s*$"
)
_DATED_FIELD = re.compile(r"\b(?:1[789]|20)\d{2}\b|\d{1,2}[./]\d{1,2}[./]\d{2,4}")
_PARAGRAPH_BREAK = re.compile(r"\r?\n[ \t]*\r?\n(?:[ \t]*\r?\n)*")
_INLINE_BUILDING = re.compile(r"[ \t]+(?P<number>[1-9]\d{0,2}[a-zA-Z]?(?:-\d{1,4})?)(?![\w/.:])"
                              r"(?P<floor>[ \t]+[IVX]{1,5}(?=[ \t]+korrus\w*\b))?")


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


def postal_line_break(left: str, right: str) -> bool:
    """Keep a likely postal separator when joining OCR's soft line wraps."""
    if max(len(left), len(right)) > 175:
        return False
    return bool(
        (_STREET.search(left) and (_locality(right) or _POSTAL_NOTE.search(right)))
        or (_STREET.search(right) and (_locality(left) or _POSTAL_NOTE.search(left)))
        or (_POSTAL_PREFIX.fullmatch(left.strip()) and _STREET.search(right))
        or (_COUNTRY.search(left) and _BARE_STREET.match(right))
        or (_POSTAL_NOTE.search(left) and _POSTAL_NOTE.search(right))
        or (_UNNUMBERED_ROAD.fullmatch(left) and _locality(right))
        or (_COUNTRY.search(right) and _NAMED_SITE.match(left))
    )


def combine_address_spans(text: str, entities: Sequence[EntitySpan], *,
                          dates: Sequence[DateSpan] = ()) -> tuple[EntitySpan, ...]:
    """Combine source-backed postal components around existing LOCATION spans.

    The result keeps half-open Unicode offsets; the optional canonical text
    provides a lookup form without asserting that the address is verified.
    Dates and overlapping entity types block joins, except a mislabelled
    street name backed by a street designator, building number and locality.
    """
    text = matching_text(text)
    spans_list=[]
    for item in entities:
        if item.label!="LOCATION":
            spans_list.append(item)
            continue
        value=text[item.start:item.end]
        breaks=list(_PARAGRAPH_BREAK.finditer(value))
        if not breaks:
            spans_list.append(item)
            continue
        # A model prediction covering two physical paragraphs is not one
        # address. Keep the witnessed fragments, not its stitched label.
        start=0
        for end,next_start in [*(b.span() for b in breaks),(len(value),len(value))]:
            piece=value[start:end]
            if piece.strip() and any(c.isalpha() for c in piece):
                spans_list.append(replace(item,start=item.start+start+len(piece)-len(piece.lstrip()),
                                          end=item.start+start+len(piece.rstrip()),canonical_text=None))
            start=next_start
    spans = tuple(spans_list)
    places = [item for item in spans
              if item.label == "LOCATION" and item.raw_label != "ADDRESS_RECONSTRUCTION"]
    if not places:
        return spans
    index = SpanIndex(spans)
    location_index = SpanIndex(places)
    date_parts=[part for item in dates for part in (getattr(item,"components",()) or ((item.start,item.end),))]
    date_index = SpanIndex(date_parts,start=lambda p:p[0],end=lambda p:p[1])
    lines = list(_LINE.finditer(text))
    added, consumed = [], set()

    def adjacent(left, right):
        return bool(re.fullmatch(r"[ \t]*\r?\n[ \t]*", text[left.end():right.start()]))

    def permitted(start, end, *, street_name=None):
        if date_index.any_overlap(start,end):
            return False
        rows = index.overlaps(start,end)
        return all(start <= item.start and item.end <= end
                   and (item.label == "LOCATION" and item.raw_label != "ADDRESS_RECONSTRUCTION"
                        or street_name and item.label == "PERSON"
                        and street_name[0] <= item.start < item.end <= street_name[1])
                   and id(item) not in consumed for item in rows)

    # A five-digit postal code disambiguates even an inline street without
    # a designator. Keep common street designators inside the match too.
    # Allow a single physical wrap before the city, never a paragraph.
    gap = r"[ \t]"
    postal = (rf"(?<!\w)[A-ZÕÄÖÜŠŽ]{_NAME}{gap}+(?:(?i:{_STREET_ENDING}|t\.){gap}+)?"
              rf"[1-9]\d{{0,3}}[a-zA-Z]?,{gap}*"
              rf"\d{{5}}(?:{gap}+|{gap}*\r?\n{gap}*)[A-ZÕÄÖÜŠŽ]{_NAME}"
              rf"(?:,{gap}*Eesti(?:{gap}+Vabariik)?)?\b")
    for match in re.finditer(postal, text):
        start, end = match.span()
        witnessed = location_index.overlaps(start, end)
        if witnessed and permitted(start, end):
            added.append(replace(witnessed[0], start=start, end=end, raw_label="ADDRESS_RECONSTRUCTION",
                                 canonical_text=" ".join(match[0].split())))
            consumed.update(id(item) for item in witnessed)

    # A house number followed by a locality and named administrative unit
    # is also sufficient evidence for streets without a designator.
    administrative = rf"\b[A-ZÕÄÖÜŠŽ]{_NAME}[ \t]+{_NUMBER},[ \t]+{_NAME},[ \t]+{_NAME}[ \t]+(?:maakond|vald)(?:,[ \t]+Eesti)?\b"
    for match in re.finditer(administrative,text):
        start,end=match.span()
        witnessed=location_index.overlaps(start,end)
        if witnessed and permitted(start,end):
            added.append(replace(witnessed[0],start=start,end=end,raw_label="ADDRESS_RECONSTRUCTION",
                                 canonical_text=" ".join(match[0].split())))
            consumed.update(id(item) for item in witnessed)

    for match in _LATVIAN_NUMBERED_STREET.finditer(text):
        start,end=match.span()
        witnessed=location_index.overlaps(start,end)
        if not witnessed or not permitted(start,end):
            continue
        added.append(replace(witnessed[0],start=start,end=end,raw_label="ADDRESS_RECONSTRUCTION",
                             canonical_text=" ".join(match[0].split())))
        consumed.update(id(item) for item in witnessed)

    # Archival street corners and unnumbered streets need a witnessed place.
    corner = rf"(?P<corner>{_NAME} ja {_NAME} (?:uul|tän)\. nurgal)"
    street = rf"(?P<city>[A-ZÕÄÖÜ][a-zõäöü]+(?:[-=] +[a-zõäöü]+)?), (?P<street>{_NAME}) (?:uulitsal|täna[vw]al)"
    for match in re.finditer(corner+"|"+street,text):
        start,end=match.span()
        witnesses=location_index.overlaps(start,end)
        if not witnesses or not permitted(start,end):
            continue
        canonical=match["corner"] or match["street"]+" tänav, "+re.sub(r"[-=] +","",match["city"])
        added.append(replace(witnesses[0],start=start,end=end,raw_label="ADDRESS_RECONSTRUCTION",canonical_text=canonical))
        consumed.update(map(id,witnesses))

    for match in _ESTONIAN_NUMBERED_STREET.finditer(text):
        if not match["marker"] and match["kind"].casefold()!="t.":
            continue
        start,end=match.span()
        witnessed=location_index.overlaps(*match.span("name"))
        nearby=location_index.overlaps(max(0,start-48),start)
        # A postal code + locality followed by a numbered street is strong
        # enough to cross one blank line. Do not join arbitrary paragraphs.
        header=re.search(r"(?m)^[ \t]*(?P<code>\d{5})[ \t]+(?P<town>[^\W\d_]+)[ \t]*\r?\n(?:[ \t]*\r?\n)?[ \t]*$",
                         text[max(0,start-64):start])
        locality=next((item for item in reversed(nearby)
                       if item.end<=start and _locality(text[item.start:item.end])
                       and re.fullmatch(r"(?:(?:[ \t]+(?:ale[wv]is|alevikus|linnas|vallas))?[ \t]*,[ \t]*|[ \t]+)",text[item.end:start],re.I)),None)
        if header:
            town_start=max(0,start-64)+header.start("town")
            locality=next((p for p in nearby if p.start<=town_start<p.end),None)
        if not witnessed and not locality:
            continue
        if header and locality:
            start=max(0,start-64)+header.start("code")
        elif locality:
            start=locality.start
        else:
            following=location_index.overlaps(end,min(len(text),end+32))
            locality=next((item for item in following if re.fullmatch(r"\. +",text[end:item.start])
                           and text[item.start:item.end].endswith(("as","is","us"))),None)
            if locality:
                end=locality.end
        if not permitted(start,end):
            continue
        canonical=f'{match["name"]} {"tee" if match["kind"].casefold() in {"t.","tee"} else "tänav"} {match["number"]}'
        if match["flat"]:
            canonical+="-"+match["flat"]
        if locality:
            canonical+=', '+(header["code"]+' '+header["town"] if header else text[locality.start:locality.end])
        added.append(replace(witnessed[0] if witnessed else locality,start=start,end=end,raw_label="ADDRESS_RECONSTRUCTION",
                             canonical_text=canonical))
        consumed.update(id(item) for item in location_index.overlaps(start,end))

    # Keep suffixless streets inside prose when the source explicitly states
    # a floor, or two numbered streets/house numbers are being compared.
    for row in places:
        if id(row) in consumed:
            continue
        surface=text[row.start:row.end]
        named=re.fullmatch(rf"(?P<street>{_NAME})(?:[ \t]+(?P<number>[1-9]\d{{0,2}}[a-zA-Z]?))?",surface)
        if not named or not surface[0].isupper():
            continue
        if named['number']:
            number,ending=named['number'],row.end
            floor=re.match(r"[ \t]+[IVX]{1,5}(?=[ \t]+korrus\w*\b)",text[ending:ending+35])
            end=ending+floor.end() if floor else ending
        elif match:=_INLINE_BUILDING.match(text,row.end):
            number,ending,end=match['number'],match.end('number'),match.end()
            floor=match['floor']
        else:
            continue
        left=text[max(0,row.start-40):row.start]
        right=text[end:end+55]
        pair=bool(re.match(rf"[ \t]+(?:ja|kuni)[ \t]+{_NAME}[ \t]+\d",right)
                  or re.search(rf"{_NAME}[ \t]+\d{{1,3}}[a-z]?[ \t]+(?:ja|kuni)[ \t]+$",left,re.I)
                     and re.match(r"[ \t]+vahel\b",right,re.I))
        if not (floor or pair) or not permitted(row.start,end):
            continue
        added.append(replace(row,end=end,raw_label="ADDRESS_RECONSTRUCTION",
                             canonical_text=f"{named['street']} {number}"))
        consumed.update(id(item) for item in location_index.overlaps(row.start,end))

    for i, line in enumerate(lines):
        value = line[0]
        if len(value)>175:
            continue
        numbered = bool(re.search(r"[0-9]",value))
        prefix = _ADDRESS_HEAD.match(value)
        floor = prefix.end() if prefix else 0
        match = _STREET.search(value, floor) if numbered else None
        bare = _BARE_STREET.match(value) if numbered and not match else None
        unnumbered = _UNNUMBERED_ROAD.fullmatch(value) if not (match or bare) else None
        site = _NAMED_SITE.match(value) if not (match or bare or unnumbered) else None
        property_name = _NAMED_PROPERTY.fullmatch(value) if not (match or bare or unnumbered or site) else None
        if not (match or bare or unnumbered or site or property_name):
            continue
        if not location_index.any_overlap(lines[max(0,i-1)].start(),lines[min(len(lines)-1,i+4)].end()):
            continue
        previous = lines[i-1] if i and adjacent(lines[i-1],line) else None
        previous_local = previous and _locality(previous[0]) and location_index.any_overlap(*previous.span())
        a,b = (match.span() if match else bare.span("street") if bare
               else unnumbered.span() if unnumbered else (0,len(value)))
        before, tail = value[floor:a].strip(" \t,;"), value[b:].strip(" \t,;.")
        if (before and (not _locality(before) or not re.search(r"[,;][ \t]*$",value[floor:a]))) or (tail and not (_locality(tail) or _NUMBER_LINE.fullmatch(tail))):
            continue
        # A suffixless street requires an independently tagged locality and
        # either a comma or a preceding international postal header.
        district = bare and i+1 < len(lines) and adjacent(line,lines[i+1]) and (
            location_index.any_overlap(*line.span()) and location_index.any_overlap(*lines[i+1].span())
            and lines[i+1][0].lstrip().casefold().startswith(value[a:b].split()[0].casefold()+"-"))
        bare_members=location_index.overlaps(line.start()+a,line.start()+b) if bare else ()
        whole_short_address=bool(bare and not before and not tail and re.fullmatch(rf"{_NAME}[ \t]+\d{{1,3}}[A-Z]?",value[a:b])
                                 and any(e.start==line.start()+a and re.fullmatch(_NAME,text[e.start:e.end])
                                         and text[e.start:e.end][:1].isupper() for e in bare_members))
        if bare and not (whole_short_address or tail and location_index.any_overlap(line.start()+b,line.end())
                         or previous_local and _COUNTRY.search(previous[0]) or district):
            continue
        if site and (not location_index.any_overlap(*line.span()) or not _locality(value[site.end():])):
            continue
        left, right = line.start()+(len(value)-len(value.lstrip())), line.end()
        # If NER included the field label, the replacement still consumes the
        # entire model prediction but highlights only the actual value.
        highlight_left = line.start()+floor if prefix else left
        parts = [piece for piece in (before, value[a:b].strip(" \t,"), tail) if piece]
        foreign_country = bool(_COUNTRY.search(tail))
        if previous is not None and not before and not prefix and permitted(*previous.span()):
            local = previous[0].strip(" \t,.")
            # A country at the end of another address does not belong to the
            # next block. A country in a tagged city/header line may.
            next_is_local = (i+1 < len(lines) and adjacent(line,lines[i+1])
                             and _locality(lines[i+1][0]) and location_index.any_overlap(*lines[i+1].span()))
            if (previous_local and (not _COUNTRY.search(local) or "," in local)
                    and (not next_is_local or "," in local or local.casefold()==lines[i+1][0].strip(" \t,.").casefold())
                    or match and _POSTAL_PREFIX.fullmatch(local)):
                left=previous.start()+(len(previous[0])-len(previous[0].lstrip()))
                highlight_left=left
                parts.insert(0,local)
                foreign_country |= bool(_COUNTRY.search(local))
        following=line
        detached_number = False
        for j,next_line in enumerate(lines[i+1:i+5],i+1):
            if not adjacent(following,next_line) or not permitted(*next_line.span()):
                break
            row=next_line[0].strip(" \t,.")
            note = bool(_POSTAL_NOTE.search(row) or _POSTAL_CONTINUATION.fullmatch(row)) and not _LEADING_NUMBER.match(row)
            if unnumbered and j+1 < len(lines) and not detached_number and not foreign_country and (
                    _NUMBER_LINE.fullmatch(row) and not _DATED_FIELD.search(row)
                    and adjacent(next_line,lines[j+1]) and _locality(lines[j+1][0])
                    and location_index.any_overlap(*lines[j+1].span()) and permitted(*lines[j+1].span())):
                # The number belongs to this street, not to the following city.
                parts[0] = f"{parts[0]} {row}"
                detached_number = True
                right,following = next_line.end(),next_line
                continue
            if foreign_country and not note or _LEADING_NUMBER.match(row) or not (_locality(row) or note):
                break
            if not (note or location_index.any_overlap(*next_line.span()) or _COUNTRY.search(row)
                    or (following is line and ',' in row)):
                break
            parts.append(row)
            right=next_line.end()
            foreign_country |= bool(_COUNTRY.search(row))
            following=next_line
        if (match and match['ocr'] or site) and not foreign_country or unnumbered and not detached_number:
            continue
        members=location_index.overlaps(left,right)
        street_name = None
        if match and len(parts) >= 2 and any(e.start >= line.start()+b or e.end <= line.start()+a for e in members):
            # Only the name immediately before an explicit street designator
            # is repairable, never a signature, recipient or interposed name.
            explicit = re.fullmatch(rf"(?P<name>{_NAME}(?:[ \t]+{_NAME}){{0,3}})[ \t]+{_STREET_ENDING}[ \t]+{_NUMBER}{_UNIT}",
                                    value[a:b], re.I)
            if explicit:
                street_name = tuple(line.start()+a+offset for offset in explicit.span('name'))
        complete_street=whole_short_address or match and not match["ocr"] and not re.fullmatch(_BOX,match[0],re.I)
        if not members or (len(parts)<2 and not complete_street) or not permitted(left,right,street_name=street_name):
            continue
        # A city can be repeated on adjacent lines. Keep both in the
        # highlighted source but only once in the canonical query.
        unique={}
        for part in parts:
            unique.setdefault(part.casefold().rstrip('.'),part)
        highlight_right = right
        if prefix and right == line.end() and not tail:
            highlight_right = line.start()+b
        added.append(EntitySpan(highlight_left,highlight_right,"LOCATION",max(item.score for item in members),
                                "ADDRESS_RECONSTRUCTION",canonical_text=", ".join(unique.values())))
        consumed.update(map(id,index.overlaps(left,right)))
    if not added:
        return spans
    return tuple(sorted([item for item in spans if id(item) not in consumed]+added,
                        key=lambda item: (item.start,item.end,item.label)))
