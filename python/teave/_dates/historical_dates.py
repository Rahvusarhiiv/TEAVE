from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

from .date_years import expand_year
from .schemas import DateSpan


@dataclass(frozen=True)
class _ShadowText:
    """A normalized view whose characters retain their original source spans."""

    original: str
    text: str
    origins: tuple[tuple[int, int], ...] | None = None

    def source_span(self, start: int, end: int) -> tuple[int, int]:
        if start >= end:
            raise ValueError("A historical date candidate cannot be empty")
        if self.origins is None:
            return start, end
        return self.origins[start][0], self.origins[end - 1][1]


@dataclass(frozen=True)
class _Token:
    text: str
    start: int
    end: int


def _alias_table(groups: dict[int, tuple[str, ...]]) -> dict[str, int]:
    return {alias: value for value, aliases in groups.items() for alias in aliases}


ET_NUMBER_WORDS = _alias_table(
    {
        1: ("esimese", "esimesel", "esimene", "ühe", "üks", "üheks"),
        2: ("teise", "teisel", "teine", "kahe", "kaks"),
        3: ("kolmanda", "kolmandal", "kolmas", "kolme", "kolm"),
        4: ("neljanda", "neljandal", "neljas", "nelja", "neli"),
        5: ("viienda", "viiendal", "viies", "viie", "viis"),
        6: ("kuuenda", "kuuendal", "kuues", "kuue", "kuus"),
        7: ("seitsmenda", "seitsmendal", "seitsmes", "seitsme", "seitse"),
        8: ("kaheksanda", "kaheksandal", "kaheksas", "kaheksa"),
        9: ("üheksanda", "üheksandal", "üheksas", "üheksa"),
        10: ("kümnenda", "kümnendal", "kümnes", "kümne", "kümme"),
        11: (
            "üheteistkümnenda",
            "üheteistkümnendal",
            "üheteistkümnes",
            "üheteistkümne",
            "üksteist",
            "üheteistkümmend",
        ),
        12: (
            "kaheteistkümnenda",
            "kaheteistkümnendal",
            "kaheteistkümnes",
            "kaheteistkümne",
            "kaksteist",
            "kaheteistkümmend",
        ),
        13: (
            "kolmeteistkümnenda",
            "kolmeteistkümnendal",
            "kolmeteistkümnes",
            "kolmeteistkümne",
            "kolmteist",
        ),
        14: (
            "neljateistkümnenda",
            "neljateistkümnendal",
            "neljateistkümnes",
            "neljateistkümne",
            "neliteist",
        ),
        15: (
            "viieteistkümnenda",
            "viieteistkümnendal",
            "viieteistkümnes",
            "viieteistkümne",
            "viisteist",
        ),
        16: (
            "kuueteistkümnenda",
            "kuueteistkümnendal",
            "kuueteistkümnes",
            "kuueteistkümne",
            "kuusteist",
        ),
        17: (
            "seitsmeteistkümnenda",
            "seitsmeteistkümnendal",
            "seitsmeteistkümnes",
            "seitsmeteistkümne",
            "seitseteist",
        ),
        18: (
            "kaheksateistkümnenda",
            "kaheksateistkümnendal",
            "kaheksateistkümnes",
            "kaheksateistkümne",
            "kaheksateist",
        ),
        19: (
            "üheksateistkümnenda",
            "üheksateistkümnendal",
            "üheksateistkümnes",
            "üheksateistkümne",
            "üheksateist",
        ),
        20: ("kahekümne", "kakskümmend", "kahekümnes", "kahekümnendal"),
        30: ("kolmekümne", "kolmkümmend", "kolmekümnes", "kolmekümnendal"),
        40: ("neljakümne", "nelikümmend"),
        50: ("viiekümne", "viiskümmend"),
        60: ("kuuekümne", "kuuskümmend"),
        70: ("seitsmekümne", "seitsekümmend"),
        80: ("kaheksakümne", "kaheksakümmend"),
        90: ("üheksakümne", "üheksakümmend"),
        100: ("sada", "saja", "sadat", "sajanda", "sajandal"),
        200: ("kakssada", "kahesaja", "kahesajanda"),
        300: ("kolmsada", "kolmesaja", "kolmesajanda"),
        400: ("nelisada", "neljasaja", "neljasajanda"),
        500: ("viissada", "viiesaja", "viiesajanda"),
        600: ("kuussada", "kuuesaja", "kuuesajanda"),
        700: ("seitsesada", "seitsmesaja", "seitsmesajanda"),
        800: ("kaheksasada", "kaheksasaja", "kaheksasajanda"),
        900: ("üheksasada", "üheksasaja", "üheksasajanda"),
        1000: ("tuhat", "tuhande", "tuhandendal", "tuhandendas"),
        2000: ("kakstuhat", "kahetuhande"),
    }
)


