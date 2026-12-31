"""One-to-one matching view for text from typeset documents."""
import re

# Unicode Zs except ordinary space. Keep this in sync with the standalone
# browser module. Do not fold tabs, newlines or paragraph boundaries.
_TYPESET_SPACE = re.compile(r"[\u00a0\u1680\u2000-\u200a\u202f\u205f\u3000]")


def matching_text(text: str) -> str:
    """Keep character and UTF-16 indices stable (not UTF-8 byte offsets)."""
    return text if text.isascii() else _TYPESET_SPACE.sub(" ", text)
