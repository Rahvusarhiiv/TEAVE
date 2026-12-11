import asyncio
import json

import pytest

from teave import EntitySpan, country_alias, decode_isbn, isbn_registration_group, recognize_datetimes, recognize_entities
from teave.browser import BrowserAnalyzer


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


@pytest.mark.parametrize(("language","variants"),[
    ('et',{'Egiptusemaal':'Egiptus','Egiptusemaalt':'Egiptus','Egiptusemaa':'Egiptus',
           'Egiptusemaale':'Egiptus','Iraanis':'Iraan','Poolas':'Poola','Prantsusmaal':'Prantsusmaa',
           'Brasiiliast':'Brasiilia','Jaapanimaalt':'Jaapan','Taanimaal':'Taani'}),
    ('fi',{'Suomessa':'Suomi','Suomeen':'Suomi','Egyptiin':'Egypti','Ranskasta':'Ranska',
           'Ruotsiin':'Ruotsi','Virosta':'Viro','Islannissa':'Islanti','Venäjällä':'Venäjä'}),
    ('lv',{'Latvijā':'Latvija','Somijā':'Somija','Igaunijas':'Igaunija',
           'Ēģiptē':'Ēģipte','Franciju':'Francija','Polijā':'Polija'}),
    ('ru',{'Египте':'Египет','России':'Россия','Францией':'Франция','Польши':'Польша',
           'Германию':'Германия','Китае':'Китай','Ираном':'Иран','Японию':'Япония'}),
])
def test_country_case_survives_ner_offsets(language,variants):
    source='🪆 '+' | '.join(variants)
    offsets=[]
    start=2
    for form in variants:
        offsets.append((start,start+len(form)))
        start+=len(form)+3
    class Model:
        def recognize(self,text,lang):
            return [EntitySpan(start,end,'LOCATION',.9,'LOC') for start,end in offsets]
    async def infer(request):
        return json.dumps({'device':'wasm','dtype':'fp32','decoder':'crf' if language=='ru' else 'argmax',
                           'entities':[{'start':start,'end':end,'label':'LOCATION','score':.9,'raw_label':'LOC'}
                                       for start,end in offsets]})
    native=recognize_entities(source,language,backend=Model())
    browser=asyncio.run(BrowserAnalyzer(infer).analyze(source,language,tasks=('ner',))).analysis.entities
    expected=list(variants.items())
    for matches in (native,browser):
        assert [(source[row.start:row.end],row.canonical_text) for row in matches]==expected


@pytest.mark.parametrize(("language","name","not_countries"),[
    ('et','Lõuna-Aafrika Vabariik',('Hiiumaal','Saaremaale','Ameerika','Tartumaalt','Euroopa Liit','tundmatu piirkond')),
    ('fi','Uusi-Seelanti',('Helsingissä','Tampereelle','Turusta','Kanada 7','tähän maahan')),
    ('lv','Jaunzēlande',('Rīgā','Liepājā','Daugavpilī','Latvijas iela')),
    ('ru','Новая Зеландия',('Москве','Санкт-Петербурге','Лондоне','Казани','улица Франции')),
])
def test_exact_country_labels_and_unrelated_ner_surfaces(language,name,not_countries):
    assert country_alias(name.upper(),language)==name
    for unsupported in not_countries:
        assert country_alias(unsupported,language) is None
    assert country_alias('Iraanis','fi') is None


def test_normalization_preserves_non_location_and_existing_canonical_values():
    source='Suomessa | Suomessa'
    class Model:
        def recognize(self,text,lang):
            return [EntitySpan(0,8,'ORGANIZATION',.9,'ORG'),
                    EntitySpan(11,19,'LOCATION',.9,'LOC',canonical_text='Original lookup')]
    rows=recognize_entities(source,'fi',backend=Model(),combine_addresses=False)
    assert [row.canonical_text for row in rows]==[None,'Original lookup']
