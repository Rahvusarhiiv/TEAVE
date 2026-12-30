"""Explicit era and old/new-style notation; no unmarked ancient-number guessing."""
from datetime import date
import re

from .schemas import DateSpan

ERA = r"(?:e\.?\s*Kr\.?|e\.[ \t]*m\.?[ \t]*a\.?|e[ \t]+m\.?[ \t]*a\.?|BCE|BC|eaa\.?|p\.?\s*m\.?\s*ē\.?|до\s+н\.?\s*э\.?)"
_ERA_YEAR = r"[1-9]\d{0,2}[ \u00a0\u202f]\d{3}|[1-9]\d{0,5}"
_BCE = re.compile(
    rf"(?<![\w-])(?:(?:aastast|aastal|aastani|aasta|umbkaudu|umbes)\s+)*"
    rf"(?P<first>{_ERA_YEAR})(?:\s*[–—-]\s*(?P<last>{_ERA_YEAR}))?"
    rf"\s*(?:aastat?\s+)?{ERA}(?!\w)", re.I)


def era_dates(text):
    results = []
    for match in _BCE.finditer(text):
        first = int(''.join(match['first'].split()))
        last = int(''.join(match['last'].split())) if match['last'] else None
        if last is not None and last > first:
            continue  # BCE years count down towards the common era.
        results.append(DateSpan(match[0], f'-{first:04d}', 'year', match.start(), match.end(),
            'explicit-bce', range_end=f'-{last:04d}' if last is not None else None,
            calendar='bce', temporal_note='Explicit before-common-era notation; there is no historical year zero.'))
    return results


def parenthetical_calendar_dates(text, month_roots):
    """Normalise the explicitly newer date only after checking the offset.

    The Julian/Gregorian day difference is verified at the old-style date,
    including the January/February century exception. Both printed dates
    remain alternatives, not a duration.
    """
    roots = '|'.join(root for _, root in month_roots)
    month = rf'(?:{roots})[^\W\d_]*\.?'
    pattern = re.compile(rf'(?<!\d)(?P<old>\d{{1,2}})\.?\s+(?P<om>{month})\s*'
        rf'\(\s*(?P<new>\d{{1,2}})\.?\s+(?P<nm>{month})\s*'
        rf'(?:(?P<style>u\.?\s*k\.?\s*j\.?|new\s+style|n\.?\s*s\.?))?\s*\)\s*'
        rf'(?P<year>1\d{{3}}|20\d{{2}})(?!\d)', re.I)
    def number(value):
        return next((n for n, root in month_roots if re.match(rf'^(?:{root})', value, re.I)), None)
    results = []
    for match in pattern.finditer(text):
        year = int(match['year'])
        try:
            old = date(year, number(match['om']), int(match['old']))
            new = date(year, number(match['nm']), int(match['new']))
        except (ValueError, TypeError):
            continue
        y = year - (old.month < 3)
        offset = y//100-y//400-2
        if year < 1582 or (new-old).days != offset:
            continue
        results.append(DateSpan(match[0], new.isoformat(), 'day', match.start(), match.end(),
            'parenthetical-old-new-calendar', alternatives=(old.isoformat(), new.isoformat()),
            calendar='dual_old_new', temporal_note=f'Paired dates match the {offset}-day Julian/Gregorian offset. Old style: {old.isoformat()}.'))
    return results
