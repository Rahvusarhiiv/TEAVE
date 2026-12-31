from dataclasses import dataclass
from functools import lru_cache
import os
import re
from typing import Sequence

import phonenumbers

from ._dates.span_index import SpanIndex
from ._isbn import isbn_matches
from ._cards import payment_card_networks
from ._spacing import matching_text
from ._language import Language, resolve_language
try:
    from ._native import Scanner
except ModuleNotFoundError as exc:
    # Do not silently hide a broken native wheel or one of its dependencies.
    if exc.name != f"{__package__}._native":
        raise
    from ._python_scanner import Scanner
    PII_BACKEND = "python"
else:
    PII_BACKEND = "rust"

_REGIONS = {"et": "EE", "fi": "FI", "lv": "LV", "ru": "RU"}
_LOCAL_EXCHANGE = re.compile(
    r"(?<!\w)(?:[Tt]elefon(?:il|inumber)?|[Tt]el\.?|[Pp]hone|[Pp]uhelin)\s*:[ \t]*"
    r"(?:[A-ZÀ-Þ][^\W\d_]*(?:['’\-][^\W\d_]+)*[ \t]+){1,3}"
    r"(?P<number>\d{4,6})(?!\w|[.,/-]\d)"
)
_NativeRow = tuple[int, int, str, str]


@dataclass(frozen=True)
class PIISpan:
    start: int
    end: int
    label: str
    validation: str
    networks: tuple[str, ...] = ()


@lru_cache(maxsize=4)
def _scanner(workers: int) -> Scanner:
    if isinstance(workers, bool) or not isinstance(workers, int) or not 1 <= workers <= 32:
        raise ValueError("workers must be an integer between 1 and 32")
    return Scanner(workers)


def default_workers() -> int:
    return min(4, getattr(os, "process_cpu_count", os.cpu_count)() or 1)


def _result(text: str, language: Language, raw: list[_NativeRow]) -> tuple[PIISpan, ...]:
    books = [PIISpan(*row) for row in isbn_matches(text)]
    book_index = SpanIndex(books)
    spans = [*books]
    for row in raw:
        start,end,label,_ = row
        if label == "URL":
            # Keep raw offsets, including the wrap, for redaction.
            stop = min(len(text), start+2048)
            if text[end:end+1] == "." and text[end-1:end] != ".":
                end += 1
            for _ in range(4):
                if text[end-1]=="." and not re.search(r"(?i)(?:^|//)www\.$",text[start:end]) and not re.match(
                        r"(?i)\s*(?:ee|fi|lv|ru|com|org|net|eu|edu|gov|io|uk|de|fr|se|no)\b",text[end:stop]):
                    break
                tail = re.match(r"[-./][ \t]*\r?\n[ \t]*\w[^\s<>\"]*",text[end-1:stop])
                if not tail:
                    break
                end += len(tail[0].rstrip(".,;!?)]}"))-1
            end = max(row[1], start+len(text[start:end].rstrip(".")))
            row = (start,end,label,row[3])
        if book_index.any_overlap(start,end):
            continue
        networks = payment_card_networks(text[start:end]) if label=="CREDIT_CARD" else ()
        if label!="CREDIT_CARD" or networks:
            spans.append(PIISpan(*row,networks))
    occupied = SpanIndex(spans)
    for phone in phonenumbers.PhoneNumberMatcher(text, _REGIONS[language], leniency=phonenumbers.Leniency.VALID):
        if not occupied.any_overlap(phone.start, phone.end):
            spans.append(PIISpan(phone.start, phone.end, "PHONE_NUMBER", "numbering-plan"))
    occupied = SpanIndex(spans)
    for match in _LOCAL_EXCHANGE.finditer(text):
        start, end = match.span("number")
        if not occupied.any_overlap(start, end):
            spans.append(PIISpan(start, end, "PHONE_NUMBER", "labelled-local-exchange"))
    if language == "et":
        for match in re.finditer(r"(?i)\b[\w-]*telefon(?:il|inumber)?[ \t:]+(1220|11[ \t]*6[ \t]*111)(?!\d)",text):
            start,end=match.span(1)
            if not occupied.any_overlap(start,end):
                spans.append(PIISpan(start,end,"PHONE_NUMBER","labelled-short-service"))
    return tuple(sorted(spans, key=lambda span: (span.start, span.end, span.label)))


def recognize_pii(text: str, language: str | None = None) -> tuple[PIISpan, ...]:
    """Return local PII candidates as source offsets, without copying sensitive values."""
    lang = resolve_language(text, language)
    text = matching_text(text)
    return _result(text, lang, _scanner(1).scan(text))


def _pii_many(texts: Sequence[str], languages: Sequence[Language], workers: int) -> list[tuple[PIISpan, ...]]:
    texts = [matching_text(text) for text in texts]
    raw = _scanner(workers).scan_many(texts)
    return [_result(text, language, rows) for text, language, rows in zip(texts, languages, raw, strict=True)]


def redact(text: str, spans: Sequence[PIISpan], *, replacement: str = "x") -> str:
    """Mask alphanumeric characters in reviewed spans, preserving source offsets."""
    if len(replacement) != 1:
        raise ValueError("replacement must be one Unicode code point")
    offsets: list[tuple[int, int]] = []
    for span in sorted(spans, key=lambda item: (item.start, item.end)):
        if not 0 <= span.start < span.end <= len(text):
            raise ValueError("Span falls outside the source text")
        if offsets and offsets[-1][1] >= span.start:
            offsets[-1] = (offsets[-1][0], max(offsets[-1][1], span.end))
        else:
            offsets.append((span.start, span.end))
    result: list[str] = []
    cursor = 0
    for start, end in offsets:
        result.append(text[cursor:start])
        result.append("".join(replacement if char.isalnum() else char for char in text[start:end]))
        cursor = end
    result.append(text[cursor:])
    return "".join(result)
