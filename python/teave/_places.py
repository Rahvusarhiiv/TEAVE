"""Conservative country-name aliases used in source linking."""

import re
import unicodedata
from collections.abc import Iterator
from dataclasses import replace
from functools import lru_cache
from importlib.resources import files

from ._language import SUPPORTED_LANGUAGES
from ._spacing import matching_text

_CASE_ENDING = re.compile(r"(?:sse|st|lt|le|ga|ni|l|s)$")
_MAA = re.compile(r"maa(?:sse|st|lt|le|ga|ni|l|s)?$")


def _key(value: str, language: str) -> str:
    value = unicodedata.normalize("NFC", matching_text(value)).strip(" .").casefold()
    return value.replace("ё", "е") if language == "ru" else value


@lru_cache(maxsize=1)
def _territory_table() -> dict[str, tuple[str, ...]]:
    data = files(__package__).joinpath("_country_names.tsv").read_text(encoding="utf-8")
    rows = (line.split("\t") for line in data.splitlines() if line and not line.startswith("#"))
    _, *locales = next(rows)
    columns = zip(*(row[1:] for row in rows), strict=True)
    return dict(zip(locales, columns, strict=True))


def _finnish_forms(name: str) -> Iterator[str]:
    if not name or name[-1] not in "aeiouyäö":
        return
    # Modern country names ending in -mi can have a genitive stem in -me;
    # Finnish consonant gradation also changes -nti to -nni in oblique cases.
    oblique = name[:-1] + "e" if name.endswith("mi") else name
    weak = re.sub(r"nti$", "nni", oblique)
    vowel = "a" if any(c in "aou" for c in name) else "ä"
    for suffix in ("n", "lle", "ksi", f"ss{vowel}", f"st{vowel}", f"ll{vowel}", f"lt{vowel}"):
        yield weak + suffix
    yield oblique + f"n{vowel}"
    if name.endswith("mi"):
        yield oblique + oblique[-1] + "n"
    elif name[-1] == name[-2]:
        yield name + f"h{name[-1]}n"
    else:
        yield name + name[-1] + "n"


def _latvian_forms(name: str) -> Iterator[str]:
    for ending, suffixes in (
        ("as", ("ās", "u", "ām")), ("es", ("ēs", "u", "ēm")),
        ("a", ("as", "ai", "u", "ā")), ("e", ("es", "ei", "i", "ē")),
        ("s", ("a", "am", "u", "ā")),
    ):
        if name.endswith(ending):
            for suffix in suffixes:
                yield name[:-len(ending)] + suffix
            break


def _russian_forms(name: str) -> Iterator[str]:
    for ending, suffixes in (
        ("ия", ("ии", "ию", "ией", "иею")),
        ("ья", ("ьи", "ье", "ью", "ьей")),
        ("а", (("и" if name[-2] in "гкхжчшщ" else "ы"), "е", "у", "ой", "ою")),
        ("я", ("и", "е", "ю", "ей", "ею")),
        ("ь", ("и", "ью", "я", "ю", "ем", "е")),
        ("й", ("я", "ю", "ем", "е")),
    ):
        if name.endswith(ending):
            for suffix in suffixes:
                yield name[:-len(ending)] + suffix
            return
    if name[-1] in "бвгджзклмнпрстфхцчшщ":
        # A fleeting -е- before the final consonant can disappear in the
        # oblique stem. Try that narrowly between consonants; the index drops
        # forms that match more than one territory.
        stems = [name]
        if re.search(r"[бвгджзклмнпрстфхцчшщ]е[клнтц]$", name):
            stems.append(name[:-2] + name[-1])
        for stem in stems:
            for suffix in ("а", "у", "ом", "е"):
                yield stem + suffix


_CASE_FORMS = {"fi": _finnish_forms, "lv": _latvian_forms, "ru": _russian_forms}


@lru_cache(maxsize=len(SUPPORTED_LANGUAGES))
def _territory_index(language: str) -> tuple[dict[str, str], dict[str, str]]:
    names = _territory_table()[language]
    matches: dict[str, set[str]] = {}
    forms: dict[str, set[str]] = {}
    form_generator = _CASE_FORMS.get(language)
    for label in names:
        key = _key(label, language)
        matches.setdefault(key, set()).add(label)
        if form_generator and len(key) >= 4 and key.isalpha():
            for form in form_generator(key):
                forms.setdefault(form, set()).add(label)
    return (
        {key: next(iter(labels)) for key, labels in matches.items() if len(labels) == 1},
        {key: next(iter(labels)) for key, labels in forms.items()
         if key not in matches and len(labels) == 1},
    )


def country_alias(value: str, language: str) -> str | None:
    """Return a known territory label, not a geographic identification."""
    if language not in SUPPORTED_LANGUAGES:
        return None
    key = _key(value, language)
    names, forms = _territory_index(language)
    if label := names.get(key):
        return label
    if language != "et":
        return forms.get(key)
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
    if language not in SUPPORTED_LANGUAGES:
        return tuple(entities)
    return tuple(replace(row, raw_label="COUNTRY_CASE_ALIAS", canonical_text=country)
                 if row.label == "LOCATION" and not row.canonical_text and
                 (country := country_alias(source := text[row.start:row.end], language)) and country != source
                 else row for row in entities)
