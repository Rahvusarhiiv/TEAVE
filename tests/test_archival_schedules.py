import pytest

from teave import recognize_datetimes


@pytest.mark.parametrize(("text","value","clock"),[
    ("30. ap. s.a.","--04-30",None),
    ("9. sep. kell\n18.","--09-09","18:00"),
    ("kell.\n19.00.","19:00","19:00"),
    ("6 II.48","1948-02-06",None),
    ("30.\nmärtsil (12. aprillil) 1917","1917-04-12",None),
])
def test_archival_short_labels_and_calendar_pair(text,value,clock):
    hit,=recognize_datetimes(text,"et")
    assert (hit.normalized,hit.time)==(value,clock)
    if "1917" in text:
        assert hit.alternatives==("1917-03-30","1917-04-12")


def test_named_month_schedule_and_comma_before_conjunction():
    text="määratud: 1., 15., ja 29. juuli,\n12. ja 26. august, 9. ja 23. september."
    assert [d.normalized for d in recognize_datetimes(text,"et")]==[
        "--07-01","--07-15","--07-29","--08-12","--08-26","--09-09","--09-23"]


def test_numbered_schedule_uses_explicit_same_year_cue_and_keeps_intervals():
    text=("1. mail 1919. a. Käesolewa aasta\njuuli, augusti ja septembri kuudel on järgmiste\n"
          "päewade peale määratud: 8, 10, 14, 15, 17,\n22—26, 28—31. juulil, "
          "5,11, 12, 14, 16, 18—23,\n25—28 ja 30. augustil ja 1, 2, 4, 8, 9, 11, 15,\n"
          "16, 18—20, 22—27, 29. ja 30. septembril.")
    dates=[d for d in recognize_datetimes(text,"et") if d.pattern=="estonian-calendar-schedule"]
    assert len(dates)==27 and all(d.normalized.startswith("1919-") for d in dates)
    assert (dates[0].normalized,dates[6].range_end,dates[-1].normalized)==("1919-07-08","1919-07-31","1919-09-30")
    assert all(text[d.start:d.end]==d.text for d in dates)


def test_numbered_people_are_not_month_days():
    roster=("11. Juhan Sutt, 12. Johannes Wiilup, 13. August Annison,\n"
            "14. Jaan Kleement, 15. Willem Stamm, 16. Hugo Kaas, "
            "17. Jaan Grünberg, 18. Julius Zink, 19. Jaan Kalla, 20. Aleksander Megler.")
    assert not recognize_datetimes(roster,"et")
    assert not recognize_datetimes("1. Heina ja põhu hinnad:","et")
    hit,=recognize_datetimes("13. augustil 1919.","et")
    assert hit.normalized=="1919-08-13"


def test_coordinated_office_hours_do_not_infer_ampm():
    first,second=recognize_datetimes("igal äri-\npäewal kella 9—1 ja 4—6","et")
    assert (first.time,first.time_end,second.time,second.time_end)==("09:00","01:00","04:00","06:00")
    assert "AM/PM" in first.temporal_note


def test_prose_duration_provides_exact_endpoint_offsets():
    text="mail 1919. a. nr. 482 all wälja antud\n100 mrg. tubaka patent,\ntähtajaga kuni 30. detsembrini 1919. a."
    span,=recognize_datetimes(text,"et")
    assert (span.normalized,span.range_end)==("1919-05","1919-12-30")
    assert [text[a:b] for a,b in span.components]==["mail 1919. a.","30. detsembrini 1919. a."]
