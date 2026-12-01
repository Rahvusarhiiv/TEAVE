import gzip
import hashlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from teave import OnnxNER
from teave import _models


def test_model_family_downloads_only_once_and_is_cached_for_offline_use(tmp_path, monkeypatch):
    hub = pytest.importorskip("huggingface_hub")
    pytest.importorskip("filelock")
    artifacts = {}
    for name in ("config.json", "tokenizer.json.gz", "onnx/model_quantized.onnx.gz"):
        data = name.encode()
        source = tmp_path / name
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_bytes(gzip.compress(data) if name.endswith(".gz") else data)
        artifacts[name] = _models._Artifact(name, len(data), hashlib.sha256(data).hexdigest())
    monkeypatch.setitem(_models._ARTIFACTS, "xlm-roberta-ner", tuple(artifacts.values()))
    calls = []

    def fake_download(repo, filename, **kwargs):
        assert repo == _models.REPOSITORY and kwargs["revision"] == _models.REVISION
        assert kwargs["token"] is False and kwargs["repo_type"] == "space"
        assert kwargs["endpoint"] == "https://huggingface.co"
        calls.append(filename)
        return str(tmp_path / filename.removeprefix("models/xlm-roberta-ner/"))

    monkeypatch.setattr(hub, "hf_hub_download", fake_download)
    cache = tmp_path / "cache"
    with ThreadPoolExecutor(2) as pool:
        paths = list(pool.map(lambda lang: OnnxNER(cache_dir=cache).prepare_model(lang), ("et", "lv")))
    (first, second) = paths
    assert first == second == OnnxNER(cache_dir=cache, local_files_only=True).prepare_model("lv")
    assert len(calls) == len(artifacts)
    for name, item in artifacts.items():
        assert (first / item.filename).read_bytes() == name.encode()


def test_corrupt_artifact_is_not_published(tmp_path):
    target = tmp_path / "cache" / "model.onnx"
    source = tmp_path / "bad.gz"
    source.write_bytes(gzip.compress(b"not the expected bytes"))
    artifact = _models._Artifact("model.onnx.gz", 22, "0" * 64)
    with pytest.raises(ValueError, match="checksum"):
        _models._materialize(source, target, artifact)
    assert list(target.parent.iterdir()) == []


def test_offline_cache_miss_and_local_override(tmp_path, monkeypatch):
    hub = pytest.importorskip("huggingface_hub")
    from huggingface_hub.errors import LocalEntryNotFoundError

    def no_network(*args, **kwargs):
        assert kwargs["local_files_only"]
        raise LocalEntryNotFoundError("not in cache")

    monkeypatch.setattr(hub, "hf_hub_download", no_network)
    with pytest.raises(FileNotFoundError, match="not cached"):
        OnnxNER(cache_dir=tmp_path / "cache", local_files_only=True).prepare_model("fi")
    assert OnnxNER(tmp_path).prepare_model("fi") == Path(tmp_path) / "finbert-ner"
