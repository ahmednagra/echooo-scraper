# app/Platforms/_Template/Parsers/ProfileParserV1.py
"""Versioned parser. NEVER edit in place once it has run against production data.

When the platform renames a field, add ProfileParserV2 and leave this one intact.
Every AccountSnapshot carries parser_version, so replay runs stored bytes through
the version that understood them. Editing V1 in place silently changes the
meaning of every historical record claiming to be V1, with no way to tell
afterwards which behaviour produced which row.
"""

from datetime import UTC, datetime

import orjson

from app.Domain.entities import AccountRef, AccountSnapshot
from app.Domain.enums import Platform

VERSION = "v1"


class ProfileParseError(ValueError):
    """Raised on a shape change. Routes the account to quarantine, not to done."""


def parse(body: bytes, ref: AccountRef) -> AccountSnapshot:
    try:
        payload = orjson.loads(body)
    except orjson.JSONDecodeError as exc:
        raise ProfileParseError(f"Body is not JSON: {exc}") from exc

    # TODO: unwrap the platform's envelope. Check the real shape - platforms
    # commonly use different wrappers on different endpoints, and assuming one
    # is how every healthy response gets misread as NOT_FOUND.
    user = payload.get("user") or payload.get("data", {}).get("user")
    if not user:
        raise ProfileParseError("Missing user — payload shape changed, or the account is gone")

    return AccountSnapshot(
        platform=Platform.TEMPLATE,
        platform_account_id=str(user["id"]),
        handle=user["username"],
        # TODO: map the rest. Prefer `or None` over `or 0` — a missing count and
        # a real zero must never become the same value.
        display_name=user.get("full_name") or None,
        biography=user.get("biography") or None,
        followers=user.get("follower_count"),
        following=user.get("following_count"),
        posts_count=user.get("media_count"),
        is_verified=bool(user.get("is_verified")),
        is_private=bool(user.get("is_private")),
        captured_at=datetime.now(UTC),
        parser_version=VERSION,
    )
