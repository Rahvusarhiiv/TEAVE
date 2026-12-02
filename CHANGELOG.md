# Changelog

## 0.1.2 (unreleased)

- Added a browser extraction API and a wheel-bundled FP32 ONNX engine.
  Browsers fetch the weights automatically from pinned model repositories
  or an operator-configured model host. Russian browser NER uses Rapido and
  its trained CRF. CPU fallback keeps full precision.

## 0.1.1

- Added a universal pure-Python wheel alongside the Rust-accelerated wheels.
  Both PII scanners use the same candidate patterns and span contract.
- Added `teave.PII_BACKEND` to report which scanner is installed.

## 0.1.0

- Typed, offline-first text indexing API for Estonian, Finnish, Latvian and Russian.
- Historical and contemporary date recognition from TeXplorer.
- Rust PII matching and ordered parallel batch scanning; region-aware phone matching.
- Optional FP32 NER with pinned, verified upstream checkpoint downloads and
  local PyTorch inference. A local FP32 ONNX adapter supports Rapido CRF decoding.
- Shared multilingual year-marker structure with per-language vocabulary.
- Platform wheels, source archive, CI and a version-tagged Trusted Publishing workflow.
