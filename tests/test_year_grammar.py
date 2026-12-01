import pytest

from teave import recognize_datetimes


@pytest.mark.parametrize(("lang", "before", "after", "alternative"), [
    ("et", "aastal", "aastal", "või"),
    ("fi", "vuonna", "vuonna", "tai"),
    ("lv", "gadā", "gadā", "vai"),
    ("ru", "год", "году", "или"),
])
def test_year_structure_shared_across_languages(lang, before, after, alternative):
    for text in (f"{before}\n 1982", f"1982.\r\n {after}"):
        span, = recognize_datetimes(text, lang)
        assert span.normalized == "1982"
        assert (span.text, span.start, span.end) == (text, 0, len(text))
    text = f"1982. –\n 1984. {after}"
    span, = recognize_datetimes(text, lang)
    assert (span.normalized, span.range_end, span.text) == ("1982", "1984", text)
    years = recognize_datetimes(f"{before} 1982. {alternative} 1984", lang)
    assert [span.normalized for span in years] == ["1982", "1984"]
    assert all("Alternative years" in span.temporal_note for span in years)
    assert not recognize_datetimes(f"1982.\n\n{after}", lang)
    assert not recognize_datetimes(f"{before} 198212", lang)


@pytest.mark.parametrize(("lang", "label", "month", "suffix"), [
    ("et", "aastal", "juunil", "a."),
    ("fi", "vuonna", "kesäkuuta", "vuonna"),
    ("lv", "gada", "jūnijā", "gadā"),
    ("ru", "года", "июня", "г."),
])
def test_year_word_in_full_dates(lang, label, month, suffix):
    for text in (f"1982.\n{label} 12. {month}", f"12. {month} 1982.\n{suffix}"):
        span, = recognize_datetimes(text, lang)
        assert span.normalized == "1982-06-12"
        assert span.text == text


def test_historical_estonian_ordinals_and_decades_survive_generic_matching():
    assert recognize_datetimes("1882mal aastal", "et")[0].normalized == "1882"
    assert recognize_datetimes("1925a.", "et")[0].text == "1925a."
    assert recognize_datetimes("1970. aastatel", "et")[0].range_end == "1979"
    assert not recognize_datetimes("aastas 1200 inimest", "et")
