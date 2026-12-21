"""Helpers for normalizing publication metadata."""

import re

_YEAR_RE = re.compile(r"(?<!\d)([12]\d{3})(?!\d)")


def publication_year(value: str | None) -> str | None:
    """Return just the 4-digit publication year from a date-ish string."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    match = _YEAR_RE.search(text)
    if not match:
        return None
    return match.group(1)