LV_NUMBER_WORDS = _alias_table(
    {
        1: ("pirmais", "pirmajā", "pirmā", "pirma", "pirmo", "viena"),
        2: ("otrais", "otrajā", "otrā", "otra", "otro", "divas", "divi"),
        3: ("trešais", "trešajā", "trešā", "trešo", "trīs"),
        4: ("ceturtais", "ceturtajā", "ceturtā", "ceturta", "ceturto", "četri"),
        5: ("piektais", "piektajā", "piektā", "piekto", "pieci"),
        6: ("sestais", "sestajā", "sestā", "sesto", "seši"),
        7: ("septītais", "septītajā", "septītā", "septīto", "septiņi"),
        8: ("astotais", "astotajā", "astotā", "astoto", "astoņi"),
        9: ("devītais", "devītajā", "devītā", "devīto", "deviņi"),
        10: ("desmitais", "desmitajā", "desmitā", "desmito", "desmit"),
        11: ("vienpadsmit", "vienpadsmitais", "vienpadsmitajā", "vienpadsmitā"),
        12: ("divpadsmit", "divpadsmitais", "divpadsmitajā", "divpadsmitā"),
        13: ("trīspadsmit", "trīspadsmitais", "trīspadsmitajā", "trīspadsmitā"),
        14: ("četrpadsmit", "četrpadsmitais", "četrpadsmitajā", "četrpadsmitā"),
        15: ("piecpadsmit", "piecpadsmitais", "piecpadsmitajā", "piecpadsmitā"),
        16: ("sešpadsmit", "sešpadsmitais", "sešpadsmitajā", "sešpadsmitā"),
        17: ("septiņpadsmit", "septiņpadsmitais", "septiņpadsmitajā", "septiņpadsmitā"),
        18: ("astoņpadsmit", "astoņpadsmitais", "astoņpadsmitajā", "astoņpadsmitā"),
        19: ("deviņpadsmit", "deviņpadsmitais", "deviņpadsmitajā", "deviņpadsmitā"),
        20: ("divdesmit", "divdesmitais", "divdesmitajā", "divdesmitā"),
        30: ("trīsdesmit", "trīsdesmitais", "trīsdesmitajā", "trīsdesmitā"),
        40: ("četrdesmit", "četrdesmitais", "četrdesmitajā", "četrdesmitā"),
        50: ("piecdesmit", "piecdesmitais", "piecdesmitajā", "piecdesmitā"),
        60: ("sešdesmit", "sešdesmitais", "sešdesmitajā", "sešdesmitā"),
        70: ("septiņdesmit", "septiņdesmitais", "septiņdesmitajā", "septiņdesmitā"),
        80: ("astoņdesmit", "astoņdesmitais", "astoņdesmitajā", "astoņdesmitā"),
        90: ("deviņdesmit", "deviņdesmitais", "deviņdesmitajā", "deviņdesmitā"),
        100: ("simts", "simti", "simtais", "simt", "simtajā", "simtu"),
        200: ("divsimt",),
        300: ("trīssimt",),
        400: ("četrsimt",),
        500: ("piecsimt",),
        600: ("sešsimt",),
        700: ("septiņsimt",),
        800: ("astoņsimt",),
        900: ("deviņsimt",),
        1000: ("tūkstoš", "tūkstoši", "tūkstošais", "tūkstošā"),
        2000: ("divtūkstoš", "divtūkstoši", "divtūkstošais", "divtūkstošajā"),
    }
)


NUMBER_WORDS = {"et": ET_NUMBER_WORDS, "lv": LV_NUMBER_WORDS}

