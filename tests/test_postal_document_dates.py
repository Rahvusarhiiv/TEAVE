import pytest

from teave import recognize_datetimes


@pytest.mark.parametrize(("source", "expected"), [
    ("6. näärikuul 1949", "1949-01-06"),
    ("5,IV.1949", "1949-04-05"),
    ("12. 11, 46. a.", "1946-11-12"),
    ("1.' juulil 1919. a.", "1919-07-01"),
])
def test_archival_month_case_and_roman_punctuation(source, expected):
    date, = recognize_datetimes(source, "et")
    assert date.normalized == expected
    assert (date.start, date.end) == (0, len(source))


@pytest.mark.parametrize(("source","expected"),[
    ("10 ja 15. sept\ns.a.", ["--09-10","--09-15"]),
    ("3., 4. ja 5. mail 1919. a.", ["1919-05-03","1919-05-04","1919-05-05"]),
    ("30/31.dets. 1931.a.", ["1931-12-30","1931-12-31"]),
])
def test_shared_fields_do_not_discard_earlier_days(source,expected):
    results=recognize_datetimes(source,"et")
    assert [d.normalized for d in results]==expected
    assert all(source[d.start:d.end]==d.text for d in results)


def test_estonian_ocr_duration_resolves_both_endpoints():
    span,=recognize_datetimes("Alatas 1. okdoobrest kunne 31 Dedsember 1946a","et")
    assert (span.normalized,span.range_end)==("1946-10-01","1946-12-31")


def test_clock_with_slash_date_and_hour_only_range():
    span,=recognize_datetimes("7/6. kell 13.30.","et")
    assert (span.normalized,span.time)==("--06-07","13:30")
    span,=recognize_datetimes("tuleval laupäeval 12 apr. kell 19-22ni.","et")
    assert (span.weekday,span.normalized,span.time,span.time_end)==(5,"--04-12","19:00","22:00")
    from teave.browser import date_month_mask_ranges
    assert "laupäeval" in [span.text[a:b] for a,b in date_month_mask_ranges(span,"et")]


def test_clock_source_is_explicit_or_coordinated_with_a_labelled_clock():
    text="välja kell 13.00 ja\nNorrköpingis oleks 1515. Kõne algus on kell 17 00, siis\nsaab kella 2032 rongiga"
    assert [(d.normalized,d.precision) for d in recognize_datetimes(text,"et")]==[
        ("13:00","time"),("15:15","time"),("17:00","time"),("20:32","time")]
    assert not recognize_datetimes("Lehekülg 1515. Vastus oleks 2032.","et")


def test_weekday_is_not_an_inferred_calendar_date():
    from teave.browser import date_month_mask_ranges
    span,=recognize_datetimes("Kohtume reedel.","et")
    assert (span.precision,span.weekday,span.text)==("weekday",4,"reedel")
    assert date_month_mask_ranges(span,"et")==((0,len(span.text)),)
