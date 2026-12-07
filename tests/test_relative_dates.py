from datetime import date

import pytest

from teave import recognize_datetimes


@pytest.mark.parametrize(("source","value","start","end"),[
    ("22 septembril 1949. kell 9.15-16.00","1949-09-22","09:15","16:00"),
    ("toimetada\npühapäeval, 18. septembril 1949 algusega kell 10.00.","1949-09-18","10:00",None),
    ("koosolek 30/6–49.","1949-06-30",None,None),
    ("28/7 1949.","1949-07-28",None,None),
])
def test_archival_clock_and_slash_date(source,value,start,end):
    span,=recognize_datetimes(source,"et")
    assert (span.normalized,span.time,span.time_end)==(value,start,end)
    assert source[span.start:span.end]==span.text


def test_relative_date_uses_preceding_explicit_day_not_previous_relative_day():
    source="18. septembril 1949. Homme on koosolek. Täna\nerakorraliselt suletakse büroo kell 16.00."
    previous,tomorrow,today,clock=recognize_datetimes(source,"et",reference_date="2026-12-03")
    assert [item.normalized for item in (previous,tomorrow,today)]==["1949-09-18","1949-09-19","1949-09-18"]
    assert today.time=="16:00"
    assert today.text=="Täna"
    assert "preceding explicit date" in today.temporal_note
    assert clock.precision == "time" and clock.time == today.time


@pytest.mark.parametrize(("lang","source","expected"),[
    ("et","täna","2026-12-03"),("fi","eilen","2026-12-02"),
    ("lv","rīt","2026-12-04"),("ru","послезавтра","2026-12-05"),
])
def test_relative_reference_option_never_reads_system_time(lang,source,expected):
    assert not recognize_datetimes(source,lang)
    span,=recognize_datetimes(source,lang,reference_date=date(2026,12,3))
    assert span.normalized==expected
    assert "2026-12-03" in span.temporal_note


def test_clock_in_next_sentence_is_not_attributed_to_relative_day():
    span,clock=recognize_datetimes("Täna kokkulepe. Uks läheb kinni kell 16.00.","et",reference_date="2026-12-03")
    assert span.time is None
    assert clock.precision == "time" and clock.time == "16:00"
