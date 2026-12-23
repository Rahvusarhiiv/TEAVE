from __future__ import annotations

import re
from functools import lru_cache

from .schemas import DateSpan
from .span_index import SpanIndex

TWO_DIGIT_YEAR_PIVOT = 30

# Productive case/number endings, not a list of document-specific phrases.
# The one OCR typo is bounded to the whole word and an explicit year context.
# Accept a physical wrap inside an inflected year word even without OCR cleanup.
ESTONIAN_YEAR_WORD = r"(?:aas(?:-?[ \t]*\r?\n[ \t]*)?ta(?:(?:-[ \t]*\r?\n[ \t]*)?(?:tesse|isse|test|telt|teta|teks|teni|tena|tega|tele|ile|ilt|iks|ist|sse|tes|tel|te|id|is|il|st|le|lt|ks|ni|na|ta|ga|d|t|s|l))?|aast\.|aatal)"
YEAR_NUMBER = r"(?:1\d{3}|20\d{2}|21\d{2})"
# Permit one physical wrap, never skip a blank paragraph or arbitrary words.
YEAR_GAP = r"[ \t]*(?:\r?\n[ \t]*)?"
YEAR_SEPARATOR = r"[ \t]*\.?" + YEAR_GAP
YEAR_WORD = {
    "et": rf"(?:{ESTONIAN_YEAR_WORD}|a\.?)",
    "fi": r"(?:vuos(?:i|ina|ien|ilta)|vuod(?:en|et|esta|eksi|elta|elle)|vuonna|vuotta|vuoteen)",
    "lv": r"(?:gad(?:ā|a|s|u|i|os|am|iem|us)|g\.)",
    "ru": r"(?:год(?:ами|ов|ам|ах|ом|а|у|е|ы)?|гг?\.?)",
}
_PREFIX_WORD = {
    "et": rf"(?!aastas(?!\w)){ESTONIAN_YEAR_WORD}",
    "fi": YEAR_WORD["fi"],
    "lv": r"gad(?:ā|a|s|u|i|os|am|iem|us)",
    "ru": r"год(?:ами|ов|ам|ах|ом|а|у|е|ы)?",
}
_CONJUNCTIONS = {
    "et": ("ja", "või"),
    "fi": ("ja", "tai|vai"),
    "lv": ("un", "vai"),
    "ru": ("и", "или|либо"),
}
_UNTIL = {"et": "kuni", "lv": "līdz", "ru": "до"}
# Finnish marks both endpoints with year-case forms. Its optional asti/saakka
# follows the end year; it is not an inter-year connector like Estonian kuni.
_FINNISH_UNTIL = re.compile(
    rf"\bvuodesta(?!\w){YEAR_GAP}(?P<first>{YEAR_NUMBER})(?!\w)\.?{YEAR_GAP}"
    rf"(?:aina\b{YEAR_GAP})?vuoteen(?!\w){YEAR_GAP}(?P<last>{YEAR_NUMBER})(?!\w)"
    rf"(?:{YEAR_GAP}(?:asti|saakka)\b)?",
    re.I,
)


