import pytest

from teave import EntitySpan, country_alias, decode_isbn, isbn_registration_group, recognize_datetimes, recognize_entities


def test_isbn_estonian_agency_without_range_file():
    number='9789985408063'
    assert isbn_registration_group(number)==('978-9985','Estonia')
    parts=decode_isbn(number)
    assert (parts.registration_group,parts.group_name,parts.registrant)==('9985','Estonia','')
    assert decode_isbn(number[:-1]+'1') is None


@pytest.mark.parametrize(("text","start","end"),[
    ("Juba 19. sajandi 80-ndail aastail tekkinud","1880","1889"),
    ("29.06.–02.07. 1955.","1955-06-29","1955-07-02"),
])
def test_calendar_range(text,start,end):
    span,=recognize_datetimes(text,'et')
    assert (span.normalized,span.range_end)==(start,end)


def test_ocr_line_number_is_not_a_bce_abbreviation():
    assert not recognize_datetimes("liha!\n\n4Ema jäägu", 'et')
    assert recognize_datetimes("4 e.m.a.",'et')[0].normalized=='-0004'


def test_estonian_alias_survives_ner_offsets():
    variants=('Egiptusemaal','Egiptusemaalt','Egiptusemaa','Egiptusemaale','Iraanis','Poolas',
              'Prantsusmaal','Brasiiliast','Jaapanimaalt','Taanimaal')
    source=' '.join(variants)
    class Model:
        def recognize(self,text,lang):
            return [EntitySpan(text.index(v),text.index(v)+len(v),'LOCATION',.9,'LOC') for v in variants]
    matches=recognize_entities(source,'et',backend=Model())
    assert [row.canonical_text for row in matches]==[
        'Egiptus','Egiptus','Egiptus','Egiptus','Iraan','Poola','Prantsusmaa','Brasiilia','Jaapan','Taani',
    ]
    for unsupported in ('Hiiumaal','Saaremaale','Ameerika','Tartumaalt','Euroopa Liit','tundmatu piirkond'):
        assert country_alias(unsupported,'et') is None
    assert country_alias('Iraanis','fi') is None
