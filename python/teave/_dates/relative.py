"""Resolve explicit deictic day words against a disclosed calendar anchor."""

from bisect import bisect_right
from datetime import date, timedelta
import re

from .schemas import DateSpan
from .span_index import SpanIndex

_DAY_WORDS = {
    "et": {"üleeile": -2, "eile": -1, "täna": 0, "homme": 1, "ülehomme": 2},
    "fi": {"toissapäivänä": -2, "eilen": -1, "tänään": 0, "huomenna": 1, "ylihuomenna": 2},
    "lv": {"aizvakar": -2, "vakar": -1, "šodien": 0, "rīt": 1, "parīt": 2},
    "ru": {"позавчера": -2, "вчера": -1, "сегодня": 0, "завтра": 1, "послезавтра": 2},
}
_PATTERNS = {lang: re.compile(r"(?<!\w)(?:" + "|".join(words) + r")(?!\w)", re.I)
             for lang, words in _DAY_WORDS.items()}
_ESTONIAN_LOCAL_CLOCK = re.compile(
    r"\bkell(?:e)?[ \t]+(?P<hour>[01]?\d|2[0-3])[.:](?P<minute>[0-5]\d)(?![\d:]|\.\d)", re.I,
)


def relative_days(text: str, language: str, dates: list[DateSpan],
                  reference_date: date | str | None) -> list[DateSpan]:
    reference = date.fromisoformat(reference_date) if isinstance(reference_date,str) else reference_date
    pattern = _PATTERNS.get(language)
    if pattern is None:
        return []
    anchors = []
    for item in dates:
        if item.precision != "day" or item.range_end or item.calendar == "bce":
            continue
        try:
            anchors.append((item.end, date.fromisoformat(item.normalized)))
        except ValueError:
            continue
    anchors.sort()
    ends = [end for end,_ in anchors]
    occupied = SpanIndex(dates)
    results = []
    for match in pattern.finditer(text):
        if occupied.any_overlap(*match.span()):
            continue
        index = bisect_right(ends, match.start()) - 1
        nearby=(index>=0 and match.start()-ends[index]<=200 and
                not re.search(r"\n[\r \t]*\n",text[ends[index]:match.start()]))
        # An editorial aside is relative to the writer, not a narrated event.
        aside=(language=="et" and match[0].casefold()=="täna" and
               (re.search(r"\bnagu[ \t]+$",text[max(0,match.start()-16):match.start()],re.I)
                or re.match(r"[ \t]+teame\b",text[match.end():match.end()+18],re.I)))
        anchor = anchors[index][1] if nearby and not aside else reference if not aside else None
        if anchor is None:
            if aside or ends:
                results.append(DateSpan(match[0],match[0],"year",match.start(),match.end(),"relative-unresolved",
                                        temporal_note="Relative expression; the document date is not known."))
            continue
        try:
            value = anchor + timedelta(days=_DAY_WORDS[language][match[0].casefold()])
        except OverflowError:
            continue
        note = f"Relative date resolved from {'the preceding explicit date' if nearby else 'the supplied reference date'} ({anchor.isoformat()})."
        # A nearby Estonian clock may follow prose; keep that prose out of the
        # date highlight. Stop at a new sentence, paragraph, or explicit date.
        clock = None
        if language == "et":
            tail = text[match.end():match.end()+120]
            for candidate in _ESTONIAN_LOCAL_CLOCK.finditer(tail):
                gap = tail[:candidate.start()]
                if (re.search(r"[.!?;]|\n[ \t\r]*\n", gap) or
                        occupied.any_overlap(match.end(), match.end()+candidate.start())):
                    break
                clock = f"{int(candidate['hour']):02d}:{candidate['minute']}"
                break
        results.append(DateSpan(match[0],value.isoformat(),"day",match.start(),match.end(),
                                "relative-day",time=clock,temporal_note=note))
    return results
