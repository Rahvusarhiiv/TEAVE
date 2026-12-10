"""Source-witnessed Estonian organisation acronym aliases."""
from collections import defaultdict
from dataclasses import replace
import re

from ._dates.span_index import SpanIndex


_PARENTHESIS = re.compile(r"[ \t]*\(([A-ZÕÄÖÜŠŽ]{2,8})(?:[a-zõäöüšž]{1,3})?\)")
_WORD = re.compile(r"[^\W\d_]+")
_ORGANISATION = "ORGANIZATION"


def _initials_match(words, acronym):
    initials = "".join(word[0].upper() for word in words)
    if initials == acronym:
        return True
    # Compounds can contribute a second letter (e.g. self-government).
    return len(words) >= 2 and len(acronym) == len(initials) + 1 and any(
        acronym == initials[:i+1] + letter + initials[i+1:]
        for i, word in enumerate(words) for letter in word[2:].upper()
    )


def link_organisation_acronyms(text, entities, language):
    if language != "et":
        return tuple(entities)
    definitions = defaultdict(dict)
    for row in entities:
        if row.label != _ORGANISATION or not (match := _PARENTHESIS.match(text, row.end)):
            continue
        surface = text[row.start:row.end]
        words = _WORD.findall(surface)
        if len(words) <= 8 and _initials_match(words, match[1]):
            definitions[match[1]][surface.casefold()] = row
    aliases = {key: next(iter(names.values())) for key, names in definitions.items() if len(names) == 1}
    if not aliases:
        return tuple(entities)
    index = SpanIndex(entities)
    aliases_pattern = "|".join(sorted(aliases, key=len, reverse=True))
    pattern = re.compile(rf"(?<!\w)({aliases_pattern})(?:[a-zõäöüšž]{{1,3}})?(?!\w)")
    output = list(entities)
    by_start = {row.start: i for i, row in enumerate(entities)}
    for match in pattern.finditer(text):
        long_form = aliases[match[1]]
        canonical = text[long_form.start:long_form.end]
        if index.any_overlap(*match.span()):
            i = by_start.get(match.start())
            if i is None or entities[i].label != _ORGANISATION or entities[i].end != match.end():
                continue
            row = entities[i]
            output[i] = replace(row, raw_label="ORG_ACRONYM_LINK", canonical_text=canonical)
        else:
            output.append(replace(long_form, start=match.start(), end=match.end(),
                                  raw_label="ORG_ACRONYM_LINK", canonical_text=canonical))
    return tuple(sorted(output, key=lambda row: (row.start, row.end)))
