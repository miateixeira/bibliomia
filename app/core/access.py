"""Guest (direct LAN) access policy for ``guest_access=checkout_only`` mode.

Home Assistant ingress requests are treated as authenticated household/admin
access by the middleware. Direct requests are restricted to this explicit
allowlist: browse/search/filter/detail reads, metadata resolution, and
checkout/return actions.
"""

from __future__ import annotations

import re

READ_METHODS = frozenset({"GET", "HEAD"})

# Public pages and non-API assets available to guests.
GUEST_PAGE_PATHS = frozenset(
    {
        "/",
        "/browse",
        "/checkout",
        "/return",
        "/health",
        "/favicon.ico",
    }
)

# Read-only API collection endpoints available to guests.
GUEST_READ_PATHS = frozenset(
    {
        "/v1/access",
        "/v1/books",
        "/v1/books/search",
        "/v1/genres",
        "/v1/genres/summary",
        "/v1/authors",
        "/v1/series",
        "/v1/locations",
        "/v1/copies",
        "/v1/borrowers",
        "/v1/loans",
        "/v1/loans/active",
        "/v1/summary",
    }
)

GUEST_READ_PREFIXES = ("/static/",)

# Item detail endpoints available read-only to guests.
GUEST_READ_PATTERNS = (
    re.compile(r"^/v1/books/\d+$"),
    re.compile(r"^/v1/copies/\d+$"),
)

# Non-read actions needed for guest circulation flows.
GUEST_POST_PATHS = frozenset(
    {
        "/v1/books/resolve",
        "/v1/loans",
    }
)
GUEST_LOAN_RETURN_RE = re.compile(r"^/v1/loans/\d+/return$")

# Admin-only pages that guests should be redirected away from.
GUEST_REDIRECT_PAGES = frozenset({"/add", "/locations"})


def is_guest_allowed(method: str, path: str) -> bool:
    """Return whether a direct guest request is permitted."""
    method = method.upper()

    if method in READ_METHODS:
        if path in GUEST_PAGE_PATHS or path in GUEST_READ_PATHS:
            return True
        if any(path.startswith(prefix) for prefix in GUEST_READ_PREFIXES):
            return True
        if any(pattern.match(path) for pattern in GUEST_READ_PATTERNS):
            return True
        return False

    if method == "POST":
        if path in GUEST_POST_PATHS:
            return True
        if GUEST_LOAN_RETURN_RE.match(path):
            return True

    return False
