"""Assign date categories from bounded source clauses, independently of linking."""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Literal

from .schemas import DateSpan
from .event_vocabulary import EVENT_CUES
from .archival_event_cues import archival_date_cue
from .._spacing import matching_text


ADULT_FIELDS = {
    'et': r'isa|ema|kasuisa|kasuema|abikaasa',
    'fi': r'isä|äiti|isäpuoli|äitipuoli|puoliso',
    'lv': r'tēvs|māte|patēvs|pamāte|laulātais|laulātā',
    'ru': r'отец|мать|отчим|мачеха|супруг|супруга',
}
CHILD_NOUNS = {'et': r'poeglaps|tütarlaps', 'fi': r'poikalapsi|tyttölapsi',
               'lv': r'zēns|meitene', 'ru': r'мальчик|девочка'}
BIRTH_CERTIFICATES = {
    'et': r'sünnitunnistus|sünniregistrist', 'fi': r'syntymätodistus|syntymärekisteristä',
    'lv': r'dzimšanas\s+apliecība|dzimšanas\s+reģistra',
    'ru': r'свидетельство\s+о\s+рождении|книги\s+рождений',
}


_DOCUMENT_DATE_EVENTS = (
    ("Organisation founded", "🏛️", re.compile(r"\b(?:loodi|asutatud|asutati|asutamine|moodustati)\b", re.I)),
    ("Photo", "📷", re.compile(r"\b(?:foto|fotol|fotod|pildistatud)\b", re.I)),
    ("Transaction", "💱", re.compile(r"\b(?:ostu\w*|ostis|osteti|müüma|müüs|müüdi|tasus)\b", re.I)),
    ("Construction", "🏗️", re.compile(r"\b(?:ehitada|ehitati|ehitami\w*)\b", re.I)),
    (
        "Death or burial",
        "🕯️",
        re.compile(
            r"\b(?:suri|surid|surnud|surm\w*|surem\w*|matmis\w*|maetud|kuoli\w*|"
            r"kuolem\w*|miris\w*|nāv\w*|умер\w*|смерт\w*|похорон\w*)\b",
            flags=re.IGNORECASE,
        ),
    ),
    (
        "Marriage",
        "💍",
        re.compile(
            r"\b(?:abiellu\w*|abielu\w*|naimis\w*|vihit\w*|laulīb\w*|"
            r"prec\w*|marri\w*|брак\w*|женил\w*)\b",
            flags=re.IGNORECASE,
        ),
    ),
    (
        "Legal or government decision",
        "⚖️",
        re.compile(
            r"\b(?:kohtuistumis\w*|kohtuistung\w*|rahukohtuniku\w*|"
            r"istung\w*|kohus|kohtu\w*|otsus\w*|kaebus\w*|valitsuse\w*|volikogu\w*|"
            r"kohtuniku\w*|ministri\w*|ministeeriumi\w*|komitee\w*|"
            r"määrus\w*|seadus\w*|eelnõu\w*|akt(?:i|is|ist|iga)?)\b",
            flags=re.IGNORECASE,
        ),
    ),
    (
        "Education",
        "🎓",
        re.compile(
            r"\b(?:õppi\w*|õpetab|gümna\w*|kool\w*|"
            r"opisk\w*|koulu\w*|todistus\w*|skol\w*|stud\w*|"
            r"образован\w*|школ\w*)\b",
            flags=re.IGNORECASE,
        ),
    ),
    (
        "Service or work",
        "🧰",
        re.compile(
            r"\b(?:teeni(?:nud|s|stus)\w*|tööta\w*|ametis\w*|"
            r"parteis|meistritöö\w*|karjäär\w*|palvel\w*|strādā\w*|служи\w*|работа\w*)\b",
            flags=re.IGNORECASE,
        ),
    ),
    (
        "Conflict",
        "⚔️",
        re.compile(
            r"\b(?:landesv(?:ä|ää|e)r\w*|lahing\w*|sõja\w*|"
            r"riigipöörde\w*|purustati|vabastati|sõtta|küüditami\w*|pommitami\w*|annekteeris|sissetungi\w*)\b",
            flags=re.IGNORECASE,
        ),
    ),
    (
        "Media or public presentation",
        "📰",
        re.compile(r"\b(?:arvustus\w*|ettekanne\w*|eessõna\w*|trükitud|ilmunud|kirjeldanud|ajalehes)\b", flags=re.IGNORECASE),
    ),
    ("Event", "🗓️", re.compile(r"\b(?:koosolekul|näitemäng\w*)\b", re.I)),
    (
        "Congress or conference",
        "🗣️",
        re.compile(
            r"\b(?:kongress\w*|konverents\w*|congress\w*|conference\w*|"
            r"kongres\w*|konferenc\w*|конгресс\w*|конференц\w*)\b",
            flags=re.IGNORECASE,
        ),
    ),
    (
        "Incident",
        "⚠️",
        re.compile(r"\b(?:sõimas\w*|jõllitate\w*)\b", flags=re.IGNORECASE),
    ),
    (
        "Travel",
        "🧳",
        re.compile(
            r"\b(?:tulime|lahkusin|saabusin|sõitsin|reisisin|külastada|viibisin)\b",
            flags=re.IGNORECASE,
        ),
    ),
    (
        "Correspondence",
        "✉️",
        re.compile(
            r"\b(?:lugupidamisega|austusega|vastus\w*|saadud|saadetud|"
            r"kirjast|[^\W\d_]{0,24}kiri)\b",
            flags=re.IGNORECASE,
        ),
    ),
    (
        "Document or signature",
        "✍️",
        re.compile(
            r"\b(?:nimel|allkirj\w*|koolijuhataja\w*)\b",
            flags=re.IGNORECASE,
        ),
    ),
    (
        "Baptism",
        "🕊️",
        re.compile(
            r"\b(?:ristiti|ristim\w*|kastett\w*|kaste\w*|krist(?:ī|i)t\w*|"
            r"крещ\w*)\b",
            flags=re.IGNORECASE,
        ),
    ),
    (
        "Birth",
        "🎂",
        re.compile(
            r"\b(?:sünd\w*|sünni\w*|snd\.?|sd\.?|süd\.?|born|synt\w*|dzim\w*|"
            r"рожд\w*)\b",
            flags=re.IGNORECASE,
        ),
    ),
)

