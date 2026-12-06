import re

import pytest

from teave import DateSpan, EntitySpan, combine_address_spans


def entities(source, names, label="LOCATION"):
    return [EntitySpan(match.start(),match.end(),label,.9,"B-LOC")
            for name in names for match in re.finditer(re.escape(name),source)]


@pytest.mark.parametrize(("source","names","contains"),[
    ("4215 Piedmont Ave. Oakland 11, Cal., USA.",("Piedmont","Oakland","Cal.","USA."),("4215","Oakland 11","USA")),
    ("Uppsala, Valhallag. 10.",("Uppsala","Valhallag"),("Uppsala","Valhallag. 10")),
    ("Traudaredsgat. 26\nBoras",("Traudaredsgat","Boras"),("Traudaredsgat. 26","Boras")),
    ("Traudaredsgatan 28. A I.\nBoras",("Traudaredsgatan","Boras"),("28. A I","Boras")),
    ("Deelbogatan 23 A\nBoras",("Deelbogatan","Boras"),("23 A","Boras")),
    ("Boras\nDalhogatan 23 A\nBoras",("Dalhogatan","Boras"),("Dalhogatan 23 A","Boras")),
    ("1644 South Eleventh Avenue\nMayvood, Illinois\nUSA.",("Mayvood","Illinois","USA."),("1644","Mayvood","Illinois","USA")),
    ("Odeüsst 15, Upsala",("Odeüsst","Upsala"),("Odeüsst 15","Upsala")),
    ("17b Offenburg / Bad.\nHermannstr 29. I.",("Offenburg","Hermannstr"),("17b Offenburg","29. I")),
    ("29. rue Sauffroy,\nParis 17e, France",("Sauffroy","Paris","France"),("29. rue Sauffroy","Paris 17e","France")),
    ("5864 -43 Ave., Woodside, N. Y. U. S. A.",("Woodside","N. Y.","U. S. A."),("5864 -43","Woodside","U. S. A")),
    ("P. O. BOX 49, NEW YORK 35, N. Y.",("NEW YORK","N. Y."),("P. O. BOX 49","NEW YORK 35")),
    ("42790. Lehigh, et.,\nBaltimore 24. Mk., U. S. A.",("Lehigh","Baltimore","U. S. A."),("42790. Lehigh","Baltimore 24","U. S. A")),
    ("Tallinn, Lossi plats 1",("Tallinn","Lossi plats"),("Tallinn","Lossi plats 1")),
    ("24 Lübeck, Moislinger Allee 8, Britische Besatzungszone, Deutschland",
     ("Lübeck","Moislinger Allee","Deutschland"),("24 Lübeck","Moislinger Allee 8","Besatzungszone")),
    ("Edenview Rd.\nGlen Eden\n69\nAuckland",("Glen Eden","Auckland"),("Edenview Rd. 69","Glen Eden","Auckland")),
    ("Friedhemstorget 20 B. Malmö",("Malmö",),("Friedhemstorget 20 B","Malmö")),
    ("Geislingen/Steige, Württemberg, Deutschland\nSchlosshalde 35-3\nU.S. Zone\nD.P. Camp",
     ("Geislingen/Steige","Württemberg","Deutschland"),("Schlosshalde 35-3","U.S. Zone","D.P. Camp")),
    ("Deer Park side W. L. A. Haniton Clyst. Excter.\nEngland.",
     ("Haniton Clyst","Excter","England"),("Deer Park side","England")),
])
def test_source_postal_block_keeps_numbers_and_places(source,names,contains):
    tag,=combine_address_spans(source,entities(source,names))
    assert tag.raw_label=="ADDRESS_RECONSTRUCTION"
    assert source[tag.start:tag.end].strip()==source.strip()
    assert combine_address_spans(source,(tag,))==(tag,)
    assert all(value in tag.canonical_text for value in contains)
    if "Dalhogatan" in source:
        assert tag.canonical_text.count("Boras")==1


def test_dont_swallow_interposed_person_or_new_paragraph():
    source="Traudaredsgatan 28.\nAda Andersson\n\nBoras"
    tags=combine_address_spans(source,
        entities(source,("Traudaredsgatan","Boras"))+entities(source,("Ada Andersson",),"PERSON"))
    assert next(tag for tag in tags if tag.label=="PERSON").start==source.index("Ada Andersson")
    assert not any(tag.canonical_text and "Boras" in tag.canonical_text for tag in tags)


def test_date_evidence_blocks_a_join_even_if_the_line_looks_like_an_address():
    source="Viimsi, Rohuneeme tee 20. III."
    spans=entities(source,("Viimsi","Rohuneeme tee"))
    date=DateSpan("20. III.","--03-20","day",source.index("20."),len(source),"test")
    assert combine_address_spans(source,spans,dates=(date,))==tuple(spans)


def test_adjacent_address_blocks_stay_separate():
    source="Firstgatan 10\nUppsala\nSecondgatan 12\nBoras"
    spans=entities(source,("Firstgatan","Uppsala","Secondgatan","Boras"))
    assert [a.canonical_text for a in combine_address_spans(source,spans)]==[
        "Firstgatan 10, Uppsala","Secondgatan 12, Boras",
    ]


@pytest.mark.parametrize("separator", ["\n", "\n\n\n"])
def test_next_postal_heading_does_not_extend_a_country_terminated_address(separator):
    source="1644 South Eleventh Avenue\nMayvood, Illinois\nUSA."+separator+"25 Estonia\n10"
    result=combine_address_spans(source,entities(source,("South Eleventh Avenue","Mayvood","Illinois","USA.","Estonia")))
    address, country = result
    assert source[address.start:address.end].endswith("USA.")
    assert source[country.start:country.end]=="Estonia"


def test_street_name_mislabeled_as_person_with_country_tail():
    from teave.browser import prepare_text

    source="13b\nFischhaber str. 61-2\nBAVARIA / GERMANY."
    assert prepare_text(source)==source
    result=combine_address_spans(source,entities(source,("BAVARIA","GERMANY"))
                                +entities(source,("Fischhaber",),"PERSON"))
    address,=result
    assert address.raw_label=="ADDRESS_RECONSTRUCTION"
    assert (address.start,address.end)==(0,len(source))


@pytest.mark.parametrize("source",[
    "Geislingen/Steige, Württemberg, Deutschland\nSchlosshalde 35-3\nU.S. Zone\nD.P. Camp",
    "Deer Park side W. L. A. Haniton Clyst. Excter.\nEngland.",
])
def test_browser_preparation_preserves_physical_postal_breaks(source):
    from teave.browser import prepare_text

    assert prepare_text(source)==source


def test_original_location_spans_can_still_be_requested_from_native_ner():
    from teave import recognize_entities

    source="Uppsala, Valhallag. 10."
    spans=entities(source,("Uppsala","Valhallag"))
    class Model:
        def recognize(self,text,language):
            return spans
    result,=recognize_entities(source,"fi",backend=Model())
    assert result.canonical_text=="Uppsala, Valhallag. 10"
    assert recognize_entities(source,"fi",backend=Model(),combine_addresses=False)==tuple(spans)
