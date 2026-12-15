"""Conservative name-form grouping, separate from identity resolution."""

from collections import Counter, defaultdict
from dataclasses import dataclass
import re
import unicodedata
from typing import Iterable

from ._language import Language

_WORD = re.compile(r"[^\W\d_]+(?:[-’'][^\W\d_]+)*", re.UNICODE)
_VOWELS = "aeiouyäö"
_VOWEL_ENDINGS = ("n","a","ä","an","än","ssa","ssä","sta","stä","lla","llä",
                  "lta","ltä","lle","ksi","na","nä","tta","ttä")
_CONSONANT_ENDINGS = ("i","in","ia","iä","iin","issa","issä","ista","istä","illa","illä",
                      "ilta","iltä","ille","iksi","ina","inä","itta","ittä","ineen","it","eja","ejä",
                      "eihin","ien","eissa","eissä","eista","eistä","eilla","eillä","eille")
_CLITICS = ("kin","kaan","kään")
_NE_ENDINGS = ("n","ssa","ssä","sta","stä","lla","llä","lle","lta","ltä","ksi","na","nä","en","t")


_LITERAL_SUFFIXES = tuple(sorted(set(_VOWEL_ENDINGS + _CONSONANT_ENDINGS)))
_ET_VOWELS = "aeiouõäöü"
_ET_CASE_ENDINGS = ("", "s", "st", "le", "l", "lt", "ks", "ni", "na", "ta", "ga", "t")


def estonian_case_bases(word: str) -> frozenset[str]:
    """Generate regular endings only; the caller must witness the base."""
    word = unicodedata.normalize("NFC",word).casefold()
    if not word.isalpha():
        return frozenset()
    bases = set()
    for ending in _ET_CASE_ENDINGS:
        if not word.endswith(ending):
            continue
        stem = word[:-len(ending)] if ending else word
        if ending and stem and stem[-1] in _ET_VOWELS:
            bases.add(stem)
        if stem.endswith("i") and len(stem)>1 and stem[-2] not in _ET_VOWELS:
            bases.add(stem[:-1])
        if stem.endswith("se") and ending != "t":
            bases.add(stem[:-1]+"k")
        if stem.endswith("nna"):
            bases.add(stem[:-3]+"nd")
    if word.endswith("ske"):
        bases.add(word[:-1])
    return frozenset(base for base in bases if len(base)>=4 and len(base)<len(word))


def finnish_case_bases(word: str) -> frozenset[str]:
    """Return possible case bases; none is a lemma without a witnessed name."""
    word = unicodedata.normalize("NFC", word).casefold()
    if not word.isalpha():
        return frozenset()
    bases = set()
    unclipped = {word}
    for ending in _CLITICS:
        if word.endswith(ending) and len(word)-len(ending) >= 4:
            base = word[:-len(ending)]
            unclipped.add(base)
            bases.add(base)
    for form in unclipped:
        for ending in _LITERAL_SUFFIXES:
            if not form.endswith(ending):
                continue
            base = form[:-len(ending)]
            if len(base) >= 4 and ending in (_VOWEL_ENDINGS if base[-1] in _VOWELS else _CONSONANT_ENDINGS):
                bases.add(base)
        # -nen nominatives have productive -se- / -s- inflection stems.
        for ending in _NE_ENDINGS:
            suffix = "se" + ending
            if form.endswith(suffix) and len(form)>len(suffix):
                bases.add(form[:-len(suffix)] + "nen")
        if form.endswith(("sta","stä")) and len(form)>4:
            bases.add(form[:-3]+"nen")
        for ending,nom in (("mäen","mäki"),("joen","joki")):
            if form.endswith(ending):
                bases.add(form[:-len(ending)] + nom)
    bases.discard(word)
    return frozenset(bases)


@dataclass(frozen=True)
class NameGroup:
    canonical: str
    variants: tuple[tuple[str,int], ...]

    @property
    def count(self) -> int:
        return sum(count for _,count in self.variants)


def group_names(names: Iterable[str], language: Language, *, attach_short: bool = False) -> tuple[NameGroup,...]:
    """Group witnessed name forms; not a claim that two mentions are one person.

    This pass takes strings from one entity type. It supports exact matches
    for all four languages and indexed, witnessed case variants for Estonian and Finnish.
    By default, bare names stay separate from full names. Even when enabled,
    a short name is linked only to a unique compatible full form.
    """
    if language not in {"et","fi","lv","ru"}:
        raise ValueError("Choose Estonian, Finnish, Latvian or Russian")
    if isinstance(names,str):
        raise TypeError("Pass names as an iterable of strings")
    counts = defaultdict(Counter)
    displays = {}
    tokens = {}
    for value in names:
        surface = " ".join(value.split())
        key = unicodedata.normalize("NFC", surface).casefold()
        if not key:
            continue
        counts[key][surface] += 1
        displays.setdefault(key,surface)
        if key not in tokens:
            tokens[key]=tuple(_WORD.findall(key))
    merged = {}
    if language in {"et","fi"}:
        case_bases = estonian_case_bases if language=="et" else finnish_case_bases
        # Index witnessed last words under the exact given-name sequence.
        # Nothing needs all pairs of full names or a guessed surname lemma.
        witnessed = defaultdict(list)
        hypotheses={}
        for key, words in tokens.items():
            if words:
                witnessed[words].append(key)
        for key, words in tokens.items():
            if not words:
                continue
            candidates = {target for base in case_bases(words[-1])
                          for target in witnessed.get((*words[:-1],base),()) if target != key}
            if candidates:
                hypotheses[key]=candidates
                if len(candidates)==1:
                    merged[key]=next(iter(candidates))
        def terminal(key):
            seen=set()
            while key in merged and key not in seen:
                seen.add(key)
                key=merged[key]
            return key if key not in seen else None
        # A clipped clitic form can match both an inflected intermediate
        # form and the nominative; that is safe only when both lead to one.
        for key,candidates in hypotheses.items():
            if key not in merged:
                roots={terminal(candidate) for candidate in candidates}
                if len(roots)==1 and None not in roots and key not in roots:
                    merged[key]=next(iter(roots))
        if attach_short and language=="fi":
            endpoints=defaultdict(set)
            for key,words in tokens.items():
                if key not in merged and len(words)>1:
                    endpoints[words[0]].add(key)
                    endpoints[words[-1]].add(key)
            for key,words in tokens.items():
                if len(words)==1:
                    candidates={target for form in {words[0],*finnish_case_bases(words[0])}
                                for target in endpoints.get(form,())}
                    if len(candidates)==1:
                        merged[key]=candidates.pop()
    result=defaultdict(Counter)
    for key, variants in counts.items():
        # Resolve chains only when the direction stays unambiguous. A cycle
        # isn't evidence for any canonical name.
        target=(terminal(key) or key) if language in {"et","fi"} else key
        result[target].update(variants)
    return tuple(NameGroup(displays[key],tuple(variants.items())) for key,variants in result.items())
