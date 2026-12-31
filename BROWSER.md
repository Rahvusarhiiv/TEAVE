# Browser extraction with TEAVE

TEAVE owns language and checkpoint selection, tokenization, inference,
span decoding and the date/PII extractors. The browser engine runs FP32
ONNX. For Russian, the desktop and browser use the same pinned Rapido export
and its trained CRF. The browser can fall back from WebGPU to WebAssembly,
but never to int8 or FP16. It does not make an inference API request or send
out the document.

## Prepare models

By default the browser engine fetches a pinned commit of each separate
Hugging Face ONNX repository:

| Languages | Browser export |
| --- | --- |
| Finnish | [Official FinBERT NER ONNX export](https://huggingface.co/Kansallisarkisto/finbert-ner/tree/70719afa0f5cc40ada29f3e8c8eb22a8e79207b0/onnx) |
| Russian | [Rapido NER + trained CRF](https://huggingface.co/pierre-tassel/rapido-ner-entity) |
| Estonian, Latvian | [XLM-RoBERTa Large NER](https://huggingface.co/paulpall/roberta-large-ner-onnx) (private pending [license clarification](https://huggingface.co/51la5/roberta-large-NER/discussions/2); anonymous NER unavailable) |

Operators preparing a different approved host can export the FinBERT and
XLM-RoBERTa checkpoints from their original format on a desktop with enough RAM
and disk space. For Russian the exporter stages the pinned, preconverted
Rapido graph and CRF, without executing upstream Python model code.

```sh
python -m pip install 'TEAVE[ner]' onnx
python -m teave.browser_export ./teave-models
# Or add just one model (Estonian and Latvian share an export):
python -m teave.browser_export ./teave-models --language fi
```

The result contains the config, tokenizer, FP32 graph, external weights and
checkpoint provenance per model directory. Download sizes are about 0.5 GB
for Finnish, 1.24 GB for Russian and 2.25 GB for Estonian/Latvian. Browser
memory consumption can be considerably higher. These are deployment assets:
host the original directory layout under a versioned, credential-free HTTPS
URL. All files (including redirected responses) must allow cross-origin GETs
from the app. Keep the weights out of the TEAVE wheel. Verify redistribution
permission before publishing any checkpoint; the converter never uploads it.

The same layout works with desktop `OnnxNER(model_root=...)`: the root
contains `finbert-ner`, `rapido-ner`, and/or `xlm-roberta-ner`. Each
selected model folder must contain `config.json`, `tokenizer.json`, and
`onnx/model.onnx` plus its external weights. Rapido also needs `crf.json`.

## Connect a frontend

1. Install the universal wheel in Pyodide and obtain the ES module source
   with `teave.browser.engine_source()` from that wheel.
2. In a dedicated model worker, import the source with a module Blob URL.
   Call `createBrowserEngine(transformers, {modelBase, wasmPaths, emit})`.
   Pass a browser build of Transformers.js (tested with 4.3.1) and explicit
   ORT runtime URLs. To override the defaults, pass a credential-free HTTPS
   `modelBase` with the original `finbert-ner`, `rapido-ner`, and
   `xlm-roberta-ner` subdirectories. The browser requests the selected
   weights automatically; no user-supplied model files are accepted. For WASM threads, serve the app with
   cross-origin isolation; don't attempt to enable browser threads without it.
3. Give `BrowserAnalyzer(infer)` an async bridge that accepts its JSON request
   and forwards it to the worker. There, call
   `engine.infer(text, spec, {device, threads})` and return the JSON result.
   Serialize worker calls. Recreate the worker to change thread settings;
   terminate it to cancel or reclaim its memory.
4. Call `await analyzer.analyze(text, language)`. Its result contains TEAVE's
   date, PII and entity spans plus checkpoint and execution details. Entity
   offsets are Python code points; an editor using JavaScript UTF-16 indices
   must adapt these when highlighting text. For an OCR workflow in which
   analysis uses repaired text, `pii_text` can preserve offsets in the
   original transcription.

TEAVE matches Unicode space separators (including thin and non-breaking
spaces) as ordinary spaces. This also applies to the NER worker request and
the wheel's structured JavaScript analyser. Each separator keeps its original
position; tabs and line breaks stay distinct. Slice the original input by
code point for display and masking. For UTF-8 files, compute byte offsets
from the original input, not the worker request.

The NER worker reuses exact, already aligned windows from the previous
analysis with the same model and device. An edited window still runs FP32
inference. Cached windows stay in that worker's memory and are discarded
when the worker/model is replaced; they are not saved to browser storage.
Pass `reuse_windows=False` for inference benchmarks. The engine reports
model-only time, tokenization time and the number of reused windows.

`BrowserAnalyzer` also combines adjacent postal spans after date extraction
and source-word repair. A combined LOCATION's offsets still select the
original source; its `canonical_text` carries a lookup form. That does not
geocode the address or change the OCR spelling. `address_spans_combined`
lets frontends avoid applying the same pass again.

`BrowserAnalyzer.analyze(..., reference_date="2026-12-03")` can resolve
relative day words when the document has no preceding full calendar date.
The frontend chooses the reference (for example the browser's local day).
The returned temporal note discloses which anchor was used.

The universal PyPI wheel bundles an optional Rust/Wasm accelerator for
`BrowserAnalyzer`. It loads locally, once per Pyodide worker on demand, and
uses the same date candidate index and core PII scanner as native Rust.
It is separate from ONNX inference, imports no browser APIs, and does not
need cross-origin isolation. If it is absent or blocked, TEAVE uses Python.
Pass `accelerate=False` to compare results or explicitly use Python;
`BrowserAnalysis.accelerated_tasks` reports use of the Wasm kernels.

## Structured tags and date display hints

`teave.browser.structured_source()` returns the optional model-free browser
module. Import it the same way as the inference engine, then call
`createStructuredAnalyzer(parsePhoneNumberFromString)` with a
libphonenumber-compatible parser. Use
`recognizeStructured(text, {dates, entities, phoneCountry, denylist, organizationCodes})`
for monetary spans, OCR-repaired contacts, local identifiers, and possible
date encodings in ticket numbers. These are review/masking candidates,
not verified owners or identities. The module has no network access and uses
Unicode code-point offsets into the original text.

The Rust/Wasm PII scanner does not replace these richer browser-specific
rules. A frontend that already uses `structured_source()` should keep using
it for those tasks rather than calling both scanners for the same purpose.

Use `classify_date_cue(text, span)` for the event label and source-clause cue,
and `date_month_mask_ranges(span, language)` for value-bearing month offsets
relative to the date mention. Keep rendering, record lookup, and linking
the cue to people or places in the application.

The application should display a clear error or offer an explicit dates/PII
only mode if its FP32 model cannot load. Keep source lookup and evidence
linking separate: these are application functions, not part of local NER.
