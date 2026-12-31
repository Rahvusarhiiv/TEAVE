"""Value-bearing month and weekday spans in recognised calendar mentions.

Offsets are relative to the date's exact processed-text slice, in Python
codepoints. The browser projects them to the original text before display.
Generic labels such as aasta/aastal, kuu, päev, kell and their counterparts
are not values and are never used as a catch-all masking vocabulary.
"""
from __future__ import annotations

from functools import lru_cache
import re

from .dates import (MONTH_ROOTS, ROMAN_MONTHS, ESTONIAN_CALENDAR_MONTHS,
                    ESTONIAN_AMBIGUOUS_MONTH, _ET_WEEKDAY)
from .historical_dates import _month_number, _shadow_text
from .schemas import DateSpan
from .._spacing import matching_text


@lru_cache(maxsize=4)
def _month_patterns(language: str):
    rows = list(MONTH_ROOTS.get(language, ()))
    if language == 'et':
        rows.extend(ESTONIAN_CALENDAR_MONTHS.items())
        rows.extend((month, ESTONIAN_AMBIGUOUS_MONTH) for month in (11, 12))
    return tuple((month, re.compile(rf'(?:{root})[^\W\d_]*', re.I))
                 for month, root in rows)


def date_month_mask_ranges(item: DateSpan, language: str) -> tuple[tuple[int, int], ...]:
    text = matching_text(item.text)
    if item.pattern == 'estonian-quarter':
        return tuple(m.span(1) for m in re.finditer(r'(?<!\w)(IV|III|II|I)(?=\.?\s+kvartal)',text,re.I))
    values = (item.normalized, item.range_end, *item.alternatives)
    months = {int(match[1]) for value in values if value
              and (match := re.match(r'^(?:\d{4}-|--)(\d{2})', value))}
    ranges = [m.span() for m in _ET_WEEKDAY.finditer(text)] if language == "et" else []
    if language == "et":
        ranges.extend(m.span() for m in re.finditer(
            r"\b(?:samal|täna|eile|üleeile|homme|ülehomme|keva\w*|sügis\w*|suve\w*|talv\w*|"
            r"(?:vara)?hommik\w*|(?:hilis)?õhtu\w*|(?:keskpäev|pärastlõun|ennelõun)\w*|"
            r"algu\w*|lõp\w*|keskpaig\w*|keskpäi\w*|esimese|teise|viimaseil|viimase)\b",
            text,re.I))
        if item.weekdays:
            ranges.extend(m.span() for m in re.finditer(r"\b(?:äri|püha)[-\s]*pä[ei][vw]iti\b",text,re.I))
    if not months:
        return tuple(ranges)
    if language == 'et' and '\n' in text:
        # A month stem recognised across an OCR wrap is still one value.
        # The editor masks the letters and leaves the line break intact.
        for month in months:
            root = ESTONIAN_CALENDAR_MONTHS.get(month, '')
            if r'\n' in root:
                ranges.extend(match.span() for match in re.finditer(rf'(?<!\w)(?:{root})(?!\w)', text, re.I)
                              if '\n' in match[0])
    for word in re.finditer(r'[^\W\d_]+', text):
        raw = word[0]
        token = _shadow_text(raw, language).text if language in {'et', 'lv'} else raw
        historic = _month_number(token, language) if language in {'et', 'lv'} else None
        roman = ROMAN_MONTHS.get(raw.upper()) if re.fullmatch(r'[IVXivx]+', raw) else None
        recognised = historic in months or roman in months or any(
            month in months and pattern.fullmatch(token)
            for month, pattern in _month_patterns(language)
        )
        if not recognised:
            continue
        end = word.end()
        # A compound's generic month marker carries no calendar value either:
        # jaanuarikuu -> xxxxxxxxkuu; tammikuun -> xxxxxkuun.
        if roman is None:
            suffix = re.search(r'kuu[^\W\d_]*$', raw, re.I)
            if suffix and suffix.start():
                end = word.start() + suffix.start()
        ranges.append((word.start(), end))
    return tuple(sorted(set(ranges)))
