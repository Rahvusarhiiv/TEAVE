from __future__ import annotations

import re
from dataclasses import replace
from datetime import date
from typing import Sequence

from .._date_index import DigitIndex
from .date_years import expand_year, ESTONIAN_YEAR_WORD, YEAR_NUMBER, YEAR_WORD, YEAR_GAP, YEAR_SEPARATOR, labelled_years
from .historical_dates import extract_historical_dates
from .schemas import DateSpan
from .span_index import DisjointIntervals, SpanIndex
from .era_dates import era_dates, parenthetical_calendar_dates
from .relative import relative_days
from .schedules import recognize_schedules, reject_roster_dates
from .periods import academic_years, estonian_periods

LATIN = "A-Za-zÀ-ÖØ-öø-ÿĀ-ž"
CYRILLIC = "А-Яа-яЁё"

MONTH_ROOTS: dict[str, list[tuple[int, str]]] = {
    "et": [
        (1, r"jaanuar|jaan"),
        (2, r"veebruar|veebuar|veebr|weebruar|weebr|februar|febr"),
        (3, r"märts"),
        (4, r"aprill|apr"),
        (5, r"mai"),
        (6, r"juuni|juun"),
        (7, r"juuli|juul"),
        (8, r"august|aug"),
        (9, r"september|septembr|sept"),
        (10, r"oktoober|oktoobr|oktober|oktobr|okt"),
        (11, r"november|novembr|nov|nowember|nowembr|now"),
        (12, r"detsember|detsembr|dets"),
    ],
    "fi": [
        (1, r"tammik"),
        (2, r"helmik"),
        (3, r"maalisk"),
        (4, r"huhtik"),
        (5, r"toukok"),
        (6, r"kesäk"),
        (7, r"heinäk"),
        (8, r"elok"),
        (9, r"syysk"),
        (10, r"lokak"),
        (11, r"marrask"),
        (12, r"jouluk"),
    ],
    "lv": [
        (1, r"janvār"),
        (2, r"februār"),
        (3, r"mārt|mart"),
        (4, r"apr[īi]l"),
        (5, r"maij"),
        (6, r"jūnij"),
        (7, r"jūlij"),
        (8, r"august|aug(?=\.)"),
        (9, r"septembr|sept(?=\.)"),
        (10, r"oktobr"),
        (11, r"novembr"),
        (12, r"decembr"),
    ],
    "ru": [
        (1, r"январ"),
        (2, r"феврал"),
        (3, r"март"),
        (4, r"апрел"),
        (5, r"ма[йяею]"),
        (6, r"июн"),
        (7, r"июл"),
        (8, r"август"),
        (9, r"сентябр"),
        (10, r"октябр"),
        (11, r"ноябр"),
        (12, r"декабр"),
    ],
}

ROMAN_MONTHS = {
    "I": 1,
    "II": 2,
    "III": 3,
    "IV": 4,
    "V": 5,
    "VI": 6,
    "VII": 7,
    "VIII": 8,
    "IX": 9,
    "X": 10,
    "XI": 11,
    "XII": 12,
}

# Shared by extraction and display masking; keep historical month spellings in
# one vocabulary rather than guessing which words in a date contain its value.
ESTONIAN_ARCHIVAL_MONTHS = {
    1: r"(?:jaanuar|januar|janvar)(?:i(?:l|s|st|ni|ga)?)?",
    2: r"(?:(?:veebruar|veebuar|weebruar|vebruar|webruar|webrur|februar|febr)(?:i(?:l|s|st|ni|ga|t)?)?|[vw]eeb\.)",
    3: r"(?:märts|marts|mä[ \t]+ts|mart)(?:i(?:l|s|st|ni|ga)?)?",
    4: r"(?:aprill|april)(?:i(?:l|s|st|ni|ga)?)?",
    5: r"mai(?:l|s|st|ni|ga)?",
    6: r"(?:juuni|juni)(?:l|s|st|ni|ga)?",
    7: r"(?:juuli|juli)(?:l|s|st|ni|ga)?",
    8: r"august(?:i(?:l|s|st|ni|ga)?)?",
    9: r"(?:september|septembr|septbr|sept|sep)(?:i(?:l|s|st|ni|ga)?)?",
    10: r"(?:oktoober|oktoobr|oktober|oktobr|oktbr)(?:i(?:l|s|st|ni|ga|ks|t)?)?|okdoobr(?:e|i)(?:st|l)?",
    # Older w/v and OCR confusions in the November stem, licensed only by
    # a date grammar. Includes a single hyphenated physical line break.
    11: r"(?:no(?:-[ \t]*\r?\n[ \t]*)?(?:v|w|m|iw)em(?:ber|i?br)?|novr|nobr|nowr|nowbr|nowb|now)(?:i(?:l|s|st|ni|ga|ks|t)?)?",
    12: r"(?:de[td]sember|de[td]sembr|dets|tetsebr|tetsb)(?:i(?:l|s|st|ni|ga)?)?",
}
ESTONIAN_CALENDAR_MONTHS = {
    **ESTONIAN_ARCHIVAL_MONTHS,
    1: rf"(?:{ESTONIAN_ARCHIVAL_MONTHS[1]}|(?:nääri|näri)(?:kuu(?:l|s|st|ni|ks)?|ku|k)?)",
    2: rf"(?:{ESTONIAN_ARCHIVAL_MONTHS[2]}|(?:küünla|küündla|küündl)(?:kuu|ku|k)?)",
    4: rf"(?:{ESTONIAN_ARCHIVAL_MONTHS[4]}|ap|(?:jüri|jürri|jüüri|jüürri)(?:kuu|ku|k)?)",
    6: rf"(?:{ESTONIAN_ARCHIVAL_MONTHS[6]}|(?:jaani|jani)(?:kuu|ku|k)?)",
    10: rf"(?:{ESTONIAN_ARCHIVAL_MONTHS[10]}|(?:viina|vina|wiina|wina)(?:kuu|ku|k)?)",
    12: rf"(?:{ESTONIAN_ARCHIVAL_MONTHS[12]}|(?:jõulu|jõulo|joulu|joulo)(?:[ \t]*(?:kuu|ku|k))?)",
}
ESTONIAN_AMBIGUOUS_MONTH = r"(?:talw|talwe|talve)(?:[ \t]*k(?:uu)?)?"


_CLOCK_MINUTE_SUFFIX = re.compile(r"[ \t]*:[ \t]*[0-5]\d(?!\d)")

_EXPLICIT_YEAR = re.compile(
    rf"(?<![{LATIN}\d])(1\d{{3}}|20\d{{2}}|21\d{{2}})(?![{LATIN}\d])"
)
_ESTONIAN_OLD_ORTHOGRAPHY = re.compile(
    rf"(?<![{LATIN}])"
    rf"(?:wladiwostok|moskwa|wälisministeerium|wabarii|walitsu|wenemaa|päew)"
    rf"[{LATIN}]*(?![{LATIN}])",
    flags=re.IGNORECASE,
)
_ESTONIAN_THIS_YEAR = rf"(?=\s){YEAR_GAP}s[ \t]*\.[ \t]*a\.?(?!\w)"
_ET_WRITTEN_HOURS = dict(zip("üks kaks kolm neli viis kuus seitse kaheksa üheksa kümme üksteist kaksteist".split(),range(1,13)))


def _named_month_word(month: int, root: str, language: str, alphabet: str) -> str:
    if language != "et":
        return rf"(?:{root})[{alphabet}]*"
    if month == 5:
        return rf"mai(?:l|s|st|ni|ga|ks|kuu[{alphabet}]*)?(?![{alphabet}])"
    return (rf"(?:(?:{root})(?:i|il|is|ist|it|iks|st|ni|s|kuu[{alphabet}]*)?"
            rf"|{ESTONIAN_ARCHIVAL_MONTHS[month]})(?![{alphabet}])")


def _paragraph_around(text: str, start: int, end: int) -> str:
    """Return the local paragraph used only as date-disambiguation evidence."""

    left_break = max(text.rfind("\n\n", 0, start), text.rfind("\r\n\r\n", 0, start))
    left = 0 if left_break < 0 else left_break + 2
    right_candidates = [
        position
        for position in (text.find("\n\n", end), text.find("\r\n\r\n", end))
        if position >= 0
    ]
    right = min(right_candidates) if right_candidates else len(text)
    return text[left:right]


def _archival_two_digit_year(
    text: str,
    match: re.Match[str],
    value: str,
    language: str,
    notation: str,
) -> int | None:
    """Return a 1900s expansion only when a local passage supports it.

    A bare ``18.II 22`` remains 2022.  The older century is selected when the
    same paragraph contains a matching explicit historical year, pre-reform
    a curated pre-reform Estonian ``w`` spelling, or both a compact Roman date
    and a narrowly curated archival-record term.  These are ranking signals,
    not a global assumption that every two-digit year in an Estonian document
    is archival.
    """

    if language != "et" or len(value) != 2:
        return None
    short_year = int(value)
    paragraph = _paragraph_around(text, match.start(), match.end())
    explicit_anchors = {
        int(item.group(1))
        for item in _EXPLICIT_YEAR.finditer(paragraph)
        if int(item.group(1)) % 100 == short_year
    }
    if len(explicit_anchors) == 1:
        return explicit_anchors.pop()
    # Compact Roman-month notation is itself strong archival evidence in the
    # supported Estonian collections. Thus 8.III.17 means 1917, while an
    # explicit nearby 2017 can still override that default.
    if notation == "roman":
        return 1900 + short_year
    if short_year >= 30:
        return None
    if _ESTONIAN_OLD_ORTHOGRAPHY.search(paragraph):
        return 1900 + short_year
    return None


def _two_digit_year_is_clock_hour(text: str, match: re.Match[str]) -> bool:
    """Reject a clock hour consumed as the optional two-digit year.

    In strings such as ``11.8. 16:26``, the otherwise valid DMY grammar sees
    ``16`` as a year.  A two-digit value in the clock-hour range followed by a
    valid ``:mm`` suffix is stronger local evidence for a time.  Four-digit
    years, archival values above 23 (for example ``43``), and punctuation such
    as ``11.8.16: note`` remain unaffected.
    """

    year_text = match.groupdict().get("year")
    if year_text is None or len(year_text) != 2 or int(year_text) > 23:
        return False
    return _CLOCK_MINUTE_SUFFIX.match(text, match.end()) is not None


def _expand_year(
    value: str,
    *,
    text: str = "",
    match: re.Match[str] | None = None,
    language: str = "",
    notation: str = "",
) -> int:
    if match is not None:
        archival = _archival_two_digit_year(text, match, value, language, notation)
        if archival is not None:
            return archival
    return expand_year(value)


def _normalized(year: int | None, month: int, day: int) -> str | None:
    validation_year = year if year is not None else 2000
    try:
        date(validation_year, month, day)
    except ValueError:
        return None
    return f"{year:04d}-{month:02d}-{day:02d}" if year else f"--{month:02d}-{day:02d}"


def _make_day_span(
    text: str,
    match: re.Match[str],
    year: int | None,
    month: int,
    day: int,
    pattern: str,
) -> DateSpan | None:
    if _two_digit_year_is_clock_hour(text, match):
        return None
    normalized = _normalized(year, month, day)
    if normalized is None:
        return None
    return DateSpan(
        text=text[match.start() : match.end()],
        normalized=normalized,
        precision="day",
        start=match.start(),
        end=match.end(),
        pattern=pattern,
    )


def _make_ambiguous_day_span(
    text: str,
    match: re.Match[str],
    year: int | None,
    months: tuple[int, ...],
    day: int,
    pattern: str,
) -> DateSpan | None:
    """Retain a date whose source genuinely permits more than one month."""

    alternatives = tuple(
        normalized
        for month in months
        if (normalized := _normalized(year, month, day)) is not None
    )
    if len(alternatives) < 2:
        return None
    year_label = f"{year:04d}" if year is not None else "----"
    month_label = "/".join(f"{month:02d}" for month in months)
    return DateSpan(
        text=text[match.start() : match.end()],
        normalized=f"{year_label}-{month_label}-{day:02d}",
        precision="ambiguous_day",
        start=match.start(),
        end=match.end(),
        pattern=pattern,
        alternatives=alternatives,
    )


def _numeric_dates(text: str, language: str, digits: DigitIndex) -> list[DateSpan]:
    results: list[DateSpan] = []
    iso = re.compile(
        r"(?<!\d)(?P<year>1\d{3}|20\d{2}|21\d{2})[ \t]*[./-][ \t]*"
        r"(?P<month>0?[1-9]|1[0-2])[ \t]*[./-][ \t]*(?P<day>0?[1-9]|[12]\d|3[01])(?!\d)"
    )
    dmy = re.compile(
        r"(?<!\d)(?P<day>0?[1-9]|[12]\d|3[01])[ \t]*[./-][ \t]*"
        r"(?P<month>0?[1-9]|1[0-2])[ \t]*[./-][ \t]*(?P<year>\d{4}|\d{2})(?!\d)"
    )
    roman_separator = r"(?:[./-]|,(?=[ \t]*[IVXivx]))" if language == "et" else r"[./-]"
    roman = re.compile(
        rf"(?<!\d)(?P<day>0?[1-9]|[12]\d|3[01])(?:[ \t]*{roman_separator}[ \t]*|[ \t]+)"
        r"(?P<month>XII|XI|IX|X|VIII|VII|VI|IV|V|III|II|I)[ \t]*\.?[ \t]*"
        r"(?P<year>\d{4}|\d{2})(?!\d)",
        flags=re.IGNORECASE,
    )
    if language == "et":
        labelled_comma = re.compile(
            rf"(?<![\w/])(?P<day>\d{{1,2}})\.[ \t]*(?P<month>\d{{1,2}}),[ \t]*"
            rf"(?P<year>\d{{2}}|{YEAR_NUMBER})\.[ \t]*a\.(?!\w)", re.I
        )
        slash_with_clock = re.compile(
            r"(?<![\w/])(?P<day>\d{1,2})/(?P<month>\d{1,2})\.(?=[ \t]+kell(?:e|a)?[ \t])", re.I
        )
        roman_with_clock = re.compile(
            r"(?<![\w/])(?P<day>\d{1,2})/(?P<month>XII|XI|IX|X|VIII|VII|VI|IV|V|III|II|I)\.?"
            r"(?=[ \t]+kell(?:e|a)?[ \t])"
        )
        for match in digits.finditer(roman_with_clock):
            span=_make_day_span(text,match,None,ROMAN_MONTHS[match['month']],int(match['day']),"archival-roman-day-month")
            if span:
                results.append(span)
        for pattern, kind in ((labelled_comma, "estonian-labelled-numeric-comma"),
                              (slash_with_clock, "estonian-slash-day-month")):
            for match in digits.finditer(pattern):
                year = match.groupdict().get("year")
                span = _make_day_span(
                    text, match, _expand_year(year, text=text, match=match, language=language,
                                              notation="roman") if year else None,
                    int(match["month"]), int(match["day"]), kind,
                )
                if span:
                    results.append(span)
        archival_slash = re.compile(
            rf"(?<![\w./])(?P<day>[0-9]{{1,2}})/(?P<month>[0-9]{{1,2}})"
            rf"(?:[ \t]*[–—-][ \t]*(?P<short>\d{{2}})|[ \t]+(?P<long>{YEAR_NUMBER}))(?!\w)"
        )
        for match in digits.finditer(archival_slash):
            year = int(match['long']) if match['long'] else _expand_year(
                match['short'],text=text,match=match,language=language,notation='numeric')
            span = _make_day_span(text,match,year,int(match['month']),int(match['day']),"archival-slash")
            if span:
                results.append(span)
    for match in digits.finditer(iso):
        span = _make_day_span(
            text,
            match,
            int(match["year"]),
            int(match["month"]),
            int(match["day"]),
            "iso",
        )
        if span:
            results.append(span)
    for match in digits.finditer(dmy):
        span = _make_day_span(
            text,
            match,
            _expand_year(
                match["year"],
                text=text,
                match=match,
                language=language,
                notation="numeric",
            ),
            int(match["month"]),
            int(match["day"]),
            "numeric-dmy",
        )
        if span:
            results.append(span)
    for match in digits.finditer(roman):
        month = ROMAN_MONTHS[match["month"].upper()]
        span = _make_day_span(
            text,
            match,
            _expand_year(
                match["year"],
                text=text,
                match=match,
                language=language,
                notation="roman",
            ),
            month,
            int(match["day"]),
            "roman-month",
        )
        if span:
            results.append(span)
    return results


