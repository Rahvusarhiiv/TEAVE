import json
import os
from pathlib import Path

import pytest

from teave import OnnxNER, recognize_entities


def test_onnx_does_not_fall_back_to_quantized_model(tmp_path):
    pytest.importorskip("onnxruntime")
    folder = tmp_path / "finbert-ner" / "onnx"
    folder.mkdir(parents=True)
    (folder / "model_quantized.onnx").touch()
    with pytest.raises(FileNotFoundError, match=r"full-precision ONNX model: .*model\.onnx"):
        recognize_entities("Mari Saar", "fi", backend=OnnxNER(tmp_path))


def test_real_onnx_execution_with_synthetic_weights(tmp_path):
    onnx = pytest.importorskip("onnx")
    pytest.importorskip("onnxruntime")
    tokenizers = pytest.importorskip("tokenizers")
    from onnx import TensorProto, helper

    folder = tmp_path / "finbert-ner"
    (folder / "onnx").mkdir(parents=True)
    vocab = {"[UNK]": 0, "[CLS]": 1, "[SEP]": 2, "Mari": 3, "Saar": 4, "Helsinki": 5}
    tokenizer = tokenizers.Tokenizer(tokenizers.models.WordLevel(vocab, unk_token="[UNK]"))
    tokenizer.pre_tokenizer = tokenizers.pre_tokenizers.Whitespace()
    tokenizer.post_processor = tokenizers.processors.TemplateProcessing(
        single="[CLS] $A [SEP]", special_tokens=[("[CLS]", 1), ("[SEP]", 2)]
    )
    tokenizer.save(str(folder / "tokenizer.json"))
    (folder / "config.json").write_text(json.dumps({"id2label": {
        "0": "O", "1": "B-PER", "2": "I-PER", "3": "B-LOC"
    }}), encoding="utf-8")
    weights = [6.0 if label == active else -6.0
               for active in (0, 0, 0, 1, 2, 3) for label in range(4)]
    graph = helper.make_graph(
        [helper.make_node("Gather", ["weights", "input_ids"], ["logits"])],
        "test",
        [helper.make_tensor_value_info("input_ids", TensorProto.INT64, ["batch", "length"])],
        [helper.make_tensor_value_info("logits", TensorProto.FLOAT, ["batch", "length", 4])],
        [helper.make_tensor("weights", TensorProto.FLOAT, [6, 4], weights)],
    )
    onnx.save(helper.make_model(graph, opset_imports=[helper.make_opsetid("", 17)], ir_version=9),
              folder / "onnx/model.onnx")
    backend = OnnxNER(tmp_path, threads=2, window_tokens=8, stride=2, batch_size=3)
    text = "🪆 Mari Saar Helsingissä ja Helsinki. xx yy zz Mari Saar"
    entities = recognize_entities(text, "fi", backend=backend)
    assert [(text[s.start:s.end], s.label) for s in entities] == [
        ("Mari Saar", "PERSON"), ("Helsinki", "LOCATION"), ("Mari Saar", "PERSON")
    ]
    assert recognize_entities(text, "fi", backend=backend) == entities
    backend.close()
    assert recognize_entities(text, "fi", backend=backend) == entities


@pytest.mark.parametrize(("language", "text"), [
    ("et", "Ülle Madise ja Hannes Hanso kohtusid Tallinnas."),
    ("fi", "Ilse Hammar on Olavi Virran tytär. Helsinki, 18. lokakuuta 1921."),
    ("lv", "Jorma Kontio un Anna-Julia Kontio dzīvo Somijā."),
    ("ru", "Владимир Путин встретился с Романом Абрамовичем в Москве."),
])
def test_optional_texplorer_model_exports(language, text):
    model_root = os.getenv("TEAVE_TEST_MODELS")
    if not model_root:
        pytest.skip("Set TEAVE_TEST_MODELS to a trusted local TeXplorer model directory")
    backend = OnnxNER(Path(model_root), threads=4)
    results = recognize_entities(text, language, backend=backend)
    assert len(results) >= 2
    assert {s.label for s in results} >= {"PERSON", "LOCATION"}
    assert all(text[s.start:s.end].strip() for s in results)
