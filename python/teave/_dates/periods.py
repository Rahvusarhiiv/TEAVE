"""Calendar envelopes for explicitly approximate periods, not exact dates."""
from calendar import monthrange
from datetime import date
import re

from .schemas import DateSpan

_Y = r"(?:1[4-9]\d{2}|20\d{2}|21\d{2})"
_PART = r"alg\w*|kesk(?:paig\w*|päi[vw]il|el)|lõp\w*|esimese\s+poole|teise\s+poole|viimaseil\s+päi[vw]il"
_SEASON = r"kevad(?:el|semestril)|sügis(?:el|semestril)|suvel|talvel"
_ACADEMIC_LABELS={
    'et':r"õppeaasta(?:l)?", 'fi':r"lukuvuo(?:si|den|tena|della)|lukuvuonna",
    'lv':r"mācību[ \t]+gad(?:s|ā|a|u)", 'ru':r"учебн(?:ый|ом|ого|ых)[ \t]+год(?:у|а|ы)?",
}


def academic_years(text,language):
    """Keep labelled years as year bounds unless a local season narrows them."""
    label=_ACADEMIC_LABELS[language]
    year=rf"(?P<y>{_Y})(?:[ \t]*[/–—-][ \t]*)(?P<e>{_Y}|\d{{2}})\.?"
    for form in (rf"{year}[ \t]+(?:{label})",rf"(?:{label})[ \t]+{year}"):
        for m in re.finditer(rf"(?<!\w){form}(?!\w)",text,re.I):
            low=int(m["y"])
            high=int(m["e"]) if len(m["e"])==4 else low//100*100+int(m["e"])
            if len(m["e"])==2 and high<low:high+=100
            if high==low+1:
                yield DateSpan(m[0],str(low),'year',*m.span(),'academic-year',range_end=str(high),
                               temporal_note="Stated academic years; institution-specific term dates are not assumed.")