MONTH_VARIANTS: dict[str, dict[int, tuple[str, ...]]] = {
    "et": {
        1: ("jaanuar", "janvar"),
        2: ("veebruar", "februar"),
        3: ("märts", "marts", "mart"),
        4: ("aprill", "april"),
        5: ("mai",),
        6: ("juuni", "juun"),
        7: ("juuli", "juul"),
        8: ("august",),
        9: ("september", "septembr"),
        10: ("oktoober", "oktoobr"),
        11: ("november", "novembr"),
        12: ("detsember", "detsembr", "dets"),
    },
    "lv": {
        1: (
            "janvar",
            "janvār",
            "januār",
            "jenvār",
            "jānvār",
            "jenuar",
            "ianvār",
            "januav",
            "janwar",
            "jannvār",
            "janār",
        ),
        2: (
            "februar",
            "februār",
            "febrnār",
            "febrūār",
            "febxuar",
            "fevruar",
            "fēbruār",
            "febrvā",
            "febvā",
        ),
        3: ("mart", "mārt"),
        4: ("april", "aprīl", "apŗīl"),
        5: ("maij", "miij", "māj"),
        6: ("junij", "jūnij", "jūnys", "jūniis", "jūnj"),
        7: ("julij", "jūlij", "jūlj", "juiij", "jiiij", "jūrlij", "juhlij"),
        8: ("august", "auğust", "auust", "augut", "angnst", "awgvst", "auguut"),
        9: ("septembr", "septembn"),
        10: ("oktobr",),
        11: ("novembr",),
        12: ("decembr", "decėmbr"),
    },
}

ET_FOLK_MONTHS = {
    "jõulu": 12,
    "küünla": 2,
    "paastu": 3,
    "jüri": 4,
    "heina": 7,
    "mihkli": 9,
}

ROMAN_VALUES = {
    "I": 1,
    "II": 2,
    "III": 3,
    "IV": 4,
    "V": 5,
    "VI": 6,
    "VII": 7,
    "VIII": 8,
    "IX": 9,
    "X": 10,
    "XI": 11,
    "XII": 12,
    "XIII": 13,
    "XIV": 14,
    "XV": 15,
    "XVI": 16,
    "XVII": 17,
    "XVIII": 18,
    "XIX": 19,
    "XX": 20,
    "XXI": 21,
    "XXII": 22,
    "XXIII": 23,
    "XXIV": 24,
    "XXV": 25,
    "XXVI": 26,
    "XXVII": 27,
    "XXVIII": 28,
    "XXIX": 29,
    "XXX": 30,
    "XXXI": 31,
}

_ROMAN_DAY_PATTERN = "|".join(sorted(ROMAN_VALUES, key=len, reverse=True))
_ROMAN_MONTH_PATTERN = "|".join(
    sorted((value for value, number in ROMAN_VALUES.items() if number <= 12), key=len, reverse=True)
)
_DAY_PATTERN = rf"(?:{_ROMAN_DAY_PATTERN}|0?[1-9]|[12]\d|3[01])"
_MONTH_PATTERN = rf"(?:{_ROMAN_MONTH_PATTERN}|0?[1-9]|1[0-2])"
# Punctuation is meaningful evidence that three neighbouring numbers form a
# date. Whitespace alone is too permissive for OCR and columnar archive text,
# where independent fields are commonly flattened onto one line.
_DATE_SEPARATOR = r"[ \t]*[./-][ \t]*"
_TOKEN_RE = re.compile(r"[^\W\d_]+|\d+", flags=re.UNICODE)
_CLOCK_MINUTE_SUFFIX = re.compile(r"[ \t]*:[ \t]*[0-5]\d(?!\d)")


_SHADOW_TRANSLATIONS = {
    lang: str.maketrans(values) for lang, values in {
        "et": {
            "$": "s",
            "w": "v",
            "W": "V",
            "&": "a",
            "q": "g",
            "Q": "G",
        },
        "lv": {
            "ü": "ū",
            "Ü": "Ū",
            "q": "g",
            "Q": "G",
            "ĕ": "e",
            "ț": "t",
            "ä": "a",
            "Ä": "A",
            "ï": "i",
            "ı": "i",
            "ń": "n",
            "å": "a",
            "ĳ": "ij",
            "Ĳ": "IJ",
            "$": "s",
            "ė": "e",
        },
    }.items()
}
_DIGIT_OCR = {"lv": ("OolI|BZ", "0011182"), "et": ("OolI|BZбt", "001118267")}
_DIGIT_OCR_RULES = {
    lang: (re.compile(rf"(?<![\w|])(?=[0-9{letters}]*[0-9])[0-9{letters}]+(?![\w|])"),
           str.maketrans(letters, digits))
    for lang, (letters, digits) in _DIGIT_OCR.items()
}


