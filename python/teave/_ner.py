from dataclasses import dataclass
from functools import lru_cache
import json
import math
from pathlib import Path
from threading import RLock
from typing import Any, Protocol, Sequence

from ._language import Language, resolve_language
from ._models import MODEL_FOLDERS, prepare_model as _prepare_model
from ._pii import default_workers

_LABELS = {"PER": "PERSON", "PERSON": "PERSON", "ORG": "ORGANIZATION", "ORGANIZATION": "ORGANIZATION",
           "LOC": "LOCATION", "LOCATION": "LOCATION", "GPE": "LOCATION"}


@dataclass(frozen=True)
class EntitySpan:
    start: int
    end: int
    label: str
    score: float
    raw_label: str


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


class OnnxNER:
    """Reuse a local ONNX Runtime CPU session across documents.

    By default the first call fetches a pinned export from Hugging Face. Text
    and inference stay local. One session is cached per instance.
    """

    def __init__(self, model_root: str | Path | None = None, *, cache_dir: str | Path | None = None,
                 local_files_only: bool = False, threads: int | None = None, batch_size: int = 4,
                 window_tokens: int = 512, stride: int = 64) -> None:
        self.root = Path(model_root).resolve() if model_root is not None else None
        self.cache_dir = Path(cache_dir).expanduser().resolve() if cache_dir is not None else None
        self.local_files_only = local_files_only
        self.threads = default_workers() if threads is None else threads
        if (not 1 <= self.threads <= 32 or not 1 <= batch_size <= 32
                or not 8 <= window_tokens <= 512 or not 0 <= stride < window_tokens - 2):
            raise ValueError("Invalid thread, batch, window or stride setting")
        self.batch_size, self.window_tokens, self.stride = batch_size, window_tokens, stride
        self._lock = RLock()
        self._session = lru_cache(maxsize=1)(self._load)

    def _load(self, folder_name: str) -> tuple:
        try:
            import numpy as np
            import onnxruntime as ort
            from tokenizers import Tokenizer
        except ImportError as exc:
            raise ImportError("Install TEAVE[ner] to use the ONNX backend.") from exc
        folder = self._model_folder(folder_name)
        options = ort.SessionOptions()
        options.intra_op_num_threads = self.threads
        options.inter_op_num_threads = 1
        model = folder / "onnx/model_quantized.onnx"
        if not model.is_file():
            raise FileNotFoundError(f"Expected a local, uncompressed ONNX model: {model}")
        config = json.loads((folder / "config.json").read_text(encoding="utf-8"))
        crf_path = folder / "crf.json"
        crf = json.loads(crf_path.read_text(encoding="utf-8")) if crf_path.is_file() else None
        if folder_name == "rapido-ner" and crf is None:
            raise FileNotFoundError(f"Expected trained Rapido CRF scores: {crf_path}")
        tokenizer = Tokenizer.from_file(str(folder / "tokenizer.json"))
        tokenizer.no_padding()
        tokenizer.enable_truncation(max_length=self.window_tokens, stride=self.stride)
        session = ort.InferenceSession(str(model), sess_options=options, providers=["CPUExecutionProvider"])
        return np, session, tokenizer, config, crf

    def _model_folder(self, name: str) -> Path:
        if self.root is not None:
            return self.root / name
        return _prepare_model(name, self.cache_dir, local_files_only=self.local_files_only)

    def prepare_model(self, language: str) -> Path:
        """Fetch/cache a model ahead of inference, or return its local folder."""
        return self._model_folder(MODEL_FOLDERS[resolve_language("", language)])

    def close(self) -> None:
        """Release the cached model session; the backend can be used again."""
        with self._lock:
            self._session.cache_clear()

    def recognize(self, text: str, language: Language) -> tuple[EntitySpan, ...]:
        if not text.strip():
            return ()
        with self._lock:
            name = MODEL_FOLDERS[language]
            np, session, tokenizer, config, crf = self._session(name)
            encoding = tokenizer.encode(text)
            windows = [encoding, *encoding.overflowing]
            inputs = session.get_inputs()
            # Some exports fix batch dimension to one. Others support padded batches.
            batch_size = 1 if any(isinstance(inp.shape[0], int) for inp in inputs) else self.batch_size
            pad = config.get("pad_token_id", 1 if name == "rapido-ner" else 0)
            labels = config["id2label"]
            primary_output = next((out.name for out in session.get_outputs() if out.name in {"logits", "emissions"}),
                                  session.get_outputs()[0].name)
            tokens: dict[tuple[int, int], tuple[int, str, float]] = {}
            for i in range(0, len(windows), batch_size):
                group = windows[i:i + batch_size]
                width = max(len(row.ids) for row in group)
                def values(row: Any, key: str) -> list[int]:
                    vector, fill = {"input_ids": (row.ids, pad), "attention_mask": (row.attention_mask, 0),
                                    "token_type_ids": (row.type_ids, 0)}[key]
                    return vector + [fill] * (width - len(vector))
                feed = {inp.name: np.asarray([values(row, inp.name) for row in group],
                                            dtype=np.int32 if inp.type == "tensor(int32)" else np.int64)
                        for inp in inputs}
                output = session.run([primary_output], feed)[0]
                for row, logits in zip(group, output, strict=True):
                    logits = logits[:len(row.ids)]
                    indices = _decode_crf(logits, crf, np) if crf is not None else logits.argmax(axis=1)
                    exps = np.exp(logits - logits.max(axis=1, keepdims=True))
                    probs = exps[np.arange(len(indices)), indices] / exps.sum(axis=1)
                    # Across overlapping windows prefer the prediction farthest
                    # from a clipped boundary, not the most confident fragment.
                    for j, ((a, b), index, probability) in enumerate(zip(row.offsets, indices, probs, strict=True)):
                        if row.special_tokens_mask[j] or a >= b:
                            continue
                        priority = min(j, len(row.ids) - j - 1)
                        if (a, b) not in tokens or priority > tokens[a, b][0]:
                            tokens[a, b] = (priority, labels[str(int(index))], float(probability))
            offsets = sorted(tokens)
            return tuple(_entities(offsets, [tokens[o][1] for o in offsets], [tokens[o][2] for o in offsets]))


def checked_entities(text: str, language: Language, backend: NERBackend) -> tuple[EntitySpan, ...]:
    result = tuple(backend.recognize(text, language))
    if any(not (0 <= span.start < span.end <= len(text) and span.label in _LABELS.values()
               and math.isfinite(span.score) and 0 <= span.score <= 1) for span in result):
        raise ValueError("NER backend returned an invalid span")
    return tuple(sorted(result, key=lambda span: (span.start, span.end, span.label)))
