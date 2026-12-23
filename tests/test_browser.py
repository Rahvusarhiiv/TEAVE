import asyncio
import json

import pytest

from teave import recognize_datetimes
from teave.browser import (BrowserAnalyzer, classify_date_cue, date_month_mask_ranges, engine_source, model_spec,
                           prepare_text, probe_language, structured_source)


@pytest.mark.parametrize("language,folder,repo,decoder,provenance_file", [
    ("et", "xlm-roberta-ner", "paulpall/roberta-large-ner-onnx", "argmax", None),
    ("lv", "xlm-roberta-ner", "paulpall/roberta-large-ner-onnx", "argmax", None),
    ("fi", "finbert-ner", "Kansallisarkisto/finbert-ner", "argmax", "onnx/provenance.json"),
    ("ru", "rapido-ner", "pierre-tassel/rapido-ner-entity", "crf", "onnx/provenance.json"),
])
def test_browser_selects_pinned_fp32_checkpoint(language, folder, repo, decoder, provenance_file):
    async def infer(request):
        instruction = json.loads(request)
        assert instruction["text"] == "📄 Ilse Hammar"
        assert instruction["spec"] == model_spec(language)
        assert instruction["spec"]["id"] == folder
        assert instruction["spec"]["decoder"] == decoder
        assert instruction["spec"]["asset_url"].startswith(f"https://huggingface.co/{repo}/resolve/")
        assert instruction["spec"].get("provenance_file") == provenance_file
        assert len(instruction["spec"]["asset_url"].split("/")[-2]) == 40
        assert instruction["device"] == "wasm"
        return json.dumps({"dtype": "fp32", "device": "wasm", "decoder": decoder, "entities": [
            {"start": 2, "end": 13, "label": "PERSON", "score": .99, "raw_label": "B-PER"},
        ]})

    result = asyncio.run(BrowserAnalyzer(infer).analyze("📄 Ilse Hammar", language, tasks=("ner",)))
    assert result.inference["source_revision"] == model_spec(language)["revision"]
    assert result.analysis.entities[0].start == 2
    assert result.analysis.entities[0].end == 13


def test_browser_cpu_fallback_keeps_full_precision():
    devices = []

    async def infer(request):
        device = json.loads(request)["device"]
        devices.append(device)
        if device == "webgpu":
            raise RuntimeError("No compatible GPU")
        return json.dumps({"dtype": "fp32", "device": device, "entities": []})

    result = asyncio.run(BrowserAnalyzer(infer).analyze("Tere!", "et", device="webgpu"))
    assert devices == ["webgpu", "wasm"]
    assert result.inference["fallback_reason"]
    assert result.inference["dtype"] == "fp32"


def test_browser_rejects_quantised_execution():
    async def infer(request):
        return '{"dtype":"q8","device":"wasm","entities":[]}'

    with pytest.raises(ValueError, match="FP32"):
        asyncio.run(BrowserAnalyzer(infer).analyze("Tere!", "et"))


def test_browser_does_not_silently_run_rapido_without_crf():
    async def infer(request):
        return '{"dtype":"fp32","device":"wasm","decoder":"argmax","entities":[]}'

    with pytest.raises(ValueError, match="trained CRF"):
        asyncio.run(BrowserAnalyzer(infer).analyze("Привет!", "ru", tasks=("ner",)))


def test_browser_can_extract_dates_and_pii_without_an_engine():
    result = asyncio.run(BrowserAnalyzer().analyze("18. oktoobril 1921", "et",
                         tasks=("datetime", "pii"), pii_text="info@example.org"))
    assert result.inference is None
    assert result.analysis.dates[0].normalized == "1921-10-18"
    assert result.analysis.pii[0].start == 0


