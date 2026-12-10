"""Conservative Estonian country-name aliases used in source linking."""

import re
import unicodedata
from dataclasses import replace
from functools import lru_cache
from importlib.resources import files

_CASE_ENDING = re.compile(r"(?:sse|st|lt|le|ga|ni|l|s)$")
_MAA = re.compile(r"maa(?:sse|st|lt|le|ga|ni|l|s)?$")


@lru_cache(maxsize=1)
def _territory_names() -> dict[str, str]:
    data = files(__package__).joinpath("_country_names_et.tsv").read_text(encoding="utf-8")
    return {name.casefold(): name for line in data.splitlines() if not line.startswith("#")
            for _, name in [line.split("\t", 1)]}


def country_alias(value: str, language: str) -> str | None:
    """Return a known Estonian territory label, not a location identification."""
    if language != "et":
        return None
    key = unicodedata.normalize("NFC", value).strip(" .").casefold()
    names = _territory_names()
    if label := names.get(key):
        return label
    if not key.isalpha():
        return None

    inflection_base = _CASE_ENDING.sub("", key)
    if label := names.get(inflection_base):
        return label
    if compound := _MAA.search(key):
        stem = key[:compound.start()]
        candidates = [stem]
        # Older -maa compounds use the genitive: e.g. -use for -us,
        # or a connecting vowel where the nominative ends in a consonant.
        if len(stem) > 4 and stem[-1:] in "aeiou":
            candidates.append(stem[:-1])
        matches = {label for name in candidates if (label := names.get(name))}
        if len(matches) == 1:
            return matches.pop()
        return None
    if inflection_base != key and inflection_base.endswith("i") and len(inflection_base) > 5:
        return names.get(inflection_base[:-1])
    return None


def annotate_country_aliases(text, entities, language):
    if language != "et":
        return tuple(entities)
    return tuple(replace(row, raw_label="COUNTRY_CASE_ALIAS", canonical_text=country)
                 if row.label == "LOCATION" and not row.canonical_text and
                 (country := country_alias(source := text[row.start:row.end], language)) and country != source
                 else row for row in entities)
