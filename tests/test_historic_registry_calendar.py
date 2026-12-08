import pytest

from teave import recognize_datetimes


@pytest.mark.parametrize(("language", "text", "normalized", "end"), [
    ("et", "23 augusti kuupäev 1919 a.", "1919-08-23", None),
    ("et", "23 augusti kuupäew 1924 a.", "1924-08-23", None),
    ("et", "1921 a. now. kuu 5 päewal", "1921-11-05", None),
    ("fi", "Vuonna 1740 lokakuun 20 p:nä", "1740-10-20", None),
    ("fi", "29 p:nä\nlokak. 1741", "1741-10-29", None),
    ("fi", "Vuosina 1753—66", "1753", "1766"),
    ("fi", "toukok. 1717", "1717-05", None),
    ("fi", "17 p:ltä syysk. 1772", "1772-09-17", None),
    ("fi", "12 p.ltä maalisk. 1778", "1778-03-12", None),
    ("fi", "Lokak. 12 p:nä 1428", "1428-10-12", None),
    ("fi", "tammik. 6 p:nä 1412", "1412-01-06", None),
    ("fi", "helmik. 13 p:nä 1429", "1429-02-13", None),
    ("fi", "Maalisk. 6 p:nä", "--03-06", None),
])
def test_archival_dates_capture_the_whole_source(language, text, normalized, end):
    source = f"📄 {text} edasi"
    span, = recognize_datetimes(source, language)
    assert (source[span.start:span.end], span.normalized, span.range_end) == (text, normalized, end)


def test_numbered_mart_is_not_a_date_but_dotted_month_is():
    assert not recognize_datetimes("3. Mart Jee", "et")
    assert recognize_datetimes("3. mart. 1920 a.", "et")[0].normalized == "1920-03-03"
