"""Model acquisition for the first-party, revision-pinned ONNX exports."""

from dataclasses import dataclass
import gzip
import hashlib
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

MODEL_FOLDERS = {"et": "xlm-roberta-ner", "fi": "finbert-ner", "lv": "xlm-roberta-ner", "ru": "rapido-ner"}
REPOSITORY = "Rahvusarhiiv/ArchXAI_TeXplorer_Demo"
REVISION = "fd71a20533781614c8cf74377ebf4e08e481c3a4"


@dataclass(frozen=True)
class _Artifact:
    remote: str
    size: int
    sha256: str

    @property
    def filename(self) -> str:
        return self.remote.removesuffix(".gz")


# Sizes and digests describe the decoded files at the pinned revision, not the
# larger, original full-precision weights. ET/LV share the same family/cache.
_ARTIFACTS = {
    "finbert-ner": (
        _Artifact("config.json", 1166, "2fa3d9f60f7b048ab38223b5feeaf33dc4299be786d157e32ec6e7d7f82b4ad6"),
        _Artifact("tokenizer.json.gz", 815579, "e0c33b484eafa2896df1db9ad3f9c20a9cb0c2bd21ae12604c1a0c70643f2d32"),
        _Artifact("onnx/model_quantized.onnx.gz", 124696600, "b4b6dcb0e04ce31b7dd6365c642bf684722e3f19a00ad62d0ab558c261532639"),
    ),
    "rapido-ner": (
        _Artifact("config.json", 772, "51b0aa456d1b3d0ca2002d0bd8e5a18985edc66135eb8e4c3d382d2edac4f514"),
        _Artifact("tokenizer.json.gz", 9081393, "6a45a698971248c9aec9c8ed69509248baa56adc8a39e609153a858c9b16c8c0"),
        _Artifact("crf.json", 1133, "7642ac2e8e09a20a586424f017a45e86b273a5a15c6db43be0e37e8449aeb1e4"),
        _Artifact("onnx/model_quantized.onnx.gz", 310463773, "d855e7a1e18836f8ff0606d15d968b7adfc113ce0192353ec26d6f2a5831afcc"),
    ),
    "xlm-roberta-ner": (
        _Artifact("config.json", 824, "c2954b854f84aadb739d6867d95a4b04a94438e90ff7b7ed07e8529dacab5933"),
        _Artifact("tokenizer.json.gz", 9096745, "4e2ade3103f65e8004863364b0fc59a3eaeca44b5e3722d4f23409ca9fe4d883"),
        _Artifact("onnx/model_quantized.onnx.gz", 560640690, "b18a4eb36c6a73dc4cf3d2e178868be55d13ae075003dd5b12c9a640d93dd38e"),
    ),
}


def _cache_hit(path: Path, artifact: _Artifact) -> bool:
    # This application-owned cache is trusted like the Hugging Face cache.
    # Reuse an atomically published file without re-reading hundreds of MB.
    try:
        return path.is_file() and path.stat().st_size == artifact.size
    except FileNotFoundError:
        return False


def _materialize(source: Path, target: Path, artifact: _Artifact) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    digest, size = hashlib.sha256(), 0
    temp = None
    try:
        reader = gzip.open(source, "rb") if artifact.remote.endswith(".gz") else source.open("rb")
        with reader, NamedTemporaryFile(dir=target.parent, suffix=".part", delete=False) as writer:
            temp = Path(writer.name)
            for block in iter(lambda: reader.read(1024 * 1024), b""):
                size += len(block)
                if size > artifact.size:
                    raise ValueError(f"{artifact.remote} exceeds its pinned decoded size")
                digest.update(block)
                writer.write(block)
        if size != artifact.size or digest.hexdigest() != artifact.sha256:
            raise ValueError(f"{artifact.remote} does not match the pinned model checksum")
        os.replace(temp, target)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def prepare_model(folder: str, cache_dir: Path | None, *, local_files_only: bool) -> Path:
    """Fetch only one model family; never pass document data or an auth token."""
    try:
        from filelock import FileLock
        from huggingface_hub import hf_hub_download
        from huggingface_hub.constants import HF_HOME
        from huggingface_hub.errors import LocalEntryNotFoundError
    except ImportError as exc:
        raise ImportError("Install TEAVE[ner] to prepare the default ONNX models.") from exc

    artifacts = _ARTIFACTS[folder]
    root = cache_dir if cache_dir is not None else Path(HF_HOME) / "teave"
    target = root / REVISION / folder
    if all(_cache_hit(target / item.filename, item) for item in artifacts):
        return target

    target.mkdir(parents=True, exist_ok=True)
    # Multiple services may prepare the same cache at once. Readers only ever
    # see complete individual files, and a failed setup can resume.
    with FileLock(str(target / ".prepare.lock"), timeout=900):
        for item in artifacts:
            destination = target / item.filename
            if _cache_hit(destination, item):
                continue
            try:
                cached = hf_hub_download(
                    REPOSITORY, f"models/{folder}/{item.remote}", repo_type="space", revision=REVISION,
                    local_files_only=local_files_only, token=False, endpoint="https://huggingface.co",
                )
            except LocalEntryNotFoundError as exc:
                if local_files_only:
                    raise FileNotFoundError(
                        f"Model {folder} is not cached; prepare it online first or supply model_root."
                    ) from exc
                raise
            _materialize(Path(cached), destination, item)
    return target
