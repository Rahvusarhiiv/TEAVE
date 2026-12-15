import pytest

from teave import payment_card_networks, recognize_datetimes, recognize_pii
from teave.browser import classify_date_cue


@pytest.mark.parametrize("source,expected",[
    ("Äripäewiti kella 9—1 ja 4 —6 p. l.", [("09:00","13:00",(0,1,2,3,4)),("16:00","18:00",(0,1,2,3,4))]),
    ("püha-\npäewiti kella 9 —11 hom.",[("09:00","11:00",(6,))]),
    ("awatuid äripäiwiti kella 9\nhomm. kella 8 õht.",[("09:00","20:00",(0,1,2,3,4))]),
    ("õhtu-\nsel ajal kella 4—7 wahel",[("16:00","19:00",())]),
    ("õhtul kella\n4 ja 7 wahel",[("16:00","19:00",())]),
    ("kohalise aja järele 3 ja 6 wahel",[("03:00","06:00",())]),
    ("kontor awatud kella 9—2.",[("09:00","14:00",())]),
    ("õhtu kell üheksa ja",[("21:00",None,())]),
    ("kell kaks päewal ära",[("14:00",None,())]),
])
def test_archival_opening_hours(source,expected):
    rows=recognize_datetimes(source,"et")
    assert [(row.time,row.time_end,row.weekdays) for row in rows]==expected
    assert all(source[row.start:row.end]==row.text for row in rows)


def test_archival_calendar_layouts():
    def values(text):
        return [(d.normalized,d.range_end) for d in recognize_datetimes(text,"et")]
    assert values("8., 9.\nja 10. weebruariks 1919. a.")==[(f"1919-02-{n:02}",None) for n in (8,9,10)]
    assert values("1918. a. weebruarikuu\n24. päewani")==[("1918-02-24",None)]
    assert values("1. detsembrist 1918 a. kuni 2. märtsini 1919 a.")==[("1918-12-01","1919-03-02")]
    assert values("detsembris\nkilow.-tundisid 7 12 17 21 24 26 27 28 29 30\njaanuaris\nkilow.-tundisid 6 10 14 17 19 20 21 22 23 24\nweebruaris\nkilow.-tundisid 5 8 11 13 14 15 16 17 18 19")==[("--12",None),("--01",None),("--02",None)]


@pytest.mark.parametrize("text,label",[
    ("Kuulu-\ntas 24. weebruaril","Media or public presentation"),
    ("Teataja nr. 7\n12. märtsist 1917.","Media or public presentation"),
    ("Neljapäewal, 28. nowembril 1918.\nNr. 2\nKolmas trükk.","Media or public presentation"),
    ("koosolekul. 24. nowembril 1918. a.","Event"),
    ("astub 20. now. kokku","Event"),
    ("kaelakohtu sead. 1909.","Legal or government decision"),
    ("18. now. 1918.\nAlla kirjutanud","Document or signature"),
    ("Tähtajaga 1. juunil 1919","Deadline"),
    ("wõtab esialgul\nwastu kella 10—12 e. l.","Service or work"),
])
def test_archival_event_labels(text,label):
    row,=recognize_datetimes(text,"et")
    assert classify_date_cue(text,row).label==label


def test_payment_card_formats_and_checksum():
    assert payment_card_networks("4111 1111 1111 1111")==("Visa",)
    assert payment_card_networks("4111 1111 1111 1112")==()
    assert payment_card_networks("2223000048400011")==("Mastercard",)
    assert payment_card_networks("378282246310005")==("American Express",)
    assert payment_card_networks("6221260000000000")==("Discover","UnionPay")
    text="💳 4111 1111 1111 1111; card 4111 1111 1111 1112; test 79927398713"
    hit,=[row for row in recognize_pii(text,"et") if row.label=="CREDIT_CARD"]
    assert text[hit.start:hit.end]=="4111 1111 1111 1111"
    assert hit.networks==("Visa",)
