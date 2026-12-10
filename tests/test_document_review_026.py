import pytest

from teave import EntitySpan, combine_address_spans, recognize_datetimes, recognize_pii
from teave._acronyms import link_organisation_acronyms


@pytest.mark.parametrize(("source", "expected"), [
    ("Juuni lõpus 1992 valis", [("1992-06-21", "1992-06-30")]),
    ("ja veebuaris 2005 esitati", [("2005-02", None)]),
    ("parlamenti kevadel 2000 ja", [("2000-03", "2000-05")]),
    ("märtsis-aprillis 2000", [("2000-03", "2000-04")]),
    ("1980. aastate lõpp", [("1986", "1989")]),
    ("1989–16. JUUNI 1993", [("1989", "1993-06-16")]),
    ("vastu 2002. ja jõustus 2003. aastal", [("2002", None), ("2003", None)]),
    ("12. novembri koosolekul 1991. aastal", [("1991-11-12", None)]),
    ("jätkuprojekt alustab 2012. aasta juunis ja kestab 2014. aasta oktoobrini.", [("2012-06", "2014-10")]),
    ("alustada reorganiseerimisega 1. jaanuaril 1992 ja lõpetada see 1. septembriks samal aastal",
     [("1992-01-01", "1992-09-01")]),
])
def test_shared_fields(source, expected):
    assert [(d.normalized,d.range_end) for d in recognize_datetimes(source, 'et')] == expected


def test_chronological_partial_days_keep_the_witnessed_year():
    source = ("9. septembril 1996 otsustas juhatus.\n\n"
              "17. septembril otsustas Vabariigi Valitsus.\n\n"
              "18. septembril kiitis nõukogu põhikirja heaks.\n\n"
              "19. septembril teatas ülikool. Enne 27. septembrit.\n\n"
              "20. septembril toimunud läbirääkimised.")
    dates=recognize_datetimes(source,'et')
    assert [d.normalized for d in dates] == [f"1996-09-{d:02}" for d in (9,17,18,19,27,20)]
    assert "1996" not in dates[-1].text
    assert recognize_datetimes("17. septembril otsustas Vabariigi Valitsus.",'et')[0].normalized == "--09-17"


@pytest.mark.parametrize(("source", "tag", "canonical"), [
    ("Kehra alewis, Uus tn. No 9", "Kehra", "Uus tänav 9, Kehra"),
    ("Ehte t. N 2", "Ehte", "Ehte tee 2"),
    ("Uus-Sadama t. N 1", "Uus-Sadama", "Uus-Sadama tee 1"),
    ("Puusepa 6", "Puusepa", "Puusepa 6"),
    ("Pärnu mnt 41A, 10119 Tallinn", "Pärnu", "Pärnu mnt 41A, 10119 Tallinn"),
])
def test_postal_numbers(source, tag, canonical):
    spans = combine_address_spans(source, [EntitySpan(0,len(tag),'LOCATION',1.,'LOC')])
    assert [(s.start,s.end,s.canonical_text) for s in spans] == [(0,len(source),canonical)]


def test_service_phone_and_isbn_checksums():
    source = 'Perearsti infotelefon 1220; lasteabitelefonil 11 6111; ISBN 0-8044-2957-X; 9780306406157; ISBN 9780306406158.'
    assert [(source[p.start:p.end],p.label) for p in recognize_pii(source,'et')] == [
        ('1220','PHONE_NUMBER'),('11 6111','PHONE_NUMBER'),
        ('0-8044-2957-X','ISBN'),('9780306406157','ISBN')]
    assert not recognize_pii('Kirje nr 1220.', 'et')


@pytest.mark.parametrize(("long_form", "short_form"), [
    ('Isemajandava Eesti', 'IME'), ('Eesti Arstide Liidu', 'EALi'),
])
def test_acronym_requires_a_witnessed_organisation(long_form, short_form):
    source = f"{long_form} ({short_form}) ning {short_form} uus plaan."
    entities = [EntitySpan(0,len(long_form),'ORGANIZATION',1.,'ORG')]
    rows = link_organisation_acronyms(source,entities,'et')
    assert [(source[row.start:row.end],row.canonical_text) for row in rows] == [
        (long_form,None),(short_form,long_form),(short_form,long_form)]
    assert not link_organisation_acronyms(source,[],'et')
