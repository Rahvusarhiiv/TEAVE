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

    def matches(self, pattern: re.Pattern[str],
                anchor: str | None = r"(?<![0-9])") -> Iterator[re.Match[str]]:
        """Scan digit-led matches anchored at each candidate position.

        Only for patterns that tolerate a match beginning at any position: a
        permissive leading guard, or no guard at all. ``anchor`` is the text
        a hypothetical match at a candidate position must match; it defaults
        to the ``(?<!\\d)`` guard shared by these grammars, and callers whose
        patterns use a different guard (such as ``(?<![Latin\\d])``) pass it
        explicitly. Pass ``anchor=None`` for a pattern whose first token is a
        literal or character class that already starts with a digit; that
        guard check is then skipped entirely. The non-overlap advance mirrors
        ``finditer`` exactly. Patterns whose guard rejects the candidate
        start, or whose tail is not anchored to a whole token, keep the
        whole-text ``finditer``: an indexed scan can skip an earlier
        overlapping candidate or read a different span there.
        """
        guard = None if anchor is None else re.compile(anchor).match
        end = 0
        for start in self.starts:
            if start < end:
                continue
            if (guard is None or guard(self.text, start)) and (found := pattern.match(self.text, start)):
                end = found.end()
                yield found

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