def _shadow_text(text: str, language: str) -> _ShadowText:
    translation = _SHADOW_TRANSLATIONS[language]
    normalized = text.translate(translation)
    pattern, digits = _DIGIT_OCR_RULES[language]
    normalized = pattern.sub(lambda match: match[0].translate(digits), normalized)
    origins = None
    if len(normalized) != len(text):
        # Latvian ĳ/Ĳ expand to two characters. All other rewrites are 1:1.
        origins = tuple((index, index + 1) for index, char in enumerate(text)
                        for _ in range(2 if char in "ĳĲ" else 1))
    return _ShadowText(text, normalized, origins)


def _expanded_year(value: int) -> int | None:
    if 0 <= value <= 99:
        value = expand_year(value)
    return value if 1000 <= value <= 2500 else None


def _make_span(
    view: _ShadowText,
    start: int,
    end: int,
    year: int | None,
    month: int,
    day: int,
    pattern: str,
) -> DateSpan | None:
    # Historical grammars also allow an archival two-digit year.  Do not turn
    # the hour in ``11.8. 16:26`` (or a written-month equivalent) into 2016.
    # The raw local shape keeps legitimate years above the 00–23 clock range,
    # four-digit years, and non-time colon punctuation intact.
    candidate_text = view.text[start:end]
    trailing_two_digits = re.search(r"(?<!\d)(\d{2})$", candidate_text)
    if (
        year is not None
        and trailing_two_digits is not None
        and int(trailing_two_digits.group(1)) <= 23
        and _expanded_year(int(trailing_two_digits.group(1))) == year
        and _CLOCK_MINUTE_SUFFIX.match(view.text, end) is not None
    ):
        return None
    validation_year = year if year is not None else 2000
    try:
        date(validation_year, month, day)
    except ValueError:
        return None
    source_start, source_end = view.source_span(start, end)
    normalized = f"{year:04d}-{month:02d}-{day:02d}" if year else f"--{month:02d}-{day:02d}"
    return DateSpan(
        text=view.original[source_start:source_end],
        normalized=normalized,
        precision="day",
        start=source_start,
        end=source_end,
        pattern=pattern,
    )


def _number_from_token(value: str, upper_bound: int) -> int | None:
    if value.isdigit():
        number = int(value)
    else:
        number = ROMAN_VALUES.get(value.upper(), 0)
    return number if 1 <= number <= upper_bound else None


def _numeric_candidates(view: _ShadowText) -> list[DateSpan]:
    candidates: list[DateSpan] = []
    patterns = (
        (
            "historical-numeric-ymd",
            re.compile(
                rf"(?<!\w)(?P<year>\d{{4}}){_DATE_SEPARATOR}"
                rf"(?P<month>0?[1-9]|1[0-2]){_DATE_SEPARATOR}"
                rf"(?P<day>0?[1-9]|[12]\d|3[01])(?!\w)",
                flags=re.IGNORECASE,
            ),
        ),
        (
            "historical-numeric-dmy",
            re.compile(
                rf"(?<!\w)(?P<day>{_DAY_PATTERN}){_DATE_SEPARATOR}"
                rf"(?P<month>{_MONTH_PATTERN}){_DATE_SEPARATOR}"
                rf"(?P<year>\d{{4}}|\d{{2}})(?!\w)",
                flags=re.IGNORECASE,
            ),
        ),
    )
    for pattern_name, pattern in patterns:
        for match in pattern.finditer(view.text):
            year = _expanded_year(int(match["year"]))
            month = _number_from_token(match["month"], 12)
            day = _number_from_token(match["day"], 31)
            if year is None or month is None or day is None:
                continue
            span = _make_span(
                view,
                match.start(),
                match.end(),
                year,
                month,
                day,
                pattern_name,
            )
            if span:
                candidates.append(span)
    return candidates


def _tokens(view: _ShadowText) -> list[_Token]:
    return [_Token(match.group(0), match.start(), match.end()) for match in _TOKEN_RE.finditer(view.text)]