def _named_dates(text: str, language: str, digits: DigitIndex) -> list[DateSpan]:
    results: list[DateSpan] = []
    alphabet = CYRILLIC if language == "ru" else LATIN
    year_word = YEAR_WORD[language]
    for month, root in MONTH_ROOTS.get(language, []):
        month_word = _named_month_word(month, root, language, alphabet)
        # In an enumerated calendar, the number after a comma can be the next
        # DAY, not a short year ("27 February, 27 March"). Reject that reading
        # before matching, so finditer can still see the following date.
        next_month = "|".join(root for _, root in MONTH_ROOTS.get(language, []))
        # A following ordinal can have a dot and wrap before the month.
        short_year_guard = rf"(?!(?:\.\s*|\s+)(?:{next_month})[{alphabet}]*(?![{alphabet}]))"
        year_value = (rf"\d{{4}}(?!\d)|\d{{2}}(?!\d){short_year_guard}" if language == "et"
                      else r"(?:1\d{3}|20\d{2}|21\d{2})(?!\d)")
        day_punctuation = r"(?:\.[’']?|[’']\.)?" if language == "et" else r"\.?"
        pattern = re.compile(
            rf"(?<!\d)(?P<day>0?[1-9]|[12]\d|3[01])[ \t]*{day_punctuation}"
            rf"(?:[ \t]+|(?<=\.)|(?=[{alphabet}])|[ \t]*\r?\n[ \t]*)"
            rf"{month_word}(?:[ \t]*\.)?"
            rf"(?:(?:[ \t]*,)?(?:[ \t]+|[ \t]*\r?\n[ \t]*)(?P<year>{year_value}))?"
            rf"(?(year)(?:{YEAR_SEPARATOR}{year_word}(?!\w))?)",
            flags=re.IGNORECASE,
        )
        for match in digits.finditer(pattern):
            span_end = match.end()
            written_year = match["year"]
            noisy_wrapped_year = None
            if language == "et" and written_year and len(written_year) == 2:
                # Handwritten page/folio numbers sometimes land between a
                # printed day/month and its four-digit year during extraction:
                # ``8. detsembril 75\n1937``.  A bare two-digit number followed
                # immediately on the next physical line by an explicit year is
                # weaker evidence than that explicit year.  Consume the whole
                # source fragment so the latter does not also appear as an
                # unrelated year-only point.
                tail = re.match(
                    r"[ \t]*\r?\n[ \t]*(?P<year>1\d{3}|20\d{2}|21\d{2})\.?",
                    text[match.end() :],
                )
                if tail is not None:
                    noisy_wrapped_year = int(tail["year"])
                    span_end = match.end() + tail.end()
            year = (
                noisy_wrapped_year
                if noisy_wrapped_year is not None
                else _expand_year(
                    written_year,
                    text=text,
                    match=match,
                    language=language,
                    notation="named",
                )
                if written_year
                else None
            )
            normalized = _normalized(year, month, int(match["day"]))
            relative_year = language == "et" and year is None and re.match(
                _ESTONIAN_THIS_YEAR, text[span_end:span_end+20])
            if relative_year:
                span_end += relative_year.end()
            span = (
                DateSpan(
                    text=text[match.start() : span_end],
                    normalized=normalized,
                    precision="day",
                    start=match.start(),
                    end=span_end,
                    pattern=(
                        "named-month-noisy-wrapped-year"
                        if noisy_wrapped_year is not None
                        else "named-month"
                    ),
                    temporal_note="The source says ‘this year’; no calendar year inferred." if relative_year else "",
                )
                if normalized is not None
                else None
            )
            if span:
                results.append(span)
        # A complete Finnish day/month can license a leading bare year.
        # Other year-first forms need an explicit year word at either edge.
        lead = rf"(?P<lead>{year_word}(?!\w){YEAR_GAP})?"
        tail = rf"(?(lead)(?:{YEAR_SEPARATOR}{year_word}(?!\w))?|{YEAR_SEPARATOR}{year_word}(?!\w))"
        if language == "fi":
            tail = rf"(?:{YEAR_SEPARATOR}{year_word}(?!\w))?"
        date_gap=rf",?(?=\s){YEAR_GAP}" if language=="et" else rf"(?=\s){YEAR_GAP}"
        year_before = rf"(?<!\w){lead}(?P<year>{YEAR_NUMBER})(?!\d){tail}{date_gap}"
        before_pattern = re.compile(
            rf"{year_before}(?P<day>0?[1-9]|[12]\d|3[01])[ \t]*\.?[ \t]+{month_word}",
            flags=re.IGNORECASE,
        )
        for match in before_pattern.finditer(text):
            span = _make_day_span(
                text,
                match,
                int(match["year"]),
                month,
                int(match["day"]),
                "named-month-year-first",
            )
            if span:
                results.append(span)
    return results


def _finnish_archival_dates(text: str, digits: DigitIndex) -> list[DateSpan]:
    """Extract Finnish month-first and ``päivänä`` archival forms.

    Finnish records often put the inflected month before the day, or insert an
    inflected form of ``päivä`` between the day and month. These layouts are
    deliberately kept separate from the more permissive multilingual named
    date grammar so a stray nearby number is never treated as a year.
    """

    results: list[DateSpan] = []
    day = r"(?P<day>0?[1-9]|[12]\d|3[01])"
    day_word = rf"(?:päi[vw][{LATIN}]*|p[:.][ \t]*(?:n[äa]|lt[äa]))"
    year = r"(?P<year>1\d{3}|20\d{2}|21\d{2})"
    field=rf"(?=\s){YEAR_GAP}"
    for month, root in MONTH_ROOTS["fi"]:
        month_word = rf"(?:{root})[{LATIN}]*(?:\.(?!\d))?"
        month_first=rf"{month_word}{field}{day}[ \t]*\.?{field}{day_word}"
        patterns = (
            re.compile(
                rf"(?<![{LATIN}\d]){month_first}(?:[ \t]*,)?(?:{field}{year}(?!\d))?"
                rf"(?:[ \t]*(?:vuonna|v\.?))?(?![{LATIN}])",
                flags=re.IGNORECASE,
            ),
            re.compile(
                rf"(?<!\d){day}[ \t]*[.,]?[ \t]*{day_word}{field}"
                rf"{month_word}(?:[ \t]*,)?(?:{field}{year}(?!\d))?"
                rf"(?:[ \t]*(?:vuonna|v\.?))?(?![{LATIN}])",
                flags=re.IGNORECASE,
            ),
            re.compile(rf"\bvuonna{field}{year}(?!\d){field}{month_first}(?!\w)",re.I),
        )
        for index, pattern in enumerate(patterns):
            for match in (digits.finditer(pattern) if index==1 else pattern.finditer(text)):
                span = _make_day_span(
                    text,
                    match,
                    int(match["year"]) if match["year"] else None,
                    month,
                    int(match["day"]),
                    "finnish-archival-day",
                )
                if span:
                    results.append(span)
    return results


def _shared_month_day_ranges(text: str, language: str, digits: DigitIndex) -> list[DateSpan]:
    """Resolve a shared month for a dash range or two slash-separated days."""

    if language != "et":
        return []
    results: list[DateSpan] = []
    for month, root in MONTH_ROOTS["et"]:
        month_word = _named_month_word(month, root, language, LATIN)
        pattern = re.compile(
            rf"(?<!\d)(?P<first>0?[1-9]|[12]\d|3[01])"
            rf"[ \t]*\.?[ \t]*(?P<separator>[/–—-])[ \t]*"
            rf"(?P<second>0?[1-9]|[12]\d|3[01])[ \t]*(?:\.{YEAR_GAP}|(?=[ \t\r\n]){YEAR_GAP})"
            rf"{month_word}(?:[ \t]*\.)?"
            rf"(?:(?:[ \t]*,)?(?=[ \t\r\n]){YEAR_GAP}(?P<year>{YEAR_NUMBER})(?!\w)"
            rf"(?:{YEAR_SEPARATOR}{YEAR_WORD['et']}(?!\w))?)?(?P<same_year>{_ESTONIAN_THIS_YEAR})?",
            flags=re.IGNORECASE,
        )
        for match in digits.finditer(pattern):
            year = int(match["year"]) if match["year"] else None
            first_normalized = _normalized(year, month, int(match["first"]))
            second_normalized = _normalized(year, month, int(match["second"]))
            if first_normalized is None or second_normalized is None:
                continue
            if match['separator'] == '/':
                if year is None:
                    continue
                y = year - (month < 3)
                offset = y//100 - y//400 - 2
                if year >= 1582 and int(match['second']) - int(match['first']) == offset:
                    results.append(DateSpan(match[0], second_normalized, 'day', match.start(), match.end(),
                        'shared-month-dual-day', alternatives=(first_normalized, second_normalized),
                        calendar='dual_old_new',
                        temporal_note=f'Paired calendar dates; verified {offset}-day Julian/Gregorian offset. Old style: {first_normalized}.'))
                    continue
                results.extend(
                    (
                        DateSpan(
                            text=match["first"], normalized=first_normalized,
                            precision="day", start=match.start("first"),
                            end=match.end("first"), pattern="shared-month-dual-day",
                        ),
                        DateSpan(
                            text=text[match.start("second") : match.end()],
                            normalized=second_normalized, precision="day",
                            start=match.start("second"), end=match.end(),
                            pattern="shared-month-dual-day",
                        ),
                    )
                )
            elif first_normalized <= second_normalized:
                results.append(
                    DateSpan(
                        text=match.group(0), normalized=first_normalized,
                        precision="day", start=match.start(), end=match.end(),
                        pattern="shared-month-day-range", range_end=second_normalized,
                        temporal_note="The source says ‘this year’; no calendar year inferred." if match['same_year'] and not year else "",
                    )
                )
    return results


def _shared_roman_day_ranges(text: str, language: str, digits: DigitIndex) -> list[DateSpan]:
    """Expand archival ``24.-26. VI-47`` ranges into both endpoints."""

    if language != "et":
        return []
    pattern = re.compile(
        r"(?<!\d)(?P<first>0?[1-9]|[12]\d|3[01])[ \t]*\.[ \t]*-[ \t]*"
        r"(?P<second>0?[1-9]|[12]\d|3[01])[ \t]*\.[ \t]*"
        r"(?P<month>XII|XI|IX|X|VIII|VII|VI|IV|V|III|II|I)"
        r"[ \t]*[-./]?[ \t]*(?P<year>\d{4}|\d{2})(?!\d)",
        flags=re.IGNORECASE,
    )
    results: list[DateSpan] = []
    for match in digits.finditer(pattern):
        year = _expand_year(
            match["year"],
            text=text,
            match=match,
            language=language,
            notation="roman",
        )
        month = ROMAN_MONTHS[match["month"].upper()]
        first = _normalized(year, month, int(match["first"]))
        second = _normalized(year, month, int(match["second"]))
        if first is None or second is None:
            continue
        results.append(
            DateSpan(
                text=match.group(0),
                normalized=first,
                precision="day",
                start=match.start(),
                end=match.end(),
                pattern="shared-roman-day-range",
                range_end=second,
            )
        )
    return results