def test_browser_scanner_failure_retains_the_fallback(monkeypatch):
    class TrappedAccelerator:
        def digit_starts(self, text):
            raise RuntimeError("Wasm trapped")

        def pii(self, text):
            raise RuntimeError("Wasm trapped")

    async def trapped(_):
        return TrappedAccelerator()

    monkeypatch.setattr("teave.browser.browser_accelerator", trapped)
    text = "📜 18. oktoobril 1921. info@example.org"
    expected = asyncio.run(BrowserAnalyzer(accelerate=False).analyze(text, "et", tasks=("datetime", "pii")))
    result = asyncio.run(BrowserAnalyzer().analyze(text, "et", tasks=("datetime", "pii")))
    assert result == expected


def test_wheel_has_engine_and_document_preparation():
    script = engine_source()
    assert "export function createBrowserEngine(" in script
    assert "export function codepointSpans(" in script
    assert "export function decodeCRF(" in script
    assert prepare_text("Tere tule-\nmast") == "Tere tulemast"
    assert not probe_language("Anna")


def test_wheel_has_structured_extraction_and_value_only_month_masking():
    script = structured_source()
    assert "export function createStructuredAnalyzer(" in script
    assert "recognizeStructured" in script
    item, = recognize_datetimes("📄 18. oktoobril 1921. aastal", "et")
    words = [item.text[start:end] for start, end in date_month_mask_ranges(item, "et")]
    assert words == ["oktoobril"]


@pytest.mark.parametrize("language,text", [
    ("et", "Ta sündis 18. oktoobril 1921."),
    ("fi", "Hän syntyi 18. lokakuuta 1921."),
    ("lv", "Viņa dzimusi 18. oktobrī 1921. gadā."),
    ("ru", "Она родилась 18 октября 1921 года."),
])
def test_date_events_keep_local_clues_in_all_languages(language, text):
    date, = recognize_datetimes(text, language)
    cue = classify_date_cue(text, date)
    assert cue.label == "Birth"
    assert cue.end <= date.start and cue.direction == "before"
def test_browser_composes_an_address_after_ner_and_keeps_source_offsets():
    from dataclasses import asdict
    from teave import EntitySpan

    source="Terve!\n\nUppsala, Valhallag. 10."
    async def infer(request):
        instruction=json.loads(request)
        spans=[EntitySpan(source.index(name),source.index(name)+len(name),"LOCATION",.9,"B-LOC")
               for name in ("Uppsala","Valhallag")]
        return json.dumps({"dtype":"fp32","device":instruction["device"],"entities":[asdict(span) for span in spans]})
    result=asyncio.run(BrowserAnalyzer(infer).analyze(source,"fi",tasks=("ner","datetime")))
    address,=result.analysis.entities
    assert result.address_spans_combined
    assert address.canonical_text=="Uppsala, Valhallag. 10"
    assert source[address.start:address.end]=="Uppsala, Valhallag. 10."


def test_browser_keeps_entities_between_duration_endpoints():
    import json
    from dataclasses import asdict

    from teave import EntitySpan

    source = "Alates 24. juunist 1947 kuni 26. juunini 1947 peeti koosseis."
    inside = source.index("kuni")

    async def infer(request):
        return json.dumps({"dtype": "fp32", "device": "wasm", "entities": [
            asdict(EntitySpan(inside, inside + 4, "PERSON", .9, "B-PER")),
        ]})

    result = asyncio.run(BrowserAnalyzer(infer).analyze(source, "et", tasks=("ner", "datetime")))
    # The intervening prose is not date evidence; only the component ranges are.
    assert [(source[e.start:e.end], e.label) for e in result.analysis.entities] == [("kuni", "PERSON")]
    assert result.analysis.dates[0].components


def test_browser_reports_combining_only_when_an_address_grows():
    import json
    from dataclasses import asdict

    from teave import EntitySpan

    source = "Tere! Kohtumine toimus Tallinnas."
    place = source.index("Tallinnas")

    async def infer(request):
        return json.dumps({"dtype": "fp32", "device": "wasm", "entities": [
            asdict(EntitySpan(place, place + len("Tallinnas"), "LOCATION", .9, "B-LOC")),
        ]})

    result = asyncio.run(BrowserAnalyzer(infer).analyze(source, "et", tasks=("ner",)))
    assert result.address_spans_combined is False