_MONTH_PREFIXES = {
    lang: (*(ET_FOLK_MONTHS if lang == "et" else ()),
           *(variant for variants in months.values() for variant in variants))
    for lang, months in MONTH_VARIANTS.items()
}


def _month_number(token: str, language: str) -> int | None:
    lowered = token.casefold()
    if not lowered.startswith(_MONTH_PREFIXES[language]):
        return None
    if language == "et":
        for root, month in ET_FOLK_MONTHS.items():
            if lowered.startswith(root):
                return month
    for month, variants in MONTH_VARIANTS[language].items():
        for variant in variants:
            if not lowered.startswith(variant):
                continue
            if language == "et" and month == 5 and variant == "mai":
                if re.fullmatch(r"mai(?:l|s|st|ks|ni|ga|kuu[a-zõäöüšž]*)?", lowered):
                    return month
                continue
            return month
    return None


def _number_value(token: _Token, language: str) -> int | None:
    if token.text.isdigit():
        return int(token.text)
    return NUMBER_WORDS[language].get(token.text.casefold())


def _plain_gap(view: _ShadowText, left: _Token, right: _Token) -> bool:
    return re.fullmatch(r"[ \t]*", view.text[left.end : right.start]) is not None


def _day_month_gap(view: _ShadowText, left: _Token, right: _Token) -> bool:
    gap = view.text[left.end : right.start]
    if re.fullmatch(r"[ \t]*", gap):
        return True
    return left.text.isdigit() and re.fullmatch(r"[ \t]*\.[ \t]*", gap) is not None


def _month_year_gap(view: _ShadowText, left: _Token, right: _Token) -> bool:
    return re.fullmatch(r"[ \t]*,?[ \t]*", view.text[left.end : right.start]) is not None


def _parse_number(tokens: list[_Token], language: str) -> int | None:
    if not tokens:
        return None
    if len(tokens) > 1 and any(token.text.isdigit() for token in tokens):
        return None
    total = 0
    current = 0
    for token in tokens:
        value = _number_value(token, language)
        if value is None:
            return None
        if token.text.isdigit() and len(tokens) == 1:
            return value
        if value == 100:
            current = max(current, 1) * 100
        elif value == 1000:
            total += max(current, 1) * 1000
            current = 0
        elif value >= 1000:
            total += value
        else:
            current += value
    return total + current


def _number_run_before(
    view: _ShadowText,
    tokens: list[_Token],
    month_index: int,
    language: str,
    maximum: int,
) -> list[_Token]:
    result: list[_Token] = []
    right = tokens[month_index]
    for index in range(month_index - 1, max(-1, month_index - maximum - 1), -1):
        token = tokens[index]
        gap_is_valid = _day_month_gap(view, token, right) if not result else _plain_gap(view, token, right)
        if _number_value(token, language) is None:
            break
        if not gap_is_valid:
            break
        result.insert(0, token)
        right = token
    return result


def _number_run_after(
    view: _ShadowText,
    tokens: list[_Token],
    month_index: int,
    language: str,
    maximum: int,
) -> list[_Token]:
    result: list[_Token] = []
    left = tokens[month_index]
    for index in range(month_index + 1, min(len(tokens), month_index + maximum + 1)):
        token = tokens[index]
        gap_is_valid = _month_year_gap(view, left, token) if not result else _plain_gap(view, left, token)
        if _number_value(token, language) is None or not gap_is_valid:
            break
        result.append(token)
        left = token
    return result


def _day_suffix(tokens: list[_Token], language: str) -> tuple[int, int] | None:
    for start in range(len(tokens)):
        value = _parse_number(tokens[start:], language)
        if value is not None and 1 <= value <= 31:
            return value, start
    return None


def _year_prefix(tokens: list[_Token], language: str) -> tuple[int, int] | None:
    if sum(token.text.isdigit() for token in tokens) > 1:
        return None
    for end in range(len(tokens), 0, -1):
        value = _parse_number(tokens[:end], language)
        if value is None:
            continue
        year = _expanded_year(value)
        if year is not None:
            return year, end
    return None