def _estonian_archival_dates(text: str, digits: DigitIndex) -> list[DateSpan]:
    """Extract strongly labelled Estonian archival date forms.

    These grammars deliberately permit at most one line break between fields.
    Labels such as aastal, kuul and päewal provide the evidence needed to read
    a month-before-day form without combining unrelated lines.
    """

    results: list[DateSpan] = []
    field_gap = r"[ \t]*(?:\r?\n[ \t]*)?"

    # These are complete words with attested productive case endings.  A
    # catch-all alphabetic suffix would make e.g. ``Augustiline`` look like a
    # month merely because it begins with ``August``.
    archival_months = ESTONIAN_ARCHIVAL_MONTHS

    # Older records commonly attach the ordinal suffix directly to the day
    # (``17mal``) and sometimes to the year (``1875mal aastal``).  Keep all
    # fields on one physical line so unrelated OCR columns are never joined.
    for month, root in archival_months.items():
        ordinal = re.compile(
            rf"(?<!\d)(?P<day>0?[1-9]|[12]\d|3[01])-?[ \t]*mal[ \t]+"
            rf"(?:{root})"
            rf"(?:[ \t]+k(?:u|uu)[ \t]+p(?:ä|a)e?(?:v|w)al)?"
            rf"(?:[ \t]+(?P<year>1\d{{3}}|20\d{{2}}|21\d{{2}})"
            rf"(?:[ \t]*mal)?(?:[ \t]+aasta(?:l|st)?)?)?"
            rf"(?![{LATIN}\d])",
            flags=re.IGNORECASE,
        )
        for match in digits.finditer(ordinal):
            span = _make_day_span(
                text,
                match,
                int(match["year"]) if match["year"] else None,
                month,
                int(match["day"]),
                "estonian-archival-ordinal",
            )
            if span:
                results.append(span)

    # Nineteenth-century parish records also use folk month names and heavily
    # abbreviated calendar labels. Every alternative here is tied to an
    # explicit four-digit year and one of four reviewed field orders; this is
    # intentionally narrower than accepting arbitrary word prefixes as months.
    historical_calendar_months = ESTONIAN_CALENDAR_MONTHS
    day = r"(?P<day>0?[1-9]|[12]\d|3[01])"
    day_ending = r"(?:[ \t]*(?:mal|sel|ma)|[ \t]*\.)?"
    month_tail = (
        r"(?:[ \t]+k[ \t]*\.?[ \t]*p[ \t]*\.?|"
        r"[ \t]+kp[ \t]*\.?|[ \t]+päe(?:v|w)al|"
        r"[ \t]*\.[ \t]*p[ \t]*\.?)?"
    )
    month_day_marker = r"(?:[ \t]+k[ \t]*\.?)?"
    day_tail = r"(?:[ \t]+(?:päe?(?:v|w)al|p[ \t]*\.))?"
    year = r"(?P<year>1\d{3}|20\d{2}|21\d{2})"
    for month, root in historical_calendar_months.items():
        layouts = (
            # ``22sel Oktoobris 1866`` and ``12mal Jouluk. p. 1879``.
            re.compile(
                rf"(?<![{LATIN}\d]){day}{day_ending}[ \t]+"
                rf"(?:{root}){month_tail}[ \t]+{year}(?!\d)",
                flags=re.IGNORECASE,
            ),
            # ``1872 10 Nowr k.p.`` and ``1873 14mal Jürri kp.``.
            re.compile(
                rf"(?<!\d){year}[ \t]*\.?(?:[ \t]*a[ \t]*\.?)?[ \t]+"
                rf"{day}{day_ending}[ \t]+"
                rf"(?:{root}){month_tail}(?![{LATIN}\d])",
                flags=re.IGNORECASE,
            ),
            # ``1871 Jürriku 30mal päwal``.
            re.compile(
                rf"(?<!\d){year}[ \t]*\.?[ \t]+(?:{root})(?:[ \t]*\.)?[ \t]+"
                rf"{day}{day_ending}{day_tail}(?![{LATIN}\d])",
                flags=re.IGNORECASE,
            ),
            # ``Märtsi k 15ma 1880`` and ``Talwek 23mal 1881``.
            re.compile(
                rf"(?<![{LATIN}\d])(?:{root}){month_day_marker}[ \t]+"
                rf"{day}{day_ending}[ \t]+{year}(?!\d)",
                flags=re.IGNORECASE,
            ),
        )
        for layout_index, pattern in enumerate(layouts):
            # Only explicitly labelled year/month/day layouts may bridge
            # single OCR line breaks; never flatten arbitrary numeric lines.
            if layout_index in {1, 2, 3}:
                pattern = re.compile(pattern.pattern.replace("[ \\t]", "[ \\t\\r\\n]"), pattern.flags)
            for match in (digits.finditer(pattern) if layout_index != 3 else pattern.finditer(text)):
                if re.search(r"\n[ \t\r]*\n", match[0]):
                    continue
                span = _make_day_span(
                    text,
                    match,
                    int(match["year"]),
                    month,
                    int(match["day"]),
                    "estonian-historical-calendar",
                )
                if span:
                    results.append(span)

    # The word ``talvekuu`` was used for both November and December. Preserve
    # that uncertainty rather than discarding the date or choosing a month.
    ambiguous_winter = re.compile(
        rf"(?<![{LATIN}\d]){ESTONIAN_AMBIGUOUS_MONTH}"
        rf"[ \t]+{day}{day_ending}[ \t]+{year}(?!\d)",
        flags=re.IGNORECASE,
    )
    ambiguous_winter = re.compile(ambiguous_winter.pattern.replace("[ \\t]", "[ \\t\\r\\n]"), ambiguous_winter.flags)
    for match in ambiguous_winter.finditer(text):
        if re.search(r"\n[ \t\r]*\n", match[0]):
            continue
        span = _make_ambiguous_day_span(
            text,
            match,
            int(match["year"]),
            (11, 12),
            int(match["day"]),
            "estonian-ambiguous-winter-month",
        )
        if span:
            results.append(span)

    # One recurring ledger layout redundantly prints the numeric month after
    # its name (``Webrur 2 28mal 1879``). Requiring February's historical name,
    # the literal month number 2, an ordinal day, and a four-digit year keeps
    # this from becoming a general three-number heuristic.
    redundant_february_number = re.compile(
        r"(?<![A-Za-zÀ-ž\d])webrur[ \t]+2[ \t]+"
        r"(?P<day>0?[1-9]|[12]\d|3[01])[ \t]*mal[ \t]+"
        r"(?P<year>1\d{3}|20\d{2}|21\d{2})(?!\d)",
        flags=re.IGNORECASE,
    )
    for match in redundant_february_number.finditer(text):
        span = _make_day_span(
            text,
            match,
            int(match["year"]),
            2,
            int(match["day"]),
            "estonian-historical-calendar",
        )
        if span:
            results.append(span)

    # A yearless folk-month date remains useful when the source explicitly
    # labels the following number as a day (``30 Jüüriku päwal``).
    yearless_juriku = re.compile(
        rf"(?<![{LATIN}\d])(?P<day>0?[1-9]|[12]\d|3[01])[ \t]+"
        rf"(?:jüüri|jüürri)(?:kuu|ku)[ \t]+päe?(?:v|w)al"
        rf"(?![{LATIN}\d])",
        flags=re.IGNORECASE,
    )
    for match in digits.finditer(yearless_juriku):
        span = _make_day_span(
            text, match, None, 4, int(match["day"]), "estonian-historical-calendar"
        )
        if span:
            results.append(span)

    yearless_december_abbreviation = re.compile(
        r"(?<!\d)(?P<day>0?[1-9]|[12]\d|3[01])[ \t]+"
        r"(?:tetsb|tetsebr)[ \t]*\.(?![A-Za-zÀ-ž])",
        flags=re.IGNORECASE,
    )
    for match in digits.finditer(yearless_december_abbreviation):
        span = _make_day_span(
            text,
            match,
            None,
            12,
            int(match["day"]),
            "estonian-historical-calendar",
        )
        if span:
            results.append(span)

    # ``Jaani k. p.`` is an attested short form of ``Jaani kuu päeval``.
    jaani = re.compile(
        r"(?<!\d)(?P<day>0?[1-9]|[12]\d|3[01])[ \t]*\.[ \t]+"
        r"jaani[ \t]+k[ \t]*\.[ \t]*p[ \t]*\.[ \t]*"
        r"(?P<year>1\d{3}|20\d{2}|21\d{2})(?!\d)",
        flags=re.IGNORECASE,
    )
    for match in digits.finditer(jaani):
        span = _make_day_span(
            text,
            match,
            int(match["year"]),
            6,
            int(match["day"]),
            "estonian-archival-ordinal",
        )
        if span:
            results.append(span)

    # Whitespace-separated Roman fields need the trailing Estonian year label;
    # without it, three neighbouring OCR tokens are too weak to call a date.
    labelled_roman = re.compile(
        r"(?<!\d)(?P<day>0?[1-9]|[12]\d|3[01])[ \t]+"
        r"(?P<month>XII|XI|IX|X|VIII|VII|VI|IV|V|III|II|I)[ \t]+"
        r"(?P<year>1\d{3}|20\d{2}|21\d{2})[ \t]+a[ \t]*\.(?!\w)",
        flags=re.IGNORECASE,
    )
    for match in digits.finditer(labelled_roman):
        span = _make_day_span(
            text,
            match,
            int(match["year"]),
            ROMAN_MONTHS[match["month"].upper()],
            int(match["day"]),
            "estonian-labelled-roman",
        )
        if span:
            results.append(span)

    # Archival forms also omit the dots between whitespace-separated fields:
    # ``10 II 37a``. The mandatory trailing year marker prevents an isolated
    # Roman numeral in prose from being interpreted as a month.
    compact_labelled_roman = re.compile(
        r"(?<!\d)(?P<day>0?[1-9]|[12]\d|3[01])[ \t]+"
        r"(?P<month>XII|XI|IX|X|VIII|VII|VI|IV|V|III|II|I)[ \t]+"
        r"(?P<year>\d{4}|\d{2})[ \t]*a[ \t]*\.?(?!\w)",
        flags=re.IGNORECASE,
    )
    for match in digits.finditer(compact_labelled_roman):
        span = _make_day_span(
            text,
            match,
            _expand_year(
                match["year"],
                text=text,
                match=match,
                language="et",
                notation="roman",
            ),
            ROMAN_MONTHS[match["month"].upper()],
            int(match["day"]),
            "estonian-labelled-roman",
        )
        if span:
            results.append(span)

    # ``s.a.`` means "the same year", not the server's wall-clock year.  Use
    # a year only when the document contains exactly one explicit candidate.
    same_year_months = {
        **archival_months,
        4: rf"(?:{archival_months[4]}|ap(?:r)?\.)",
        6: r"(?:(?:juuni|juni)(?:l|s|st|ni|ga)?|jaani)",
    }
    explicit_document_years = {
        int(match.group(1)) for match in digits.finditer(_EXPLICIT_YEAR)
    }
    same_year = next(iter(explicit_document_years)) if len(explicit_document_years) == 1 else None
    for month, root in same_year_months.items():
        same_year_pattern = re.compile(
            rf"(?<!\d)(?P<day>0?[1-9]|[12]\d|3[01])[ \t]*\.[ \t]+"
            rf"(?:{root})\.?(?=\s){YEAR_GAP}s[ \t]*\.[ \t]*a\.?(?!\w)",
            flags=re.IGNORECASE,
        )
        for match in digits.finditer(same_year_pattern):
            span = _make_day_span(
                text,
                match,
                same_year,
                month,
                int(match["day"]),
                "estonian-same-year",
            )
            if span:
                results.append(span)

    for month, root in MONTH_ROOTS["et"]:
        # A labelled deadline can follow either year-first or month-first
        # registry layouts. Restrict the day-word and marker to calendar forms.
        archival_word = _named_month_word(month, root, "et", LATIN)
        day_fields = (rf"{archival_word}\.?{field_gap}kuu(?:l)?{field_gap}"
                      rf"(?P<day>0?[1-9]|[12]\d|3[01])\.?{field_gap}"
                      rf"päe(?:v|w)(?:al|ani)(?!\w)")
        for expression in (
            rf"(?<!\w)(?P<year>{YEAR_NUMBER}){YEAR_SEPARATOR}{YEAR_WORD['et']}(?!\w){field_gap}{day_fields}",
            rf"(?<!\w){day_fields}(?=\s){field_gap}(?P<year>{YEAR_NUMBER})"
            rf"(?:{YEAR_SEPARATOR}{YEAR_WORD['et']}(?!\w))?",
            rf"(?<!\w)(?P<day>0?[1-9]|[12]\d|3[01])\.?(?=\s){YEAR_GAP}{archival_word}"
            rf"(?=\s){YEAR_GAP}kuupäe[vw](?:al|a)?(?=\s){YEAR_GAP}(?P<year>{YEAR_NUMBER})(?!\d)"
            rf"(?:{YEAR_SEPARATOR}{YEAR_WORD['et']}(?!\w))?",
        ):
            for match in re.finditer(expression, text, re.I):
                if span := _make_day_span(text, match, int(match['year']), month,
                                          int(match['day']), 'estonian-month-day-fields'):
                    results.append(span)
        labelled = re.compile(
            rf"(?<!\d)(?P<year>1\d{{3}}|20\d{{2}}|21\d{{2}})"
            rf"[ \t]*\.?[ \t]*aasta(?:l)?{field_gap}"
            rf"(?:{root})[{LATIN}]*[ \t-]+kuu(?:l)?{field_gap}"
            rf"(?P<day>0?[1-9]|[12]\d|3[01])[ \t]*\.?{field_gap}päe(?:v|w)al"
            rf"(?![{LATIN}])",
            flags=re.IGNORECASE,
        )
        for match in digits.finditer(labelled):
            span = _make_day_span(
                text,
                match,
                int(match["year"]),
                month,
                int(match["day"]),
                "estonian-labelled-year-month-day",
            )
            if span:
                results.append(span)

    stamped = re.compile(
        r'(?<!\d)(?:["\u201e\u201c][ \t]*)?(?P<day>0?[1-9]|[12]\d|3[01])'
        r'[ \t]*["\u201c\u201d]?[ \t]+dets(?:ember|embr)?[ \t]*\.[ \t]*'
        r'(?P<year>1\d{3}|20\d{2}|21\d{2})[ \t]+a[ \t]*\.(?!\w)',
        flags=re.IGNORECASE,
    )
    for match in stamped.finditer(text):
        span = _make_day_span(
            text,
            match,
            int(match["year"]),
            12,
            int(match["day"]),
            "estonian-received-stamp",
        )
        if span:
            results.append(span)

    # Month-level statements carry more information than a bare year while
    # making no claim about an unstated day.
    month_only = re.compile(
        r"(?<!\d)(?P<year>1\d{3}|20\d{2}|21\d{2})[ \t]*\.[ \t]*"
        r"a[ \t]*\.[ \t]+aprill(?:i(?:s|l|st)?)?(?![A-Za-zÀ-ž])",
        flags=re.IGNORECASE,
    )
    for match in digits.finditer(month_only):
        year_value = int(match["year"])
        results.append(
            DateSpan(
                text=text[match.start() : match.end()],
                normalized=f"{year_value:04d}-04",
                precision="month",
                start=match.start(),
                end=match.end(),
                pattern="estonian-month-only",
            )
        )

    return results


