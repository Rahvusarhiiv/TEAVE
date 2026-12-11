# TEAVE

Tools for Extraction, Analysis, Validation and Enrichment, from the National Archives
of Estonia. TEAVE runs local text indexing for Estonian (`et`), Finnish (`fi`),
Latvian (`lv`) and Russian (`ru`). It is an alpha release for Python 3.10+.

| Install | Includes |
| --- | --- |
| `pip install TEAVE` | Date and PII recognition. Platform wheels use Rust for PII scanning and date candidate indexing; the universal wheel works without a compiler or native extension. |
| `pip install 'TEAVE[ner]'` | All default desktop named entity recognition (NER) models. |
| `pip install 'TEAVE[onnx]'` | Russian NER or trusted local ONNX models, without PyTorch. |

## Python API

Import the following from `teave`. The `language` argument is optional unless
noted; when omitted, it is detected locally from the text.

| Function, class or method | Purpose |
| --- | --- |
| `Analyzer(ner=None, workers=None)` | Configure document analysis and the worker limit for native batch PII scanning. Supply a custom NER backend if needed. |
| `Analyzer.analyze(text, language=None, *, tasks=None, reference_date=None)` | Return an `Analysis` for one document. Dates and PII run by default; NER also runs by default when a backend is supplied. |
| `Analyzer.analyze_many(texts, language=None, *, tasks=None, process_pool=None, reference_date=None)` | Analyse a batch in input order. On a server, pass a reusable `ProcessPoolExecutor` to parallelise date and PII recognition, but not NER. |
| `detect_language(text, *, min_confidence=0.75)` | Return a supported language code or raise `LanguageError`. Set the language explicitly for short, mixed or OCR-damaged text. |
| `recognize_datetimes(text, language=None, *, entities=(), reference_date=None)` | Return dates, ranges and clocks. Relative day words use the preceding explicit calendar day or the supplied `date` / ISO date. Without either, no relative calendar date is invented. |
| `group_names(names, language, *, attach_short=False)` | Group exact name forms in all supported languages and witnessed Finnish inflections in one pass. This does not resolve identity or distinguish namesakes; opt into unique short-name attachment only when appropriate. |
| `recognize_pii(text, language=None)` | Return `PIISpan` candidates for email, explicit HTTP(S)/WWW URLs, IPs, phone numbers, supported personal IDs, bank/card numbers and ISBNs. |
| `isbn13(value)`, `isbn_registration_group(value)`, `decode_isbn(value, range_message=None)` | Validate ISBN-10/13 and identify built-in agency groups for Estonia, Finland and Latvia. Supply an [International ISBN Agency Range Message](https://www.isbn-international.org/range_file_generation) to decode all groups, registrant and publication numbers. Publisher names, titles and formats require a catalogue. |
| `country_alias(value, language)` | Normalize country and territory names against bundled [Unicode CLDR](https://cldr.unicode.org/) data for Estonian, Finnish, Latvian and Russian, including supported case forms. Returns a lookup label, not a geographic identification. No network required. |
| `recognize_entities(text, language=None, *, backend=None, combine_addresses=True)` | Return `EntitySpan` results for people, organisations and places. By default, combine source-backed postal addresses without linking identities or looking up coordinates. |
| `combine_address_spans(text, entities, *, dates=())` | Reassemble postal address spans from existing NER results. Supply recognised dates to block a join across them. Does not run a model or query a mapping service. |
| `redact(text, spans, *, replacement="x")` | Mask alphanumeric characters in reviewed PII spans while preserving punctuation and offsets. |
| `NERBackend` | Protocol for custom backends: implement `recognize(text, language)`. |
| `TransformerNER(cache_dir=None, local_files_only=False, batch_size=4, window_tokens=512, stride=64)` | Default desktop backend. Runs pinned models locally in FP32: PyTorch for Estonian, Finnish and Latvian; ONNX Runtime with the trained CRF for Russian. Constructor options are keyword-only. |
| `TransformerNER.prepare_model(language)` | Fetch and verify the selected model in the Hub cache without loading it into memory. Takes an explicit language code. |
| `OnnxNER(model_root, *, threads=None, batch_size=4, window_tokens=512, stride=64)` | Run trusted, caller-provided FP32 ONNX models without downloads. See the [model folder layout](https://github.com/Rahvusarhiiv/TEAVE/blob/main/BROWSER.md#prepare-models). |
| `TransformerNER.recognize(text, language)`, `OnnxNER.recognize(text, language)` | Run the chosen backend directly for an explicit language code. |
| `TransformerNER.close()`, `OnnxNER.close()` | Release the cached inference session; the backend can be used again. |

### Results and other exports

| Symbol | Contents |
| --- | --- |
| `Analysis` | Language and tuples of date, PII and entity results. |
| `DateSpan` | Source text and offsets, normalized value and precision, with optional range, time, calendar and event metadata. |
| `EntitySpan` | Source offsets, entity label, score and model or repair tag. Reconstructed addresses also have a `canonical_text` lookup form. |
| `PIISpan` | Source offsets, candidate label and validation method. Does not copy the sensitive value. |
| `Language` | Type alias for the four supported language codes. |
| `LanguageError` | Raised when a language is unsupported or detection is uncertain. |
| `PII_BACKEND` | `"rust"` or `"python"`, depending on the installed wheel. |
| `NameGroup` | A witnessed canonical spelling, source variants and mention count. |
| `__version__` | Installed TEAVE version. |

See [the performance report](https://github.com/Rahvusarhiiv/TEAVE/blob/main/PERFORMANCE.md)
for benchmarks and configuration for batch processing and browser extraction.

Results use **half-open Unicode code point offsets** (`text[start:end]`), not
UTF-8 bytes or JavaScript UTF-16 indices. Candidates and redacted results
should be reviewed: detection is not identity verification or a guarantee of
anonymisation.

## Default NER models

| Languages | Desktop runtime | Model and approximate first download |
| --- | --- | --- |
| Estonian, Latvian | PyTorch | [XLM-RoBERTa Large NER](https://huggingface.co/51la5/roberta-large-NER), 2.25 GB shared |
| Finnish | PyTorch | [FinBERT NER](https://huggingface.co/Kansallisarkisto/finbert-ner), 497 MB |
| Russian | ONNX Runtime + trained CRF | [Rapido NER FP32 ONNX](https://huggingface.co/paulpall/rapido-ner-entity-onnx), 1.24 GB |

Model weights are not bundled in the wheel. The default backend downloads only
the selected pinned public files, verifies their checksums and reuses the Hub
cache. It never uploads document text or executes model-repository code. To use
a prepared cache offline, set `local_files_only=True`.

## Browser and Pyodide API

The universal wheel also provides the following via `teave.browser`. The
frontend supplies Transformers.js and a local Worker for FP32 ONNX inference.
See the [integration guide](https://github.com/Rahvusarhiiv/TEAVE/blob/main/BROWSER.md)
and [TeXplorer](https://huggingface.co/spaces/Rahvusarhiiv/ArchXAI_TeXplorer_Demo).

| Function, class or method | Purpose |
| --- | --- |
| `BrowserAnalyzer(infer=None, *, accelerate=True)` | Configure local browser extraction and an optional async JSON bridge to the inference worker. Pure-Python extraction remains available when the bundled Wasm accelerator cannot load. |
| `await BrowserAnalyzer.analyze(text, language=None, ...)` | Run selected extraction tasks with browser model selection and optional GPU-to-CPU fallback. Returns a `BrowserAnalysis`. |
| `BrowserAnalysis` | Wraps `Analysis`, optional inference details, and the tasks that actually used the Rust/Wasm accelerator. |
| `prepare_text(text, *, join_lines=True)` | Prepare text for the browser; optionally repair wrapped lines. Offsets from later analysis refer to the prepared text. |
| `probe_language(text)` | Return local language candidates and confidences, including unsupported languages. |
| `model_spec(language)` | Return the pinned browser model and decoder configuration. |
| `engine_source()` | Return the JavaScript inference engine module for a local worker. |
| `structured_source()` | Return the model-free browser module for money, identifiers and date fragments. |
| `classify_date_cue(text, span)` | Classify a date using nearby event wording; does not link the event to an identity. |
| `date_month_mask_ranges(span, language)` | Return relative offsets for value-bearing month text in a date span. |

TEAVE is licensed under [GPL-3.0-only](https://github.com/Rahvusarhiiv/TEAVE/blob/main/LICENSE).
See the [release guide](https://github.com/Rahvusarhiiv/TEAVE/blob/main/RELEASING.md)
for wheel builds and publishing.

![ArchXAI — Interreg Central Baltic Programme, co-funded by the European Union](https://raw.githubusercontent.com/Rahvusarhiiv/TEAVE/main/docs/archxai.png)
