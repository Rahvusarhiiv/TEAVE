import hashlib
import os
from pathlib import Path

import pytest

from teave import TransformerNER, recognize_entities
from teave import _models


def spec_for(folder, weights="model.safetensors"):
    artifacts = []
    for name in ("config.json", "tokenizer.json", weights):
        data = (folder / name).read_bytes()
        digest = (hashlib.sha256(data).hexdigest() if name == weights else
                  hashlib.sha1(f"blob {len(data)}\0".encode() + data, usedforsecurity=False).hexdigest())
        artifacts.append(_models._Artifact(name, len(data), digest))
    return _models._Model("example/full-precision", "0" * 40, *artifacts)


def test_model_family_requests_pinned_files_and_reuses_hub_cache(tmp_path, monkeypatch):
    hub = pytest.importorskip("huggingface_hub")
    for name in ("config.json", "tokenizer.json", "model.safetensors"):
        (tmp_path / name).write_bytes(name.encode())
    model = spec_for(tmp_path)
    monkeypatch.setitem(_models.MODELS, "et", model)
    monkeypatch.setitem(_models.MODELS, "lv", model)
    calls = []

    def fake_download(repo, filename, **kwargs):
        assert repo == model.repo and kwargs["revision"] == model.revision
        assert kwargs["token"] is False and kwargs["cache_dir"] == tmp_path
        assert kwargs["endpoint"] == "https://huggingface.co"
        calls.append((filename, kwargs["local_files_only"]))
        return str(tmp_path / filename)

    monkeypatch.setattr(hub, "hf_hub_download", fake_download)
    _models._verify.cache_clear()
    assert TransformerNER(cache_dir=tmp_path).prepare_model("et") == tmp_path
    assert TransformerNER(cache_dir=tmp_path, local_files_only=True).prepare_model("lv") == tmp_path
    names = ["config.json", "tokenizer.json", "model.safetensors"]
    assert calls == [(name, offline) for offline in (False, True) for name in names]
    assert _models._verify.cache_info().hits == 3


def test_modified_weights_are_rejected(tmp_path):
    path = tmp_path / "model.safetensors"
    expected = _models._Artifact(path.name, 3, hashlib.sha256(b"old").hexdigest())
    path.write_bytes(b"bad")
    with pytest.raises(ValueError, match="checksum"):
        _models._verify(path, path.stat().st_size, path.stat().st_mtime_ns, expected)


def test_rapido_prepares_verified_graph_external_weights_and_crf_in_one_snapshot(tmp_path, monkeypatch):
    hub = pytest.importorskip("huggingface_hub")
    pinned = _models.MODELS["ru"]
    assert pinned.repo == "pierre-tassel/rapido-ner-entity"
    assert len(pinned.revision) == 40
    assert {row.filename for row in pinned.extra_artifacts} == {"onnx/model.onnx_data", "onnx/crf.json"}
    artifacts = []
    for row in (pinned.config, pinned.tokenizer, pinned.weights, *pinned.extra_artifacts):
        data = row.filename.encode()
        path = tmp_path / row.filename
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        artifacts.append(_models._Artifact(row.filename, len(data), hashlib.sha256(data).hexdigest()))
    revised = _models._Model(pinned.repo, pinned.revision, *artifacts[:3], tuple(artifacts[3:]))
    monkeypatch.setitem(_models.MODELS, "ru", revised)
    calls = []

    def fake_download(repo, filename, **kwargs):
        assert repo == pinned.repo and kwargs["revision"] == pinned.revision
        assert kwargs["token"] is False and kwargs["local_files_only"]
        calls.append(filename)
        return str(tmp_path / filename)

    monkeypatch.setattr(hub, "hf_hub_download", fake_download)
    backend = TransformerNER(cache_dir=tmp_path, local_files_only=True)
    assert backend.prepare_model("ru") == tmp_path
    assert calls == [row.filename for row in artifacts]
    weights = tmp_path / "onnx/model.onnx_data"
    weights.write_bytes(bytes(weights.stat().st_size))
    with pytest.raises(ValueError, match=r"model.onnx_data .*checksum"):
        backend.prepare_model("ru")


def test_offline_cache_miss(tmp_path, monkeypatch):
    hub = pytest.importorskip("huggingface_hub")
    from huggingface_hub.errors import LocalEntryNotFoundError

    def no_network(*args, **kwargs):
        assert kwargs["local_files_only"]
        raise LocalEntryNotFoundError("not in cache")

    monkeypatch.setattr(hub, "hf_hub_download", no_network)
    with pytest.raises(FileNotFoundError, match="not cached"):
        TransformerNER(cache_dir=tmp_path, local_files_only=True).prepare_model("fi")


def test_fp32_pytorch_inference_with_synthetic_checkpoint(tmp_path, monkeypatch):
    torch = pytest.importorskip("torch")
    transformers = pytest.importorskip("transformers")
    tokenizers = pytest.importorskip("tokenizers")
    hub = pytest.importorskip("huggingface_hub")
    vocab = {"[UNK]": 0, "[CLS]": 1, "[SEP]": 2, "Mari": 3, "Saar": 4}
    tokenizer = tokenizers.Tokenizer(tokenizers.models.WordLevel(vocab, unk_token="[UNK]"))
    tokenizer.pre_tokenizer = tokenizers.pre_tokenizers.Whitespace()
    tokenizer.post_processor = tokenizers.processors.TemplateProcessing(
        single="[CLS] $A [SEP]", special_tokens=[("[CLS]", 1), ("[SEP]", 2)]
    )
    tokenizer.save(str(tmp_path / "tokenizer.json"))
    config = transformers.BertConfig(vocab_size=len(vocab), hidden_size=8, num_hidden_layers=1,
                                     num_attention_heads=1, intermediate_size=8, id2label={0: "O", 1: "I-PER"})
    model = transformers.BertForTokenClassification(config).float()
    with torch.no_grad():
        model.classifier.weight.zero_()
        model.classifier.bias.copy_(torch.tensor([-5.0, 5.0]))
    model.save_pretrained(tmp_path)
    monkeypatch.setitem(_models.MODELS, "fi", spec_for(tmp_path))
    monkeypatch.setattr(hub, "hf_hub_download", lambda repo, filename, **kwargs: str(tmp_path / filename))
    backend = TransformerNER(cache_dir=tmp_path, batch_size=2, window_tokens=8, stride=2)
    rows = recognize_entities("Mari Saar", "fi", backend=backend)
    assert [(s.start, s.end, s.label) for s in rows] == [(0, 9, "PERSON")]
    assert backend._session(backend._key("fi")).infer(
        {"input_ids": [[1, 3, 2]], "attention_mask": [[1, 1, 1]], "token_type_ids": [[0, 0, 0]]}
    ).dtype.name == "float32"


@pytest.mark.parametrize(("language", "text"), [
    ("et", "Ülle Madise ja Hannes Hanso kohtusid Tallinnas."),
    ("fi", "Ilse Hammar on Olavi Virran tytär. Helsinki, 18. lokakuuta 1921."),
    ("lv", "Jorma Kontio un Anna-Julia Kontio dzīvo Somijā."),
    ("ru", "Владимир Путин встретился с Романом Абрамовичем в Москве."),
])
def test_optional_published_fp32_models(language, text):
    if not os.getenv("TEAVE_TEST_FP32"):
        pytest.skip("Set TEAVE_TEST_FP32 to check installed Hub snapshots without networking")
    backend = TransformerNER(local_files_only=True)
    assert {s.label for s in recognize_entities(text, language, backend=backend)} >= {"PERSON", "LOCATION"}
