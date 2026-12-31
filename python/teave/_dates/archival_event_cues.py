"""Narrow archival date cues, shared with TeXplorer's release bridge."""
import re

from .._spacing import matching_text

ARCHIVAL_CUES = (
    ("Transaction", "💱", r"\b(?:arve|lasku|rēķins|сч[её]т)(?=\s*(?:nr|nro|№|kuup[äa]ev|päiväys|datums|дата))"),
    ("Deadline", "⏳", r"\b(?:tähtajaga|tähtajaks|tähtaeg|määrä(?:aika\w*|päiv\w*)|termiņ\w*|крайний\s+срок|срок\s+подачи)\b"),
    ("Legal or government decision", "⚖️", r"\b(?:kinnitatud|[vw]alis|vahvistettu|hyväksyttiin|"
        r"apstiprināt\w*|apstiprināja|ievēlēja|утвержд[её]н\w*|избран\w*)\b|\bsead(?=\.)"),
    ("Document or signature", "✍️", r"\b(?:alla\s+kirjutanud|allekirjoit\w*|parakstīj\w*|parakstīts|подписа\w*)\b"),
    ("Death or burial", "🕯️", r"\b(?:ära[-\s]*surnud|edesmenn\w*|miruš\w*|скончал\w*)\b"),
    ("Service or work", "🧰", r"\b(?:töötunn\w*|työaika\w*|työtunn\w*|darba\s+laik\w*|рабочие\s+часы|"
        r"часы\s+при[её]ма)\b|\b(?:kontor|büroo)\s+a[vw]atud\b|\b[vw]õtab\s+(?:esialgul\s+)?[vw]astu(?=\s+kella)"),
    ("Conflict", "⚔️", r"\b(?:[vw]äesalgad|[vw]äeosad)[^.!?;]{0,105}?\btungima\b|"
        r"\b(?:sotajouk\w*\s+hyökkä\w*|karaspēks\s+iebruka|войска\s+вторг\w*)\b"),
    ("Media or public presentation", "📰", r"\b(?:[vw]äljaanne\w*|[vw]äljaand[ed]\w*|(?:esimene|teine|kolmas|neljas)\s+trükk|"
        r"hääle[-\s]*kandja[^.!?;]{0,45}?numbris|teataja|kuulu(?:-[ \t]*\r?\n[ \t]*)?tas|"
        r"painos\w*|julkaistu|izdevum\w*|publicēts|опубликован\w*|издани[ея])\b"),
    ("Event", "🗓️", r"\b(?:koosolek\w*|kokkukutse\w*|astub(?=[^.!?;]{0,32}\d[^!?;]{0,36}\bkokku)|"
        r"kokou\w*|koollekuts\w*|sapulc\w*|sasauk\w*|заседани\w*|созыв\w*)\b"),
)
_PATTERNS = [(label,emoji,re.compile(pattern,re.I)) for label,emoji,pattern in ARCHIVAL_CUES]
_ABBREVIATION = re.compile(r"\b(?:nr|no|a|sead|apr|now|nom|dets|okt)\.",re.I)


def archival_date_cue(text, start, end):
    """Return one cue and absolute offsets, without guessing across paragraphs."""
    lo=max(0,start-65)
    window=matching_text(text[lo:min(len(text),end+170)])
    candidates=[]
    for label,emoji,pattern in _PATTERNS:
        for match in pattern.finditer(window):
            a,b=lo+match.start(),lo+match.end()
            before=b<=end and a<start
            if a<start<b and not (label=="Service or work" and b<=end):
                continue
            if not before and a<end:
                continue
            gap=window[b-lo:start-lo] if before else window[end-lo:a-lo]
            distance=len(gap)
            if (distance>48 and label!="Conflict") or re.search(r"\r?\n[ \t]*\r?\n|[!?;]",gap):
                continue
            clean=_ABBREVIATION.sub("",gap)
            clean=re.sub(r"(?<=\d)\.(?!\d)","",clean)
            if not before or label=="Event":
                clean=re.sub(r"^\s*\.\s*","",clean)
            if label=="Legal or government decision" and match[0].lower()=="sead":
                clean=clean.removeprefix(".")
            if re.search(r"\.(?:\s|$)",clean):
                continue
            candidates.append((not before,distance,a,b,label,emoji))
    if candidates:
        after,distance,a,b,label,emoji=min(candidates)
        return label,emoji,a,b,distance,"after" if after else "before" if b<=start else "overlap"
    return None
