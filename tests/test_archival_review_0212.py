import pytest
from teave import recognize_datetimes, recognize_pii
from teave._acronyms import link_organisation_acronyms
from teave._addresses import combine_address_spans
from teave._ner import EntitySpan


@pytest.mark.parametrize("text,start,end", [
    ("1984 /85 majandusaastal", "1984", "1985"),
    ("juulist septembrini 2005", "2005-07", "2005-09"),
])
def test_periods(text,start,end):
    span, = recognize_datetimes(text, "et")
    assert (span.text,span.normalized,span.range_end)==(text,start,end)


def test_address():
    text="AS; Lastekodu 46, Tallinn, Harju maakond, Eesti; Reg"
    parts=[EntitySpan(text.index(s),text.index(s)+len(s),"LOCATION",1,"LOC")
           for s in ("Lastekodu","Tallinn","Harju","Eesti")]
    span, = combine_address_spans(text,parts)
    assert text[span.start:span.end]==text.split("; ")[1]


def test_witnessed_cases():
    names=["Põhjala Selts", "Põhjala Seltsile", "Linna Muuseum", "Linna Muuseumis",
           "Ajutine Selts", "Ajutise Selts"]
    text="; ".join(names)
    parts=[EntitySpan(text.index(s),text.index(s)+len(s),"ORGANIZATION",1,"ORG") for s in names]
    rows=link_organisation_acronyms(text,parts,"et")
    assert [r.canonical_text or text[r.start:r.end] for r in rows]==[names[0]]*2+[names[2]]*2+[names[4]]*2


@pytest.mark.parametrize("url",["www.\nopengroup.org","https://www.\nopengroup.org","https://scaledagi-\nleframework.com",
                                "https://copilot.microsoft.com/\n137","https://itbac.eu/lukka-\nme-umber/"])
def test_wrapped_urls(url):
    text="📜 "+url+"."
    span, = recognize_pii(text,"et")
    assert text[span.start:span.end]==url