def _estonian_written_calendar_dates(text: str) -> list[DateSpan]:
    """Extract tightly labelled calendar dates written out in Estonian.

    A year-first formula needs both ``aastal`` and ``päeval``. Day-first
    entries allow a month followed directly by a written cardinal year.
    Parenthesised Arabic repetitions win when supplied by the source.
    """

    number_words = {
        "esimesel": 1,
        "teisel": 2,
        "kolmandal": 3,
        "neljandal": 4,
        "viiendal": 5,
        "wiiendal": 5,
        "kuuendal": 6,
        "seitsmendal": 7,
        "kaheksandal": 8,
        "üheksandal": 9,
        "kümnendal": 10,
        "üheteistkümnendal": 11,
        "kaheteistkümnendal": 12,
        "kolmeteistkümnendal": 13,
        "neljateistkümnendal": 14,
        "viieteistkümnendal": 15,
        "wiieteistkümnendal": 15,
        "kuueteistkümnendal": 16,
        "seitsmeteistkümnendal": 17,
        "kaheksateistkümnendal": 18,
        "üheksateistkümnendal": 19,
    }
    tens = {
        "kümne": 10,
        "kahekümne": 20,
        "kolmekümne": 30,
        "neljakümne": 40,
        "viiekümne": 50,
        "wiiekümne": 50,
        "kuuekümne": 60,
        "seitsmekümne": 70,
        "kaheksakümne": 80,
        "üheksakümne": 90,
    }

    def written_ordinal(value: str) -> int | None:
        words = re.findall(rf"[{LATIN}]+", value.casefold())
        if not words:
            return None
        if words[-1] == "mal" and len(words)>1:
            words[-2:] = [words[-2]+"mal"]
        def standardize(word):
            word=word.replace("üleksa","üheksa").replace("kümmn","kümn")
            return re.sub(r"(nda)(?:mal|l|le)?$|ndel$",lambda m: (m[1] or "nda")+"l",word)
        words=[standardize(word) for word in words]
        joined = "".join(words)
        if joined in number_words:
            return number_words[joined]
        if len(words) == 2 and words[0] in tens and words[1] in number_words:
            return tens[words[0]] + number_words[words[1]]
        return None

    def written_year(value: str) -> int | None:
        words = re.findall(rf"[{LATIN}]+", value.casefold())
        if not words:
            return None
        total = 0
        remainder: list[str] = []
        for word in words:
            if word in {"tuhat", "tuhande", "ühetuhat", "ühetuhande", "ükstuhat"}:
                total += 1000
            elif word in {"üheksasada", "üheksasaja"}:
                total += 900
            else:
                remainder.append(word)
        if remainder:
            ordinal = written_ordinal(" ".join(remainder))
            if ordinal is None:
                return None
            total += ordinal
        return total if 1000 <= total <= 2199 else None

    months = {
        "jaanuar": 1,
        "näär": 1,
        "veebruar": 2,
        "weebruar": 2,
        "märts": 3,
        "aprill": 4,
        "mai": 5,
        "juuni": 6,
        "juuli": 7,
        "august": 8,
        "september": 9,
        "septembr": 9,
        "oktoober": 10,
        "oktoobr": 10,
        "november": 11,
        "novembr": 11,
        "nowember": 11,
        "nowembr": 11,
        "detsember": 12,
        "jõulu": 12,
        "joulu": 12,
    }
    month_pattern = "|".join(sorted(months, key=len, reverse=True))
    pattern = re.compile(
        rf"(?<![{LATIN}])"
        rf"(?P<year_words>(?:ühe|üks)?tuh(?:at|ande)(?:(?=[ \t\r\n-])-?{YEAR_GAP}[{LATIN}]+){{1,5}})"
        rf"[ \t]*(?:\((?P<numeric_year>1\d{{3}}|20\d{{2}}|21\d{{2}})\))?"
        rf"[ \t]*\.?[ \t\r\n]+aasta(?:l)?[ \t\r\n]+"
        rf"(?P<month>{month_pattern})[{LATIN}]*[ \t-]+kuu(?:[ \t-]+kuu)?[ \t-]+"
        rf"(?P<day_words>\d{{1,2}}|[{LATIN}]+(?:(?=[ \t\r\n-])-?{YEAR_GAP}[{LATIN}]+){{0,2}})"
        rf"[ \t]*(?:\((?P<numeric_day>0?[1-9]|[12]\d|3[01])\))?"
        rf"[ \t-]+päe(?:v|w)al"
        rf"(?:[ \t]+kell[ \t]+(?:"
        rf"(?P<hour>[01]?\d|2[0-3])(?:[.:](?P<minute>[0-5]\d))?"
        rf"|(?P<hour_word>[{LATIN}]+)[ \t]*"
        rf"(?:\((?P<hour_repeat>[01]?\d|2[0-3])\))?"
        rf")[ \t]*(?P<daypart>õhtul|homm?ikul)?"
        rf"[ \t]*(?:minutit)?)?",
        flags=re.IGNORECASE,
    )
    results: list[DateSpan] = []
    for match in pattern.finditer(text):
        year = (
            int(match["numeric_year"])
            if match["numeric_year"]
            else written_year(match["year_words"])
        )
        day = (
            int(match["numeric_day"])
            if match["numeric_day"]
            else int(match["day_words"]) if match["day_words"].isdigit() else written_ordinal(match["day_words"])
        )
        month_key = match["month"].casefold().replace("w", "v")
        month = months.get(match["month"].casefold()) or months.get(month_key)
        if year is None or day is None or month is None:
            continue
        normalized = _normalized(year, month, day)
        if normalized is None:
            continue
        time_value: str | None = None
        if match["hour"] is not None or match["hour_word"] is not None:
            written_hours = {
                "üks": 1,
                "ühe": 1,
                "kaks": 2,
                "kahe": 2,
                "kolm": 3,
                "kolme": 3,
                "neli": 4,
                "nelja": 4,
                "viis": 5,
                "wiis": 5,
                "viie": 5,
                "kuus": 6,
                "kuue": 6,
                "seitse": 7,
                "seitsme": 7,
                "kaheksa": 8,
                "üheksa": 9,
                "kümme": 10,
                "üksteist": 11,
                "kaksteist": 12,
            }
            hour = (
                int(match["hour_repeat"])
                if match["hour_repeat"] is not None
                else int(match["hour"])
                if match["hour"] is not None
                else written_hours.get((match["hour_word"] or "").casefold(), -1)
            )
            if not 0 <= hour <= 23:
                continue
            daypart = (match["daypart"] or "").casefold()
            if daypart == "õhtul" and 1 <= hour < 12:
                hour += 12
            elif daypart == "hommikul" and hour == 12:
                hour = 0
            time_value = f"{hour:02d}:{int(match['minute'] or 0):02d}"
        results.append(
            DateSpan(
                text=match.group(0),
                normalized=normalized,
                precision="day",
                start=match.start(),
                end=match.end(),
                pattern="estonian-written-calendar",
                time=time_value,
            )
        )

    # Day first: nominative cardinal year after an inflected month.
    cardinal = {stem+"kümmend": n*10 for n,stem in enumerate(
        ("kaks","kolm","neli","viis","kuus","seitse","kaheksa","üheksa"),2)}
    for match in re.finditer(
        rf"\b({'|'.join(number_words)})\s+({month_pattern})[a-zõäöü]*\s+"
        rf"tuhat\s+üheksa(?:sada|da)\s+({'|'.join(cardinal)})(?:\s+(üks|kaks|kolm|neli|[vw]iis|kuus|seitse|kaheksa|üheksa))?\b",
        text,re.I):
        units = ("","üks","kaks","kolm","neli","viis","kuus","seitse","kaheksa","üheksa")
        year = 1900 + cardinal[match[3].casefold()] + units.index((match[4] or "").lower().replace("w","v"))
        normalized = _normalized(year,months[match[2].casefold()],number_words[match[1].casefold()])
        if normalized:
            results.append(DateSpan(text=match[0], normalized=normalized, precision="day",
                                    start=match.start(), end=match.end(), pattern="estonian-written-calendar"))

    quoted_months = {
        1: r"jaanuar|januar|jaan",
        2: r"veebruar|veebr|weebruar|weebr|februar|febr",
        3: r"märts|marts",
        4: r"aprill|april|apr",
        5: r"mai",
        6: r"juuni|juni",
        7: r"juuli|juli",
        8: r"august|aug",
        9: r"september|septembr|septbr|sept",
        10: r"oktoober|oktoobr|oktober|oktobr|oktbr|okt",
        11: r"november|novembr|novem|nov|nobr|nowember|nowembr|nowem|nowbr|nowb|now",
        12: r"detsember|detsembr|dets|tetsebr|tetsb",
    }
    quoted_alternatives = "|".join(
        rf"(?P<quoted_month_{month}>{root})"
        for month, root in quoted_months.items()
    )
    exact_alternatives = "|".join(
        rf"(?P<exact_month_{month}>{root})"
        for month, root in quoted_months.items()
    )

    # Archival forms also put an Arabic year first and separate printed form
    # fields with dashes.  Keep the required ``aasta(l)`` and month/day words:
    # those labels are what distinguish these dates from unrelated OCR table
    # numbers.  The day may precede the month (``1906 aasta \"13\"
    # weebruaril``) or follow a redundant ``kuu`` label.
    year_first_month_day = re.compile(
        rf"(?<!\d)(?P<year>1\d{{3}}|20\d{{2}}|21\d{{2}})"
        rf"[ \t]*\.?[ \t]+aasta(?:l)?[ \t-]+"
        rf"(?:{exact_alternatives})[{LATIN}]*[ \t]*\.?"
        rf"(?:[ \t-]+kuu)?[ \t-]+"
        rf'[\"“”]?[ \t]*(?P<day>0?[1-9]|[12]\d|3[01])'
        rf"(?![ \t]*/)[ \t]*\.?"
        rf"(?:[ \t-]+|[ \t]*\r?\n[ \t]*)päe(?:v|w)al"
        rf"(?![{LATIN}])",
        flags=re.IGNORECASE,
    )
    for match in year_first_month_day.finditer(text):
        month = next(
            month
            for month in quoted_months
            if match[f"exact_month_{month}"] is not None
        )
        span = _make_day_span(
            text,
            match,
            int(match["year"]),
            month,
            int(match["day"]),
            "estonian-labelled-year-month-day",
        )
        if span:
            results.append(span)

    year_first_day_month = re.compile(
        rf"(?<!\d)(?P<year>1\d{{3}}|20\d{{2}}|21\d{{2}})"
        rf"[ \t]*\.?[ \t]+aasta(?:l)?[ \t-]+"
        rf'[\"“”]?[ \t]*(?P<day>0?[1-9]|[12]\d|3[01])'
        rf'[ \t]*\.?[ \t]*[\"“”]?[ \t]+'
        rf"(?:{exact_alternatives})[{LATIN}]*"
        rf"(?![{LATIN}])",
        flags=re.IGNORECASE,
    )
    for match in year_first_day_month.finditer(text):
        month = next(
            month
            for month in quoted_months
            if match[f"exact_month_{month}"] is not None
        )
        span = _make_day_span(
            text,
            match,
            int(match["year"]),
            month,
            int(match["day"]),
            "estonian-labelled-year-day-month",
        )
        if span:
            results.append(span)

    year_first_dual_day = re.compile(
        rf"(?<!\d)(?P<year>17\d{{2}}|18\d{{2}}|19(?:0\d|1[0-8]))"
        rf"[ \t]*\.?[ \t]+aasta(?:l)?[ \t-]+"
        rf"(?:{exact_alternatives})[{LATIN}]*[ \t]*\.?"
        rf"(?:[ \t-]+kuu)?[ \t-]+"
        rf"(?P<old_day>0?[1-9]|[12]\d|3[01])[ \t]*/[ \t]*"
        rf"(?P<new_day>0?[1-9]|[12]\d|3[01])"
        rf"[ \t]*\.?[ \t-]+päe(?:v|w)al(?![{LATIN}])",
        flags=re.IGNORECASE,
    )
    for match in year_first_dual_day.finditer(text):
        month = next(
            month
            for month in quoted_months
            if match[f"exact_month_{month}"] is not None
        )
        year = int(match["year"])
        old_normalized = _normalized(year, month, int(match["old_day"]))
        new_normalized = _normalized(year, month, int(match["new_day"]))
        if old_normalized is None or new_normalized is None:
            continue
        old_date = date.fromisoformat(old_normalized)
        new_date = date.fromisoformat(new_normalized)
        expected_offset = year // 100 - year // 400 - 2
        if (new_date - old_date).days != expected_offset:
            continue
        results.append(
            DateSpan(
                text=match.group(0),
                normalized=new_normalized,
                precision="day",
                start=match.start(),
                end=match.end(),
                pattern="estonian-dual-calendar",
                alternatives=(old_normalized, new_normalized),
                calendar="dual_old_new",
            )
        )

    # A printed full stop is a strong token boundary even when OCR removes
    # the following space (``25 aug.1911 a.``).  Requiring that stop avoids
    # accepting arbitrary month-prefix-plus-number strings.
    compact_day_month_year = re.compile(
        rf'(?<!\d)(?:[\"“”][ \t]*)?(?P<day>0?[1-9]|[12]\d|3[01])'
        rf'[ \t]*\.?[ \t]*[\"“”]?[ \t]+'
        rf"(?:{exact_alternatives})[{LATIN}]*[ \t]*\."
        rf"(?P<year>1\d{{3}}|20\d{{2}}|21\d{{2}})"
        rf"(?:[ \t]*\.?[ \t]*a[ \t]*\.)?",
        flags=re.IGNORECASE,
    )
    for match in compact_day_month_year.finditer(text):
        month = next(
            month
            for month in quoted_months
            if match[f"exact_month_{month}"] is not None
        )
        span = _make_day_span(
            text,
            match,
            int(match["year"]),
            month,
            int(match["day"]),
            "estonian-compact-named-date",
        )
        if span:
            results.append(span)
    quoted_day = re.compile(
        r'["“”][ \t]*(?P<day>0?[1-9]|[12]\d|3[01])'
        r'[ \t]*\.?[ \t]*["“”][ \t]+'
        rf'(?:{quoted_alternatives})[{LATIN}]*[ \t]+'
        r'(?P<year>1\d{3}|20\d{2}|21\d{2})'
        r'(?:[ \t]*\.?[ \t]*a[ \t]*\.)?',
        flags=re.IGNORECASE,
    )
    for match in quoted_day.finditer(text):
        month = next(
            month
            for month in quoted_months
            if match[f"quoted_month_{month}"] is not None
        )
        normalized = _normalized(int(match["year"]), month, int(match["day"]))
        if normalized:
            results.append(
                DateSpan(
                    text=match.group(0),
                    normalized=normalized,
                    precision="day",
                    start=match.start(),
                    end=match.end(),
                    pattern="estonian-quoted-day",
                )
            )

    # In Russian-Imperial records a slash-separated pair can give the Julian
    # (Old Style) day first and Gregorian (New Style) day second. Accept this
    # only when the difference exactly matches the calendar offset for that
    # year; an arbitrary slash must never silently discard one date.
    dual_calendar = re.compile(
        rf"(?<!\d)(?P<old_day>0?[1-9]|[12]\d|3[01])[ \t]*/[ \t]*"
        rf"(?P<new_day>0?[1-9]|[12]\d|3[01])[ \t]+"
        rf"(?:{exact_alternatives})[{LATIN}]*[ \t]*\.?[ \t]+"
        rf"(?P<year>17\d{{2}}|18\d{{2}}|19(?:0\d|1[0-8]))"
        rf"(?:[ \t]*\.?[ \t]*a[ \t]*\.)?",
        flags=re.IGNORECASE,
    )
    for match in dual_calendar.finditer(text):
        month = next(
            month
            for month in quoted_months
            if match[f"exact_month_{month}"] is not None
        )
        year = int(match["year"])
        old_day = int(match["old_day"])
        new_day = int(match["new_day"])
        old_normalized = _normalized(year, month, old_day)
        new_normalized = _normalized(year, month, new_day)
        if old_normalized is None or new_normalized is None:
            continue
        old_date = date.fromisoformat(old_normalized)
        new_date = date.fromisoformat(new_normalized)
        expected_offset = year // 100 - year // 400 - 2
        if (new_date - old_date).days != expected_offset:
            continue
        results.append(
            DateSpan(
                text=match.group(0),
                normalized=new_normalized,
                precision="day",
                start=match.start(),
                end=match.end(),
                pattern="estonian-dual-calendar",
                alternatives=(old_normalized, new_normalized),
                calendar="dual_old_new",
            )
        )

    # A month and explicit year are useful even when the source has no day.
    month_year = re.compile(
        rf"(?<![{LATIN}])(?:{exact_alternatives})(?:i|il|is|ist|st|ni|s)?(?:[ \t]*\.[ \t]*|[ \t]+)"
        rf"(?P<year>1\d{{3}}|20\d{{2}}|21\d{{2}})"
        rf"(?:[ \t]*\.?[ \t]*a[ \t]*\.)?",
        flags=re.IGNORECASE,
    )
    for match in month_year.finditer(text):
        month = next(
            month
            for month in quoted_months
            if match[f"exact_month_{month}"] is not None
        )
        results.append(
            DateSpan(
                text=match.group(0),
                normalized=f"{int(match['year']):04d}-{month:02d}",
                precision="month",
                start=match.start(),
                end=match.end(),
                pattern="estonian-month-year",
            )
        )

    # Duration endpoints can be stated as the end of a named month.
    month_end = re.compile(
        rf"(?<!\d)(?P<year>1\d{{3}}|20\d{{2}}|21\d{{2}})"
        rf"[ \t]*\.?[ \t]*a[ \t]*\.[ \t]+"
        rf"(?:{exact_alternatives})[{LATIN}]*kuu[ \t]+lõpuni",
        flags=re.IGNORECASE,
    )
    for match in month_end.finditer(text):
        month = next(
            month
            for month in quoted_months
            if match[f"exact_month_{month}"] is not None
        )
        results.append(
            DateSpan(
                text=match.group(0),
                normalized=f"{int(match['year']):04d}-{month:02d}",
                precision="month",
                start=match.start(),
                end=match.end(),
                pattern="estonian-month-end",
            )
        )

    # Ordinary numeric days sometimes carry a full stop after both the month
    # and year. The generic named-date grammar intentionally stops at the
    # month, so recognise the longer, four-digit form here and let overlap
    # resolution prefer it.
    punctuated_exact = re.compile(
        rf"(?<!\d)(?P<day>0?[1-9]|[12]\d|3[01])[ \t]*\.[ \t]*"
        rf"(?:{exact_alternatives})[{LATIN}]*[ \t]*\.?[ \t]*"
        rf"(?P<year>1\d{{3}}|20\d{{2}}|21\d{{2}})[ \t]*\."
        rf"(?:[ \t]*a[ \t]*\.)?",
        flags=re.IGNORECASE,
    )
    for match in punctuated_exact.finditer(text):
        month = next(
            month
            for month in quoted_months
            if match[f"exact_month_{month}"] is not None
        )
        normalized = _normalized(int(match["year"]), month, int(match["day"]))
        if normalized:
            results.append(
                DateSpan(
                    text=match.group(0),
                    normalized=normalized,
                    precision="day",
                    start=match.start(),
                    end=match.end(),
                    pattern="estonian-punctuated-exact",
                )
            )
    return results


