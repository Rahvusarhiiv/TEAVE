"""Conservative Estonian country-name aliases used in source linking."""
import unicodedata
from dataclasses import replace

_COUNTRIES={
    "egiptuse":"Egiptus","egiptus":"Egiptus","iraan":"Iraan","poola":"Poola",
    "gruusia":"Gruusia","prantsus":"Prantsusmaa","prantsusmaa":"Prantsusmaa",
}


def country_alias(value: str, language: str) -> str | None:
    """Reduce known country names and country-case variants, not arbitrary -maa names."""
    if language!="et":
        return None
    value=unicodedata.normalize("NFC",value).strip(" .").casefold()
    if value in _COUNTRIES:
        return _COUNTRIES[value]
    for ending in ("maasse","maast","maalt","maale","maal","maa","isse","asse","ist","ast","is","as","i","s"):
        if value.endswith(ending) and (name:=_COUNTRIES.get(value[:-len(ending)])):
            return name
    return None


def annotate_country_aliases(text, entities, language):
    if language!="et":return tuple(entities)
    return tuple(replace(row,raw_label="COUNTRY_CASE_ALIAS",canonical_text=country)
                 if row.label=="LOCATION" and not row.canonical_text and
                 (country:=country_alias(source:=text[row.start:row.end],language)) and country!=source
                 else row for row in entities)
