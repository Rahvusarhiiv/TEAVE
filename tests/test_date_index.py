import pytest

from teave import recognize_datetimes
from teave._date_index import DigitIndex
from teave._dates.historical_dates import _shadow_text


@pytest.mark.parametrize(("language", "text"), [
    ("et", "📜 ١9. juulil 1831. a. 1883. Tetsebr 31.\n1871\nJürriku\n30mal päwal; "
           "\n\n1 / 14. jaanuaril 1904; 22. – 24. juunil 1947; ８2. now."),
    ("fi", "📜 20 päivänä kesäkuuta 1904, huhtikuun 2 päivänä. 19. huhtikuuta 1904."),
    ("lv", "📜 18. novembrī 1918. 7. februārī, 1. maijā 1920 un 19. oktobrī."),
    ("ru", "📜 30 ноября 1989 года в 8.30 утра, 15 апреля 1918."),
])
def test_indexed_date_rules_keep_the_full_scan_results(language, text, monkeypatch):
    results = recognize_datetimes(text, language)
    monkeypatch.setattr(DigitIndex, "finditer", lambda self, pattern: pattern.finditer(self.text))
    assert results == recognize_datetimes(text, language)


def test_index_keeps_python_code_point_offsets():
    assert list(DigitIndex("🚂õ19 ٢0 2").starts) == [2, 6, 8]
    assert list(DigitIndex("\ud80017").starts) == [1]


def test_ocr_shadow_preserves_offsets_and_whole_word_checks():
    view = _shadow_text("📜 ĳ Ūl 9O| ABC9 OI 4_9 ١O", "lv")
    assert view.text == "📜 ij Ūl 901 ABC9 OI 4_9 ١O"
    assert view.source_span(8, 11) == (7, 10)
    assert view.source_span(2, 4) == (2, 3)
    assert _shadow_text("w 187t OI W", "et").text == "v 1877 OI V"


def test_anchored_matches_keep_non_overlap_and_skip_guarded_candidates():
    import re
    index = DigitIndex("12 ja 34.56 78")
    permissive = re.compile(r"\d+")
    guarded = re.compile(r"(?<!x)\d+")
    assert [m.group(0) for m in index.matches(permissive)] == ["12", "34", "56", "78"]
    # The default (?<!\d) anchor mirrors the shared digit-led guard.
    assert [m.group(0) for m in index.matches(guarded)] == ["12", "34", "56", "78"]
    # anchor=None trusts the pattern's own first token.
    literal = re.compile(r"\d{2}")
    assert [m.group(0) for m in index.matches(literal, anchor=None)] == ["12", "34", "56", "78"]