def estonian_periods(text, month_forms):
    month = "(?:" + "|".join(p.pattern for _,p in month_forms) + ")"
    def month_number(word):
        return next(n for n,pattern in month_forms if pattern.fullmatch(word))
    def span(m, start, end=None, precision='month', note='', pattern='estonian-bounded-period'):
        return DateSpan(m[0],start,precision,*m.span(),pattern,range_end=end,temporal_note=note)
    for m in re.finditer(rf"(?<!\w)(?P<a>{month})(?<=st)\s+(?:kuni\s+)?(?P<b>{month})(?<=ni)\s+(?P<y>{_Y})(?!\w)",text,re.I):
        a,b=month_number(m["a"]),month_number(m["b"])
        if a<=b:
            yield span(m,f"{m['y']}-{a:02}",f"{m['y']}-{b:02}")
    for m in re.finditer(rf"(?<!\w)(?P<y>{_Y})\.?\s*(?:aasta\b|a\.)\s*(?P<h>II|I)\s+(?:poolaasta\w*|pool(?:eks|el|eni|est|t|e)?|p\.)(?!\w)",text,re.I):
        lo,hi=(1,6) if m["h"].upper()=="I" else (7,12)
        yield span(m,f"{m['y']}-{lo:02}",f"{m['y']}-{hi:02}")
    for m in re.finditer(r"(?<!\w)(?P<c>1\d|20|21)\.[ \t]+sajandi[ \t]+(?P<d>[1-9]0)[-–]?nda(?:il|tel|te)[ \t]+aasta(?:il|tel|te)\b",text,re.I):
        start=(int(m["c"])-1)*100+int(m["d"])
        yield span(m,str(start),str(start+9),"year")
    for m in re.finditer(rf"(?<![\w/])(?P<da>\d{{1,2}})\.(?P<ma>\d{{1,2}})\.[ \t]*[–—-][ \t]*(?P<db>\d{{1,2}})\.(?P<mb>\d{{1,2}})\.[ \t]*(?P<y>{_Y})\.?(?!\w)",text):
        try:
            year=int(m['y'])
            a=date(year,int(m['ma']),int(m['da']))
            b=date(year,int(m['mb']),int(m['db']))
        except ValueError:continue
        if a<=b:yield span(m,a.isoformat(),b.isoformat(),"day")
    for m in re.finditer(rf"(?<!\w)(?P<y>{_Y})\.?[ \t]+(?P<s>{_SEASON})(?!\w)",text,re.I):
        start,end={"kev":(3,5),"süg":(9,11),"suv":(6,8),"tal":(12,2)}[m["s"][:3].lower()]
        if m["s"].casefold().endswith("semestril"):
            start,end=(1,6) if start==3 else (9,12)
        yield span(m,f"{m['y']}-{start:02}",f"{int(m['y'])+(end<start):04}-{end:02}",
                   note="Approximate season or semester; institutional dates vary.")
    for m in re.finditer(rf"(?<!\w)(?P<y>{_Y})\.?[ \t]*(?:aasta\w*|a\.?)[ \t]*(?P<a>{month})[-–—/](?P<b>{month})(?!\w)",text,re.I):
        a,b=month_number(m["a"]),month_number(m["b"])
        if a<=b:
            yield span(m,f"{m['y']}-{a:02}",f"{m['y']}-{b:02}")
    marker=r"(?:aasta\b|a\.|a(?!\w))"
    first=rf"(?P<y>{_Y})\.?[ \t]*{marker}[ \t]*(?P<m>{month})(?:kuu\b)?[ \t]+(?P<p>{_PART})"
    second=rf"(?P<m>{month})[ \t]+(?P<p>{_PART})[ \t]+(?P<y>{_Y})"
    for expression in (first,second):
        for m in re.finditer(rf"(?<!\w)(?:{expression})(?!\w)",text,re.I):
            year,n=int(m["y"]),month_number(m["m"])
            last=monthrange(year,n)[1]
            part=m["p"].casefold()
            lo,hi=(1,10) if part.startswith("alg") else (21,last) if part.startswith(("lõp","viim")) else (11,20)
            yield span(m,f"{year}-{n:02}-{lo:02}",f"{year}-{n:02}-{hi:02}",
                       'day',"Approximate part of month; the day bounds are conventions.")
    for m in re.finditer(rf"(?<!\w)(?P<y>{_Y})\.[ \t]*aasta[ \t]+(?P<p>{_PART})(?!\w)",text,re.I):
        part=m["p"].casefold()
        if part.startswith("esimese"):lo,hi=1,6
        elif part.startswith("teise"):lo,hi=7,12
        elif part.startswith("alg"):lo,hi=1,3
        elif part.startswith("lõp"):lo,hi=10,12
        elif part.startswith("kesk"):lo,hi=5,8
        else:continue
        yield span(m,f"{m['y']}-{lo:02}",f"{m['y']}-{hi:02}",
                   note="Approximate part of year; the month bounds are conventions.")
    for m in re.finditer(rf"(?<!\w)(?P<y>{_Y})/(?P<end>\d{{2}}|{_Y})\.?[ \t]+õppeaasta(?:l)?[ \t]+(?P<s>kevadel|sügisel)\b",text,re.I):
        year=int(m["y"])
        end=int(m["end"]) if len(m["end"])==4 else year//100*100+int(m["end"])
        if len(m["end"])==2 and end<year:end+=100
        if end!=year+1:continue
        spring=m["s"].lower()=="kevadel"
        y,lo,hi=(end,3,5) if spring else (year,9,11)
        yield span(m,f"{y:04}-{lo:02}",f"{y:04}-{hi:02}",note="Season scoped to the named academic year, not an official term date.")
    for m in re.finditer(rf"(?<!\w)(?P<y>{_Y})[-–]?ndail[ \t]+aastail\b",text,re.I):
        if int(m["y"])%10==0:
            yield span(m,m["y"],str(int(m["y"])+9),"year")
    for m in re.finditer(rf"\baasta(?:tel|il|teks)[ \t]+(?P<y>{_Y})[–—-](?P<e>\d{{2}})(?!\d)",text,re.I):
        low=int(m["y"]);high=low//100*100+int(m["e"])
        if high<low:high+=100
        if high-low<=40:yield span(m,str(low),str(high),"year")
    for m in re.finditer(rf"(?<![\w\d])(?P<d>\d{{1,2}})[ \t]+(?P<m>\d{{2}})\.(?P<y>{_Y})(?![\w\d])",text):
        try:value=date(int(m["y"]),int(m["m"]),int(m["d"])).isoformat()
        except ValueError:continue
        yield span(m,value,precision='day')
    for m in re.finditer(rf"(?<![\w\d])(?:0[1-9]|[12]\d|3[01])\.\?[ \t]*(?P<y>{_Y})(?!\w)",text):
        yield span(m,m["y"],precision="year",note="The day is written but the month is unknown.")
    for m in re.finditer(rf"(?<!\w)(?P<m>{month})[ \t]+esimesel[ \t]+nädalal\b",text,re.I):
        yield span(m,f"--{month_number(m['m']):02}-01",f"--{month_number(m['m']):02}-07","day",
                   note="Approximate first week; year and exact days are not stated.")
    for m in re.finditer(r"\bviimase[ \t]+(?:aasta|nädala)\b",text,re.I):
        yield span(m,m[0],precision="year",note="Relative period; a document date is needed.",pattern="relative-period")
