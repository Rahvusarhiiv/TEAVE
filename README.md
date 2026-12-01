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
from teave import Analyzer, OnnxNER, recognize_entities

ner = OnnxNER("/path/to/local/models", threads=4)
text = "Mari Saar külastas Tallinna."
print(recognize_entities(text, "et", backend=ner))
print(Analyzer(ner=ner).analyze(text, "et"))
```

The supplied adapter uses CPU ONNX Runtime. Point it at the **uncompressed**
TeXplorer model-export directory, not the static site's compressed transport:

| Languages | Folder | Model |
| --- | --- | --- |
| Estonian, Latvian | `xlm-roberta-ner` | [51la5/roberta-large-NER](https://huggingface.co/51la5/roberta-large-NER) |
| Finnish | `finbert-ner` | [Kansallisarkisto/finbert-ner](https://huggingface.co/Kansallisarkisto/finbert-ner) |
| Russian | `rapido-ner` | [pierre-tassel/rapido-ner-entity](https://huggingface.co/pierre-tassel/rapido-ner-entity) |

Each folder needs `tokenizer.json`, `config.json` and `onnx/model_quantized.onnx`.
Rapido also needs its exported `crf.json`. A developer with the TeXplorer build
workspace can use its `static_prototype/public/models` directly. Weights are not
included in the package, and TEAVE never downloads or executes remote model code.
Use trusted exports and check upstream model and training-data terms separately.

To opt in to a download, the [pinned public demo revision](https://huggingface.co/spaces/Rahvusarhiiv/ArchXAI_TeXplorer_Demo/tree/fd71a20533781614c8cf74377ebf4e08e481c3a4/models)
has the matching compressed artifacts. For example, for Finnish (using the
`hf` CLI and `gzip`):

```bash
hf download Rahvusarhiiv/ArchXAI_TeXplorer_Demo --repo-type space \
  --revision fd71a20533781614c8cf74377ebf4e08e481c3a4 \
  --include 'models/finbert-ner/*' 'models/finbert-ner/onnx/*' --local-dir teave-assets
gzip -dk teave-assets/models/finbert-ner/tokenizer.json.gz \
  teave-assets/models/finbert-ner/onnx/model_quantized.onnx.gz
# Use OnnxNER("teave-assets/models") and language="fi".
```

Applications can also supply their own `NERBackend` to avoid depending on a
specific model or artifact layout. NER returns people, organisations, and places
only; it does not perform identity linking or public lookups.

### Dates, privacy and performance

- **Datetime:** source-aware calendar rules from TeXplorer, including supported
  historical spellings, partial dates, ranges, and clocks attached to a date.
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

### Integration

Python servers and a future Python-backed Hugging Face Space can import TEAVE
directly. The existing browser-only TeXplorer cannot install native CPython wheels.
Its current Python date adapter and browser ONNX model transport can stay in
place. A future browser port can expose the Rust scanner through WebAssembly and
keep Transformers.js for inference; use the same Unicode span contract and shared
golden fixtures. This revision does not modify or redeploy the demo.

See [RELEASING.md](RELEASING.md) for builds, CI and Trusted Publishing. TEAVE is
licensed under GPL-3.0-only; see [LICENSE](LICENSE).
