"""Local, non-authoritative payment-card format checks."""
import re

from ._spacing import matching_text


def payment_card_networks(value: str) -> tuple[str, ...]:
    """Return possible networks for a Luhn-valid PAN; never verifies an account."""
    value = matching_text(value)
    if not re.fullmatch(r"[0-9](?:[ -]?[0-9]){11,18}", value):
        return ()
    digits = value.replace(" ", "").replace("-", "")
    n = len(digits)
    if len(set(digits)) == 1 or sum(
        (v * 2 - 9 * (v >= 5)) if i % 2 else v
        for i, v in enumerate(map(int, reversed(digits)))
    ) % 10:
        return ()
    two, three, four, six = (int(digits[:k]) for k in (2, 3, 4, 6))
    matches = (
        ("Visa", digits[0] == "4" and n in (13, 16, 19)),
        ("Mastercard", n == 16 and (51 <= two <= 55 or 2221 <= four <= 2720)),
        ("American Express", n == 15 and two in (34, 37)),
        ("Discover", n >= 16 and (four == 6011 or two == 65 or 644 <= three <= 649 or 622126 <= six <= 622925)),
        ("UnionPay", n >= 16 and two == 62),
        ("JCB", n >= 16 and 3528 <= four <= 3589),
    )
    specific = tuple(network for network, matched in matches if matched)
    if specific:
        return specific
    # Do not classify all 5/6-prefixed numbers as Maestro. Use an explicit
    # subset of known prefixes and leave other formats unknown.
    return ("Maestro",) if four in (5018, 5020, 5038, 5612, 5893, 6304, 6390, 6759, 6761, 6762, 6763) else ()