def _year_dates(text: str, language: str) -> list[DateSpan]:
    results: list[DateSpan] = []
    if language == "fi":
        seasons = {
            r'kevät|kevään|keväällä|keväästä|kevääseen|kevääksi|keväältä': (3,5),
            r'kesä|kesän|kesällä|kesästä|kesään|kesäksi|kesältä': (6,8),
            r'syksy|syksyn|syksyllä|syksystä|syksyyn|syksyksi': (9,11),
            r'syystalvi|syystalven|syystalvella|syystalvesta|syystalveen': (10,12),
        }
        for root, (first, last) in seasons.items():
            for match in re.finditer(rf'(?<!\w)(?:(?:myöhään|varhain)[ \t]+)?(?:{root})'
                                     rf',?(?=\s){YEAR_GAP}(?:vuonna[ \t]+)?(?P<year>{YEAR_NUMBER})(?!\w)', text, re.I):
                results.append(DateSpan(match[0], f'{match["year"]}-{first:02}', 'month', match.start(), match.end(),
                    'finnish-season', range_end=f'{match["year"]}-{last:02}',
                    temporal_note='Approximate season bounds; the source does not state exact dates.'))
        for match in re.finditer(rf'\b(?:talvi|talvella|talven),?(?=\s){YEAR_GAP}(?:vuonna[ \t]+)?'
                                 rf'(?P<year>{YEAR_NUMBER})(?!\w)',text,re.I):
            results.append(DateSpan(match[0],match['year'],'year',match.start(),match.end(),'finnish-winter',
                                    temporal_note='Winter is stated; its months may span adjacent calendar years.'))
        for match in re.finditer(rf'\b(?:vuosi[ \t]*\.|v\.){YEAR_GAP}(?P<year>{YEAR_NUMBER})(?!\w)',text,re.I):
            results.append(DateSpan(match[0],match['year'],'year',match.start(),match.end(),'labelled-year'))
        for match in re.finditer(r'(?<!\w)(?P<year>1\d{2}0|20\d0|21\d0)[-–]luvu'
                                 rf'(?:(?:lla|lta|lle|ssa|sta)\b|n\b{YEAR_GAP}'
                                 r'(?P<part>alkupuolella|loppupuolella|alussa|lopussa|puolivälissä)\b)',text,re.I):
            year=int(match['year'])
            lo,hi=_decade_part(match['part'])
            results.append(DateSpan(match[0],str(year+lo),'year',match.start(),match.end(),
                                    'decade',range_end=str(year+hi)))
        for match in re.finditer(r'(?iu)\b(?:alusta|alussa)\s+vuotta\s+(?P<first>1\d{3}|20\d{2})\s+syksyyn\s+(?P<last>1\d{3}|20\d{2})\b', text):
            if int(match['last']) >= int(match['first']):
                results.append(DateSpan(match[0], f'{match["first"]}-01', 'month', match.start(), match.end(),
                    'finnish-year-season-range', range_end=f'{match["last"]}-11',
                    temporal_note='From the beginning of the year until autumn; month bounds are approximate.'))
        for month, root in MONTH_ROOTS["fi"]:
            month_pattern = rf"(?<!\w)(?:{root})[{LATIN}]*\.?(?:\s+(?P<part>alussa|alkupuolella|puolivälissä|lopussa|lopulla|loppupuolella))?\s+(?P<year>1\d{{3}}|20\d{{2}}|21\d{{2}})(?!\d)"
            for match in re.finditer(month_pattern, text, re.I):
                # Qualifiers are imprecise; do not invent a particular day.
                results.append(DateSpan(match[0], f"{match['year']}-{month:02d}", "month",
                    match.start(), match.end(), "qualified-month" if match['part'] else "named-month-year",
                    temporal_note=f"Month qualifier in source: {match['part']}" if match['part'] else ""))
    if language == "ru":
        decade = r'(?:1\d{2}|20\d|21\d)0'
        for match in re.finditer(rf"(?<!\w)(?:(?P<first>{decade})(?:[-–]х)?[ \t]*[–—-][ \t]*)?"
                                 rf"(?P<last>{decade})[-–]?х\s+год(?:ов|ах)\b", text, re.I):
            first,last = int(match['first'] or match['last']),int(match['last'])
            if first <= last:
                results.append(DateSpan(match[0], str(first), 'year', match.start(), match.end(),
                                        'decade-range' if match['first'] else 'decade', range_end=str(last+9)))
        for match in re.finditer(rf"(?<!\w)с[ \t]+(?P<first>{YEAR_NUMBER})(?:[-–]го)?[ \t]+"
                                 rf"(?:по|до)[ \t]+(?P<last>{YEAR_NUMBER})(?:[-–](?:го|й))?"
                                 rf"[ \t]+{YEAR_WORD['ru']}(?!\w)", text, re.I):
            if match['first'] <= match['last']:
                results.append(DateSpan(match[0], match['first'], 'year', match.start(), match.end(),
                                        'labelled-year-duration', range_end=match['last']))
        for month, root in MONTH_ROOTS["ru"]:
            month_pattern = rf"(?<!\w)(?:(?P<part>начал[оеа]|середин[аеы]|кон(?:ец|це|ца))\s+)?(?:{root})[а-яё]*\s+(?P<year>1\d{{3}}|20\d{{2}}|21\d{{2}})(?:\s+год[ау]?)?\b"
            for match in re.finditer(month_pattern, text, re.I):
                # A full day/month/year span wins over this contained partial.
                results.append(DateSpan(match[0], f"{match['year']}-{month:02}", "month", match.start(), match.end(),
                                        "qualified-month" if match["part"] else "named-month-year"))
    if language == "et":
        results.extend(_estonian_centuries(text))
        for match in re.finditer(
            r"\b(?:sünd(?:inud|is)?\.?|kuni[ \t]+(?:oma[ \t]+)?surmani)[ \t]+(?P<year>1\d{3}|20\d{2}|21\d{2})(?!\w)",
            text, re.I,
        ):
            start, end = match.span("year")
            results.append(DateSpan(text[start:end], match["year"], "year", start, end, "cued-year"))
        for match in re.finditer(
            r"(?<!\w)(?P<year>1\d{2}0|20\d0|21\d0)"
            r"(?:[-–]?nd(?:atel|atest|ad|ate)(?:[ \t]+aasta(?:tel|test|te))?|\.[ \t]*aasta(?:tel|teni|te))\b"
            r"(?:[ \t]+(?P<part>algu\w*|lõp(?:p|u\w*|us)|kesk(?:e|paig)\w*))?",
            text, re.I,
        ):
            base = int(match["year"])
            low, high = _decade_part(match['part'])
            results.append(DateSpan(match[0], str(base+low), "year", match.start(), match.end(),
                                    "decade", range_end=str(base+high)))
    # Equal-sized Estonian decade matches must retain their range endpoint.
    return results + labelled_years(text, language)


def _decade_part(value):
    part=(value or '').casefold()
    if part.startswith(('algu','al')):
        return 0,4
    if part.startswith(('lõp','lop')):
        return 6,9
    if part.startswith(('kesk','puoli')):
        return 4,6
    return 0,9


