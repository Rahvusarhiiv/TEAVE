from dataclasses import dataclass
from functools import lru_cache
import json
import math
from pathlib import Path
from threading import RLock
from typing import Any, Callable, Protocol, Sequence

from ._language import Language, resolve_language
from ._models import MODELS, _Model, prepare_model as _prepare_model
from ._pii import default_workers
from ._spacing import matching_text

_LABELS = {"PER": "PERSON", "PERSON": "PERSON", "ORG": "ORGANIZATION", "ORGANIZATION": "ORGANIZATION",
           "LOC": "LOCATION", "LOCATION": "LOCATION", "GPE": "LOCATION",
           "CORP": "ORGANIZATION", "GRP": "ORGANIZATION"}
_ONNX_FOLDERS = {"et": "xlm-roberta-ner", "fi": "finbert-ner", "lv": "xlm-roberta-ner", "ru": "rapido-ner"}


@dataclass(frozen=True)
class EntitySpan:
    start: int
    end: int
    label: str
    score: float
    raw_label: str
    canonical_text: str | None = None


class NERBackend(Protocol):
    """A local model backend using half-open Python character offsets."""

    def recognize(self, text: str, language: Language) -> Sequence[EntitySpan]: ...


def _entities(offsets: Sequence[tuple[int, int]], tags: Sequence[str], scores: Sequence[float]) -> list[EntitySpan]:
    result: list[EntitySpan] = []
    start = end = 0
    label = raw = ""
    sum_score = count = 0

    def flush() -> None:
        if count:
            result.append(EntitySpan(start, end, label, sum_score / count, raw))

    for (a, b), tag, prob in zip(offsets, tags, scores, strict=True):
        if not 0 <= a < b:
            continue
        prefix, _, kind = tag.partition("-")
        parsed = _LABELS.get(kind if kind else prefix, "")
        if not parsed or not kind or prefix in {"B", "S", "U"} or label != parsed:
            flush()
            label, raw, count, sum_score, start = parsed, tag, 0, 0, a
        if parsed:
            count += 1
            sum_score += prob
            end = b
            if prefix in {"S", "E", "U", "L"}:
                flush()
                label, count, sum_score = "", 0, 0
    flush()
    return result


def _decode_crf(logits: Any, crf: dict, np: Any) -> Any:
    count = logits.shape[1]
    start, end, transitions = (np.asarray(crf[key], dtype=np.float64) for key in ("start", "end", "transitions"))
    if start.shape != (count,) or end.shape != (count,) or transitions.shape != (count, count):
        raise ValueError("CRF scores do not match ONNX output labels")
    positions = np.arange(count)
    delta = logits[0] + start
    back = []
    for row in logits[1:]:
        scores = delta[:, None] + transitions
        best = scores.argmax(axis=0)
        back.append(best)
        delta = scores[best, positions] + row
    path = [int((delta + end).argmax())]
    for best in reversed(back):
        path.append(int(best[path[-1]]))
    return np.asarray(path[::-1])


@dataclass(frozen=True)
class _Runtime:
    np: Any
    tokenizer: Any
    labels: dict[int, str]
    pad: int
    batch_size: int
    inputs: tuple[str, ...]
    infer: Callable[[dict[str, list[list[int]]]], Any]
    crf: dict | None = None


