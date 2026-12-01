# Changelog

## 0.1.0

- Typed, offline-first text indexing API for Estonian, Finnish, Latvian and Russian.
- Historical and contemporary date recognition from TeXplorer.
- Rust PII matching and ordered parallel batch scanning; region-aware phone matching.
- Optional FP32 NER with pinned, verified upstream checkpoint downloads and
  local PyTorch inference. A local FP32 ONNX adapter supports Rapido CRF decoding.
- Shared multilingual year-marker structure with per-language vocabulary.
- Platform wheels, source archive, CI and a version-tagged Trusted Publishing workflow.
