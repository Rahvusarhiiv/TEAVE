import pytest

from teave import recognize_datetimes
from teave.browser import classify_date_cue
from teave._acronyms import link_organisation_acronyms
from teave._addresses import combine_address_spans
from teave._ner import EntitySpan


@pytest.mark.parametrize("line", [
    "/ 2.16 / 4.50 /", "/ 24.10 / 5.50 /", "24.20 / 2.72 /", "/ 2.03 /1.02 /",
    "/ 6 / 8 / 53 /", ". 12 / 5 / 58 /", "/ 86 / 6 / 1 / 68 / 157 /",
    "/ 47 /—/ 1 / 2 / 10 /—/ /", "/ 103 / 29 / 12 / 10 / 27 /",
    "aasta 1000 marka kuus", "aastal 1000 m.",
])
def test_numeric_rows_are_not_calendar_dates(line):
    assert not recognize_datetimes(line,"et")


def test_calendar_and_event_evidence():
    text="Nr Kümnendal augustil tuhat üheksada kakskümmend ilmusid"
    day,=recognize_datetimes(text,"et")
    assert day.normalized=="1920-08-10"
    for text,category in [('„Riigi Teataja" nr. 30 31, 1019. a.',"Media or public presentation"),
                          ("ARVE NR: 03125834 KUUPAEV: 22. 11.2026","Transaction")]:
        day,=recognize_datetimes(text,"et")
        assert classify_date_cue(text,day).label==category


def mentions(text,names,label):
    return [EntitySpan(text.index(v),text.index(v)+len(v),label,1,label) for v in names]


@pytest.mark.parametrize("text,names",[
    ("Tallinnas, Laial tän. nr. 45, kõrt. 4",["Tallinnas","Laial"]),
    ("Tallinnas, Laial tän nr. 9",["Tallinnas","Laial"]),
    ("Laial tän. nr. 5. Tallinnas",["Laial","Tallinnas"]),
    ("Laia tänawasse nr. 12",["Laia"]),
    ("Laia ja Tolli uul. nurgal",["Laia","Tolli"]),
    ("Rak- weres, Laial uulitsal",["weres","Laial"]),
])
def test_address_coverage(text,names):
    span,=combine_address_spans(text,mentions(text,names,"LOCATION"))
    assert text[span.start:span.end]==text


def test_organisation_variants_are_not_global_renames():
    names=["Riigi Teataja","Riigi Teatajas","Miigi Teataja","R iigi Tea- taja",
           "Rahwaste liit","Rahvasteliit","Wene Ajutine Walitsus","Eesti Ajutine Valitsus","A."]
    text="; ".join(names)
    rows=link_organisation_acronyms(text,mentions(text,names,"ORGANIZATION"),"et")
    keys=[row.canonical_text or text[row.start:row.end] for row in rows]
    assert keys[:4]==["Riigi Teataja"]*4
    assert keys[4]==keys[5]
    assert keys[6]!=keys[7]
    assert len(keys)==8