_ROMAN_CENTURIES = {prefix + suffix: decade + unit
                    for prefix, decade in (("", 0), ("X", 10), ("XX", 20))
                    for unit, suffix in enumerate(("", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX"))
                    if 1 <= decade + unit <= 22}
_CENTURY_NUMBER = r"(?:[1-9]|1\d|2[0-2])\.|(?-i:[IVX]{1,5})\.?"
_CENTURY = re.compile(
    rf"(?<![\w.-])(?P<first>{_CENTURY_NUMBER})"
    rf"(?:\s*[–—-]\s*(?P<last>{_CENTURY_NUMBER}))?"
    r"\s+sajand(?:i(?:l|s|sse|st|le|ni|ks|ga|te(?:l|st)?)?)?\b"
    r"(?:[ \t]+(?P<qualifier>alg(?:ul|uses|usest)|keskel|lõp(?:ul|us|ust)|(?:esimese|teise)(?:st|l)?\s+poole(?:st|l)?)\b)?",
    re.I,
)


def _estonian_centuries(text: str) -> list[DateSpan]:
    def number(token):
        token = token.rstrip('.')
        return int(token) if token.isdigit() else _ROMAN_CENTURIES.get(token)

    spans = []
    for match in _CENTURY.finditer(text):
        first, last = number(match['first']), number(match['last'] or match['first'])
        if not first or not last:
            continue
        if first > last or re.match(r"[ \t]+(?:e\.?[ \t]*(?:Kr\b|m\.?[ \t]*a\b)|BCE\b|BC\b)",
                                    text[match.end():match.end()+20], re.I):
            continue
        qualifier = match['qualifier']
        note = ("Century bounds only; the source's qualifier does not specify a year."
                if qualifier else "Century bounds; the source does not specify an exact year.")
        low, high = (first-1)*100+1, last*100
        if first == last and qualifier:
            if qualifier.casefold().startswith("teise"):
                low += 50
            elif qualifier.casefold().startswith("esimese"):
                high -= 50
        spans.append(DateSpan(match[0], f'{low:04d}', 'year', match.start(), match.end(),
                              'century', range_end=f'{high:04d}', temporal_note=note))
    return spans


def _merge_dash_date_ranges(text: str, dates: list[DateSpan]) -> list[DateSpan]:
    """Join adjacent explicit endpoints; retain each endpoint's own precision."""
    candidates = list(dates)
    # A bare four-digit ending year is justified by the preceding date and
    # dash, not by a global rule treating every four-digit number as a year.
    for item in dates:
        if item.range_end or item.normalized.startswith("--"):
            continue
        tail = re.match(r"[ \t]*[–—-][ \t]*(1\d{3}|20\d{2}|21\d{2})(?![\w./-])", text[item.end:])
        if tail:
            start, end = item.end + tail.start(1), item.end + tail.end(1)
            if not any(d.start <= start < d.end for d in candidates):
                candidates.append(DateSpan(text[start:end], tail[1], "year", start, end, "range-year"))
    ordered = sorted(candidates, key=lambda d: (d.start, d.end))
    result = []
    index = 0
    while index < len(ordered):
        first = ordered[index]
        second = ordered[index+1] if index+1 < len(ordered) else None
        if (second and not first.range_end and not second.range_end
            and re.fullmatch(r"[ \t]*[–—-][ \t]*", text[first.end:second.start])
            and not first.normalized.startswith("--") and not second.normalized.startswith("--")
            and first.normalized[:4] <= second.normalized[:4]
            and (first.normalized[:4] != second.normalized[:4] or first.normalized <= second.normalized)):
            result.append(DateSpan(text[first.start:second.end], first.normalized, first.precision,
                                   first.start, second.end, "dash-date-duration", time=first.time,
                                   range_end=second.normalized, calendar=first.calendar))
            index += 2
        else:
            result.append(first)
            index += 1
    return result


_ET_YEAR_PREFIX_FIELDS=rf"(?:{ESTONIAN_YEAR_WORD}(?!\w)|a[ \t]*\.|a(?!\w))[, ]*{YEAR_GAP}"
_ET_YEAR_FIRST_PREFIX=re.compile(rf"{YEAR_NUMBER}{YEAR_SEPARATOR}{_ET_YEAR_PREFIX_FIELDS}",re.I)


def _estonian_year_first_partial_dates(text: str, digits: DigitIndex) -> list[DateSpan]:
    """Extract archival year-first months and bounded seasonal durations."""

    results: list[DateSpan] = []
    year_prefix = (
        rf"(?<!\d)(?P<year>1\d{{3}}|20\d{{2}}|21\d{{2}}){YEAR_SEPARATOR}"
        rf"{_ET_YEAR_PREFIX_FIELDS}"
    )
    for month, root in MONTH_ROOTS["et"]:
        month_field=rf"{_estonian_month_word(month, root)}(?:-?{YEAR_GAP}kuu(?:l|s|st|ni)?\b)?"
        part=rf"(?P<part>alg(?:ul|uses|usest)|kesk(?:el|päi[vw]il)|l[õö]p(?:ul|us|ust|uni)|viimaseil{YEAR_GAP}päi[vw]il)"
        pattern = re.compile(
            rf"{year_prefix}{month_field}(?:(?=\s){YEAR_GAP}{part}\b)?",
            flags=re.IGNORECASE,
        )
        for match in digits.finditer(pattern):
            results.append(
                DateSpan(
                    text=match.group(0),
                    normalized=f"{int(match['year']):04d}-{month:02d}",
                    precision="month",
                    start=match.start(),
                    end=match.end(),
                    pattern="estonian-year-first-month",
                    temporal_note=f"Part of month: {match['part']}; exact days not stated." if match['part'] else "",
                )
            )
        for expression in (
            rf"(?<!\w)(?P<year>{YEAR_NUMBER})\.?{YEAR_GAP}{_estonian_month_word(month,root)}(?=\s){YEAR_GAP}kuu(?:l|s|st|ni)\b",
            rf"(?<!\w){month_field}(?=\s){YEAR_GAP}\((?P<year>{YEAR_NUMBER})\)",
        ):
            for match in re.finditer(expression,text,re.I):
                results.append(DateSpan(match[0],f"{match['year']}-{month:02d}",'month',*match.span(),'estonian-labelled-month'))

    spring = re.compile(
        rf"{year_prefix}(?P<season>keva(?:-?{YEAR_GAP})d|sügis|suve)[{LATIN}]*(?!\w)", flags=re.IGNORECASE
    )
    for match in digits.finditer(spring):
        year = int(match["year"])
        season = match['season'].casefold()
        first, last = (3, 5) if season.startswith('keva') else (9, 11) if season.startswith('sügis') else (6, 8)
        results.append(
            DateSpan(
                text=match.group(0),
                normalized=f"{year:04d}-{first:02d}",
                precision="month",
                start=match.start(),
                end=match.end(),
                pattern="estonian-season-duration",
                range_end=f"{year + (first > last):04d}-{last:02d}",
                temporal_note="Approximate northern-hemisphere season, not exact stated endpoints.",
            )
        )
    for match in re.finditer(rf"{year_prefix}(?P<part>alg(?:ul|us(?:es|t)?)|l[õö]p(?:p|u(?:l|s|-?{YEAR_GAP}ni))|k[ea]skpaiku)\b", text, re.I):
        if re.search(r"(?i)\baastate\b",match[0]):
            continue  # The decade grammar retains the range.
        year = match['year']
        # Year parts are approximate, not assertions of exact month bounds.
        results.append(DateSpan(match[0], year, 'year', match.start(), match.end(), 'estonian-approximate-year-part', temporal_note=f"Approximate part of year: {match['part']}; exact bounds not stated."))
    return results


def _estonian_month_word(month: int, root: str) -> str:
    suffix = (r'(?:l|s|st|ni|ks|le|lt|ga|kuu(?:s|st|ni|l)?)?' if month == 5 else
              r'(?:i(?:l|s|st|t|ni|ks|le|lt|ga)?|l|s|st|t|it|is|ni|ks|le|lt|ga|i?kuu(?:s|st|ni|l)?)?')
    return rf'(?:{root}){suffix}(?!\w)'


def _estonian_month_periods(text: str) -> list[DateSpan]:
    """Month endpoints and labelled quarters, without guessing missing days."""
    results = []
    for month, root in MONTH_ROOTS['et']:
        modern = rf"(?:{root})(?:is|it)?(?!\w)" if month==2 else r"(?!)"
        for match in re.finditer(rf'(?<!\w)(?:{_estonian_month_word(month, root)}|{modern})\.?(?:[ \t]+kuu(?:s|st|ni|l)?)?'
                                rf'(?:[ \t]+(?P<part>alguses|algul|lõpus|lõpul|keskel))?'
                                rf'{YEAR_GAP}(?P<year>{YEAR_NUMBER})(?!\w)', text, re.I):
            if re.search(rf"{YEAR_NUMBER}{YEAR_SEPARATOR}{YEAR_WORD['et']}[, ]*{YEAR_GAP}$",
                         text[max(0,match.start()-40):match.start()],re.I):
                continue  # This is the end of a year-first endpoint, not the next year's month.
            # Do not downgrade a visibly day-bearing stamp to a month by
            # bridging its next line when the full-date grammar rejected it.
            if '\n' in match[0] and re.search(r'(?<!\d)\d{1,2}["”’\']?\.?[ \t]+$',text[max(0,match.start()-18):match.start()]):
                continue
            results.append(DateSpan(match[0], f'{match["year"]}-{month:02d}', 'month',
                match.start(), match.end(), 'estonian-month-year',
                temporal_note=f"Part of month: {match['part']}; exact days not stated." if match['part'] else ""))
    for match in re.finditer(rf'(?<!\w)(?P<year>{YEAR_NUMBER}){YEAR_SEPARATOR}'
        rf'(?:{ESTONIAN_YEAR_WORD}|a\.?)(?!\w){YEAR_GAP}(?P<quarter>IV|III|II|I|[1-4])\.?'
        rf'{YEAR_GAP}kvartal[{LATIN}]*(?!\w)', text, re.I):
        q = {'I':1,'II':2,'III':3,'IV':4}.get(match['quarter'].upper())
        q = q or int(match['quarter'])
        first = q*3-2
        results.append(DateSpan(match[0], f'{match["year"]}-{first:02d}', 'month',
            match.start(), match.end(), 'estonian-quarter', range_end=f'{match["year"]}-{q*3:02d}',
            temporal_note=f'Calendar quarter Q{q}; no particular day is stated.'))
    return results


def _attach_numeric_clock_times(text: str, dates: list[DateSpan]) -> list[DateSpan]:
    """Colon-delimited timestamps are language independent; bare hours are not."""
    results = []
    for item in dates:
        match = re.match(r'[ \t]+(?P<hour>[01]\d|2[0-3]):(?P<minute>[0-5]\d)(?::(?P<second>[0-5]\d))?(?![\d:])', text[item.end:item.end+40])
        if match and item.precision == 'day' and not item.time and not item.range_end:
            end = item.end+match.end()
            clock=f'{match["hour"]}:{match["minute"]}'+(f':{match["second"]}' if match['second'] else '')
            item = replace(item, text=text[item.start:end], end=end, time=clock)
        results.append(item)
    return results


_RU_CLOCK = re.compile(
    r"[ \t]+в[ \t]+(?P<hour>[01]?\d|2[0-3])(?:[.:](?P<minute>[0-5]\d))?"
    r"(?:[ \t]+(?P<part>утра|дня|вечера|ночи)\b)?(?![\d:]|\.\d)", re.I
)


def _attach_russian_clock_times(text, dates):
    results = []
    for item in dates:
        match = _RU_CLOCK.match(text, item.end, min(len(text), item.end+50))
        if match and item.precision == 'day' and not item.range_end and not item.time and (match['minute'] or match['part']):
            hour = int(match['hour'])
            part = (match['part'] or '').casefold()
            if part in {'дня','вечера'} and 1 <= hour < 12:
                hour += 12
            elif part in {'ночи','утра'} and hour == 12:
                hour = 0
            item = replace(item, end=match.end(), text=text[item.start:match.end()],
                           time=f"{hour:02d}:{int(match['minute'] or 0):02d}")
        results.append(item)
    return results


_ORDINAL_DAY = r"(?:[12]\d|3[01]|0?[1-9])(?!\d)"
_SHARED_DAY_LIST = re.compile(
    rf"(?<![\w./-])(?P<days>(?:{_ORDINAL_DAY}\.[ \t]*,{YEAR_GAP}){{0,20}}"
    rf"{_ORDINAL_DAY}(?:\.?[ \t]*,?{YEAR_GAP}(?:ja|või)|\.[ \t]*,){YEAR_GAP})\Z", re.I
)
_YEAR_HEADING = re.compile(rf"^[ \t]*(?P<year>{YEAR_NUMBER})\.?[ \t]*\r?\n(?:[ \t]*\r?\n){{0,2}}[ \t]*\Z", re.M)


def _estonian_adjacent_date_context(text: str, dates: list[DateSpan]) -> list[DateSpan]:
    """Resolve shared months and isolated year headings without copying spans."""
    result: list[DateSpan] = []
    anchor=None
    for item in dates:
        if (anchor and item.normalized.startswith("--") and re.search(r"s\s*\.\s*a\.?$",item.text,re.I)):
            gap=text[anchor.end:item.start] if item.start-anchor.end<=500 else "\n\n"
            if not re.search(r"\r?\n[ \t]*\r?\n",gap):
                year=int(anchor.normalized[:4])
                lo=_normalized(year,int(item.normalized[2:4]),int(item.normalized[-2:]))
                hi=(_normalized(year,int(item.range_end[2:4]),int(item.range_end[-2:]))
                    if item.range_end and item.range_end.startswith("--") else item.range_end)
                if lo and (not item.range_end or hi):
                    item=replace(item,normalized=lo,range_end=hi,
                                 temporal_note="Same year as the preceding dated mention in this paragraph.")
        if re.fullmatch(r"[12]\d{3}(?:-\d\d){0,2}",item.normalized) and not item.range_end:
            anchor=item
        previous_end = result[-1].end if result else 0
        if (item.precision == "day" and not item.range_end and not item.calendar
                and re.match(r"\d{1,2}(?!\d)", item.text)
                and re.fullmatch(r"(?:\d{4}-|--)\d{2}-\d{2}", item.normalized)):
            year, month, day = item.normalized.rsplit('-', 2)
            year = '' if year == '-' else year
            # Only a freestanding heading, not a trailing year from prose or
            # from a date above this one, licenses a year across a blank line.
            if not year and (heading := _YEAR_HEADING.search(text, max(previous_end, item.start-50), item.start)):
                if normalized := _normalized(int(heading['year']), int(month), int(day)):
                    year = heading['year']
                    item = replace(item, start=heading.start('year'), text=text[heading.start('year'):item.end],
                                   normalized=normalized, pattern='year-heading-named-day')
            elif days := _SHARED_DAY_LIST.search(text, max(previous_end, item.start-200), item.start):
                shared = []
                for number in re.finditer(rf"({_ORDINAL_DAY})\.?", days['days']):
                    normalized = _normalized(int(year) if year else None, int(month), int(number[1]))
                    if not normalized:
                        shared = []
                        break
                    start, end = days.start('days')+number.start(), days.start('days')+number.end()
                    alternative = bool(re.search(r"\bvõi\b", days[0], re.I))
                    note = ("Alternative days; the source does not assert both." if alternative else
                            "Month and any stated year are shared with the last day in the list.")
                    shared.append(DateSpan(text[start:end], normalized, 'day', start, end, 'shared-month-day-list',
                                           temporal_note=note))
                if shared and alternative:
                    item = replace(item, temporal_note=note)
                result.extend(shared)
        result.append(item)
    return result


_ET_MONTH_FORMS = tuple((month,re.compile(
                        rf"(?:{_estonian_month_word(month, root)}|{_named_month_word(month,root,'et',LATIN)})",re.I))
                        for month,root in MONTH_ROOTS['et'])
_ET_MONTH = "(?:"+"|".join(pattern.pattern for _,pattern in _ET_MONTH_FORMS)+")"


def _estonian_labelled_split_day(text):
    pattern = re.compile(
        rf"(?<!\w)(?P<year>{YEAR_NUMBER})\.?{YEAR_GAP}(?:a\.|aasta(?:l)?)"
        rf"{YEAR_GAP}(?P<month>{_ET_MONTH}){YEAR_GAP}(?:kuu{YEAR_GAP})?"
        rf"(?P<day>{_ORDINAL_DAY})\.?{YEAR_GAP}päe[vw](?:al|ani|aks|ast)(?!\w)", re.I)
    for match in pattern.finditer(text):
        month=next(n for n, form in _ET_MONTH_FORMS if form.fullmatch(match["month"]))
        if span:=_make_day_span(text,match,int(match["year"]),month,int(match["day"]),"estonian-labelled-split-day"):
            yield span


def _estonian_month_table(text, dates):
    pattern=re.compile(rf"(?m)^[ \t]*(?P<month>{_ET_MONTH})[ \t]*\r?\n"
                       r"[ \t]*[^\W\d_][^\n\d]{0,40}[ \t]+\d+(?:[ \t]+\d+){3,}[ \t]*(?=$|\r?\n)",re.I)
    matches=list(pattern.finditer(text))
    if not matches:
        return dates
    table=SpanIndex(matches,start=lambda m:m.start(),end=lambda m:m.end())
    retained=[span for span in dates if not (span.normalized.startswith("--") and table.any_overlap(span.start,span.end))]
    for match in matches:
        month=next(n for n,form in _ET_MONTH_FORMS if form.fullmatch(match["month"]))
        retained.append(DateSpan(match["month"],f"--{month:02d}","month",*match.span("month"),"estonian-month-table"))
    return sorted(retained,key=lambda span:span.start)


def _estonian_calendar_context(text: str, dates: list[DateSpan]) -> list[DateSpan]:
    """Resolve locally witnessed elisions without highlighting intervening prose."""
    out=[]
    skipped=set()
    anchor=None
    year_anchor=None
    chronology_until=0
    for i,item in enumerate(dates):
        if i in skipped:
            continue
        look=text[item.end:item.end+85]
        if item.pattern=="estonian-season-duration" and item.range_end:
            recurring=re.match(r"(?i)[ \t]+(?P<half>esimese|teise)[ \t]+poole[ \t]+igal[ \t]+"
                               r"(?P<weekday>esmaspäeval|teisipäeval|kolmapäeval|neljapäeval|reedel|laupäeval|pühapäeval)\b",look)
            if recurring:
                # The season is already approximate; a half-season does not
                # license either an exact start day or a list of dates.
                end=item.end+recurring.end()
                if i+1<len(dates) and dates[i+1].pattern=="estonian-weekday" and dates[i+1].end<=end:
                    skipped.add(i+1)
                item=replace(item,text=text[item.start:end],end=end,
                             temporal_note=f"Recurring weekday: {recurring['weekday']}; {recurring['half']} poole (approximate season).")
        is_explicit=bool(re.fullmatch(r"[12]\d{3}-\d\d-\d\d",item.normalized))
        if (item.precision=="year" and not item.range_end and re.fullmatch(r"[12]\d{3}",item.normalized)
                and re.search(r"(?i)\baasta\w*\b|\ba\.?(?!\w)",item.text)):
            year_anchor=item
        if item.precision=="day" and item.normalized.startswith("--"):
            explicit_same=re.match(r"(?i)[ \t]+samal[ \t]+aastal\b",look)
            meeting=re.match(rf"(?i)[ \t]+(?:nõukogu[ \t]+)?(?:koosolekul|istungil)[ \t]+(?P<year>{YEAR_NUMBER})(?:\.[ \t]*aastal)?\b",look)
            inferred=None
            next_date=dates[i+1] if i+1<len(dates) else None
            if explicit_same and anchor and item.start-anchor.end<=2500:
                inferred=anchor.normalized[:4]
                item=replace(item,end=item.end+explicit_same.end(),text=text[item.start:item.end+explicit_same.end()])
            elif explicit_same:
                item=replace(item,end=item.end+explicit_same.end(),text=text[item.start:item.end+explicit_same.end()],
                             temporal_note="Same year stated, but no unambiguous preceding year is present.")
            elif meeting:
                inferred=meeting["year"]
                year_bounds=(item.end+meeting.start("year"),item.end+meeting.end())
                if i+1<len(dates) and dates[i+1].start==year_bounds[0] and dates[i+1].normalized==inferred:
                    skipped.add(i+1)
                item=replace(item,components=((item.start,item.end),year_bounds),end=year_bounds[1],
                             text=text[item.start:year_bounds[1]])
            elif (next_date and re.fullmatch(r"[12]\d{3}-\d\d-\d\d",next_date.normalized)
                  and re.fullmatch(r"[ \t]*/[ \t]*",text[item.end:next_date.start])):
                inferred=next_date.normalized[:4]
            elif (anchor and item.start<chronology_until
                  and item.normalized[2:4]==anchor.normalized[5:7]
                  and int(item.normalized[-2:])>=int(anchor.normalized[-2:])):
                inferred=anchor.normalized[:4]
            elif (year_anchor and item.start-year_anchor.end<=180
                  and not re.search(r"\n[\r \t]*\n|\b[12]\d{3}\b",text[year_anchor.end:item.start])):
                witnessed_year=year_anchor.normalized
                previous=text[max(year_anchor.end,item.start-35):item.start]
                weekday=next((number for root,number in _ET_WEEKDAY_ROOTS.items()
                              if re.search(rf"\b{root}\w*[, \t]*$",previous,re.I)),None)
                try:
                    check=date(int(witnessed_year),int(item.normalized[2:4]),int(item.normalized[-2:]))
                    if weekday is None or check.weekday()==weekday:
                        inferred=witnessed_year
                except ValueError:
                    pass
            if inferred and (value:=_normalized(int(inferred),int(item.normalized[2:4]),int(item.normalized[-2:]))):
                item=replace(item,normalized=value,temporal_note="Year inferred from nearby source context.")
        if item.precision=="day" and re.fullmatch(r"[12]\d{3}-\d\d-\d\d",item.normalized):
            if is_explicit:
                anchor=item
                year_anchor=None
                # Infer across paragraphs only for a local run of at least
                # two subsequent days in the anchor's month. Other dated
                # passages elsewhere in the document do not break this run.
                shared=0
                chronology_until=0
                for later in dates[i+1:i+14]:
                    if later.start-item.end>5500 or not later.normalized.startswith("--"+item.normalized[5:7]+"-"):
                        break
                    if later.precision=="day" and int(later.normalized[-2:])>=int(item.normalized[-2:]):
                        shared+=1
                        chronology_until=later.end
                if shared<2:
                    chronology_until=0
            lead=re.search(rf"(?<![\w/])(?P<year>{YEAR_NUMBER})[ \t]*[–—-][ \t]*$",text[max(0,item.start-18):item.start])
            if lead and lead["year"]<=item.normalized[:4]:
                start=item.start-18+lead.start() if item.start>=18 else lead.start()
                item=replace(item,start=start,text=text[start:item.end],range_end=item.normalized,
                             normalized=lead["year"],precision="year",pattern="dash-date-duration")
        tail=re.match(r"(?i)[ \t]+(?:alg(?:us(?:es)?|ul)|lõp(?:p|us|ul))\b",look)
        if item.precision=="year" and tail and re.search(r"(?i)\baasta\w*\.?$",item.text):
            item=replace(item,end=item.end+tail.end(),text=text[item.start:item.end+tail.end()],
                         temporal_note="Approximate part of year; exact bounds not stated.")
        if item.precision=="year":
            before=text[max(out[-1].end if out else 0,item.start-90):item.start]
            prior=re.search(rf"(?P<year>{YEAR_NUMBER})\.[ \t]+(?:ja|kui)[ \t]+(?:[^.!?\d\n]{{0,30}}[ \t]+)?$",before,re.I)
            if prior and re.search(r"(?i)\baasta",item.text):
                start=item.start-len(before)+prior.start()
                out.append(DateSpan(text[start:start+5],prior["year"],"year",start,start+5,"shared-year-label"))
        out.append(item)
    return out


def _estonian_periods_with_shared_fields(text: str) -> list[DateSpan]:
    """Only explicit month words or interval cues may license a shared year."""
    def month(value):
        return next(number for number,pattern in _ET_MONTH_FORMS if pattern.fullmatch(value))

    spans = []
    for m in re.finditer(rf"(?<!\w)(?P<a>{_ET_MONTH})[ \t]*[-–—/][ \t]*(?P<b>{_ET_MONTH})"
                        rf"(?=\s){YEAR_GAP}(?P<year>{YEAR_NUMBER})(?!\w)",text,re.I):
        first,last=month(m["a"]),month(m["b"])
        if first<=last:
            spans.append(DateSpan(m[0],f"{m['year']}-{first:02}","month",*m.span(),"estonian-year-month-period",
                                  range_end=f"{m['year']}-{last:02}",
                                  temporal_note="Shared year; a slash may indicate alternatives." if "/" in m[0] else ""))
    for m in re.finditer(rf"(?i)\b(?P<season>kevad(?:el)?|suvi|suvel|sügis(?:el)?|talv(?:el)?)[ \t]+(?P<year>{YEAR_NUMBER})(?!\w)",text):
        start,end={"kev":(3,5),"suv":(6,8),"süg":(9,11),"tal":(12,2)}[m["season"][:3].casefold()]
        year=int(m["year"])
        spans.append(DateSpan(m[0],f"{year:04}-{start:02}","month",*m.span(),"estonian-season-duration",
                              range_end=f"{year+(start>end):04}-{end:02}",temporal_note="Approximate season."))
    for m in re.finditer(rf"(?i)(?<=\s)(?P<year>{YEAR_NUMBER})\.[ \t]+(?P<part>alguses|lõpus)\b",text):
        if re.search(rf"(?i){YEAR_NUMBER}\.\s+aasta\b[^.!?\d\n]{{1,32}}\bja\s*$",text[max(0,m.start()-65):m.start()]):
            spans.append(DateSpan(m[0],m["year"],"year",*m.span(),"estonian-approximate-year-part",
                                  temporal_note="Approximate part of year; exact bounds not stated."))
    for m in re.finditer(rf"(?<!\w)(?P<year>{YEAR_NUMBER})\.?[ \t]+(?P<a>{_ET_MONTH})"
                        rf"(?:[ \t]*[–—-][ \t]*(?P<b>{_ET_MONTH}))?", text,re.I):
        first,last=month(m['a']),month(m['b']) if m['b'] else None
        if last is not None and last<first:
            continue
        spans.append(DateSpan(m[0],f"{m['year']}-{first:02}",'month',m.start(),m.end(),
                              'estonian-year-month-period', range_end=f"{m['year']}-{last:02}" if last else None))
    for m in re.finditer(rf"\b(?:ajavahemikul|alat[ea]s)(?=\s){YEAR_GAP}(?P<d1>[0-9]{{1,2}})\.?[ \t]+(?P<a>{_ET_MONTH})(?<=st)"
                        rf"(?=\s){YEAR_GAP}(?P<until>(?:kuni|kunne)[ \t]+)?(?P<d2>[0-9]{{1,2}})\.?[ \t]+(?P<b>{_ET_MONTH})"
                        rf"(?=\s){YEAR_GAP}(?P<year>{YEAR_NUMBER})(?:{YEAR_SEPARATOR}{YEAR_WORD['et']})?(?!\w)",text,re.I):
        if not m['until'] and not m['b'].casefold().endswith('ni'):
            continue
        first=_normalized(int(m['year']),month(m['a']),int(m['d1']))
        last=_normalized(int(m['year']),month(m['b']),int(m['d2']))
        if first and last and first<=last:
            spans.append(DateSpan(m[0],first,'day',m.start(),m.end(),'estonian-inflected-date-range',range_end=last))
    return spans


def _date_value_start(value: str) -> date | None:
    try:
        if re.fullmatch(r"\d{4}", value):
            return date(int(value), 1, 1)
        if re.fullmatch(r"\d{4}-\d{2}", value):
            return date.fromisoformat(f"{value}-01")
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            return date.fromisoformat(value)
    except ValueError:
        return None
    return None


def _merge_estonian_duration_ranges(
    text: str, dates: list[DateSpan]
) -> list[DateSpan]:
    """Combine explicit Estonian start/end mentions into one duration."""

    # If a slash looks like dual dating but does not pass the exact historical
    # offset check, do not retain only its second day through a nested generic
    # match. That would present an unsupported interpretation as certainty.
    possible_dual = tuple(
        re.finditer(
            rf"(?<!\d)\d{{1,2}}[ \t]*/[ \t]*\d{{1,2}}[ \t]+"
            rf"[{LATIN}]+[ \t]*\.?[ \t]+(?:17|18|19)\d{{2}}",
            text,
            flags=re.IGNORECASE,
        )
    )
    valid_dual_ranges = {
        (item.start, item.end) for item in dates if item.calendar == "dual_old_new"
    }
    dates = [
        item
        for item in dates
        if not any(
            match.start() <= item.start < item.end <= match.end()
            and not any(
                match.start() <= start < end <= match.end()
                for start, end in valid_dual_ranges
            )
            for match in possible_dual
        )
    ]

    direct_ranges: list[DateSpan] = []
    year_range = re.compile(
        r"(?<!\d)(?P<start>1\d{3}|20\d{2}|21\d{2})[ \t]*\.?[ \t]*a[ \t]*\."
        r"[ \t]*[-–—][ \t]*"
        r"(?P<end>1\d{3}|20\d{2}|21\d{2})[ \t]*\.?[ \t]*a[ \t]*\.",
        flags=re.IGNORECASE,
    )
    for match in year_range.finditer(text):
        if int(match["start"]) > int(match["end"]):
            continue
        direct_ranges.append(
            DateSpan(
                text=match.group(0),
                normalized=match["start"],
                precision="year",
                start=match.start(),
                end=match.end(),
                pattern="estonian-year-duration",
                range_end=match["end"],
            )
        )

    available = [
        item
        for item in sorted(dates, key=lambda value: (value.start, value.end))
        if not any(span.start <= item.start < item.end <= span.end for span in direct_ranges)
    ]
    paired: list[DateSpan] = []
    consumed: set[int] = set()
    for index, first in enumerate(available[:-1]):
        if index in consumed or first.range_end is not None:
            continue
        second = available[index + 1]
        if index + 1 in consumed or second.range_end is not None and second.pattern!="estonian-season-duration":
            continue
        gap = text[first.end : second.start]
        inflected=(first.pattern=="estonian-year-first-month" and first.text.casefold().endswith("st")
                   and second.pattern in {"estonian-year-first-month","estonian-approximate-year-part","estonian-season-duration"}
                   and re.sub(r"[\s-]","",second.text.casefold()).endswith("ni")
                   and re.fullmatch(r"[ \t]*(?:\r?\n[ \t]*)?",gap))
        directional=(re.search(r"\b(?:alusta\w*|algas|alates)\b",text[max(0,first.start-160):first.start],re.I)
                     and re.search(r"\b(?:lõpeta\w*|lõppes|kestab)\b",gap,re.I)
                     and (second.text.casefold().endswith("ni") or second.text.casefold().endswith("samal aastal")))
        if len(gap) > 160 or not (inflected or directional or re.search(r"\bkun{1,2}i\b", gap, flags=re.IGNORECASE)):
            continue
        # A connector cannot skip an intervening date or a new sentence. The
        # endpoint belongs to this clause, not the next unrelated year mention.
        if re.search(r"\b\d{4}\b|[!?][ \t\n]+|\.[ \t\n]+[A-ZÀ-Ž]", gap) or "\n\n" in gap:
            continue
        start_value, end_value = first.normalized, second.range_end or second.normalized
        note = ""
        if (start_value.startswith("--") and end_value.startswith("--")
                and re.fullmatch(r"\s+kun{1,2}i\s+", gap, re.I)
                and first.text.rstrip(".").casefold().endswith("st")
                and second.text.rstrip(".").casefold().endswith("ni")):
            for anchor in reversed(available[:index]):
                local = text[anchor.end:first.start]
                if len(local) > 500 or re.search(r"\r?\n[ \t]*\r?\n", local):
                    break
                if not anchor.range_end and re.fullmatch(r"[12]\d{3}(?:-\d\d){0,2}", anchor.normalized):
                    year = int(anchor.normalized[:4])
                    lo = _normalized(year, int(start_value[2:4]), int(start_value[-2:]))
                    hi = _normalized(year, int(end_value[2:4]), int(end_value[-2:]))
                    if lo and hi and lo <= hi:
                        start_value, end_value = lo, hi
                        note = "Year inferred from the preceding date in the same paragraph."
                    break
            ordered = True
            if start_value > end_value:
                note = "The range crosses New Year; its years are not stated."
        else:
            first_value = _date_value_start(start_value)
            second_value = _date_value_start(end_value)
            ordered = first_value is not None and second_value is not None and first_value <= second_value
        if not ordered:
            continue
        precision = (
            "day"
            if first.precision == second.precision == "day"
            else "year"
            if first.precision == second.precision == "year"
            else "month"
        )
        # A month/year grammar may leave the short year suffix outside the
        # first endpoint. Keep it with that endpoint, not with the prose.
        first_end=first.end
        if re.search(r"\d{4}\.?$",first.text):
            marker=re.match(r"\.?[ \t]+a\.(?!\w)",gap,re.I)
            if marker:
                first_end+=marker.end()
        paired.append(
            DateSpan(
                text=text[first.start : second.end],
                normalized=start_value,
                precision=precision,
                start=first.start,
                end=second.end,
                pattern="estonian-duration",
                time=first.time,
                range_end=end_value,
                calendar=first.calendar,
                components=((first.start,first_end),(second.start,second.end)),
                temporal_note=note,
            )
        )
        consumed.update({index, index + 1})

    remaining = [item for index, item in enumerate(available) if index not in consumed]
    return sorted((*remaining, *paired, *direct_ranges), key=lambda item: (item.start, item.end))


def _resolve_overlaps(candidates: list[DateSpan]) -> list[DateSpan]:
    selected: list[DateSpan] = []
    occupied = DisjointIntervals()
    for candidate in sorted(
        candidates,
        key=lambda item: (-(item.end - item.start), item.start,
                          item.pattern!='estonian-bounded-period', item.normalized),
    ):
        if not occupied.claim(candidate.start, candidate.end):
            continue
        selected.append(candidate)
    return sorted(selected, key=lambda item: (item.start, item.end))


def _merge_exact_and_historical(
    exact_candidates: list[DateSpan], historical_candidates: list[DateSpan]
) -> list[DateSpan]:
    """Prefer exact day spans, then historical days, then exact year-only spans."""

    exact_days = [
        item
        for item in exact_candidates
        if item.precision in {"day", "month", "ambiguous_day"}
    ]
    exact_years = [item for item in exact_candidates if item.precision == "year"]
    selected = _resolve_overlaps(exact_days)
    occupied = DisjointIntervals()
    for item in selected:
        occupied.claim(item.start, item.end)
    for candidate in sorted(
        historical_candidates,
        key=lambda item: (-(item.end - item.start), item.start, item.normalized),
    ):
        if not occupied.claim(candidate.start, candidate.end):
            continue
        selected.append(candidate)
    for candidate in _resolve_overlaps(exact_years):
        if not occupied.claim(candidate.start, candidate.end):
            continue
        selected.append(candidate)
    return sorted(selected, key=lambda item: (item.start, item.end))


_ET_CLOCK = re.compile(
        rf"\b(?:algusega[ \t]+)?(?:(?P<prefix>homm?ikul|õhtu(?:l|-{YEAR_GAP}sel{YEAR_GAP}ajal)?|öösel|(?<!-\n)päe[vw]al){YEAR_GAP})?(?:kell(?:[ae])?\.?|kl\.)"
        r"(?=[ \t\r\n])[ \t]*(?:\r?\n[ \t]*)?"
        r"(?:(?P<fraction>kolmveerand|veerand|pool)[ \t]+)?"
        r"(?:(?P<hour>2[0-4]|[01]?\d)(?:[.: ]?(?P<minute>[0-5]\d))?"
        rf"|(?P<hour_word>{'|'.join(_ET_WRITTEN_HOURS)}))(?![\w:]|\.\d)"
        r"(?:(?:[ \t]*[–—-][ \t]*|[ \t]+ja[ \t]+(?=\d{1,2}[ \t]+[vw]ahel\b))(?:kell[ \t]+)?(?P<endhour>[01]?\d|2[0-3])"
        r"(?:[.: ]?(?P<endminute>[0-5]\d))?(?:-?ni\b)?(?![\w:]|\.\d))?"
        rf"(?:[ \t]+[vw]ahel\b)?(?:\.?{YEAR_GAP}(?P<daypart>hom(?:m|[-]{YEAR_GAP}m)?ikul?|homm?i(?:-{YEAR_GAP})kul?|hom[m]?\.|õhtul?|õht\.|öösi|öösel|päe[vw]al|päe[vw]a|[ep][ \t]*\.[ \t]*l\."
        rf"|(?:enne|peale|pärast)[ \t]+lõu(?:-{YEAR_GAP})?nat)(?!\w))?(?:[ \t]+(?P<approx>paiku))?",
        flags=re.IGNORECASE,
)
_ET_CLOCK_GAP = re.compile(rf"[ \t]*[.,]?{YEAR_GAP}(?:ühel{YEAR_GAP}äripäe(?:v|w|rv)al{YEAR_GAP})?", re.I)
_ET_SPLIT_MONTH = re.compile(
    rf"(?<![\w\d])(?P<day>[0-9]{{1,2}})\.?{YEAR_GAP}(?P<a>[{LATIN}]{{2,12}})-[ \t]*\r?\n[ \t]*(?P<b>[{LATIN}]{{2,12}})(?!\w)",
    re.I,
)


def _estonian_split_month_dates(text: str):
    for m in _ET_SPLIT_MONTH.finditer(text):
        word = m["a"] + m["b"]
        n = next((month for month, pattern in _ET_MONTH_FORMS if pattern.fullmatch(word)), None)
        if n is None:
            continue
        normalized = _normalized(None, n, int(m["day"]))
        if normalized:
            yield DateSpan(m[0], normalized, "day", *m.span(), "estonian-split-month")
_ET_WEEKDAY_ROOTS = {
    'esmaspäev': 0, 'teisipäev': 1, 'kolmapäev': 2, 'neljapäev': 3,
    'reede': 4, 'laupäev': 5, 'pühapäev': 6,
}
_ET_WEEKDAY = re.compile(
    r"\b(?:esmas|teisi|kolma|nelja|lau|püha)päe[vw](?:al|ast|ani|aks|a|ad|iti)?\b"
    r"|\breede(?:l|ni|st|ks|d|i)?\b", re.I
)
_ET_DAYPART = r"varahommikul|hommikul|hommikuti|keskpäeval|pärastlõunal?|päeval|õhtul|õhtuti"
_ET_DAYPART_HOURS = {
    'varahommikul': ('04:00','08:00'), 'hommikul': ('06:00','12:00'),
    'hommikuti': ('06:00','12:00'), 'keskpäeval': ('11:00','13:00'),
    'päeval': ('12:00','18:00'), 'pärastlõuna': ('12:00','18:00'),
    'pärastlõunal': ('12:00','18:00'), 'õhtul': ('18:00','23:59'), 'õhtuti': ('18:00','23:59'),
}


def _estonian_clock_value(match: re.Match[str]):
    hour = int(match["hour"]) if match["hour"] else _ET_WRITTEN_HOURS[match["hour_word"].casefold()]
    fraction = (match["fraction"] or "").casefold()
    if (fraction and (not 1 <= hour <= 24 or match['minute'])) or (not fraction and hour > 23):
        return None
    daypart = (match["daypart"] or match["prefix"] or "").casefold().replace("w","v")
    pm = daypart.startswith(("peale ", "pärast ","õht")) or re.fullmatch(r"p\s*\.\s*l\.", daypart)
    am = daypart.startswith(("enne ","hom")) or re.fullmatch(r"e\s*\.\s*l\.", daypart)
    if (pm and 1 <= hour < 12) or (daypart in ("päeval","päeva") and 1 <= hour <= 6):
        hour += 12
    elif fraction and pm and hour == 12:
        hour = 24
    elif not fraction and daypart.startswith("öös") and hour == 12:
        hour = 0
    minute = {"veerand":15, "pool":30, "kolmveerand":45}.get(fraction, int(match['minute'] or 0))
    if fraction:
        hour = (hour - 1) % 24
    end = int(match['endhour']) if match['endhour'] else None
    if end is not None and (pm and 1<=end<12 or daypart in ("päeval","päeva") and 1<=end<=6):
        end+=12
    elif end==12 and am:
        end=0 if hour==0 else 12
    return dict(time=f"{hour:02d}:{minute:02d}", time_approximate=bool(match['approx']),
                time_end=f"{end:02d}:{match['endminute'] or '00'}" if end is not None else None)


def _attach_estonian_clock_times(text: str, dates: list[DateSpan]) -> list[DateSpan]:
    """Attach a following clock; keep other explicitly labelled clocks date-free."""
    result: list[DateSpan] = []
    for item in dates:
        if item.range_end or item.precision != 'day':
            result.append(item)
            continue
        if item.time is not None:
            # Some exact date grammars already include a bare clock. Extend
            # and reinterpret it only when the fuller grammar consumes more.
            match = next((m for m in _ET_CLOCK.finditer(text, max(item.start,item.end-65), item.end+72)
                          if m.start() < item.end < m.end()), None)
        else:
            gap = _ET_CLOCK_GAP.match(text, item.end)
            match = _ET_CLOCK.match(text, gap.end(), min(len(text),item.end+72))
        value = _estonian_clock_value(match) if match else None
        result.append(replace(item, text=text[item.start:match.end()],end=match.end(),**value) if value else item)
    return result


def _attach_estonian_dayparts(text: str, dates: list[DateSpan]) -> list[DateSpan]:
    """Preserve vague time and weekday constraints without inventing a year."""
    result = []
    for item in dates:
        end, start = item.end, item.start
        tail = text[end:end+70]
        daypart = re.match(rf"\s+({_ET_DAYPART})\b", tail, re.I) if item.precision=='day' and not item.range_end else None
        prefix = re.search(rf"(?iu)\b({_ET_DAYPART})\s+$", text[max(0,start-22):start]) if item.precision=='day' and not item.range_end else None
        part = (daypart[1] if daypart else prefix[1] if prefix else '').casefold()
        if daypart:
            end += daypart.end()
        if prefix:
            start = max(0,start-22)+prefix.start()
        week = re.match(r"\s*\(\s*(?:oli\s+)?(?P<day>esmaspäev|teisipäev|kolmapäev|neljapäev|reede|laupäev|pühapäev)\s*\)", text[end:end+60], re.I)
        weekday = _ET_WEEKDAY_ROOTS[week['day'].casefold()] if week else None
        if week:
            end += week.end()
        before = text[max(0,start-48):start]
        prefix_week = next((w for w in _ET_WEEKDAY.finditer(before)
                            if re.fullmatch(r"[ ,\t]*(?:\r?\n[ \t]*)?", before[w.end():])), None)
        if prefix_week and weekday is None:
            weekday = next((number for root,number in _ET_WEEKDAY_ROOTS.items()
                            if prefix_week[0].casefold().replace("w","v").startswith(root)), None)
            if weekday is not None:
                start = max(0,start-48)+prefix_week.start()
        changes = dict(start=start, end=end, text=text[start:end], weekday=weekday)
        if part and not item.time:
            low, high = _ET_DAYPART_HOURS[part]
            changes.update(time=low, time_end=high, time_approximate=True,
                           temporal_note="Approximate daypart window; these hour bounds are display conventions, not stated times.")
        if weekday is not None:
            if item.normalized.startswith('--'):
                note = "Weekday stated; no year inferred from weekday alone."
            else:
                try:
                    note = "Weekday agrees with stated date." if date.fromisoformat(item.normalized).weekday() == weekday else "Weekday conflicts with stated date; check source/calendar."
                except ValueError:
                    note = "Weekday stated; date has insufficient precision to verify."
            changes['temporal_note'] = ' '.join(filter(None, (changes.get('temporal_note',item.temporal_note), note)))
        result.append(replace(item, **changes))
    return result


def _estonian_unanchored_times(text: str, dates: Sequence[DateSpan]) -> list[DateSpan]:
    occupied = SpanIndex(dates)
    extra = []
    clocks=list(_ET_CLOCK.finditer(text))
    clock_end=0
    schedule=re.compile(r"(?i)\b(?P<work>(?:äri|argi)[-\s]*pä[ei][vw]iti|igal\s+(?:äri|argi)[-\s]*päe[vw]al)\b|\b(?P<sunday>püha)[-\s]*päe[vw]iti\b")
    for i,match in enumerate(clocks):
        if match.start()<clock_end:
            continue
        if occupied.any_overlap(*match.span()) or not (value := _estonian_clock_value(match)):
            continue
        prefix=text[max(0,match.start()-75):match.start()]
        recurring=next((m for m in schedule.finditer(prefix) if not prefix[m.end():].strip()),None)
        weekdays=tuple(range(5)) if recurring and recurring["work"] else (6,) if recurring else ()
        start=match.start()-(len(prefix)-recurring.start()) if recurring else match.start()
        end=match.end()
        nxt=clocks[i+1] if i+1<len(clocks) else None
        if (nxt and not value["time_end"] and not occupied.any_overlap(*nxt.span())
                and (join:=re.fullmatch(r"\s*(?P<explicit>(?:(?:ja\s+)?kestab\s+)?kun{1,2}i|[–—-])?\s*",text[end:nxt.start()],re.I))
                and (join["explicit"] or match["daypart"] and nxt["daypart"])
                and (last:=_estonian_clock_value(nxt))):
            value["time_end"]=last["time"];end=nxt.end();clock_end=end
        continuation=re.match(r"[ \t]+ja[ \t]+(([01]?\d|2[0-3])[ \t]*[–—-][ \t]*([01]?\d|2[0-3])"
                              r"(?P<pm>[ \t]+p\s*\.\s*l\.)?)(?![\w.:])",
                              text[end:end+40],re.I) if value["time_end"] else None
        office=bool(weekdays or re.search(r"\b(?:kontor|büroo|kassa)\w*\s+(?:a[wv]atud|lahti)\s*$",prefix,re.I))
        if (office and (not continuation or (continuation["pm"] and continuation["pm"].strip())) and value["time_end"] and value["time_end"]<value["time"] and
                7<=int(value["time"][:2])<=12 and 1<=int(value["time_end"][:2])<=7 and not match["daypart"]):
            value["time_end"]=f"{int(value['time_end'][:2])+12:02d}"+value["time_end"][2:]
            value["time_approximate"]=True
        overnight=value["time_end"] and value["time_end"]<value["time"]
        note=("Ends on the following day." if end==clock_end and overnight and nxt["daypart"] and match["daypart"]
              else "The source does not specify AM/PM or which day the end falls on." if overnight else "")
        if value["time_approximate"] and office and not note:
            note="Afternoon endpoint inferred from the opening-hours context."
        extra.append(DateSpan(text[start:end],value["time"],"time",start,end,"estonian-unanchored-clock",
                              temporal_note=note,weekdays=weekdays,**value))
        if continuation:
            lo,hi=(end+j for j in continuation.span(1))
            hours=[int(continuation[k]) for k in (2,3)]
            if continuation["pm"]:hours=[h+12 if 1<=h<12 else h for h in hours]
            if not occupied.any_overlap(lo,hi):
                clock=f"{hours[0]:02d}:00"
                extra.append(DateSpan(text[lo:hi],clock,"time",lo,hi,"estonian-coordinated-hours",
                                      time=clock,time_end=f"{hours[1]:02d}:00",weekdays=weekdays))
        # A compact time explicitly coordinated with a labelled clock in a
        # travel sentence, rather than a bare number after 'oleks' anywhere.
        following = re.match(r"[ \t]+ja(?=\s)[ \t]*(?:\r?\n[ \t]*)?[^.\n\d]{1,60}\boleks[ \t]+([01]\d|2[0-3])([0-5]\d)(?=[.,;]|$)",
                             text[match.end():match.end()+95], re.I)
        if following:
            start,end=match.end()+following.start(1),match.end()+following.end(2)
            clock=f"{following[1]}:{following[2]}"
            if not occupied.any_overlap(start,end):
                extra.append(DateSpan(text[start:end],clock,"time",start,end,
                                      "estonian-coordinated-clock",time=clock))
    for match in re.finditer(r"(?i)\bkohalise\s+aja\s+järele[ \t]+([01]?\d|2[0-3])[ \t]+ja[ \t]+([01]?\d|2[0-3])[ \t]+[vw]ahel\b",text):
        if not occupied.any_overlap(*match.span()):
            time=f"{int(match[1]):02}:00"
            extra.append(DateSpan(match[0],time,"time",*match.span(),"estonian-local-clock-window",time=time,
                time_end=f"{int(match[2]):02}:00",temporal_note="Local clock time; AM/PM not stated."))
    occupied=SpanIndex((*dates,*extra))
    for match in _ET_WEEKDAY.finditer(text):
        if occupied.any_overlap(*match.span()):
            continue
        weekday = next(number for root,number in _ET_WEEKDAY_ROOTS.items() if match[0].casefold().replace("w","v").startswith(root))
        part=re.match(rf"[ \t]+({_ET_DAYPART})\b",text[match.end():match.end()+30],re.I)
        end=match.end()
        fields={}
        if part:
            end+=part.end()
            low,high=_ET_DAYPART_HOURS[part[1].casefold()]
            fields=dict(time=low,time_end=high,time_approximate=True)
        extra.append(DateSpan(text[match.start():end],match[0],"weekday",match.start(),end,"estonian-weekday",weekday=weekday,**fields))
    return extra


_LV_CLOCK = re.compile(
    r"\b(?:pulksten|p[lī]kst\.)[ \t]+(?P<hour>[01]?\d|2[0-3])(?:[.,:](?P<minute>[0-5]\d))?"
    r"(?![\w\d]|[.,:]\d)(?:[ \t]+(?P<part>dienā|no[ \t]+rīta|rītā|vakarā|naktī))?",re.I
)


def _latvian_clock_times(text, dates):
    results=[]
    taken=set()
    for item in dates:
        if item.precision=="day" and not item.time and not item.range_end:
            gap=re.match(rf"[.,; ]*{YEAR_GAP}",text[item.end:item.end+24])
            match=_LV_CLOCK.match(text,item.end+gap.end())
            if match:
                taken.add(match.start())
                item=replace(item,end=match.end(),text=text[item.start:match.end()],time=_latvian_clock_value(match))
        results.append(item)
    occupied=SpanIndex(results)
    for match in _LV_CLOCK.finditer(text):
        if match.start() not in taken and not occupied.any_overlap(*match.span()):
            clock=_latvian_clock_value(match)
            results.append(DateSpan(match[0],clock,"time",*match.span(),"latvian-clock",time=clock))
    return sorted(results,key=lambda d:d.start)


def _latvian_clock_value(match):
    hour=int(match["hour"])
    part=(match["part"] or "").casefold()
    if part in {"dienā","vakarā"} and 1<=hour<=11:
        hour+=12
    elif hour==12 and (part in {"rītā","naktī"} or part.startswith("no")):
        hour=0
    return f"{hour:02d}:{match['minute'] or '00'}"


def extract_dates(text: str, language: str, *, digit_starts: Sequence[int] | None = None,
                  reference_date: date | str | None = None) -> list[DateSpan]:
    if language not in MONTH_ROOTS:
        return []
    # EPUB and typesetting spaces are horizontal separators. Keep line and
    # paragraph boundaries intact, and return the exact original slices.
    original = text
    if re.search(r"[\u00a0\u2000-\u200a\u202f\u205f\u3000]", text):
        text = re.sub(r"[\u00a0\u2000-\u200a\u202f\u205f\u3000]", " ", text)
    digits = DigitIndex(text, digit_starts)
    exact_candidates = _numeric_dates(text, language, digits)
    exact_candidates.extend(_shared_month_day_ranges(text, language, digits))
    exact_candidates.extend(_shared_roman_day_ranges(text, language, digits))
    exact_candidates.extend(academic_years(text,language))
    if language == "et":
        # Keep tightly labelled archival patterns ahead of the more general
        # named-month grammar when both cover the same source span.
        exact_candidates.extend(_estonian_archival_dates(text, digits))
        exact_candidates.extend(_estonian_labelled_split_day(text))
        for match in re.finditer(r"\bsead\.[ \t]+(?P<year>1[6789]\d{2}|20\d{2})(?!\d)",text,re.I):
            exact_candidates.append(DateSpan(match["year"],match["year"],"year",*match.span("year"),"estonian-law-edition-year"))
        exact_candidates.extend(_estonian_written_calendar_dates(text))
        exact_candidates.extend(_estonian_year_first_partial_dates(text, digits))
        exact_candidates.extend(_estonian_month_periods(text))
        exact_candidates.extend(_estonian_periods_with_shared_fields(text))
        exact_candidates[:0]=[*estonian_periods(text,_ET_MONTH_FORMS),*_estonian_split_month_dates(text)]
        # A day/period with a source-backed year-first month cannot also
        # borrow the following endpoint's year through a month-first rule.
        year_first_month_end={s.start+m.end() for s in exact_candidates
                              if s.pattern=="estonian-year-first-month" and (m:=_ET_YEAR_FIRST_PREFIX.match(s.text))}
        exact_candidates=[s for s in exact_candidates
                          if not (s.pattern=="estonian-month-year" and s.start in year_first_month_end)]
        # A trailing year already owned by a month-first date cannot also
        # introduce the next ledger row (Janik 9mal 1875 / Winak 16mal 1875).
        trailing_years = {s.end - 4 for s in exact_candidates
                          if s.precision in {"day", "ambiguous_day"}
                          and re.search(r"\d{4}$", s.text)
                          and not re.match(r"\d{4}\b", s.text)}
        exact_candidates = [s for s in exact_candidates if not (
            s.start in trailing_years and re.match(r"\d{4}\b", s.text))]
    elif language == "fi":
        exact_candidates.extend(_finnish_archival_dates(text, digits))
    exact_candidates.extend(_named_dates(text, language, digits))
    exact_candidates.extend(_year_dates(text, language))
    historical_candidates = extract_historical_dates(text, language)
    explicit_eras = era_dates(text) + parenthetical_calendar_dates(text, MONTH_ROOTS[language])
    if explicit_eras:
        def unclaimed(item):
            return not any(s.start < item.end and item.start < s.end for s in explicit_eras)
        exact_candidates = [s for s in exact_candidates if unclaimed(s)] + explicit_eras
        historical_candidates = [s for s in historical_candidates if unclaimed(s)]
    merged = _merge_exact_and_historical(exact_candidates, historical_candidates)
    def numeric_row(span):
        if not re.fullmatch(r"[\d ./,\t]+",span.text) or re.fullmatch(r"\d{1,2}\.?",span.text):
            return False
        left,right=text[max(0,span.start-18):span.start],text[span.end:span.end+18]
        if "/" in span.text and (re.search(r"\d\.$",left) or re.match(r"\.\d",right)):
            return True  # e.g. the middle of 24.10 / 5.50
        if re.search(r"\d\s+/\s+\d\s+/\s+\d",span.text):
            return bool(re.search(r"/\s*$",left) or re.match(r"\s*/",right) or not re.search(r"\d{4}",span.text))
        return bool(re.search(r"[\d.—][ \t]*/[ \t]*$",left) or re.match(r"[ \t]*/[ \t]*[—.\d]",right))
    merged=[s for s in merged if not numeric_row(s)]
    if language == "et":
        # A cardinal duration or an explicit age is not a calendar year.
        merged=[s for s in merged if not (s.precision=="year" and
                (re.fullmatch(r"\d{4}\s+aastat", s.text, re.I) or
                 re.fullmatch(r"\d{4}\s+aasta", s.text, re.I) and
                 re.match(r"\s+van(?:u|a)", text[s.end:s.end+20], re.I)))]
        merged=[span for span in merged if not (
            span.precision=="year" and re.match(r"\s*(?:mar[kg]\w*|kroon\w*|rubla\w*|euro\w*|m\.)",text[span.end:span.end+25],re.I))
            and not re.search(r"§+[ \t]*$",text[max(0,span.start-16):span.start])]
        merged = _estonian_adjacent_date_context(text, reject_roster_dates(text,merged))
        merged = recognize_schedules(text,merged,_ET_MONTH_FORMS)
        merged = _estonian_calendar_context(text,merged)
        merged = _estonian_month_table(text,merged)
    merged = _merge_estonian_duration_ranges(text, merged) if language == "et" else merged
    merged = _merge_dash_date_ranges(text, merged)
    merged = _attach_numeric_clock_times(text, merged)
    if language == "ru":
        merged = _attach_russian_clock_times(text, merged)
    if language == "lv":
        merged = _latvian_clock_times(text, merged)
    if language == "et":
        merged = _attach_estonian_dayparts(text, _attach_estonian_clock_times(text, merged))
    relative = relative_days(text,language,merged,reference_date)
    extra = _estonian_unanchored_times(text, (*merged,*relative)) if language == "et" else []
    result = sorted((*merged,*relative,*extra),key=lambda item:item.start) if relative or extra else merged
    if original is not text:
        return [replace(d, text=original[d.start:d.end]) for d in result]
    return result