class _WindowedNER:
    def __init__(self, *, batch_size: int, window_tokens: int, stride: int) -> None:
        if not 1 <= batch_size <= 32 or not 8 <= window_tokens <= 512 or not 0 <= stride < window_tokens - 2:
            raise ValueError("Invalid batch, window or stride setting")
        self.batch_size, self.window_tokens, self.stride = batch_size, window_tokens, stride
        self._lock = RLock()
        self._session = lru_cache(maxsize=1)(self._load)

    def _load(self, key: _Model | str) -> _Runtime:
        raise NotImplementedError

    def _key(self, language: Language) -> _Model | str:
        raise NotImplementedError

    def _tokenizer(self, folder: Path) -> Any:
        from tokenizers import Tokenizer

        tokenizer = Tokenizer.from_file(str(folder / "tokenizer.json"))
        tokenizer.no_padding()
        tokenizer.enable_truncation(max_length=self.window_tokens, stride=self.stride)
        return tokenizer

    def close(self) -> None:
        """Release the cached model session; the backend can be used again."""
        with self._lock:
            self._session.cache_clear()

    def recognize(self, text: str, language: Language) -> tuple[EntitySpan, ...]:
        if not text.strip():
            return ()
        with self._lock:
            runtime = self._session(self._key(language))
            np = runtime.np
            encoding = runtime.tokenizer.encode(matching_text(text))
            windows = [encoding, *encoding.overflowing]
            tokens: dict[tuple[int, int], tuple[int, str, float]] = {}
            for i in range(0, len(windows), runtime.batch_size):
                group = windows[i:i + runtime.batch_size]
                # Tokenizers' Rust getters materialize Python lists. Read each
                # requested input and each alignment array once per window,
                # rather than rebuilding ids and special masks for each token.
                feeds = {}
                for key in runtime.inputs:
                    attribute, fill = {"input_ids": ("ids", runtime.pad), "attention_mask": ("attention_mask", 0),
                                       "token_type_ids": ("type_ids", 0)}[key]
                    vectors = [getattr(row, attribute) for row in group]
                    width = max(map(len, vectors))
                    feeds[key] = [row + [fill] * (width - len(row)) for row in vectors]
                output = runtime.infer(feeds)
                for row, logits, padded_ids in zip(group, output, feeds['input_ids'], strict=True):
                    offsets, special = row.offsets, row.special_tokens_mask
                    size = len(offsets)
                    if size > len(padded_ids):
                        raise ValueError("Tokenizer offsets exceed the model input")
                    logits = logits[:size]
                    indices = _decode_crf(logits, runtime.crf, np) if runtime.crf is not None else logits.argmax(axis=1)
                    exps = np.exp(logits - logits.max(axis=1, keepdims=True))
                    probs = exps[np.arange(len(indices)), indices] / exps.sum(axis=1)
                    # Across overlapping windows prefer the prediction farthest
                    # from a clipped boundary, not the most confident fragment.
                    for j, ((a, b), index, probability, is_special) in enumerate(zip(offsets, indices, probs, special, strict=True)):
                        if is_special or a >= b:
                            continue
                        priority = min(j, size - j - 1)
                        if (a, b) not in tokens or priority > tokens[a, b][0]:
                            tokens[a, b] = (priority, runtime.labels[int(index)], float(probability))
            offsets = sorted(tokens)
            return tuple(_entities(offsets, [tokens[o][1] for o in offsets], [tokens[o][2] for o in offsets]))


class TransformerNER(_WindowedNER):
    """Fetch pinned models and run FP32 locally (PyTorch, or ONNX for Russian)."""

    def __init__(self, *, cache_dir: str | Path | None = None, local_files_only: bool = False,
                 batch_size: int = 4, window_tokens: int = 512, stride: int = 64) -> None:
        super().__init__(batch_size=batch_size, window_tokens=window_tokens, stride=stride)
        self.cache_dir = Path(cache_dir).expanduser().resolve() if cache_dir is not None else None
        self.local_files_only = local_files_only

    def _key(self, language: Language) -> _Model:
        return MODELS[language]

    def prepare_model(self, language: str) -> Path:
        """Fetch and verify only the selected model, without loading it into memory."""
        return _prepare_model(self._key(resolve_language("", language)), self.cache_dir,
                              local_files_only=self.local_files_only)

    def _load(self, key: _Model | str) -> _Runtime:
        assert isinstance(key, _Model)
        if key.weights.filename.endswith(".onnx"):
            return self._load_rapido(key)
        try:
            import numpy as np
            import torch
            from transformers import AutoModelForTokenClassification
        except ImportError as exc:
            raise ImportError("Install TEAVE[ner] to use the default FP32 models.") from exc
        folder = _prepare_model(key, self.cache_dir, local_files_only=self.local_files_only)
        model, loading = AutoModelForTokenClassification.from_pretrained(
            folder, local_files_only=True, trust_remote_code=False,
            weights_only=True, use_safetensors=key.weights.filename.endswith(".safetensors"),
            dtype=torch.float32, output_loading_info=True,
        )
        # Fail rather than proceeding with a randomly initialized classifier.
        if loading["missing_keys"] or loading["mismatched_keys"]:
            raise RuntimeError(f"Incomplete full-precision model weights for {key.repo}")
        model.eval()

        def infer(feed: dict[str, list[list[int]]]) -> Any:
            with torch.inference_mode():
                tensors = {name: torch.tensor(rows, dtype=torch.long, device="cpu") for name, rows in feed.items()}
                return model(**tensors).logits.detach().cpu().numpy()

        inputs = ("input_ids", "attention_mask", "token_type_ids") if model.config.model_type == "bert" else ("input_ids", "attention_mask")
        return _Runtime(np, self._tokenizer(folder), model.config.id2label,
                        model.config.pad_token_id or 0, self.batch_size, inputs, infer)

    def _load_rapido(self, key: _Model) -> _Runtime:
        np, ort = _onnx_dependencies()
        folder = _prepare_model(key, self.cache_dir, local_files_only=self.local_files_only)
        return _load_onnx(self, folder, np, ort, threads=default_workers(), require_crf=True)


