"""Revision-pinned upstream FP32 checkpoints. No model-specific code is fetched."""

from dataclasses import dataclass
from functools import lru_cache
import hashlib
from pathlib import Path


@dataclass(frozen=True)
class _Artifact:
    filename: str
    size: int
    digest: str  # SHA-256 for LFS blobs; Git blob SHA-1 for small metadata files.


@dataclass(frozen=True)
class _Model:
    repo: str
    revision: str
    config: _Artifact
    tokenizer: _Artifact
    weights: _Artifact
    extra_artifacts: tuple[_Artifact, ...] = ()


_XLM = _Model(
    "51la5/roberta-large-NER", "a1e14ce81283022007d6229f98d6325dda413454",
    _Artifact("config.json", 852, "6a591efe90373ce8068d907ba9c788a5556175f1"),
    _Artifact("tokenizer.json", 9096718, "5c2a19dc5563363648d36534824b5a5423fe4ac9"),
    _Artifact("pytorch_model.bin", 2239692364, "7eb522dbc4c6a8d172dd64fdd274c6450db29b636e258655a8d44049b6091bcb"),
)
_FIN = _Model(
    "Kansallisarkisto/finbert-ner", "247d5c8fb547611129984dfbff579cc288446efe",
    _Artifact("config.json", 1517, "483d0f13d04f5f34f5257b93e6a43b40af959b50"),
    _Artifact("tokenizer.json", 1217558, "a4b4dc19b2102e06cf61168725220f3cbf8b758f"),
    _Artifact("pytorch_model.bin", 495859501, "5943ca1bb7761d14faebd641001c4f50fa2b54e81c8d8dec4f32ba7a1f701c5b"),
)
RAPIDO_ONNX = _Model(
    "pierre-tassel/rapido-ner-entity", "e8a677fe791ba5ac89bfc811338641aa322295dc",
    _Artifact("onnx/config.json", 916, "861d4871186ef26468664924a77b0537e192dbd4"),
    _Artifact("tokenizer.json", 17082734, "3a56def25aa40facc030ea8b0b87f3688e4b3c39eb8b45d5702b3a1300fe2a20"),
    _Artifact("onnx/model.onnx", 4628649, "ccbf3c356d2e164e967314608af8fc0d3d1d0ba0c1b4dd124e287eb5bf47619d"),
    (
        _Artifact("onnx/model.onnx_data", 1221494812, "d19c6a5f5fac73cc37fa4eae0188bf5803e98f3b747f7e4ce7e6c4aee89e38d1"),
        _Artifact("onnx/crf.json", 1674, "f8088b35d17fe39a474f74cd7359e9c524791a83"),
    ),
)
MODELS = {"et": _XLM, "fi": _FIN, "lv": _XLM, "ru": RAPIDO_ONNX}


@lru_cache(maxsize=24)
def _verify(path: Path, size: int, modified_ns: int, expected: _Artifact) -> None:
    # Include mtime/size in the process-local cache key so warm loads don't
    # re-read multi-GB weights. Hub cache files are treated as immutable.
    if size != expected.size:
        raise ValueError(f"{expected.filename} does not match the pinned model size")
    digest = hashlib.sha256() if len(expected.digest) == 64 else hashlib.sha1(usedforsecurity=False)
    if len(expected.digest) == 40:
        digest.update(f"blob {size}\0".encode())
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    if digest.hexdigest() != expected.digest:
        raise ValueError(f"{expected.filename} does not match the pinned model checksum")


def prepare_model(spec: _Model, cache_dir: Path | None, *, local_files_only: bool) -> Path:
    """Fetch and verify only the required data files from one pinned snapshot."""
    try:
        from huggingface_hub import hf_hub_download
        from huggingface_hub.errors import LocalEntryNotFoundError
    except ImportError as exc:
        extra = "onnx" if spec.weights.filename.endswith(".onnx") else "ner"
        raise ImportError(f"Install TEAVE[{extra}] to prepare this FP32 model.") from exc

    snapshot = None
    for artifact in (spec.config, spec.tokenizer, spec.weights, *spec.extra_artifacts):
        try:
            path = Path(hf_hub_download(
                spec.repo, artifact.filename, revision=spec.revision, cache_dir=cache_dir,
                local_files_only=local_files_only, token=False, endpoint="https://huggingface.co",
            ))
        except LocalEntryNotFoundError as exc:
            if local_files_only:
                raise FileNotFoundError(f"{spec.repo} is not cached; prepare it online first.") from exc
            raise
        stat = path.stat()
        _verify(path, stat.st_size, stat.st_mtime_ns, artifact)
        root = path.parents[len(Path(artifact.filename).parts)-1]
        if snapshot is not None and snapshot != root:
            raise ValueError("Pinned model files must belong to one local snapshot")
        snapshot = root
    assert snapshot is not None
    return snapshot
