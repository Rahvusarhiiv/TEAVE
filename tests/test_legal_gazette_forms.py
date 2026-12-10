import pytest

from teave import recognize_datetimes, recognize_entities
from teave._ner import EntitySpan


@pytest.mark.parametrize(("text", "values"), [
    ("Samal veebruarikuul (1918)", [("1918-02", None, None)]),
    ("Päev hiljem, 25/II kella üheksa", [("--02-25", None, "09:00")]),
    ("1919\nmärtsi kuul", [("1919-03", None, None)]),
    ("1905 aast.", [("1905", None, None)]),
    ("Ükstuhat üheksasaja üleksateistkümmnendamal\naastal augusti kuu kahekümmne kaheksanda-\nmal päewal",
     [("1919-08-28", None, None)]),
    ("Tuhat üheksasaja üheksateistkümmnendel aastal\naugusti kuu 28 päewal", [("1919-08-28", None, None)]),
    ("Tuhat üheksasada kahekümne\nneljanda aasta septembri kuu 4 päeval", [("1924-09-04", None, None)]),
    ("1917 ning 1918 a.", [("1917", None, None),("1918", None, None)]),
    ("1918 a.jaanuaril", [("1918-01", None, None)]),
    ("1918 a.veebruaril", [("1918-02", None, None)]),
    ("1918 a. veebruari algul", [("1918-02-01", "1918-02-10", None)]),
    ("1919 a. oktoobrikuu viimaseil\npäivil", [("1919-10-21", "1919-10-31", None)]),
    ("1919 aastal. Üritus 10-14 novembril s.a.", [("1919", None, None),("1919-11-10","1919-11-14", None)]),
    ("28-mal novembril 1920 a.", [("1920-11-28", None, None)]),
    ("1918 aas\ntast kuni 1919 a. sügiseni", [("1918", "1919-11", None)]),
    ("1919 a.keva-\ndel", [("1919-03", "1919-05", None)]),
    ("1919 a.augusti keskpäivil", [("1919-08-11", "1919-08-20", None)]),
    ("1918 a.novembrist 1919 a.aprillini", [("1918-11", "1919-04", None)]),
    ("1918 a.märtsist 1919 a.löpu-\nni", [("1918-03", "1919", None)]),
    ("n.a. N 1019 - 1932 a),", [("1932", None, None)]),
    ("1925 a., 13 augustil.", [("1925-08-13", None, None)]),
])
def test_archival_date_spans(text,values):
    rows=recognize_datetimes(text,"et")
    assert [(r.normalized,r.range_end,r.time) for r in rows]==values
    assert all(text[r.start:r.end]==r.text for r in rows)


def test_month_qualifiers_use_disclosed_display_bounds():
    for text in ("1918 a. veebruari algul","1919 a. oktoobrikuu viimaseil\npäivil","1919 a.augusti keskpäivil"):
        row,=recognize_datetimes(text,"et")
        assert row.text==text and row.range_end and "bounds are conventions" in row.temporal_note


def test_finnish_and_latvian_archive_clocks():
    fi=recognize_datetimes("1 p:nä marraskuuta 1925. Helsingissä, maaliskuun 22 p:nä 1927.","fi")
    assert [r.normalized for r in fi]==["1925-11-01","1927-03-22"]
    lv=recognize_datetimes("ka 13. oktobrī 1925. g.,\npulksten 12 dienā, Rīgā, 22. septembrī 1925. g.","lv")
    assert [(r.normalized,r.time) for r in lv]==[("1925-10-13","12:00"),("1925-09-22",None)]


def test_source_witness_repairs_latvian_court_and_address_but_not_city():
    text="Rīgas apgabaltiesas 8. iecirkņa tiesu izpildītājs Rīgā, Bruņinieku\nielā Ne 73, dz. 1."
    class Model:
        def recognize(self, value, language):
            return [EntitySpan(value.index(term),value.index(term)+len(term),"LOCATION",.8,"LOC")
                    for term in ("Rīgas","Rīgā","Bruņinieku\nielā")]
    rows=recognize_entities(text,"lv",backend=Model())
    assert [(r.label,text[r.start:r.end]) for r in rows]==[
        ("ORGANIZATION","Rīgas apgabaltiesas"),("LOCATION","Rīgā"),("LOCATION","Bruņinieku\nielā Ne 73, dz. 1")]
