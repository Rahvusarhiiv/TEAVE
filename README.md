# TEAVE

Tools for Extraction, Analysis, Validation and Enrichment, from the National Archives
of Estonia. TEAVE is an offline-first Python library for indexing Estonian (`et`),
Finnish (`fi`), Latvian (`lv`) and Russian (`ru`) text. This is an alpha release.

```bash
python -m pip install TEAVE  # once the first release has been published
# or, from this checkout, with a Rust toolchain:
python -m pip install .
```

```python
from dataclasses import asdict
from teave import Analyzer, recognize_datetimes, recognize_pii, redact

text = "Koosolek toimus 24. juunil 1947. Kirjuta aadressil info@example.org."
result = Analyzer().analyze(text, language="et")
print(asdict(result)["dates"][0]["normalized"])  # 1947-06-24
print(redact(text, result.pii))

dates = recognize_datetimes("24.–26. VI-47.", "et")
pii = recognize_pii("Yhteys: test@example.org", "fi")
batch = Analyzer(workers=4).analyze_many([text, text], "et", tasks=("pii",))
```

Omit the language to use seeded `langdetect` independently for each document.
Uncertain/unsupported detections raise `LanguageError`; explicitly set the language
for short, OCR-damaged or mixed-language texts. Offsets are **half-open Unicode code
point indices** into the original string (`text[start:end]`), not UTF-8 bytes or
JavaScript UTF-16 indices. Results are immutable dataclasses. Nothing sends text to
a service.

### Named entities

```bash
python -m pip install 'TEAVE[ner]'
```

```python
from teave import Analyzer, recognize_entities

text = "Mari Saar külastas Tallinna."
print(recognize_entities(text, "et"))
print(Analyzer().analyze(text, "et", tasks=("ner", "datetime", "pii")))
```

TEAVE downloads the selected model on the first NER call and runs it locally
with CPU ONNX Runtime. Bare `Analyzer().analyze(...)` still selects only dates
and PII; requesting NER is what enables the download. Models come from a
[pinned public TeXplorer revision](https://huggingface.co/spaces/Rahvusarhiiv/ArchXAI_TeXplorer_Demo/tree/fd71a20533781614c8cf74377ebf4e08e481c3a4/models):

| Languages | First download (approx.) | Model |
| --- | --- | --- |
| Estonian, Latvian (shared cache) | 396 MB | [51la5/roberta-large-NER](https://huggingface.co/51la5/roberta-large-NER) |
| Finnish | 82 MB | [Kansallisarkisto/finbert-ner](https://huggingface.co/Kansallisarkisto/finbert-ner) |
| Russian | 179 MB | [pierre-tassel/rapido-ner-entity](https://huggingface.co/pierre-tassel/rapido-ner-entity) |

Downloaded artifacts are unpacked, checked against pinned SHA-256 digests and
cached. A complete unpacked cache can be used without network access. Requests
retrieve public files without sending document text or a Hugging Face token.
No remote model code is executed. Weights are not included in the wheel;
upstream model and training-data terms still apply.

```python
from teave import OnnxNER, recognize_entities

OnnxNER().prepare_model("fi")  # Optional: prefetch on a connected build machine.
ner = OnnxNER(local_files_only=True, threads=4)
print(recognize_entities("Ilse Hammar syntyi Helsingissä.", "fi", backend=ner))
```

Compressed files occupy the standard Hugging Face Hub cache. Decoded files are
stored in `$HF_HOME/teave` by default; pass `cache_dir=` to choose another
location. Budget roughly 207 MB/489 MB/966 MB combined disk space for Finnish,
Russian, or Estonian/Latvian, respectively, before transient download overhead.

For managed/offline deployments, `OnnxNER(model_root=...)` skips the Hub
entirely. Point it to an uncompressed TeXplorer model-export directory with
subfolders `xlm-roberta-ner`, `finbert-ner`, or `rapido-ner`. Each needs
`tokenizer.json`, `config.json` and `onnx/model_quantized.onnx`; Rapido also
needs `crf.json`. Applications can instead supply their own `NERBackend`.
NER returns people, organisations and places; it does not link identities.

### Dates, privacy and performance

- **Datetime:** source-aware calendar rules from TeXplorer, including supported
  historical spellings, partial dates, ranges, and clocks attached to a date.
  The four languages share numeric year rules, wrap boundaries and explicit
  year-list/range handling; year words and conjunctions are language-specific.
  Not a general time-zone or standalone time parser.
- **PII:** email, explicit HTTP(S)/WWW URLs, IP candidates, phone numbers,
  checksummed Estonian and Finnish personal IDs, selected IBAN countries and
  Luhn-valid card candidates. This is detection, not identity verification.
  Names are a separate NER task. The masking helper preserves punctuation and
  offsets; it is **not a guarantee of effective anonymisation**. Review omissions
  and protect all exports.
- **Parallelism:** Rust runs independent documents on a bounded reusable Rayon
  pool while releasing Python's GIL. ONNX uses configurable native threads and
  batches sliding token windows when the model allows it. Language detection,
  phone matching, and the historical Python date grammar are not Rayon tasks.
  Use bounded batches and reuse `OnnxNER`; sessions can be large.

On one local ARM64 machine, a synthetic 1,200-document batch (3.38 million
characters) took a median 232 ms on one Rust worker and 78 ms on four, across
five warmed runs. Outputs matched exactly. This measures the native scanner
and Python result conversion, not phone matching, date parsing or inference.

### Why Rust for the native scanner?

Rust is not inherently faster than C or C++. The relevant comparison would use
the same rules, data, thread budget and Python boundary; we have not benchmarked
a C or C++ implementation. We chose Rust for memory-safety guarantees in the
scanner and for the PyO3/Rayon/Cargo toolchain. Portability comes from building
and testing the native wheels on the target platforms, not from the source
language. The CPython stable ABI reduces the wheel count across Python versions
but does not make one wheel work across different operating systems or CPUs.

### Integration

Python servers and a future Python-backed Hugging Face Space can import TEAVE
directly. The existing browser-only TeXplorer cannot install native CPython wheels.
Its current Python date adapter and browser ONNX model transport can stay in
place. A future browser port can expose the Rust scanner through WebAssembly and
keep Transformers.js for inference; use the same Unicode span contract and shared
golden fixtures. This revision does not modify or redeploy the demo.

See [RELEASING.md](RELEASING.md) for builds, CI and Trusted Publishing. TEAVE is
licensed under GPL-3.0-only; see [LICENSE](LICENSE).
