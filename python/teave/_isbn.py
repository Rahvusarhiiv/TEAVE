import re

ISBN = re.compile(
    r"(?<!\w)(?:(?P<label>ISBN(?:[- ](?:10|13))?)[ \t]*:?[ \t]*)?"
    r"(?P<value>(?:97[89](?:[ \t-]?\d){10}|(?:\d[ \t-]?){9}[\dX]))"
    r"(?!\w|[- ]?\d)", re.I,
)


def isbn_matches(text):
    for match in ISBN.finditer(text):
        value = re.sub(r"[ \t-]", "", match["value"]).upper()
        if not value.isascii():
            continue
        if len(value) == 13:
            total = sum(int(d) * (1 if i % 2 == 0 else 3) for i, d in enumerate(value))
            if total % 10 == 0:
                yield (*match.span("value"), "ISBN", "isbn-13-checksum")
        # A bare ISBN-10 can be indistinguishable from an unrelated number.
        elif match["label"] or "-" in match["value"]:
            total = sum((10 - i) * (10 if d == "X" else int(d)) for i, d in enumerate(value))
            if total % 11 == 0:
                yield (*match.span("value"), "ISBN", "isbn-10-checksum")
