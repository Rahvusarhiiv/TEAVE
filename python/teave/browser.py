"""TEAVE extraction with a local browser/WASM inference engine.

The host runs the JavaScript module supplied by this wheel and provides ONNX
Runtime (via Transformers.js), model asset access and worker lifecycle.
"""

from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from importlib.resources import files
import json
import math
import re
from typing import Awaitable, Callable, Iterable

from . import Analysis, Task, combine_address_spans, recognize_pii
from ._browser_accelerator import browser_accelerator
from ._dates.dates import extract_dates
from ._pii import _result as finish_pii
from ._spacing import matching_text
from ._language import Language, language_candidates, resolve_language
from ._models import MODELS, RAPIDO_ONNX
from ._ner import EntitySpan, _LABELS
from ._preprocess import join_wrapped_lines
from ._browser_boundary import repair_institution_boundaries, repair_subword_boundaries
from ._acronyms import link_organisation_acronyms
from ._roster import repair_roster_names
from ._places import annotate_country_aliases
from ._dates.span_index import SpanIndex
from ._dates.biographical import add_biographical_dates
from ._dates.masking import date_month_mask_ranges as date_month_mask_ranges
from ._dates.events import classify_date_cue as classify_date_cue


def prepare_text(text: str, *, join_lines: bool = True) -> str:
    """Prepare document text while keeping the caller in control of OCR repair."""
    return join_wrapped_lines(text).text if join_lines else text


def probe_language(text: str) -> tuple[tuple[str, float], ...]:
    """Report the detector results so a frontend can ask about uncertain text."""
    if len(re.findall(r"[^\W\d_]", text)) < 8:
        return ()
    return language_candidates(text)


_XLM_EXPORT = ("paulpall/roberta-large-ner-onnx", "4b8518c5978c6178c2204d286c3a4016f1f84112")
_ASSETS = {
    "et": _XLM_EXPORT,
    "lv": _XLM_EXPORT,
    "fi": ("Kansallisarkisto/finbert-ner", "70719afa0f5cc40ada29f3e8c8eb22a8e79207b0"),
    "ru": (RAPIDO_ONNX.repo, RAPIDO_ONNX.revision),
}
_FOLDERS = {"et": "xlm-roberta-ner", "lv": "xlm-roberta-ner",
            "fi": "finbert-ner", "ru": "rapido-ner"}


def model_spec(language: Language) -> dict[str, str | int]:
    repo, commit = _ASSETS[language]
    export = f"https://huggingface.co/{repo}/resolve/{commit}/"
    if language == "ru":
        # Both routes use the same data-only graph and trained CRF.
        return {"id": _FOLDERS[language], "source": "pierre-tassel/rapido-ner-entity",
                "revision": "f25efde00c476f568b4177da1ed1ad0a81189136",
                "tokenizer": "sentencepiece", "decoder": "crf", "provenance_file": "onnx/provenance.json", "labels": 7, "asset_url": export}
    model = MODELS[language]
    spec: dict[str, str | int] = {
        "id": _FOLDERS[language], "source": model.repo, "revision": model.revision,
        "tokenizer": "wordpiece" if language == "fi" else "sentencepiece",
        "decoder": "argmax", "asset_url": export,
    }
    if language == "fi":
        spec["provenance_file"] = "onnx/provenance.json"
    return spec


@lru_cache(maxsize=1)
def engine_source() -> str:
    """Return a self-contained ES module (no model weights or network imports)."""
    package = files("teave")
    return "\n".join(package.joinpath(name).read_text(encoding="utf-8")
                     for name in ("_browser_spans.mjs", "_browser_crf.mjs", "_browser_engine.mjs"))


@lru_cache(maxsize=1)
def structured_source() -> str:
    """Return local browser rules for money, identifiers and date fragments.

    The browser imports the module once and supplies its libphonenumber
    parser. The rules preserve offsets in Unicode code points and make no
    network requests, including when they use accepted organisation codes
    or already recognised dates as context.
    """
    return files("teave").joinpath("_browser_structured.mjs").read_text(encoding="utf-8")


@dataclass(frozen=True)
class BrowserAnalysis:
    analysis: Analysis
    inference: dict | None = None
    accelerated_tasks: tuple[str, ...] = ()
    address_spans_combined: bool = False


