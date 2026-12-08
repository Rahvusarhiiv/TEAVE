"""Calendar lists and false positives from numbered OCR name lists."""
from bisect import bisect_right
from datetime import date
import re

from .schemas import DateSpan
from .span_index import SpanIndex


_HEADER = re.compile(
    r"\b(?:päe[vw]ade(?:le|l)?\s+peale\s+määratud|määratud)\s*:", re.I
)
_DAY = r"(?:[12]\d|3[01]|0?[1-9])(?!\d)"
_FIELD = rf"{_DAY}(?:\s*[-–—]\s*{_DAY})?\.?"
_DATES = re.compile(rf"({_DAY})(?:\s*[-–—]\s*({_DAY}))?\.?", re.I)
_ROSTER = re.compile(
    r"(?m)(?:^|[,;])[ \t]*(?:\r?\n[ \t]*)?(?P<n>[1-9]\d?)\.?[ \t]+"
    r"(?P<name>[A-ZÀ-Ž][^\W\d_]+(?:[ \t]+|\r?\n)[A-ZÀ-Ž][^\W\d_]+(?:[-’'][^\W\d_]+)*)"
)


def _value(year, month, day):
    try:
        value=date(year or 2000,month,day)
    except ValueError:
        return None
    return value.isoformat() if year else f"--{month:02d}-{day:02d}"


def recognize_schedules(text, dates, months):
    month_word="|".join(pattern.pattern for _,pattern in months)
    # Bounded by the cue and no empty physical line. A complete named month
    # must immediately follow each list of days or written day ranges.
    clause=re.compile(
        rf"(?P<days>{_FIELD}(?:(?:\s*,\s*(?:ja\s+)?|\s+ja\s+){_FIELD}){{0,35}})"
        rf"\s+(?P<month>{month_word})\.?",re.I
    )
    following=re.compile(r"\s*(?:,\s*(?:ja\s+)?|ja\s+)")
    anchors=[d for d in dates if d.precision in {"year","month","day"}
             and re.match(r"[12]\d{3}(?:-|$)",d.normalized)]
    ends=sorted((d.end,int(d.normalized[:4])) for d in anchors)
    positions=[end for end,_ in ends]
    extracted=[]
    for header in _HEADER.finditer(text):
        body=text[header.end():header.end()+1400]
        body=re.split(r"\r?\n[ \t]*\r?\n",body,maxsplit=1)[0]
        cursor=len(body)-len(body.lstrip())
        at=bisect_right(positions,header.start())-1
        year=ends[at][1] if at>=0 else None
        beginning=header.start()
        if not re.search(r"(?i)\b(?:käesole[vw]a|sama)\s+aasta\b",
                         text[max(0,beginning-180):beginning]):
            year=None  # Do not silently date a generic list from unrelated prose.
        local=[]
        while match:=clause.match(body,cursor):
            month=next(n for n,pattern in months if pattern.fullmatch(match["month"]))
            days=list(_DATES.finditer(match["days"]))
            if not days:
                break
            for idx, token in enumerate(days):
                first=_value(year,month,int(token[1]))
                last=_value(year,month,int(token[2])) if token[2] else None
                if not first or token[2] and (not last or last<first):
                    continue
                start=header.end()+match.start("days")+token.start()
                end=header.end()+(match.end() if idx==len(days)-1 else match.start("days")+token.end())
                local.append(DateSpan(text[start:end],first,"day",start,end,
                                      "estonian-calendar-schedule",range_end=last))
            tail=following.match(body,match.end())
            if not tail:
                break
            cursor=tail.end()
        if len(local)>=2:
            extracted.extend(local)
    if not extracted:
        return dates
    occupied=SpanIndex(extracted)
    return sorted([*extracted,*(d for d in dates if not occupied.any_overlap(d.start,d.end))],
                  key=lambda d:d.start)


def reject_roster_dates(text, dates):
    rows=list(_ROSTER.finditer(text))
    runs=[]
    group=[]
    for row in rows:
        if group and (int(row["n"])!=int(group[-1]["n"])+1
                      or re.search(r"\n[ \t\r]*\n",text[group[-1].end():row.start()])
                      or row.start()-group[-1].end()>100):
            if len(group)>=3:
                runs.extend(group)
            group=[]
        group.append(row)
    if len(group)>=3:
        runs.extend(group)
    entries={row.start("n"):row.end("name") for row in runs}
    return [d for d in dates if not (
        d.normalized.startswith("--") and d.precision=="day" and
        (d.end<=entries.get(d.start,-1)
         or (re.fullmatch(r"\d{1,2}\.\s+(?:Jaan|Mart)", d.text)
             and re.match(r"[ \t]+[A-ZÀ-Ž][^\W\d_]+", text[d.end:d.end+60]))
         or (re.fullmatch(r"(?i)\d{1,2}\.\s+heina",d.text) and
             re.match(r"[ \t]+ja\s+[^\d.!?\n]{2,65}:",text[d.end:d.end+75])))
    )]
