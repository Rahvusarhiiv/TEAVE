import re
from dataclasses import dataclass
from xml.etree import ElementTree

ISBN_RANGE_URL = "https://www.isbn-international.org/export_rangemessage.xml"
# Stable agency identifiers for the three archival regions supported by the
# app. Unknown registrations still use the caller's official range message.
_REGISTRATION_AGENCIES = {"978-9916":"Estonia","978-9985":"Estonia",
                          "978-9934":"Latvia","978-9984":"Latvia",
                          "978-951":"Finland","978-952":"Finland"}

ISBN = re.compile(
    r"(?<!\w)(?:(?P<label>ISBN(?:[- ](?:10|13))?)[ \t]*:?[ \t]*)?"
    r"(?P<value>(?:97[89](?:[ \t-]?\d){10}|(?:\d[ \t-]?){9}[\dX]))"
    r"(?!\w|[- ]?\d)", re.I,
)


@dataclass(frozen=True)
class ISBNParts:
    isbn13: str
    prefix: str
    registration_group: str
    group_name: str
    registrant: str
    publication: str
    check_digit: str


def _ean_check(digits):
    return str(-sum(int(d) * (1 if i % 2 == 0 else 3) for i, d in enumerate(digits)) % 10)


def isbn13(value: str) -> str | None:
    """Validate an ISBN-10/13 and return its canonical ISBN-13, if valid."""
    value = re.sub(r"[\s-]", "", value).upper()
    if re.fullmatch(r"97[89][0-9]{10}", value) and value[-1] == _ean_check(value[:-1]):
        return value
    if re.fullmatch(r"[0-9]{9}[0-9X]", value) and not sum(
            (10-i)*(10 if d == 'X' else int(d)) for i, d in enumerate(value)) % 11:
        body = '978' + value[:-1]
        return body + _ean_check(body)
    return None


def isbn_registration_group(value: str) -> tuple[str,str] | None:
    """Return a known local registration group and its agency, not book language."""
    number=isbn13(value)
    if number:
        for key,agency in _REGISTRATION_AGENCIES.items():
            if number.startswith(key.replace('-','')):
                return key,agency
    return None


def decode_isbn(value: str, range_message: str | bytes | None = None) -> ISBNParts | None:
    """Decode with a caller-provided International ISBN Agency Range Message.

    No registry or network is consulted. Group names are the agency's labels,
    not necessarily language of the book. Publisher, title and binding are
    catalogue facts, not values directly recoverable from the digits.
    """
    number = isbn13(value)
    if not number:
        return None
    if range_message is None:
        if known:=isbn_registration_group(number):
            prefix,group=known[0].split('-')
            return ISBNParts(number,prefix,group,known[1],'','',number[-1])
        return None
    if len(range_message) > 2_000_000 or re.search(
            br"<!ENTITY\b", range_message.encode() if isinstance(range_message,str) else range_message, re.I):
        return None
    try:
        root = ElementTree.fromstring(range_message)
    except ElementTree.ParseError:
        return None
    def length(rules, tail):
        padded=tail[:7].ljust(7,"0")
        for rule in rules.findall("Rules/Rule"):
            bounds=(rule.findtext("Range") or '').split("-")
            size=rule.findtext("Length") or ''
            if len(bounds)==2 and bounds[0]<=padded<=bounds[1] and re.fullmatch(r"[0-7]",size):
                return int(size)
        return 0
    prefix=next((x for x in root.findall("EAN.UCCPrefixes/EAN.UCC") if x.findtext("Prefix")==number[:3]),None)
    size=length(prefix,number[3:-1]) if prefix is not None else 0
    if not size:
        return None
    group=number[3:3+size]
    key=number[:3]+'-'+group
    row=next((x for x in root.findall("RegistrationGroups/Group") if x.findtext("Prefix")==key),None)
    tail=number[3+size:-1]
    size=length(row,tail) if row is not None else 0
    if not 0<size<len(tail):
        return None
    return ISBNParts(number,number[:3],group,row.findtext("Agency") or '',tail[:size],tail[size:],number[-1])


def isbn_matches(text):
    for match in ISBN.finditer(text):
        value = re.sub(r"[ \t-]", "", match["value"]).upper()
        if not value.isascii():
            continue
        # A bare ISBN-10 can be indistinguishable from an unrelated number.
        if (len(value)==13 or match["label"] or "-" in match["value"]) and isbn13(value):
            yield (*match.span("value"), "ISBN", f"isbn-{len(value)}-checksum")
