# app/Platforms/_Template/TemplateIdentity.py
"""handle | profile URL | numeric id -> AccountRef.

Callers pass whatever they have. Normalising here, next to the platform that
owns the rule, keeps it out of the API edge.

Handle at minimum: a URL with query string, an @ prefix, mixed case, a trailing
slash, a numeric id, and a content URL (a post, not a profile) which must be
REJECTED rather than silently treated as a handle.
"""

import re
from urllib.parse import urlparse

from app.Domain.entities import AccountRef
from app.Domain.enums import Platform

_HANDLE_RE = re.compile(r"^[A-Za-z0-9._-]{1,30}$")  # TODO: the platform's real rule
_NUMERIC_RE = re.compile(r"^\d{4,}$")

#: URL path segments that are NOT profiles. Getting this list wrong means
#: silently scraping the wrong thing.
_RESERVED = frozenset({"p", "post", "video", "watch", "explore", "search", "about", "settings"})


def resolve(identifier: str) -> AccountRef:
    value = identifier.strip()
    if not value:
        raise ValueError("Empty identifier")

    if _NUMERIC_RE.match(value):
        return AccountRef(platform=Platform.TEMPLATE, platform_account_id=value)

    if "example.com" in value.lower():  # TODO: the platform's domain
        value = _handle_from_url(value)

    value = value.lstrip("@").rstrip("/").lower()
    if not _HANDLE_RE.match(value):
        raise ValueError(f"Not a valid handle: {identifier!r}")

    return AccountRef(platform=Platform.TEMPLATE, handle=value)


def _handle_from_url(url: str) -> str:
    if "://" not in url:
        url = f"https://{url}"

    segments = [s for s in urlparse(url).path.split("/") if s]
    if not segments:
        raise ValueError(f"No handle in URL: {url!r}")

    head = segments[0].lower()
    if head in _RESERVED:
        raise ValueError(f"URL points at content, not a profile: {url!r}")
    return head
