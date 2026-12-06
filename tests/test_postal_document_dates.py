import pytest

from teave import recognize_datetimes


@pytest.mark.parametrize(("source", "expected"), [
    ("6. näärikuul 1949", "1949-01-06"),
    ("5,IV.1949", "1949-04-05"),
])
def test_archival_month_case_and_roman_punctuation(source, expected):
    date, = recognize_datetimes(source, "et")
    assert date.normalized == expected
    assert (date.start, date.end) == (0, len(source))
