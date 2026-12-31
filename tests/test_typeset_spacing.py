import asyncio
from dataclasses import asdict
import json

import pytest

from teave import (Analyzer, EntitySpan, combine_address_spans, payment_card_networks,
                   recognize_datetimes, recognize_pii, redact)
from teave._python_scanner import Scanner
from teave._spacing import matching_text
from teave.browser import BrowserAnalyzer, prepare_text


def test_spacing_is_one_to_one_and_does_not_flatten_layout():
    spaces = "\xa0\u1680" + "".join(map(chr, range(0x2000, 0x200b))) + "\u202f\u205f\u3000"
    layout = "📚\t\r\n\n\u2028\u2029\u200b"
    assert matching_text(spaces + layout) == " " * len(spaces) + layout
    assert prepare_text(spaces + layout, join_lines=False) == spaces + layout


@pytest.mark.parametrize("language,printed", [
    ("et", "14. juunil 1996"), ("fi", "14. kesäkuuta 1996"),
    ("lv", "14. jūnijā 1996. gadā"), ("ru", "14 июня 1996 года"),
])
def test_original_date_surface(language, printed):
    source = "📚 " + printed.replace(" ", "\u2009")
    date, = recognize_datetimes(source, language)
    assert date.normalized == "1996-06-14"
    assert date.text == source[date.start:date.end] == source[2:]


@pytest.mark.parametrize("space", ["\xa0", "\u202f", "\u2009"])
@pytest.mark.parametrize("address,street", [
    ("Endla 10a, 10122 Tallinn", "Endla"),
    ("Tallinn, Laki t. 26", "Laki"),
    ("Pärnu mnt 41A, 10119 Tallinn", "Pärnu"),
])
def test_address_keeps_exact_offsets(space, address, street):
    original = "📚 Aadress: " + address
    source = original.replace(" ", space)
    spans = [EntitySpan(source.index(name), source.index(name)+len(name), "LOCATION", .9, "LOC")
             for name in (street, "Tallinn")]
    row, = combine_address_spans(source, spans)
    assert row.raw_label == "ADDRESS_RECONSTRUCTION"
    assert original[row.start:row.end] == address
    assert (row,) == combine_address_spans(original, spans)


def test_pii_batch_and_redaction_keep_separators():
    original = "📚 4111 1111 1111 1111; EE38 2200 2210 2014 5685; ISBN 978 9985 40806 3; +372 5123 4567"
    docs = [original.replace(" ", space) for space in ("\xa0", "\u202f", "\u2009")]
    expected = recognize_pii(original, "et")
    assert [s.label for s in expected] == ["CREDIT_CARD", "IBAN_CODE", "ISBN", "PHONE_NUMBER"]
    for text, result in zip(docs, Analyzer().analyze_many(docs, "et", tasks=("pii",)), strict=True):
        assert result.pii == recognize_pii(text, "et") == expected
        assert payment_card_networks(text[2:21]) == ("Visa",)
        assert redact(text, result.pii) == "".join("x" if c.isdigit() or c == "E" else c for c in text)
    assert not payment_card_networks("4111 1111\n1111 1111")


def test_browser_matches_python_with_separate_pii_text(monkeypatch):
    plain = "📚 Ada (1815 – 1852). 14. juunil 1996."
    source = plain.replace(" ", "\u2009")
    pii = "📕 4111 1111 1111 1111".replace(" ", "\u202f")
    person = EntitySpan(2, 5, "PERSON", .9, "PER")

    async def infer(request):
        assert json.loads(request)["text"] == plain
        return json.dumps({"dtype": "fp32", "device": "wasm", "entities": [asdict(person)]})

    class Probe:
        def digit_starts(self, text):
            assert text == plain
            return [i for i, c in enumerate(text) if c.isdigit() and not text[i-1].isdigit()]

        def pii(self, text):
            assert text == "📕 4111 1111 1111 1111"
            return Scanner(1).scan(text)

    async def accelerator(size):
        assert size == len(plain.encode())
        return Probe()

    monkeypatch.setattr("teave.browser.browser_accelerator", accelerator)
    result = asyncio.run(BrowserAnalyzer(infer).analyze(source, "et", pii_text=pii))
    assert result.accelerated_tasks == ("datetime", "pii")
    assert result.analysis.pii == recognize_pii(pii, "et")
    dates = result.analysis.dates
    assert dates == recognize_datetimes(source, "et", entities=[person])
    assert [d.normalized for d in dates] == ["1815", "1996-06-14"]
    assert all(d.text == source[d.start:d.end] for d in dates)