_DOCUMENT_DATE_EVENTS = tuple(
    (label, emoji, re.compile(pattern.pattern + r"|\b(?:" + "|".join(EVENT_CUES.get(label, (r"(?!)",))) + r")\b", re.I))
    for label, emoji, pattern in _DOCUMENT_DATE_EVENTS
)

# A second, deliberately conservative layer for OCR/typing errors in event
# words. These are correctly spelled representative forms, not observed
# misspellings. One edit is allowed only in a word of at least seven letters;
# the productive regular expressions above remain the primary path.
_FUZZY_EVENT_TERMS: dict[str, tuple[str, ...]] = {
    "Death or burial": ("suremise", "maetud", "kuoleminen", "pohoronen"),
    "Marriage": ("abiellunud", "abiellumise", "laulibas"),
    "Legal or government decision": (
        "kohtuniku", "valitsuse", "volikogu", "ministeeriumi", "komitee",
        "määrus", "seadus", "eelnõu"
    ),
    "Education": ("gümnaasium", "opiskeli", "todistus", "obrazovanie"),
    "Service or work": ("teeninud", "töötanud", "palvelus", "strādāja"),
    "Conflict": ("riigipöörde", "purustati", "vabastati"),
    "Media or public presentation": ("arvustus", "ettekanne"),
    "Congress or conference": ("kongress", "konverents", "conference"),
    "Incident": ("jõllitate",),
    "Travel": ("lahkusin", "saabusin", "külastada", "viibisin"),
    "Correspondence": ("lugupidamisega", "austusega", "saadetud", "ärakiri"),
    "Document or signature": ("allkirjaga", "koolijuhataja"),
    "Baptism": ("ristimine", "kastettu", "kristīts"),
    "Birth": ("sündinud", "sündimise", "syntyminen", "dzimšanas"),
}