class BrowserAnalyzer:
    """Own extraction, language/model selection and FP32 GPU-to-CPU fallback.

    `infer` is the async JS transport for this package's `engine_source()`.
    Its JSON request contains text for the local worker only. The engine
    fetches weights, never sends text to a model host, and returns code-point
    spans for the same document. Dates and PII do not use the inference engine.
    """

    def __init__(self, infer: Callable[[str], Awaitable[str]] | None = None, *,
                 accelerate: bool = True):
        self._infer = infer
        self._accelerate = accelerate

    async def analyze(self, text: str, language: str | None = None, *,
                      tasks: Iterable[Task] = ("ner", "datetime", "pii"),
                      pii_text: str | None = None, device: str = "wasm", threads: int = 1,
                      reuse_windows: bool = True,
                      reference_date: date | str | None = None,
                      progress: Callable[[str, float], None] | None = None) -> BrowserAnalysis:
        selected = frozenset(tasks)
        if selected - {"ner", "datetime", "pii"}:
            raise ValueError("Choose datetime, pii or ner")
        if device not in {"wasm", "webgpu"} or type(threads) is not int or not 1 <= threads <= 32:
            raise ValueError("Invalid browser device or thread count")
        lang = resolve_language(text, language)
        original = text
        text = matching_text(text)
        execution = None
        entities = ()
        if "ner" in selected:
            if self._infer is None:
                raise RuntimeError("The TEAVE FP32 browser engine is not available")
            spec = model_spec(lang)

            async def predict(backend: str):
                reply = json.loads(await self._infer(json.dumps(
                    {"text": text, "spec": spec, "device": backend, "threads": threads,
                     "reuseWindows": reuse_windows},
                    ensure_ascii=False,
                )))
                if reply.get("dtype") != "fp32" or reply.get("device") != backend:
                    raise ValueError("The TEAVE browser engine did not run FP32 on the requested device")
                if spec["decoder"] == "crf" and reply.get("decoder") != "crf":
                    raise ValueError("The TEAVE browser engine did not use Rapido's trained CRF")
                return reply

            fallback = False
            try:
                reply = await predict(device)
            except Exception:
                if device != "webgpu":
                    raise
                fallback = True
                if progress:
                    progress("GPU unavailable · retrying on CPU", .35)
                reply = await predict("wasm")
            spans = []
            for row in reply.pop("entities"):
                span = EntitySpan(**row)
                if (type(span.start) is not int or type(span.end) is not int
                        or not (0 <= span.start < span.end <= len(text))
                        or span.label not in _LABELS.values()
                        or not isinstance(span.raw_label, str)
                        or not math.isfinite(span.score) or not 0 <= span.score <= 1):
                    raise ValueError("The TEAVE browser engine returned an invalid span")
                spans.append(span)
            entities = tuple(sorted(spans, key=lambda span: (span.start, span.end, span.label)))
            decoder_label = " + trained CRF" if spec["decoder"] == "crf" else ""
            execution = {**reply, "model": f"{spec['source']} · FP32 ONNX{decoder_label}", "model_id": spec["id"],
                         "source_revision": spec["revision"], "fallback_reason": "WebGPU unavailable" if fallback else ""}
        if progress and "datetime" in selected:
            progress("Extracting dates", .84)
        pii_source = text if pii_text is None or "pii" not in selected else matching_text(pii_text)
        accelerated = []
        accelerator = None
        if self._accelerate:
            # The accelerator buffer is byte-sized, not code-point-sized.
            date_bytes = len(text.encode("utf-8", "surrogatepass")) if "datetime" in selected else 0
            pii_bytes = 0
            if "pii" in selected:
                pii_bytes = date_bytes if pii_source is text and date_bytes else len(pii_source.encode("utf-8", "surrogatepass"))
            accelerator = await browser_accelerator(max(date_bytes, pii_bytes))
        dates = ()
        if "datetime" in selected:
            offsets = None
            if accelerator:
                try:
                    offsets = accelerator.digit_starts(text)
                    accelerated.append("datetime")
                except Exception:
                    pass  # Encoding limitations, Wasm trap or memory pressure.
            dates = tuple(extract_dates(original, lang, digit_starts=offsets,reference_date=reference_date))
        if entities:
            if progress:
                progress("Repairing model spans", .88)
            # Component ranges are exact source offsets; the surrounding
            # span of a prose-crossing duration is not date evidence, so it
            # must not mask entities.
            date_parts = [part for d in dates
                          for part in (d.components or ((d.start, d.end),))]
            index = SpanIndex(date_parts, start=lambda p: p[0], end=lambda p: p[1])
            non_date = [item for item in entities if not index.any_overlap(item.start, item.end)]
            entities = repair_institution_boundaries(text,repair_subword_boundaries(text, repair_roster_names(text,non_date)),lang)
            entities = link_organisation_acronyms(text, entities, lang)
            if "datetime" in selected:
                dates = add_biographical_dates(original, dates, entities)
            entities = combine_address_spans(text, entities, dates=dates)
            entities = annotate_country_aliases(text,entities,lang)
        if "pii" in selected and progress:
            progress("Scanning identifiers", .93)
        # A caller may retain the original OCR transcription in its editor.
        pii = ()
        if "pii" in selected:
            raw = None
            if accelerator:
                try:
                    raw = accelerator.pii(pii_source)
                    accelerated.append("pii")
                except Exception:
                    # Encoding limitations, Wasm trap or memory pressure.
                    pass
            pii = finish_pii(pii_source, lang, raw) if raw is not None else recognize_pii(pii_source, lang)
        # An address is combined only when a reconstruction replaced a
        # witnessed model span or extended the span list.
        address_combined = any(span.raw_label == "ADDRESS_RECONSTRUCTION" for span in entities)
        return BrowserAnalysis(Analysis(lang, dates, pii, entities), execution, tuple(accelerated),
                               address_spans_combined=address_combined)