class OnnxNER(_WindowedNER):
    """Run caller-provided, full-precision local ONNX models without downloads."""

    def __init__(self, model_root: str | Path, *, threads: int | None = None, batch_size: int = 4,
                 window_tokens: int = 512, stride: int = 64) -> None:
        super().__init__(batch_size=batch_size, window_tokens=window_tokens, stride=stride)
        self.root = Path(model_root).expanduser().resolve()
        self.threads = default_workers() if threads is None else threads
        if not 1 <= self.threads <= 32:
            raise ValueError("Invalid thread setting")

    def _key(self, language: Language) -> str:
        return _ONNX_FOLDERS[language]

    def _load(self, key: _Model | str) -> _Runtime:
        assert isinstance(key, str)
        np, ort = _onnx_dependencies()
        return _load_onnx(self, self.root / key, np, ort, threads=self.threads, require_crf=key == "rapido-ner")


def _onnx_dependencies() -> tuple[Any, Any]:
    try:
        import numpy as np
        import onnxruntime as ort
    except ImportError as exc:
        raise ImportError("Install TEAVE[onnx] to run FP32 ONNX models.") from exc
    return np, ort


def _load_onnx(backend: _WindowedNER, folder: Path, np: Any, ort: Any, *, threads: int,
               require_crf: bool) -> _Runtime:
    model = folder / "onnx/model.onnx"
    if not model.is_file():
        raise FileNotFoundError(f"Expected a local full-precision ONNX model: {model}")
    metadata = model.parent if (model.parent / "crf.json").is_file() else folder
    config = json.loads((metadata / "config.json").read_text(encoding="utf-8"))
    crf_path = metadata / "crf.json"
    crf = json.loads(crf_path.read_text(encoding="utf-8")) if crf_path.is_file() else None
    if require_crf and crf is None:
        raise FileNotFoundError(f"Expected trained Rapido CRF scores: {crf_path}")
    options = ort.SessionOptions()
    options.intra_op_num_threads, options.inter_op_num_threads = threads, 1
    session = ort.InferenceSession(str(model), sess_options=options, providers=["CPUExecutionProvider"])
    inputs = session.get_inputs()
    names = tuple(inp.name for inp in inputs)
    batch_size = 1 if any(isinstance(inp.shape[0], int) for inp in inputs) else backend.batch_size
    outputs = session.get_outputs()
    output = next((out.name for out in outputs if out.name in {"logits", "emissions"}), outputs[0].name)

    def infer(feed: dict[str, list[list[int]]]) -> Any:
        arrays = {inp.name: np.asarray(feed[inp.name], dtype=np.int32 if inp.type == "tensor(int32)" else np.int64)
                  for inp in inputs}
        return session.run([output], arrays)[0]

    return _Runtime(np, backend._tokenizer(folder), {int(k): v for k, v in config["id2label"].items()},
                    config.get("pad_token_id", 1 if require_crf else 0), batch_size, names, infer, crf)


def checked_entities(text: str, language: Language, backend: NERBackend) -> tuple[EntitySpan, ...]:
    result = tuple(backend.recognize(text, language))
    if any(not (0 <= span.start < span.end <= len(text) and span.label in _LABELS.values()
               and math.isfinite(span.score) and 0 <= span.score <= 1) for span in result):
        raise ValueError("NER backend returned an invalid span")
    return tuple(sorted(result, key=lambda span: (span.start, span.end, span.label)))