def _within_one_edit(left: str, right: str) -> bool:
    """Return whether two normalized words differ by exactly one edit."""

    if left == right or abs(len(left) - len(right)) > 1:
        return False
    if len(left) == len(right):
        return sum(a != b for a, b in zip(left, right)) == 1
    shorter, longer = (left, right) if len(left) < len(right) else (right, left)
    short_index = long_index = differences = 0
    while short_index < len(shorter) and long_index < len(longer):
        if shorter[short_index] == longer[long_index]:
            short_index += 1
            long_index += 1
            continue
        differences += 1
        if differences > 1:
            return False
        long_index += 1
    return True


def _fuzzy_event_matches(window: str, label: str) -> tuple[re.Match[str], ...]:
    """Return long, one-edit event words for one semantic category."""

    terms = _FUZZY_EVENT_TERMS.get(label, ())
    if not terms:
        return ()
    result: list[re.Match[str]] = []
    for match in re.finditer(r"[^\W\d_]{7,}", window, flags=re.UNICODE):
        word = unicodedata.normalize("NFKC", match.group(0)).casefold()
        if any(
            word[:3] == term[:3] and _within_one_edit(word, term)
            for term in terms
        ):
            result.append(match)
    return tuple(result)


@dataclass(frozen=True)
class DateEventCue:
    """One event word that can grammatically own a nearby date."""

    emoji: str
    label: str
    start: int
    end: int
    distance: int
    direction: Literal["before", "overlap", "after"]


_SAFE_ABBREVIATION = re.compile(
    r"\b(?:a|sünd|snd|sd|süd|jaan|veebr|febr|märts|apr|aug|sept|okt|nov|now|dets|jsk|jaosk|no|nr|ev|lut|kog|sead)\.",
    flags=re.IGNORECASE,
)


def _date_led_entry(source_text: str, span: DateSpan) -> bool:
    prefix = source_text[max(0, span.start - 3):span.start]
    return span.precision == "day" and (span.start == 0 or bool(re.search(r"[.!?\n]\s*$", prefix)))


def _cue_gap_is_local(source_text: str, cue: DateEventCue, span: DateSpan) -> bool:
    """Reject event words separated from the date by a real clause boundary."""

    left, right = (
        (cue.end, span.start)
        if cue.end <= span.start
        else (span.end, cue.start)
        if span.end <= cue.start
        else (span.start, span.start)
    )
    gap = source_text[left:right]
    # Chronicle entries often put a full stop after the introductory date.
    # It is not a sentence boundary between that date and its event.
    if cue.direction == "after" and _date_led_entry(source_text, span):
        gap = re.sub(r"^\s*\.\s*", "", gap)
    if "\n\n" in gap or "\r\n\r\n" in gap or re.search(r"[!?;]", gap):
        return False
    normalized_gap = " ".join(gap.split())
    if (
        cue.label == "Birth"
        and re.fullmatch(
            r"(?:aeg\s+ning\s+koht|aeg\s+ja\s+koht)\s*\.?\s*(?:\d{1,2}/)?",
            normalized_gap,
            re.I,
        )
    ):
        return True
    if (
        cue.label == "Legal or government decision"
        and re.fullmatch(r"protokoll\s*\.?", normalized_gap, re.I)
    ):
        return True
    cue_text = source_text[cue.start : cue.end].casefold()
    if (
        cue.direction == "before"
        and cue_text in {"sünd", "snd", "sd", "süd"}
        and gap.startswith(".")
    ):
        gap = gap[1:]
    cleaned = _SAFE_ABBREVIATION.sub("", gap)
    cleaned = re.sub(r"(?<=\d)\.(?=\s|$)", "", cleaned)
    return re.search(r"\.(?=\s|$)", cleaned) is None


