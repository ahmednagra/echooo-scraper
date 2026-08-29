# app/Domain/entities.py
"""The universal shape every platform normalises into.

Modelled on yt-dlp's info_dict: one intermediate representation that flows
through fetch -> rawstore -> parse -> persist, so adding a platform never
ripples outward into the pipeline.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from app.Domain.enums import FetchOutcome, Platform


@dataclass(frozen=True, slots=True)
class AccountRef:
    """A resolved, canonical pointer to one account.

    handle changes over time; platform_account_id does not. Everything downstream
    keys on platform_account_id, which is why resolution runs before fetch.
    """

    platform: Platform
    handle: str | None = None
    platform_account_id: str | None = None

    def cache_key(self) -> str:
        return f"{self.platform.value}:{self.platform_account_id or self.handle}"


@dataclass(frozen=True, slots=True)
class FetchRequest:
    ref: AccountRef
    url: str
    headers: dict[str, str]
    impersonate: str | None = None
    parser: str = "profile"


@dataclass(frozen=True, slots=True)
class FetchResult:
    request: FetchRequest
    outcome: FetchOutcome
    status_code: int | None = None
    body: bytes | None = None
    egress_id: str | None = None
    elapsed_ms: int = 0
    raw_key: str | None = None

    @property
    def bytes_in(self) -> int:
        return len(self.body) if self.body else 0


@dataclass(frozen=True, slots=True)
class AccountSnapshot:
    """One point-in-time observation. Append-only; never updated in place."""

    platform: Platform
    platform_account_id: str
    handle: str
    display_name: str | None = None
    biography: str | None = None
    followers: int | None = None
    following: int | None = None
    posts_count: int | None = None
    is_verified: bool = False
    is_private: bool = False
    is_business: bool = False
    category: str | None = None
    external_url: str | None = None
    avatar_url: str | None = None
    captured_at: datetime | None = None
    parser_version: str = "v1"
    extra: dict[str, Any] = field(default_factory=dict)
