"""Reusable, semantics-preserving starting positions for digit-led grammars."""

import re
from typing import Iterator, Sequence

try:
    from ._native import digit_starts as _native_starts
except ModuleNotFoundError as exc:
    if exc.name != f"{__package__}._native":
        raise
    _native_starts = None

_ASCII_DIGIT_START = re.compile(r"(?<![0-9])[0-9]")


class DigitIndex:
    r"""Only for patterns with a mandatory ASCII digit and `(?<!\d)` or stricter."""

    def __init__(self, text: str, starts: Sequence[int] | None = None):
        self.text = text
        if starts is not None:
            self.starts = starts
            return
        if _native_starts:
            try:
                self.starts = _native_starts(text)
                return
            except UnicodeEncodeError:
                # Python strings can contain unpaired surrogates.
                pass
        self.starts = [m.start() for m in _ASCII_DIGIT_START.finditer(text)]

    def finditer(self, pattern: re.Pattern[str]) -> Iterator[re.Match[str]]:
        # On numeric-heavy input the regex engine can search faster than
        # repeatedly entering it from Python. Keep its non-overlapping order.
        if len(self.starts) * 8 > len(self.text):
            yield from pattern.finditer(self.text)
            return
        end = 0
        for start in self.starts:
            if start >= end and (match := pattern.match(self.text, start)):
                end = match.end()
                yield match
