from threading import Lock
from typing import Literal, cast

from langdetect import DetectorFactory, LangDetectException
from langdetect.detector_factory import PROFILES_DIRECTORY

from ._spacing import matching_text

Language = Literal["et", "fi", "lv", "ru"]
SUPPORTED_LANGUAGES = frozenset({"et", "fi", "lv", "ru"})
_factory: DetectorFactory | None = None
_lock = Lock()


class LanguageError(ValueError):
    """Language was unsupported or could not be established."""


def language_candidates(text: str) -> tuple[tuple[str, float], ...]:
    """Return local detector candidates, including unsupported languages."""
    global _factory
    if not text.strip():
        return ()
    if _factory is None:
        with _lock:
            if _factory is None:
                factory = DetectorFactory()
                factory.load_profile(PROFILES_DIRECTORY)
                factory.set_seed(0)
                _factory = factory
    detector = _factory.create()
    try:
        detector.append(matching_text(text))
        return tuple((candidate.lang, candidate.prob) for candidate in detector.get_probabilities())
    except LangDetectException:
        return ()


def detect_language(text: str, *, min_confidence: float = 0.75) -> Language:
    """Detect language locally without forcing a choice from supported languages."""
    if not 0 <= min_confidence <= 1:
        raise ValueError("min_confidence must be between zero and one")
    if not text.strip():
        raise LanguageError("Empty text; supply an explicit language.")
    candidates = language_candidates(text)
    if not candidates:
        raise LanguageError("No reliable language detected; pass language explicitly.") from None
    best, probability = candidates[0]
    if best not in SUPPORTED_LANGUAGES or probability < min_confidence:
        raise LanguageError(f"Detection returned {best} ({probability:.0%}); pass et, fi, lv or ru explicitly.")
    return cast(Language, best)


def resolve_language(text: str, language: str | None) -> Language:
    if language is None:
        return detect_language(text)
    if language not in SUPPORTED_LANGUAGES:
        raise LanguageError("Choose et, fi, lv or ru.")
    return cast(Language, language)
