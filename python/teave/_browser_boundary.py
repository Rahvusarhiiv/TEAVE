"""Conservative source-word repairs for token classification spans."""
from dataclasses import replace
import re

from ._dates.span_index import SpanIndex
from ._ner import EntitySpan


_SOURCE_WORD = re.compile(r"[^\W\d_]+", re.UNICODE)
_LV_COURT_SUFFIX=re.compile(r"[ \t]+(?:apgabalties|rajonties|pilsētas[ \t]+ties)(?:a|as|ai|u|ā)\b",re.I)


def repair_institution_boundaries(text, entities, language):
    """Recover a named Latvian court when NER tagged only its locality."""
    if language!="lv":
        return tuple(entities)
    index=SpanIndex(entities)
    rows=[]
    for row in entities:
        if (row.label=="LOCATION" and text[row.start:row.start+1].isupper()
                and (suffix:=_LV_COURT_SUFFIX.match(text,row.end))
                and not index.any_overlap(row.end,suffix.end())):
            row=replace(row,end=suffix.end(),label="ORGANIZATION",raw_label="SOURCE_INSTITUTION_BOUNDARY_REPAIR",
                        canonical_text=None)
        rows.append(row)
    return tuple(rows)


def repair_subword_boundaries(text: str, entities: list[EntitySpan]) -> list[EntitySpan]:
    """Reunite model fragments INSIDE a source word, not adjacent names.

    No name dictionary or annotated boundaries are consulted. Expansion needs
    at least 65% letter coverage and a name-cased source word. Lowercase words
    need corroborating fragments of the same type. Competing labels block it.
    This does not fuse names across whitespace, commas or conjunctions.
    """
    if not text or not entities:
        return list(entities)
    # A URL/email fragment is not a named person/institution/place. Filtering
    # before stemming prevents dictionaries manufacturing names from hosts.
    electronic=SpanIndex(list(re.finditer(
        r'(?:https?://|www\.)[^\s<>]{1,2048}|(?<![\w.@-])[^\s@<>]{1,64}@[^\s@<>]{1,253}\.[^\s@<>]{2,63}|(?<![\w@.-])(?:[\w-]{1,63}\.){1,10}(?:ee|fi|lv|ru|com|org|net|eu|edu|gov|io|uk|de|fr|se|no)(?!\w)',text,re.I)),start=lambda m:m.start(),end=lambda m:m.end())
    entities=[e for e in entities if not any(r.start()<=e.start and e.end<=r.end() for r in electronic.overlaps(e.start,e.end))]
    ordered = sorted(entities, key=lambda e: (e.start, e.end))
    index = SpanIndex(ordered)
    proposals = []
    cursor = 0
    for word in _SOURCE_WORD.finditer(text):
        while cursor < len(ordered) and ordered[cursor].end <= word.start():
            cursor += 1
        overlapping = []
        i = cursor
        while i < len(ordered) and ordered[i].start < word.end():
            if ordered[i].end > word.start():
                overlapping.append(ordered[i])
            i += 1
        if not overlapping or len({e.label for e in overlapping}) != 1:
            continue
        covered = set()
        for e in overlapping:
            covered.update(range(max(e.start, word.start()), min(e.end, word.end())))
        if len(covered) < 3 or len(covered)/len(word[0]) < .65:
            continue
        if not word[0][:1].isupper() and len(overlapping) < 2:
            continue
        start = min(word.start(), *(e.start for e in overlapping))
        end = max(word.end(), *(e.end for e in overlapping))
        if len(overlapping) == 1 and (start, end) == (overlapping[0].start, overlapping[0].end):
            continue
        proposals.append((start, end, overlapping))
    # One model span may touch several words. Combine intersecting proposals
    # once so a longer phrase cannot produce overlapping repaired copies.
    clusters = []
    for start, end, members in proposals:
        if clusters and start < clusters[-1][1]:
            old_start, old_end, old_members = clusters[-1]
            clusters[-1] = (old_start, max(old_end, end), old_members+members)
        else:
            clusters.append((start, end, members))
    consumed = set()
    repaired = []
    for start, end, members in clusters:
        # A competing tag in the proposed gap blocks a cross-type absorption.
        if any(e.label != members[0].label for e in index.overlaps(start, end)):
            continue
        unique = {id(e): e for e in members}
        consumed.update(unique)
        first = next(iter(unique.values()))
        repaired.append(replace(first, start=start, end=end,
                                score=min(e.score for e in unique.values()),
                                raw_label="SOURCE_WORD_BOUNDARY_REPAIR"))
    result = sorted([e for e in entities if id(e) not in consumed]+repaired,
                    key=lambda e: (e.start, e.end))
    joined = []
    for right in result:
        left = joined[-1] if joined else None
        # The period of a first-name initial may be labelled O. It is still
        # part of the written name, including compact "A.Surname" forms.
        if (left and left.label == right.label == "PERSON"
                and left.end - left.start == 1 and text[left.start:left.end].isupper()
                and (left.start == 0 or not text[left.start-1].isalpha())
                and text[right.start:right.start+1].isupper() and right.end - right.start >= 3
                and re.fullmatch(r"\.[ \t]*", text[left.end:right.start])
                and not any(e.label != "PERSON" for e in index.overlaps(left.start, right.end))):
            joined[-1] = replace(left, end=right.end,
                                 score=min(left.score, right.score), raw_label="SOURCE_INITIAL_REPAIR")
        else:
            joined.append(right)
    return joined
