import pytest

from teave import recognize_datetimes
from teave.browser import classify_date_cue


@pytest.mark.parametrize("text,start,end", [
    ("1919. a. II poolaastaks", "1919-07", "1919-12"),
    ("1919. a. II pooleks", "1919-07", "1919-12"),
    ("1919. a. I p.", "1919-01", "1919-06"),
])
def test_archival_half_year(text, start, end):
    row, = recognize_datetimes(text, "et")
    assert (row.text, row.normalized, row.range_end) == (text, start, end)


@pytest.mark.parametrize("text,start,end", [
    ("öösel kella 9 õhtu kunni kella 9 hom-\nmiku", "21:00", "09:00"),
    ("kella 9 õhtu kunni kella 12 öösi", "21:00", "00:00"),
    ("igal argipäewal kella 8. hom. ja kestab kunni\nkella 6 õhtu", "08:00", "18:00"),
    ("kella 12 päewa kunni kella 4 peale lõunat", "12:00", "16:00"),
    ("Kella 4. p. l. - kella 9. õhtul", "16:00", "21:00"),
])
def test_archival_clock_range(text, start, end):
    row, = recognize_datetimes(text, "et")
    assert (row.text, row.time, row.time_end) == (text, start, end)


def test_ocr_split_month_range_and_law_reference():
    for text, low, high in [
        ("algab 1. april-\nlist kunni 1. oktoobrini kella 6. hom.", "--04-01", "--10-01"),
        ("ja 1. oktoob-\nrist kunni 1. aprillini kella 7. hom.", "--10-01", "--04-01"),
    ]:
        span, clock = recognize_datetimes(text, "et")
        assert (span.normalized, span.range_end) == (low, high)
        assert clock.precision == "time"
        assert len(span.components) == 2
    year, = recognize_datetimes("Balti Eraseadus § 1103., 1864. a. wäljaanne", "et")
    assert year.normalized == "1864"


@pytest.mark.parametrize("lang,text,label", [
    ("et", "18. weebruaril\n1919. a. ärasurnud\nGeorg Jüri p. Jürgensoni", "Death or burial"),
    ("fi", "Määräaika 24. helmikuuta 1919.", "Deadline"),
    ("lv", "Apstiprināja 24. februārī 1919. g.", "Legal or government decision"),
    ("ru", "Подписано 24 февраля 1919 года.", "Document or signature"),
])
def test_multilingual_archival_events(lang, text, label):
    date, = recognize_datetimes(text, lang)
    cue = classify_date_cue(text, date)
    assert cue.label == label
