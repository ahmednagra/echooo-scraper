# app/Platforms/Instagram/InstagramIdentity.py
import re
from urllib.parse import urlparse

from app.Domain.entities import AccountRef
from app.Domain.enums import Platform

_HANDLE_RE = re.compile(r"^[A-Za-z0-9._]{1,30}$")
_NUMERIC_RE = re.compile(r"^\d{4,}$")

_RESERVED_PATHS = frozenset({"p", "reel", "reels", "stories", "explore", "accounts", "direct", "tv", "s", "challenge"})


def resolve(identifier: str) -> AccountRef:
    """handle | profile URL | numeric id -> AccountRef.

    Callers pass whatever they have. Normalising here — rather than at the API
    edge — keeps the rule next to the platform that owns it.
    """
    value = identifier.strip()
    if not value:
        raise ValueError("Empty identifier")

    if _NUMERIC_RE.match(value):
        return AccountRef(platform=Platform.INSTAGRAM, platform_account_id=value)

    if "instagram.com" in value.lower():
        value = _handle_from_url(value)

    value = value.lstrip("@").rstrip("/").lower()

    if not _HANDLE_RE.match(value):
        raise ValueError(f"Not a valid Instagram handle: {identifier!r}")

    return AccountRef(platform=Platform.INSTAGRAM, handle=value)


def _handle_from_url(url: str) -> str:
    if "://" not in url:
        url = f"https://{url}"

    segments = [s for s in urlparse(url).path.split("/") if s]
    if not segments:
        raise ValueError(f"No handle in URL: {url!r}")

    head = segments[0].lower()
    if head in _RESERVED_PATHS:
        raise ValueError(f"URL points at content, not a profile: {url!r}")

    return head
