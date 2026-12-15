from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class DateSpan:
    text: str
    normalized: str
    precision: Literal["day", "month", "year", "ambiguous_day", "time", "weekday"]
    start: int
    end: int
    pattern: str
    alternatives: tuple[str, ...] = ()
    # Optional clock time explicitly written with this calendar date. Keeping
    # it separate preserves ISO date compatibility for the timeline axis.
    time: str | None = None
    # A second explicit endpoint turns this mention into a duration. The value
    # follows the same YYYY / YYYY-MM / YYYY-MM-DD precision convention as
    # ``normalized``.
    range_end: str | None = None
    # A disclosed calendar interpretation. ``dual_old_new`` means the source
    # supplied Julian/Gregorian days and ``normalized`` retains the latter.
    calendar: Literal["dual_old_new", "bce"] | None = None
    time_end: str | None = None
    time_approximate: bool = False
    weekday: int | None = None  # Monday=0; explicit source evidence only.
    temporal_note: str = ""
    event_category: str = ""
    event_emoji: str = ""
    category_sources: tuple[str, ...] = ()
    # Absolute code-point ranges of value-bearing endpoints when a duration
    # crosses prose. Empty means the entire contiguous span is the value.
    components: tuple[tuple[int, int], ...] = ()
    weekdays: tuple[int, ...] = ()  # Recurring schedule; Monday=0.