def classify_date_cue(
    source_text: str, span: DateSpan
) -> DateEventCue | None:
    """Choose the cue that introduces a date, before considering later cues.

    In biographical prose the cue immediately before a date normally owns it:
    ``sündinud <date> õppis <date range>``. A later cue is still supported
    for constructions such as ``<date> suri``, but only when no local preceding
    cue exists. This avoids resolving equal distances by an arbitrary event-list
    order.
    """

    if not source_text or not (0 <= span.start < span.end <= len(source_text)):
        return None
    if span.event_category and "Local event rules" not in span.category_sources:
        return DateEventCue(span.event_emoji, span.event_category, span.start, span.start, 0, "overlap")
    certificate = _certificate_birth_bounds(source_text,span)
    if certificate:
        return DateEventCue('🎂','Birth',span.start,span.end,0,'overlap')
    start = max(0, span.start - 64)
    # A date-led entry may name both parents before saying "sünnib", or
    # both spouses before "abielu". Only widen this explicitly date-led case.
    date_led = _date_led_entry(source_text, span)
    end = min(len(source_text), span.end + (220 if date_led else 64))
    window = matching_text(source_text[start:end])
    candidates: list[tuple[int, int, int, DateEventCue]] = []
    direction_rank = {"before": 0, "overlap": 1, "after": 2}
    for priority, (label, emoji, pattern) in enumerate(_DOCUMENT_DATE_EVENTS):
        exact_matches = tuple(pattern.finditer(window))
        exact_bounds = {(match.start(), match.end()) for match in exact_matches}
        fuzzy_matches = tuple(
            match
            for match in _fuzzy_event_matches(window, label)
            if (match.start(), match.end()) not in exact_bounds
        )
        for match in (*exact_matches, *fuzzy_matches):
            absolute_start = start + match.start()
            absolute_end = start + match.end()
            if absolute_end <= span.start:
                direction: Literal["before", "overlap", "after"] = "before"
                distance = span.start - absolute_end
            elif absolute_start >= span.end:
                direction = "after"
                distance = absolute_start - span.end
            else:
                direction = "overlap"
                distance = 0
            cue = DateEventCue(
                emoji=emoji,
                label=label,
                start=absolute_start,
                end=absolute_end,
                distance=max(0, distance),
                direction=direction,
            )
            # In archival forms ``sünd. Treufeldti`` introduces a maiden
            # surname rather than a birth date. Do not let the abbreviation
            # reach across that surname and steal a later event's date.
            cue_text = source_text[cue.start : cue.end].casefold().rstrip(".")
            if (
                label == "Birth"
                and cue.direction == "before"
                and cue_text in {"sünd", "snd", "sd", "süd"}
                and re.match(
                    r"(?u)^\.?\s+[A-ZÕÄÖÜŠŽ][^\W\d_'-]{2,}\b",
                    source_text[cue.end : span.start],
                )
            ):
                continue
            limit = 200 if date_led and direction == "after" else 48
            gap = source_text[span.end:absolute_start] if direction == "after" else ""
            if distance <= limit and not (direction == "after" and re.search(r"\b\d{4}\b", gap)) and _cue_gap_is_local(source_text, cue, span):
                candidates.append(
                    (direction_rank[direction], max(0, distance), priority, cue)
                )
    archival = archival_date_cue(source_text,span.start,span.end)
    if archival:
        label,emoji,a,b,distance,direction=archival
        candidates.append((direction_rank[direction],distance,len(_DOCUMENT_DATE_EVENTS),
                           DateEventCue(emoji,label,a,b,distance,direction)))
    return min(candidates, key=lambda item: item[:3])[3] if candidates else None


def classify_document_date_event(
    source_text: str, span: DateSpan
) -> tuple[str, str] | None:
    """Return the conservative event cue around one date mention."""

    cue = classify_date_cue(source_text, span)
    return (cue.emoji, cue.label) if cue is not None else None


def _certificate_birth_bounds(text, date):
    prior=text[max(0,date.start-500):date.start]
    tail=text[date.end:date.end+240]
    for language, heading in BIRTH_CERTIFICATES.items():
        if not re.search(heading, prior, re.I):
            continue
        child = re.search(r'\b(?:' + CHILD_NOUNS[language] + r')\b', tail, re.I)
        adult = r'\b(?:' + ADULT_FIELDS[language] + r')\s*[:—–]'
        if child and not re.search(adult + r'|\b\d{4}\b', tail[:child.start()], re.I):
            end = re.search(adult, tail[child.end():], re.I)
            if end:
                return date.start, date.end+child.end()+end.start()
    return None
