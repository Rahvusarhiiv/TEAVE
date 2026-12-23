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


def _case_keys(words):
    """Propose stems, but never invent a canonical spelling from a suffix."""
    for i,word in enumerate(words):
        stems = set()
        for ending in ("sse","s","st","le","l","lt","ks","ni","na","ta","ga","t",""):
            if not word.endswith(ending):
                continue
            stem = word.removesuffix(ending)
            if len(stem) < 4:
                continue
            stems.add(stem)
            # Genitive vowel, weak grade d/t, -us : -use, -ne : -se.
            if stem.endswith(("a","e","i","u")):
                stems.add(stem[:-1])
            if stem.endswith("du"):
                stems.add(stem[:-2]+"t")
            if stem.endswith("se"):
                stems.add(stem[:-2]+"ne")
        for stem in stems:
            yield "".join((*words[:i],stem,*words[i+1:]))


def _organisation_variants(text, entities):
    """Retain source offsets; only join OCR variants with a unique, repeated anchor."""
    forms = defaultdict(list)
    clean = {}
    kept = []
    for row in entities:
        raw = text[row.start:row.end]
        if row.label == "LOCATION" and raw.casefold().rstrip(".") == "tall" and text[row.start:row.end+1].startswith("Tall."):
            row = replace(row, canonical_text="Tallinn", raw_label="COUNTRY_CASE_ALIAS")
        if row.label == _ORGANISATION:
            surface = re.sub(r"[-=]\s+(?=[a-zõäöü])", "", raw.strip())
            if len("".join(_WORD.findall(surface))) < 2:
                continue
            if len(surface) <= 120 and not row.canonical_text:
                # Compound spellings are comparison keys, not rewritten evidence.
                key = "".join(_WORD.findall(surface)).casefold()
                if not surface.isupper():
                    key=key.replace("w","v")
                forms[key].append(row.start)
                clean[row.start]=(surface,key)
        kept.append(row)
    observed = set(forms)
    for key in sorted(observed, key=lambda k: (len(k), k), reverse=True):
        surface = clean[forms[key][0]][0]
        if surface.isupper() or len(key)<6:
            continue
        words = _WORD.findall(surface.casefold().replace("w","v"))
        candidates = {k for k in _case_keys(words) if k in forms and k != key}
        if len(candidates)==1:
            target = candidates.pop()
            for pos in forms.pop(key):
                forms[target].append(pos)
                clean[pos]=(clean[pos][0],target)
    anchors = defaultdict(set)
    # Deletion signatures find one-character corruptions without all-pairs comparisons.
    for key, occurrences in forms.items():
        if 10 <= len(key) <= 50 and len(occurrences)>=2:
            for i in range(len(key)):
                anchors[key[:i]+key[i+1:]].add(key)
    canonical = {}
    for key, occurrences in forms.items():
        name = min((clean[pos][0] for pos in occurrences),
                   key=lambda s:(len(s),"w" in s.casefold(),s.count(" ")))
        canonical[key] = name
    for row in kept:
        if row.start in clean and row.label == _ORGANISATION:
            _,key=clean[row.start]
            if 10 <= len(key) <= 50 and len(forms[key])==1:
                possible = {k for i in range(len(key)) for k in anchors.get(key[:i]+key[i+1:],())
                            if k[-6:]==key[-6:] and sum(a!=b for a,b in zip(k,key))==1}
                if len(possible)==1:
                    key=possible.pop()
            if canonical[key]!=text[row.start:row.end]:
                row=replace(row,canonical_text=canonical[key],raw_label="ORG_SPELLING_LINK")
        yield row


def link_organisation_acronyms(text, entities, language):
    if language != "et":
        return tuple(entities)
    entities = tuple(_organisation_variants(text, entities))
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
