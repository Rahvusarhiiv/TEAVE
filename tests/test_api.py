from dataclasses import asdict

import pytest

from teave import (
    Analyzer, EntitySpan, LanguageError, PIISpan, detect_language,
    recognize_datetimes, recognize_entities, recognize_pii, redact,
)


@pytest.mark.parametrize(("language", "text", "normalized"), [
    ("et", "Koosolek toimus 24. juunil 1947.", "1947-06-24"),
    ("et", "26mal Oktobris 1866", "1866-10-26"),
    ("fi", "Hän syntyi 18. lokakuuta 1921.", "1921-10-18"),
    ("lv", "Tikšanās notika 2019. gada 16. janvārī.", "2019-01-16"),
    ("ru", "Собрание состоялось 16 января 2019 года.", "2019-01-16"),
])
def test_date_grammar_retains_exact_offsets(language, text, normalized):
    results = recognize_datetimes(text, language)
    assert normalized in [item.normalized for item in results]
    assert all(text[item.start:item.end] == item.text for item in results)


def test_ranges_and_times():
    item, = recognize_datetimes("24.-26. VI-47.", "et")
    assert (item.normalized, item.range_end) == ("1947-06-24", "1947-06-26")
    item, = recognize_datetimes("Reede, 09.10.2026 18:00", "et")
    assert (item.normalized, item.time) == ("2026-10-09", "18:00")
    assert not recognize_datetimes("Tili: 191008", "fi")


@pytest.mark.parametrize(("language", "text"), [
    ("et", "Eesti rahvusarhiiv säilitab ajaloolisi dokumente ja võimaldab neid uurida."),
    ("fi", "Suomen Kansallisarkisto säilyttää historiallisia asiakirjoja tutkimusta varten."),
    ("lv", "Latvijas Nacionālais arhīvs glabā vēsturiskus dokumentus un nodrošina piekļuvi tiem."),
    ("ru", "Российский архив хранит исторические документы и предоставляет доступ к ним."),
])
def test_langdetect_locally(language, text):
    assert detect_language(text) == language
    result = Analyzer().analyze(text)
    assert result.language == language
    assert asdict(result)["language"] == language


def test_no_silent_language_fallback():
    with pytest.raises(LanguageError):
        Analyzer().analyze("This document is written in English and does not contain much else.")
    with pytest.raises(LanguageError):
        detect_language("1234")
    with pytest.raises(LanguageError):
        recognize_datetimes("2025", "en")
    assert Analyzer().analyze("", "et").dates == ()


def test_pii_checks_and_unicode_offsets():
    text = "🪆 Õie: info@example.org; https://example.org/a. Tunnus 010101-123N; +358 40 1234567; 2001:db8::1"
    values = {text[s.start:s.end]: s.label for s in recognize_pii(text, "fi")}
    assert values == {"info@example.org": "EMAIL_ADDRESS", "https://example.org/a": "URL",
                      "010101-123N": "FI_PERSONAL_CODE", "+358 40 1234567": "PHONE_NUMBER",
                      "2001:db8::1": "IP_ADDRESS"}
    masked = redact(text, recognize_pii(text, "fi"))
    assert len(masked) == len(text) and "xxxx@xxxxxxx.xxx" in masked and "010101" not in masked
    assert not any(s.label == "FI_PERSONAL_CODE" for s in recognize_pii("010101-123A", "fi"))
    assert recognize_pii("37605030299", "et")[0].label == "EE_PERSONAL_CODE"
    assert recognize_pii("EE38 2200 2210 2014 5685", "et")[0].label == "IBAN_CODE"
    assert recognize_pii("4111 1111 1111 1111", "et")[0].label == "CREDIT_CARD"
    assert not any(s.label == "IBAN_CODE" for s in recognize_pii("EE38 2200 2210 2014 568K", "et"))
    with pytest.raises(ValueError):
        redact("abc", [PIISpan(0, 4, "test", "test")])


def test_ordered_parallel_batches_match_serial_and_reuse():
    docs = ["Õie info@example.org", "Aeg 24. juunil 1947.", "IP 192.0.2.1", ""] * 8
    expected = [Analyzer(workers=1).analyze(text, "et") for text in docs]
    analyzer = Analyzer(workers=4)
    assert analyzer.analyze_many(iter(docs), "et") == expected
    assert analyzer.analyze_many(reversed(docs), "et") == expected[::-1]
    assert analyzer.analyze_many([], "et") == []
    with pytest.raises(TypeError):
        analyzer.analyze_many("a string", "et")


def test_backend_protocol_and_explicit_task_choice(monkeypatch):
    class LocalBackend:
        def recognize(self, text, language):
            assert language == "et"
            return (EntitySpan(2, 6, "PERSON", 0.9, "B-PER"),)

    text = "📚 Mari abi@example.org"
    backend = LocalBackend()
    entity, = recognize_entities(text, "et", backend=backend)
    assert text[entity.start:entity.end] == "Mari"
    result = Analyzer(ner=backend).analyze(text, "et")
    assert result.entities and result.pii
    assert not Analyzer(ner=backend).analyze(text, "et", tasks=("pii",)).entities
    monkeypatch.setattr("teave._default_ner", lambda: backend)
    assert recognize_entities(text, "et") == (entity,)
    assert Analyzer().analyze(text, "et", tasks=("ner",)).entities == (entity,)
    assert not Analyzer().analyze(text, "et").entities  # No model needed by default.
def test_server_process_pool_preserves_order_and_rejects_ner():
    from concurrent.futures import ProcessPoolExecutor
    from multiprocessing import get_context

    docs = ["📜 19. veebruaril 1902; www.example.org.", "23. juulil 1921 Tallinnas."]
    analyzer = Analyzer(workers=2)
    with ProcessPoolExecutor(2, mp_context=get_context("spawn")) as pool:
        assert analyzer.analyze_many(iter(docs), "et", process_pool=pool) == analyzer.analyze_many(docs, "et")
        with pytest.raises(ValueError, match="not NER"):
            analyzer.analyze_many(docs, "et", tasks=("ner",), process_pool=pool)