@lru_cache(maxsize=4)
def _year_patterns(language: str) -> tuple[re.Pattern, ...]:
    # "aastas 1200 inimest" is an annual rate, not a leading year label.
    word = rf"(?<!\w){_PREFIX_WORD[language]}(?!\w)"
    suffix_word = YEAR_WORD[language]
    join, alternative = _CONJUNCTIONS[language]
    if language == "et":
        join += "|ning"
    prefix = rf"(?P<prefix>{word}{YEAR_GAP})?"
    suffix = rf"(?P<suffix>{YEAR_SEPARATOR}{suffix_word}(?!\w))?"
    # Legacy Estonian ordinals, e.g. 1882mal aastal, are not generic suffixes.
    ordinal = rf"(?:mal{YEAR_GAP})?" if language == "et" else ""
    until = rf"|(?<=\s)(?:{_UNTIL[language]})(?=\s)" if language in _UNTIL else ""
    range_suffix = suffix
    enumeration_separator = rf"\.?{YEAR_GAP}(?:{join}|{alternative}|,){YEAR_GAP}"
    if language == "et":
        # Academic and financial year labels license a slash period, not a
        # generic fraction or unrelated adjacent number.
        range_suffix = (rf"(?P<suffix>{YEAR_SEPARATOR}(?:{suffix_word}"
                        rf"|õpp?eaasta\w*|majandus(?:(?:lik|lise|likul|lises|-{YEAR_GAP}lise){YEAR_GAP})?aasta\w*)(?!\w))?")
        enumeration_separator = rf"(?:{enumeration_separator}|\.[ \t]*\r?\n[ \t]*)"
    patterns = (
        rf"{word}{YEAR_GAP}(?P<year>{YEAR_NUMBER})(?!\w)\.?",
        rf"(?<!\w)(?P<year>{YEAR_NUMBER})(?!\d){YEAR_SEPARATOR}{ordinal}{suffix_word}(?!\w)",
        rf"(?<!\w){prefix}(?P<first>{YEAR_NUMBER})\.?{YEAR_GAP}"
        rf"(?P<separator>[–—-]|/{until}){YEAR_GAP}(?P<last>{YEAR_NUMBER}|\d{{2}})(?!\w){range_suffix}",
        rf"(?<!\w){prefix}(?P<chain>{YEAR_NUMBER}(?:{enumeration_separator}"
        rf"{YEAR_NUMBER}(?!\w)){{1,20}}){suffix}",
        rf"\b(?:{alternative})\b",
    )
    return tuple(re.compile(pattern, re.I) for pattern in patterns)


def labelled_years(text: str, language: str) -> list[DateSpan]:
    """Apply one grammar to explicit year labels, ranges and enumerations."""
    results = []
    if language not in YEAR_WORD:
        return results
    before, after, duration, enumeration, alternative = _year_patterns(language)
    ranges = [(match, match['separator']) for match in duration.finditer(text)
              if (match['prefix'] or match['suffix']) and not (
                  language=='et' and not match['prefix'] and re.search(
                     r"(?<!\w)(?:nr\.?|№|N)\s*$", text[max(0,match.start()-16):match.start()]))]
    if language == "fi":
        ranges.extend((match, "") for match in _FINNISH_UNTIL.finditer(text))
    for match, separator in sorted(ranges, key=lambda row: row[0].start()):
        first, last = int(match['first']), int(match['last'])
        if len(match['last']) == 2:
            finnish_short_range=(language=="fi" and separator in "–—-" and match['prefix']
                                 and match['prefix'].casefold().lstrip().startswith("vuosina"))
            if separator != '/' and not finnish_short_range: continue
            last = (first // 100)*100+last
            if last < first and not finnish_short_range: last += 100
            if not finnish_short_range and last != first+1: continue
        if first > last or separator == '/' and last != first + 1 and language == 'et':
            continue
        results.append(DateSpan(match[0], str(first), 'year', match.start(), match.end(),
                                'labelled-year-duration', range_end=str(last)))
    # A shared leading/trailing year label also licenses each member of a
    # bounded enumeration. Conjunctions are evidence, never duration markers.
    lists = []
    for match in enumeration.finditer(text):
        if not (match['prefix'] or match['suffix']): continue
        lists.append(match)
        years = list(re.finditer(YEAR_NUMBER, match['chain']))
        # A leading label can coincide with a generic single-year candidate.
        # The list preserves both separate dates, with alternative provenance.
        note = "Alternative years; the source does not assert both." if alternative.search(match['chain']) else ""
        for index, year in enumerate(years):
            start, end = match.start('chain')+year.start(), match.start('chain')+year.end()
            if index == 0 and match['prefix']: start = match.start()
            if index == len(years)-1 and match['suffix']: end = match.end()
            results.append(DateSpan(text[start:end], year[0], 'year', start, end, 'labelled-year-list',
                temporal_note=note))
    listed = SpanIndex(lists, start=lambda m: m.start(), end=lambda m: m.end())
    for pattern, kind in ((before, "labelled-year"), (after, "year")):
        for match in pattern.finditer(text):
            if not listed.any_overlap(*match.span('year')):
                results.append(DateSpan(match[0], match['year'], 'year', match.start(), match.end(), kind))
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
