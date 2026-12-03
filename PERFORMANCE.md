# Extraction performance

The largest improvement came from doing less work: date regexes that must
start at a digit now share a candidate index. They still run against the full
original text, with the same lookarounds and non-overlapping match order.
The historical OCR pass reuses translation tables and allocates an offset
map only when an OCR correction changes the number of characters. These
improvements also work in the pure-Python wheel.

| Component | Native Python | Pyodide / browser |
| --- | --- | --- |
| Date candidate index | Rust kernel; Python fallback | Same Rust kernel in Wasm; Python fallback |
| Core PII (e.g. email, IP, national ID, IBAN, card) | Rust scanner; Rayon for independent documents | Same scanner in Wasm, single-threaded; Python fallback |
| Date grammar, disambiguation, phone numbering-plan validation | Shared Python | Shared Python when called via `BrowserAnalyzer`; richer structured tags have a separate JS API |
| Independent dates + PII for many documents | Optional reusable process pool | Split independent work at the worker level if needed; no Python process pool |
| NER | PyTorch or ONNX Runtime; model state stays in-process | ONNX Runtime via Transformers.js; no change to weights or precision |

OCR/token indexing and offset/interval operations are good candidates for
further Rust work if they dominate real profiles. The substantial date
grammar layer already shares exact behavior across platforms. A full rewrite
would have to reproduce lookaround, Unicode and archival precedence rules;
port only after verifying accuracy and a measured benefit. Similarly, do not
reimplement native ONNX computation or move number-plan validation without
a parity corpus. The free-standing Wasm kernels don't need threads, a CPython
extension, or additional HTTP requests.

## Measured on an archival sample

Estonian, the first 50,000 Unicode code points from ordered PAGE XML text
in the human-annotated archival corpus. ARM64 Linux, CPython 3.12.3, Chromium
141 with Pyodide 0.29.3 in a worker. Medians of nine warm runs. Times cover
analysis only, not loading Python, installing the wheel, model inference,
NER postprocessing or frontend rendering. Both releases returned 56 date
spans and 13 PII spans with identical serialized analysis digests, including
source offsets and normalized values.

| Execution | Baseline 0.1.7 | 0.1.8 candidate | Speedup |
| --- | ---: | ---: | ---: |
| Desktop/server, pure Python | 198.6 ms | 88.1 ms | 2.25× |
| Desktop/server, native wheel | 190.7 ms | 82.3 ms | 2.32× |
| Chromium, Python fallback | 404.3 ms | 174.7 ms | 2.31× |
| Chromium, with Rust/Wasm | 404.3 ms | 162.4 ms | 2.49× |

In the new browser build, dates alone took about 144–146 ms. Core PII
including the Python phone validator took 28.5 ms without the asset and
16.8 ms with it. First combined extraction in the browser took 344 ms
without Wasm and 376 ms with it (versus 573 ms before); this includes
one-time regex initialization and Wasm compilation but not wheel
installation. The universal wheel with the asset is about 492 KiB compressed,
up from 99 KiB. That trade-off matters most for short texts and single
date-only requests. The current TeXplorer frontend uses the date path and its
own structured-tag module; the combined benchmark is not a measurement of
TeXplorer's entire Explore button.

The complete 498,279-character corpus also gave identical outputs
(548 dates and 36 PII spans). The universal wheel improved from 2.07 s to
0.85 s, a 2.45× speedup.

On the server, a batch of twelve copies of the 50,000-character document
took 2.30 s on the old native wheel, 0.98 s on the new native wheel without
a process pool, and 0.25 s with a warm, reusable four-process pool. The
first batch with process startup took 0.39 s. This was about 4× faster than
the new wheel without the pool and 9.3× faster than the old batch. A pool is
for independent documents; it does not speed up a single short request.
Pool size, input density, serialization and hardware affect these results.

## Reproduce

Install each wheel into its own environment or isolated package directory.
Use the same sample and the same dependency versions:

```bash
python tools/benchmark.py /path/to/page-xml --export-text /tmp/teave-sample.txt
python tools/benchmark.py /tmp/teave-sample.txt --workers 4 --batch 12
# New version, reusing the process pool across timed runs:
python tools/benchmark.py /tmp/teave-sample.txt --workers 4 --batch 12 --processes 4
```

For browser measurements, assemble a ZIP containing the pure-Python
packages `phonenumbers`, `langdetect` and `six.py` at its root. With a local
Pyodide distribution and Playwright's Chromium installed, run:

```bash
node tools/benchmark-browser.mjs /path/to/pyodide /path/to/deps.zip \
  /path/to/baseline.whl /path/to/new-browser-wheel.whl /tmp/teave-sample.txt et
```

For a Playwright installation outside TEAVE, set `TEAVE_PLAYWRIGHT_PATH` to
the absolute package directory. The harness binds to loopback and compares
digests; it doesn't send text or results to a remote service.

On a server, create the pool once and pass it to multiple calls. Protect the
script entry point as usual with the spawn start method:

```python
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path
from teave import Analyzer

if __name__ == "__main__":
    documents = [path.read_text(encoding="utf-8") for path in Path("documents").glob("*.txt")]
    analyzer = Analyzer()
    with ProcessPoolExecutor(max_workers=4, mp_context=get_context("spawn")) as workers:
        analyses = analyzer.analyze_many(documents, "et", process_pool=workers)
```

## NER follow-up

On the same ARM64 host, Chromium 141 ran a 4,611-character Finnish sample
through FP32 FinBERT on four Wasm threads. With an already loaded model,
the original worker took 710 ms; the new worker with reuse disabled took
695 ms. Of those 695 ms, 673 ms were in the ONNX model, so this is not a
large first-pass speedup. Re-exploring unchanged text reused all nine
windows and ran no inference (under the timer's 1 ms display precision).
An edit near the beginning reused eight windows and took 83 ms versus
677 ms with reuse disabled. Offsets, labels and scores agreed exactly.
Loading the model and running other TeXplorer stages are not included.

For native FP32 FinBERT with four CPU threads, a 19,812-character sample
took 1.715 s before versus 1.696 s after (five warm runs, median). Removing
repeated tokenizer buffer copies preserves output but model compute still
dominates. These runs used the pinned local FP32 export, not the quantized
browser artifact or a remote inference service.

The Finnish name-form pass indexes witnessed name tokens and checks a
bounded list of case endings instead of comparing every full name with
every other full name. In a TeXplorer replay of 250 distinct synthetic
`-koski` names and their `-koskilla` forms, both paths returned 250
groups. The case-grouping pass took 240.4 ms with the old matcher and 4.2 ms
with TEAVE (median of seven runs on the same host). This measures only the
case-grouping pass; NER, fuzzy linking, namesake handling and lookups are
not included.
