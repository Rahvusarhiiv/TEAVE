"""TEAVE — Tools for Extraction, Analysis, Validation and Enrichment."""

from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from importlib.metadata import version
from typing import TYPE_CHECKING, Iterable, Literal, Sequence

if TYPE_CHECKING:
    from concurrent.futures import ProcessPoolExecutor

from ._dates.dates import extract_dates as _extract_dates
from ._dates.schemas import DateSpan
from ._dates.biographical import add_biographical_dates
from ._language import Language, LanguageError, detect_language, resolve_language
from ._ner import EntitySpan, NERBackend, OnnxNER, TransformerNER, checked_entities
from ._addresses import combine_address_spans
from ._browser_boundary import repair_institution_boundaries
from ._acronyms import link_organisation_acronyms
from ._isbn import ISBNParts, ISBN_RANGE_URL, decode_isbn, isbn13, isbn_registration_group
from ._roster import repair_roster_names
from ._spacing import matching_text
from ._places import annotate_country_aliases, country_alias
from ._pii import PII_BACKEND, PIISpan, _pii_many, default_workers, recognize_pii, redact
from ._cards import payment_card_networks
from .grouping import NameGroup, group_names

__version__ = version("TEAVE")
__all__ = [
    "payment_card_networks",
    "Analysis", "Analyzer", "DateSpan", "EntitySpan", "Language", "LanguageError",
    "NERBackend", "OnnxNER", "TransformerNER", "PII_BACKEND", "PIISpan", "detect_language", "recognize_datetimes",
    "recognize_entities", "recognize_pii", "redact", "NameGroup", "group_names",
    "combine_address_spans",
    "ISBNParts", "ISBN_RANGE_URL", "decode_isbn", "isbn13", "isbn_registration_group",
    "country_alias",
]

Task = Literal["datetime", "pii", "ner"]


@dataclass(frozen=True)
class Analysis:
    language: Language
    dates: tuple[DateSpan, ...] = ()
    pii: tuple[PIISpan, ...] = ()
    entities: tuple[EntitySpan, ...] = ()


def recognize_datetimes(text: str, language: str | None = None, *,
                        entities: Sequence[EntitySpan] = (),
                        reference_date: date | str | None = None) -> tuple[DateSpan, ...]:
    """Recognize dates; relative days use a preceding full date or reference_date."""
    return add_biographical_dates(text, _extract_dates(text, resolve_language(text, language),
                                 reference_date=reference_date), entities)


@lru_cache(maxsize=1)
def _default_ner() -> TransformerNER:
    return TransformerNER()


def recognize_entities(text: str, language: str | None = None, *, backend: NERBackend | None = None,
                       combine_addresses: bool = True) -> tuple[EntitySpan, ...]:
    """Recognize names, fetching a full-precision checkpoint if needed."""
    lang = resolve_language(text, language)
    text = matching_text(text)
    spans = checked_entities(text, lang,
                             backend if backend is not None else _default_ner())
    spans = link_organisation_acronyms(text, repair_institution_boundaries(text,repair_roster_names(text,spans),lang), lang)
    result=combine_address_spans(text, spans) if combine_addresses else spans
    return annotate_country_aliases(text,result,lang)


class Analyzer:
    """Compose tasks; request NER explicitly or supply a backend."""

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
        return selected

    def analyze(self, text: str, language: str | None = None, *, tasks: Iterable[Task] | None = None,
                reference_date: date | str | None = None) -> Analysis:
        selected = self._tasks(tasks)
        lang = resolve_language(text, language)
        pii = recognize_pii(text, lang) if "pii" in selected else ()
        return self._combine(text, lang, selected, pii, reference_date)

    def analyze_many(self, texts: Iterable[str], language: str | None = None, *,
                     tasks: Iterable[Task] | None = None,
                     process_pool: "ProcessPoolExecutor | None" = None,
                     reference_date: date | str | None = None) -> list[Analysis]:
        """Analyze a bounded batch in order; an optional server pool runs dates and PII in parallel.

        Reuse a caller-owned process pool across batches. NER is not supported
        on this path: keep the model in the caller's inference runtime instead.
        """
        selected = self._tasks(tasks)
        if isinstance(texts, str):
            raise TypeError("Pass an iterable of documents, not a single str")
        if process_pool is not None:
            if "ner" in selected:
                raise ValueError("Process-pool batches support datetime and PII, not NER")
            from itertools import repeat

            return list(process_pool.map(_analyze_document, texts, repeat(language), repeat(selected),
                                         repeat(reference_date)))
        docs = list(texts)
        languages = [resolve_language(text, language) for text in docs]
        if not docs:
            return []
        pii = _pii_many(docs, languages, min(self.workers, len(docs))) if "pii" in selected else [()] * len(docs)
        return [self._combine(text, lang, selected, spans, reference_date)
                for text, lang, spans in zip(docs, languages, pii, strict=True)]

    def _combine(self, text: str, lang: Language, tasks: frozenset[Task],
                 pii: tuple[PIISpan, ...], reference_date: date | str | None = None) -> Analysis:
        entities = recognize_entities(text, lang, backend=self.ner, combine_addresses=False) if "ner" in tasks else ()
        dates = recognize_datetimes(text, lang, entities=entities,reference_date=reference_date) if "datetime" in tasks else ()
        if entities:
            entities = combine_address_spans(text, entities, dates=dates)
        return Analysis(lang, dates, pii, entities)


def _analyze_document(text: str, language: str | None, tasks: frozenset[Task],
                      reference_date: date | str | None) -> Analysis:
    return Analyzer(workers=1).analyze(text, language, tasks=tasks,reference_date=reference_date)
