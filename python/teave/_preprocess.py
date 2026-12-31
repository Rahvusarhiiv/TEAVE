from __future__ import annotations

import re
from dataclasses import dataclass

from ._addresses import postal_line_break
from ._roster import _ROW
from ._spacing import matching_text


_PARAGRAPH_BREAK = re.compile(r"\n[ \t]*\n+")
_SOFT_HYPHENATED_BREAK = re.compile(
    r"(?P<left>[^\W\d_]{2,})-[ \t]*\n[ \t]*(?P<right>[^\W\d_]{2,})",
    flags=re.UNICODE,
)
_OCR_SPLIT_MARKER = re.compile(
    r"(?P<left>[^\W\d_]{2,})[¬\u00ad][ \t]*(?P<break>\n[ \t]*)?"
    r"(?P<right>[^\W\d_]{2,})",
    flags=re.UNICODE,
)
# Join only a wrap that visibly cuts between alphabetic text. Numeric columns,
# dates, addresses and form fields retain their physical line boundary, so
# ``17\n10 -\n29`` cannot become the plausible-looking date ``17 - 10 - 29``.
_TEXT_SINGLE_BREAK = re.compile(
    r"(?<=[^\W\d_])[ \t]*\n[ \t]*(?=[^\W\d_])", flags=re.UNICODE
)
_ESTONIAN_FORM_FIELD_CONTINUATIONS = frozenset(
    {
        "sündimise",
        "sünniaeg",
        "surmaaeg",
        "abiellumise",
        "elukoht",
    }
)


@dataclass(frozen=True)
class PreparedText:
    text: str
    joined_line_breaks: int = 0
    dehyphenated_line_breaks: int = 0
    repaired_ocr_splits: int = 0


def join_wrapped_lines(text: str) -> PreparedText:
    """Join isolated layout line breaks while retaining paragraph boundaries.

    Office/PDF/OCR extraction often preserves visual wrapping as newlines. Those
    breaks interrupt sentences for date grammars and language models. Blank-line
    paragraph separators remain intact, and a lowercase word split with a trailing
    hyphen is reassembled. The UI offers an opt-out for verse, tables, addresses,
    and other documents where every physical line matters.
    """

    if not isinstance(text, str):
        raise TypeError("text must be a string")
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    paragraphs: list[str] = []
    cursor = 0
    joined = 0
    dehyphenated = 0
    repaired_ocr_splits = 0
    for boundary in _PARAGRAPH_BREAK.finditer(matching_text(normalized)):
        (
            paragraph,
            paragraph_joined,
            paragraph_dehyphenated,
            paragraph_ocr_splits,
        ) = _join_paragraph(
            normalized[cursor : boundary.start()]
        )
        paragraphs.append(paragraph)
        paragraphs.append("\n\n")
        joined += paragraph_joined
        dehyphenated += paragraph_dehyphenated
        repaired_ocr_splits += paragraph_ocr_splits
        cursor = boundary.end()
    (
        paragraph,
        paragraph_joined,
        paragraph_dehyphenated,
        paragraph_ocr_splits,
    ) = _join_paragraph(normalized[cursor:])
    paragraphs.append(paragraph)
    joined += paragraph_joined
    dehyphenated += paragraph_dehyphenated
    repaired_ocr_splits += paragraph_ocr_splits
    return PreparedText(
        "".join(paragraphs), joined, dehyphenated, repaired_ocr_splits
    )


def _join_paragraph(value: str) -> tuple[str, int, int, int]:
    dehyphenated = 0
    repaired_ocr_splits = 0
    marker_line_breaks = 0

    def rejoin_word(match: re.Match[str]) -> str:
        nonlocal dehyphenated
        right = match.group("right")
        # An uppercase continuation is more likely a true hyphen followed by a
        # new record/heading than OCR line wrapping.
        if right[:1].isupper():
            return match.group(0)
        # A PDF line-end hyphen can also sit between a complete proper name
        # and the next printed form label.  Joining ``Eduard-\nsündimise aeg``
        # as ``Eduardsündimise`` corrupts both the name and the event cue.  A
        # small semantic class of independently meaningful form-field words,
        # corroborated by the following source text, is safer than guessing
        # from lowercase alone.  The source hyphen is layout punctuation and
        # is therefore replaced by a word boundary.
        following = match.string[match.end() : match.end() + 24]
        if (
            match.group("left")[:1].isupper()
            and right.casefold() in _ESTONIAN_FORM_FIELD_CONTINUATIONS
            and re.match(r"(?iu)^[ \t]+(?:aeg|koht|nimi)\b", following)
        ):
            dehyphenated += 1
            return f'{match.group("left")} {right}'
        dehyphenated += 1
        return match.group("left") + right

    value = _SOFT_HYPHENATED_BREAK.sub(rejoin_word, value)

    def repair_ocr_split(match: re.Match[str]) -> str:
        nonlocal marker_line_breaks, repaired_ocr_splits
        right = match.group("right")
        # OCR continuation markers such as ``Tam¬ mikuun`` and soft hyphens
        # are meaningful here only when the following fragment is lowercase.
        if right[:1].isupper():
            return match.group(0)
        repaired_ocr_splits += 1
        marker_line_breaks += int(bool(match.group("break")))
        return match.group("left") + right

    value = _OCR_SPLIT_MARKER.sub(repair_ocr_split, value)
    joined = 0

    def join_text_line(match: re.Match[str]) -> str:
        nonlocal joined
        source = match.string
        # Inspect only short physical lines near the boundary; large prose
        # paragraphs should not be re-scanned for every wrap.
        start = source.rfind("\n", max(0, match.start() - 176), match.start()) + 1
        end = source.find("\n", match.end(), match.end() + 176)
        left=matching_text(source[start:match.start()])
        right=matching_text(source[match.end():end if end >= 0 else match.end()+176])
        if (match.start() - start <= 175 and
                (postal_line_break(left,right) or _ROW.fullmatch(left) and _ROW.fullmatch(right))):
            return match.group(0)
        joined += 1
        return " "

    value = _TEXT_SINGLE_BREAK.sub(join_text_line, value)
    return (
        value,
        joined + dehyphenated + marker_line_breaks,
        dehyphenated,
        repaired_ocr_splits,
    )


__all__ = ["PreparedText", "join_wrapped_lines"]
