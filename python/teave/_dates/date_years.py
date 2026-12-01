from __future__ import annotations

import re
from .schemas import DateSpan

TWO_DIGIT_YEAR_PIVOT = 30

# Productive case/number endings, not a list of document-specific phrases.
# The one OCR typo is bounded to the whole word and an explicit year context.
ESTONIAN_YEAR_WORD = r"(?:aasta(?:tesse|isse|test|telt|teta|teks|teni|tena|tega|tele|ile|ilt|iks|ist|sse|tes|tel|te|id|is|il|st|le|lt|ks|ni|na|ta|ga|d|t|s|l)?|aatal)"
YEAR_NUMBER = r"(?:1\d{3}|20\d{2}|21\d{2})"
# Permit one physical wrap, never skip a blank paragraph or arbitrary words.
YEAR_GAP = r"[ \t]*(?:\r?\n[ \t]*)?"
YEAR_SEPARATOR = r"[ \t]*\.?[ \t]*(?:\r?\n[ \t]*)?"


def estonian_labelled_years(text: str) -> list[DateSpan]:
    """Explicit year labels license singles, lists and ranges, not bare IDs."""
    results = []
    # "aastas 1200 inimest" is an annual rate, not a year label. The
    # productive case inventory remains available after an explicit year.
    word = rf"(?<!\w)(?!aastas(?!\w)){ESTONIAN_YEAR_WORD}(?!\w)"
    for match in re.finditer(rf"{word}{YEAR_GAP}(?P<year>{YEAR_NUMBER})(?!\w)\.?", text, re.I):
        results.append(DateSpan(match[0], match['year'], 'year', match.start(), match.end(), 'labelled-year'))
    prefix = rf"(?P<prefix>{word}{YEAR_GAP})?"
    suffix = rf"(?P<suffix>{YEAR_SEPARATOR}{ESTONIAN_YEAR_WORD}(?!\w))?"
    duration = re.compile(
        rf"(?<!\w){prefix}(?P<first>{YEAR_NUMBER})\.?{YEAR_GAP}"
        rf"(?P<separator>[–—-]|/){YEAR_GAP}(?P<last>{YEAR_NUMBER}|\d{{2}})(?!\w){suffix}", re.I)
    for match in duration.finditer(text):
        if not (match['prefix'] or match['suffix']): continue
        first, last = int(match['first']), int(match['last'])
        if len(match['last']) == 2:
            if match['separator'] != '/': continue
            last = (first // 100)*100+last
            if last < first: last += 100
            if last != first+1: continue
        if first > last: continue
        results.append(DateSpan(match[0], str(first), 'year', match.start(), match.end(),
                                'labelled-year-duration', range_end=str(last)))
    # A shared leading/trailing year label also licenses each member of a
    # bounded enumeration. Conjunctions are evidence, never duration markers.
    enumeration = re.compile(
        rf"(?<!\w){prefix}(?P<chain>{YEAR_NUMBER}(?:\.?{YEAR_GAP}(?:ja|või|,){YEAR_GAP}"
        rf"{YEAR_NUMBER}(?!\w)){{1,20}}){suffix}", re.I)
    for match in enumeration.finditer(text):
        if not (match['prefix'] or match['suffix']): continue
        years = list(re.finditer(YEAR_NUMBER, match['chain']))
        for index, year in enumerate(years):
            start, end = match.start('chain')+year.start(), match.start('chain')+year.end()
            if index == 0 and match['prefix']: start = match.start()
            if index == len(years)-1 and match['suffix']: end = match.end()
            results.append(DateSpan(text[start:end], year[0], 'year', start, end, 'labelled-year-list',
                temporal_note="Alternative years joined by 'või'; the source does not assert both." if re.search(r'\bvõi\b',match['chain'],re.I) else ''))
    return results


def expand_year(value: str | int) -> int:
    """Expand a two-digit year with one deterministic public-demo policy.

    Values 00–29 map to 2000–2029 and 30–99 map to 1930–1999. The fixed
    pivot keeps modern dates useful while preventing common archival stamps
    such as ``43`` from being displayed as a future year.
    """

    year = int(value)
    if 0 <= year < 100:
        century = 2000 if year < TWO_DIGIT_YEAR_PIVOT else 1900
        return century + year
    return year
