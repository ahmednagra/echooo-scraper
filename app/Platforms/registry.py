# app/Platforms/registry.py
"""Adapter registry with URL-pattern dispatch and lazy import.

Two behaviours taken from gallery-dl:

  find(url)  routes a bare URL to its owning adapter, so callers that only have
             a link never need to know the platform. Our public API accepts
             "handle or id or url", and this is what makes the url case work.

  lazy       adapters are imported on first use. gallery-dl generates a
             lazy_extractors module for its 1000+ classes; we keep the patterns
             in the registry table instead, so matching needs no import at all
             and there is no codegen step to keep in sync.
"""

import importlib
import re
from dataclasses import dataclass
from functools import cache

from app.Domain.entities import AccountRef
from app.Platforms.base import PlatformAdapter


@dataclass(frozen=True)
class _Entry:
    platform: str
    path: str
    pattern: re.Pattern[str]


_REGISTRY: tuple[_Entry, ...] = (
    _Entry(
        platform="instagram",
        path="app.Platforms.Instagram.InstagramAdapter:InstagramAdapter",
        pattern=re.compile(r"(?:https?://)?(?:www\.)?instagram\.com/", re.IGNORECASE),
    ),
)

_BY_PLATFORM = {entry.platform: entry for entry in _REGISTRY}


@cache
def get_adapter(platform: str) -> PlatformAdapter:
    try:
        entry = _BY_PLATFORM[platform.lower()]
    except KeyError:
        raise ValueError(f"Unsupported platform: {platform}") from None

    module_path, class_name = entry.path.split(":")
    return getattr(importlib.import_module(module_path), class_name)()


def find(url: str) -> PlatformAdapter:
    """Route a URL to its adapter without knowing the platform up front."""
    for entry in _REGISTRY:
        if entry.pattern.search(url):
            return get_adapter(entry.platform)
    raise ValueError(f"No adapter matches URL: {url!r}")


def resolve_any(identifier: str, platform: str | None = None) -> tuple[PlatformAdapter, AccountRef]:
    """Single entry point for the API layer.

    With a platform, use it. Without one, infer from a URL. A bare handle is
    ambiguous across platforms by nature, so that case must name its platform.
    """
    if platform:
        adapter = get_adapter(platform)
    elif "://" in identifier or ".com/" in identifier:
        adapter = find(identifier)
    else:
        raise ValueError(f"Cannot infer platform from {identifier!r} — pass platform explicitly")

    return adapter, adapter.resolve(identifier)


def supported_platforms() -> list[str]:
    return sorted(_BY_PLATFORM)
