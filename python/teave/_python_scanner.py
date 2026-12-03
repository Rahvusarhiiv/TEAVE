"""Compiler-free implementation of the native PII scanner contract."""

from datetime import date
from functools import lru_cache
from importlib.resources import files
from ipaddress import ip_address
import re
import unicodedata

Hit = tuple[int, int, str, str]
_FI_CHECK = "0123456789ABCDEFHJKLMNPRSTUVWXY"
_URL_TRAILING = ".,;!?)]}"


def _valid_date(year: int, month: int, day: int) -> bool:
    try:
        date(year, month, day)
    except ValueError:
        return False
    return True


def _estonian_id(value: str) -> bool:
    century = 1800 + (int(value[0]) - 1) // 2 * 100
    if not _valid_date(century + int(value[1:3]), int(value[3:5]), int(value[5:7])):
        return False
    digits = [int(ch) for ch in value]

    def weighted(weights):
        return sum(digit * weight for digit, weight in zip(digits, weights)) % 11

    check = weighted((1, 2, 3, 4, 5, 6, 7, 8, 9, 1))
    if check == 10:
        check = weighted((3, 4, 5, 6, 7, 8, 9, 1, 2, 3)) % 10
    return check == digits[-1]


def _finnish_id(value: str) -> bool:
    century_marker = value[6].upper()
    century = 1800 if century_marker == "+" else 1900 if century_marker in "-YXWVU" else 2000
    individual = int(value[7:10])
    return (individual >= 2
            and _valid_date(century + int(value[4:6]), int(value[2:4]), int(value[:2]))
            and _FI_CHECK[(int(value[:6]) * 1000 + individual) % 31] == value[-1].upper())


def _iban(value: str) -> bool:
    # Country and lengths are checked by the shared candidate patterns.
    compact = value.replace(" ", "").upper()
    remainder = 0
    for ch in compact[4:] + compact[:4]:
        remainder = (remainder * (10 if ch.isdigit() else 100) + int(ch, 36)) % 97
    return remainder == 1


def _card(value: str) -> bool:
    digits = [int(ch) for ch in reversed(value) if ch.isdigit()]
    def double(digit):
        return 2 * digit - 9 * (digit >= 5)
    return len(set(digits)) > 1 and sum(d if i % 2 == 0 else double(d) for i, d in enumerate(digits)) % 10 == 0


def _ip(value: str) -> bool:
    try:
        ip_address(value)
    except ValueError:
        return False
    return True


_VALIDATORS = {
    "IP_ADDRESS": ("syntax", _ip),
    "EE_PERSONAL_CODE": ("checksum-and-calendar", _estonian_id),
    "FI_PERSONAL_CODE": ("checksum-and-calendar", _finnish_id),
    "IBAN_CODE": ("checksum", _iban),
    "CREDIT_CARD": ("checksum", _card),
}


@lru_cache(maxsize=1)
def _rules():
    rows = []
    for line in files(__package__).joinpath("_pii_patterns.tsv").read_text(encoding="utf-8").splitlines():
        label, expression = line.split("\t")
        # Rust's Unicode case-folded [A-Z] includes ſ and K, but unlike
        # Python's IGNORECASE it does not include dotted or dotless I.
        if label == "EMAIL_ADDRESS":
            expression = expression.removeprefix("(?i)").replace("[A-Z", "[A-Za-zſK")
        elif label == "URL":
            # Rust regex uses Unicode White_Space, excluding Python's four
            # additional C0 separators. The protocol is the only cased text.
            expression = (expression.removeprefix("(?i)")
                          .replace("https?", "[Hh][Tt][Tt][Pp][Ssſ]?").replace("www", "[Ww][Ww][Ww]")
                          .replace(r"\s", r"\t-\r \x85\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000"))
        expression = expression.replace("(?i-u:", "(?ai:")
        rows.append((label, re.compile(expression), expression.startswith(r"\b"), expression.endswith(r"\b")))
    return rows


def _extra_word_char(ch: str) -> bool:
    # Unicode regex word boundaries count marks, connector punctuation (not
    # just "_") and join controls as word characters, unlike Python's re.
    return bool(ch) and (unicodedata.category(ch) in {"Mn", "Mc", "Me", "Pc"} or ch in "\u200c\u200d")


def _scan(text: str) -> list[Hit]:
    hits: set[Hit] = set()
    for label, pattern, left_word, right_word in _rules():
        for match in pattern.finditer(text):
            start, end = match.span()
            if label == "URL":
                end = start + len(match[0].rstrip(_URL_TRAILING))
            before, after = text[start - 1:start] if start else "", text[end:end + 1]
            if (before.isalnum() or before == "_" or after.isalnum() or after == "_"
                    or left_word and _extra_word_char(before) or right_word and _extra_word_char(after)):
                continue
            if label == "EMAIL_ADDRESS" and (before and before in ".%+-@" or after == "-"):
                continue
            if label == "IP_ADDRESS" and (before in (".", ":")
                    or after == "." and text[end + 1:end + 2] in tuple("0123456789")
                    or after == ":" and ":" in match[0]):
                continue
            if label == "IP_ADDRESS":
                prefix = text[max(0, start-48):start]
                if (re.search(r"(?<!\w)(?:version|versioon|versio|versija|версия|punkt|section)[ \t]*[:=]?[ \t]*$", prefix, re.I)
                        or match[0] == "::" and not re.search(r"\[$|\bIPv6[ \t]*[:=]?[ \t]*$", prefix, re.I)):
                    continue
            if label == "CREDIT_CARD" and after in (" ", "-") and text[end + 1:end + 2] in tuple("0123456789"):
                continue
            if label in _VALIDATORS:
                status, valid = _VALIDATORS[label]
                if not valid(text[start:end]):
                    continue
            else:
                status = "syntax"
            hits.add((start, end, label, status))
    return sorted(hits)


class Scanner:
    """Same scanner interface, with sequential batch execution."""

    def __init__(self, workers: int):
        if not 1 <= workers <= 32:
            raise ValueError("workers must be between 1 and 32")

    def scan(self, text: str) -> list[Hit]:
        return _scan(text)

    def scan_many(self, texts: list[str]) -> list[list[Hit]]:
        return [_scan(text) for text in texts]