def _written_month_candidates(view: _ShadowText, language: str) -> list[DateSpan]:
    tokens = _tokens(view)
    results: list[DateSpan] = []
    for month_index, month_token in enumerate(tokens):
        month = _month_number(month_token.text, language)
        if month is None:
            continue

        before = _number_run_before(
            view, tokens, month_index, language, maximum=5
        )
        day_match = _day_suffix(before, language)
        if day_match is None:
            continue
        day, day_start_index = day_match
        day_tokens = before[day_start_index:]

        after = _number_run_after(view, tokens, month_index, language, maximum=8)
        year_match = _year_prefix(after, language)
        year = year_match[0] if year_match else None
        end = after[year_match[1] - 1].end if year_match else month_token.end
        start = day_tokens[0].start

        # In Estonian, a title-cased bare ``Mart`` is a person's given name,
        # while the modern month is ``märts``. Without an attached year there
        # is not enough evidence to reinterpret a numbered-list item such as
        # ``2. Mart Je.`` as 2 March. Lowercase historical ``mart`` and any form
        # with an explicit year remain available to the archival parser.
        if (
            language == "et"
            and month_token.text == "Mart"
            and year_match is None
            and all(token.text.isdigit() for token in day_tokens)
        ):
            continue

        has_written_number = any(not token.text.isdigit() for token in day_tokens)
        if year_match:
            has_written_number = has_written_number or any(
                not token.text.isdigit() for token in after[: year_match[1]]
            )
        pattern = "historical-written" if has_written_number else "historical-month-variant"
        span = _make_span(view, start, end, year, month, day, pattern)
        if span:
            results.append(span)
    return results


LV_FEASTS: tuple[tuple[str, int, int], ...] = (
    (r"jāņu\s+dien(?:a|ā)|jāņos", 6, 24),
    (r"marijas\s+debesbraukšanas(?:\s+dien(?:a|ā))?", 8, 15),
    (r"pētera\s+un\s+pāvila(?:\s+dien(?:a|ā))?", 6, 29),
    (r"krusta\s+paaugstināšanas(?:\s+dien(?:a|ā))?", 9, 14),
    (r"visu\s+svēto(?:\s+dien(?:a|ā))?", 11, 1),
    (r"jaungada(?:\s+dien(?:a|ā))?", 1, 1),
    (r"mārtiņa\s+dien(?:a|ā)", 11, 10),
    (r"jēkaba\s+dien(?:a|ā)", 7, 25),
    (r"katrīnas\s+dien(?:a|ā)", 11, 25),
    (r"mateja\s+dien(?:a|ā)", 9, 21),
    (r"matīsa\s+dien(?:a|ā)", 2, 24),
    (r"terezijas\s+dien(?:a|ā)", 10, 15),
    (r"nikolaja\s+dien(?:a|ā)", 12, 6),
    (r"olafa\s+dien(?:a|ā)", 7, 29),
    (r"marka\s+dien(?:a|ā)", 4, 25),
    (r"otmāra\s+dien(?:a|ā)", 11, 16),
    (r"laurentija\s+dien(?:a|ā)", 8, 10),
)


def _latvian_feast_candidates(view: _ShadowText) -> list[DateSpan]:
    results: list[DateSpan] = []
    for phrase, month, day in LV_FEASTS:
        pattern = re.compile(rf"(?<!\w)(?:{phrase})(?!\w)", flags=re.IGNORECASE)
        for match in pattern.finditer(view.text):
            end = match.end()
            year: int | None = None
            following = re.match(
                r"\s*,?\s*(\d{4})(?:\s*\.\s*(?:gadā|gada|gads))?(?!\d)",
                view.text[end:],
                flags=re.IGNORECASE,
            )
            if following:
                candidate_year = _expanded_year(int(following.group(1)))
                if candidate_year is not None:
                    year = candidate_year
                    end += following.end()
            span = _make_span(view, match.start(), end, year, month, day, "historical-feast")
            if span:
                results.append(span)
    return results


def extract_historical_dates(text: str, language: str) -> list[DateSpan]:
    """Extract bounded Estonian/Latvian historical and OCR date candidates.

    This intentionally does not infer document-wide day/month/year fields. Every
    returned date is backed by a single local grammar and exact original offsets.
    """

    if language not in NUMBER_WORDS:
        return []
    view = _shadow_text(text, language)
    candidates = _numeric_candidates(view)
    candidates.extend(_written_month_candidates(view, language))
    if language == "lv":
        candidates.extend(_latvian_feast_candidates(view))
    return candidates
