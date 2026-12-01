"""TEAVE — Tools for Extraction, Analysis, Validation and Enrichment."""

from dataclasses import dataclass
from importlib.metadata import version
from typing import Iterable, Literal

from ._dates.dates import extract_dates as _extract_dates
from ._dates.schemas import DateSpan
from ._language import Language, LanguageError, detect_language, resolve_language
from ._ner import EntitySpan, NERBackend, OnnxNER, checked_entities
from ._pii import PIISpan, _pii_many, default_workers, recognize_pii, redact

__version__ = version("TEAVE")
__all__ = [
    "Analysis", "Analyzer", "DateSpan", "EntitySpan", "Language", "LanguageError",
    "NERBackend", "OnnxNER", "PIISpan", "detect_language", "recognize_datetimes",
    "recognize_entities", "recognize_pii", "redact",
]

Task = Literal["datetime", "pii", "ner"]


@dataclass(frozen=True)
class Analysis:
    language: Language
    dates: tuple[DateSpan, ...] = ()
    pii: tuple[PIISpan, ...] = ()
    entities: tuple[EntitySpan, ...] = ()


def recognize_datetimes(text: str, language: str | None = None) -> tuple[DateSpan, ...]:
    """Recognize dates, including supported ranges and times attached to dates."""
    return tuple(_extract_dates(text, resolve_language(text, language)))


def recognize_entities(text: str, language: str | None = None, *, backend: NERBackend) -> tuple[EntitySpan, ...]:
    """Recognize PERSON, ORGANIZATION and LOCATION using a caller-owned backend."""
    return checked_entities(text, resolve_language(text, language), backend)


class Analyzer:
    """Compose independent tasks. Only use NER when a backend is supplied."""

    def __init__(self, *, ner: NERBackend | None = None, workers: int | None = None) -> None:
        self.ner = ner
        self.workers = default_workers() if workers is None else workers
        if isinstance(self.workers, bool) or not isinstance(self.workers, int) or not 1 <= self.workers <= 32:
            raise ValueError("workers must be an integer between 1 and 32")

    def _tasks(self, tasks: Iterable[Task] | None) -> frozenset[Task]:
        selected = frozenset(tasks if tasks is not None else
                             ("datetime", "pii", "ner") if self.ner is not None else ("datetime", "pii"))
        if selected - {"datetime", "pii", "ner"}:
            raise ValueError("Choose datetime, pii or ner")
        if "ner" in selected and self.ner is None:
            raise ValueError("NER requires a backend, for example OnnxNER(model_root)")
        return selected

    def analyze(self, text: str, language: str | None = None, *, tasks: Iterable[Task] | None = None) -> Analysis:
        selected = self._tasks(tasks)
        lang = resolve_language(text, language)
        pii = recognize_pii(text, lang) if "pii" in selected else ()
        return self._combine(text, lang, selected, pii)

    def analyze_many(self, texts: Iterable[str], language: str | None = None, *,
                     tasks: Iterable[Task] | None = None) -> list[Analysis]:
        """Analyze a bounded batch in input order; with no language, detect per document."""
        selected = self._tasks(tasks)
        if isinstance(texts, str):
            raise TypeError("Pass an iterable of documents, not a single str")
        docs = list(texts)
        languages = [resolve_language(text, language) for text in docs]
        if not docs:
            return []
        pii = _pii_many(docs, languages, min(self.workers, len(docs))) if "pii" in selected else [()] * len(docs)
        return [self._combine(text, lang, selected, spans)
                for text, lang, spans in zip(docs, languages, pii, strict=True)]

    def _combine(self, text: str, lang: Language, tasks: frozenset[Task],
                 pii: tuple[PIISpan, ...]) -> Analysis:
        dates = tuple(_extract_dates(text, lang)) if "datetime" in tasks else ()
        entities = checked_entities(text, lang, self.ner) if "ner" in tasks and self.ner is not None else ()
        return Analysis(lang, dates, pii, entities)
