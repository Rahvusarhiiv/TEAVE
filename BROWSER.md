# Browser extraction with TEAVE

TEAVE owns language and checkpoint selection, tokenization, inference,
span decoding and the date/PII extractors. The browser engine runs FP32
ONNX. It can fall back from WebGPU to WebAssembly, but never to int8 or
FP16. It does not make an inference API request or send out the document.

## Prepare models

The pinned desktop checkpoints are distributed in their original format
upstream. Convert them on a desktop with enough RAM and disk space:

```sh
python -m pip install 'TEAVE[ner]' onnx
python -m teave.browser_export ./teave-models
# Or add just one model (Estonian and Latvian share an export):
python -m teave.browser_export ./teave-models --language fi
```

The result contains the config, tokenizer, FP32 graph, external weights and
checkpoint provenance per model directory. Download sizes are about 0.5 GB
for Finnish, 0.7 GB for Russian and 2.24 GB for Estonian/Latvian. Browser
memory consumption can be considerably higher. These are deployment assets:
host the original directory layout under a versioned, credential-free HTTPS
URL. All files (including redirected responses) must allow cross-origin GETs
from the app. Keep the weights out of the TEAVE wheel. Verify redistribution
permission before publishing any checkpoint; the converter never uploads it.

## Connect a frontend

1. Install the universal wheel in Pyodide and obtain the ES module source
   with `teave.browser.engine_source()` from that wheel.
2. In a dedicated model worker, import the source with a module Blob URL.
   Call `createBrowserEngine(transformers, {modelBase, wasmPaths, emit})`.
   Pass a browser build of Transformers.js (tested with 4.3.1), explicit ORT
   runtime URLs, and the HTTPS model root. The browser requests the selected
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

The application should display a clear error or offer an explicit dates/PII
only mode if its FP32 model cannot load. Keep source lookup and evidence
linking separate: these are application functions, not part of local NER.
