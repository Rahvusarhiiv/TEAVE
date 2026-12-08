import pytest

from teave._dates.dates import extract_dates


@pytest.mark.parametrize(("text", "expected"), [
    ("25.\nweebruarini", [("--02-25", None, None, None)]),
    ("1919/1920 majandus-\nlise aasta", [("1919", "1920", None, None)]),
    ("2. weeb.\ns. a.", [("--02-02", None, None, None)]),
    ("22. mä tsil 1919.", [("1919-03-22", None, None, None)]),
    ("1918/19 õpeaasta kewadel", [("1918", "1919", None, None)]),
    ("1913.\n1914. ning 1917. ja 1918. aastatel.",
     [(str(year), None, None, None) for year in (1913, 1914, 1917, 1918)]),
    ("10. septembril s. a kell 0", [("--09-10", None, "00:00", None)]),
    ("27. —31.\nmärtsil", [("--03-27", "--03-31", None, None)]),
    ("Neljapäewal, 27. märtsil 1919.", [("1919-03-27", None, None, 3)]),
    ("1918. a. weebruari kuu 24. päewani", [("1918-02-24", None, None, None)]),
    ("oktobri kuu 15. päewani 1919. aastal", [("1919-10-15", None, None, None)]),
    ("teisipäewal 29. aprillil 1919. a. kl. 5 p. l.", [("1919-04-29", None, "17:00", 1)]),
    ("5. juunil 1919. a. kell 6 p. l.", [("1919-06-05", None, "18:00", None)]),
    ("1. aprillil 1920. a. ühel\näripäerval kell 2 peale lõunat", [("1920-04-01", None, "14:00", None)]),
    ("22.\nmärtsil 1920. a. ühel äripäewal kell 2 peale lõu-\nnat", [("1920-03-22", None, "14:00", None)]),
    ("6. aprillil 1919 kell 8 e. l.", [("1919-04-06", None, "08:00", None)]),
    ("kestab 15. maist kuni 14. juunini.", [("--05-15", "--06-14", None, None)]),
    ("2. Jaan Seemen'ile", []),
    ("Tarvitati 1919/1920 toodet.", []),
])
def test_archival_grammar(text, expected):
    results = extract_dates(text, "et")
    assert [(d.normalized, d.range_end, d.time, d.weekday) for d in results] == expected
    assert all(text[d.start:d.end] == d.text for d in results)


def test_same_paragraph_range_year():
    text = "Arutati 20. aprillil 1919. Näitus kestab 15. maist kuni 14. juunini."
    item = extract_dates(text, "et")[-1]
    assert (item.normalized, item.range_end) == ("1919-05-15", "1919-06-14")
    assert "inferred" in item.temporal_note
    assert [text[a:b] for a, b in item.components] == ["15. maist", "14. juunini."]


@pytest.mark.parametrize(("language", "text", "value"), [
    # Suomen Virallinen Lehti no. 99 (1923) and no. 267 (1928), page-one OCR.
    ("fi", "maaliskuun 19 p:nä 1923.", "1923-03-19"),
    ("fi", "Keskiviikkona 14 p:nä Marraskuuta", "--11-14"),
    ("fi", "28 ,p:nä toukokuuta 1923", "1923-05-28"),
    # Latvian National Library legal gazettes, extracted text.
    ("lv", "1923. g. 6. septembrī.", "1923-09-06"),
    ("lv", "1. sept.", "--09-01"),
    ("lv", "29. aug.", "--08-29"),
    ("lv", "gada 20. aprili", "--04-20"),
])
def test_archival_external_samples(language, text, value):
    assert [d.normalized for d in extract_dates(text, language)] == [value]
