# app/Platforms/Instagram/Parsers/ProfileParserV1.py
"""Versioned parser. Never edit in place once it has run against production data.

When Instagram renames a field, add ProfileParserV2 and leave this one intact —
scripts/reparse.py then replays rawstore blobs through the version they were
captured under, instead of re-scraping 30M accounts.
"""

from datetime import UTC, datetime

import orjson

from app.Domain.entities import AccountRef, AccountSnapshot
from app.Domain.enums import Platform

VERSION = "v1"


class ProfileParseError(ValueError):
    pass


def parse(body: bytes, ref: AccountRef) -> AccountSnapshot:
    try:
        payload = orjson.loads(body)
    except orjson.JSONDecodeError as exc:
        raise ProfileParseError(f"Body is not JSON: {exc}") from exc

    user = (payload.get("data") or {}).get("user")
    if not user:
        raise ProfileParseError("Missing data.user — payload shape changed or account is gone")

    return AccountSnapshot(
        platform=Platform.INSTAGRAM,
        platform_account_id=str(user["id"]),
        handle=user["username"],
        display_name=user.get("full_name") or None,
        biography=user.get("biography") or None,
        followers=_count(user, "edge_followed_by"),
        following=_count(user, "edge_follow"),
        posts_count=_count(user, "edge_owner_to_timeline_media"),
        is_verified=bool(user.get("is_verified")),
        is_private=bool(user.get("is_private")),
        is_business=bool(user.get("is_business_account")),
        category=user.get("category_name") or user.get("business_category_name"),
        external_url=user.get("external_url") or None,
        avatar_url=user.get("profile_pic_url_hd") or user.get("profile_pic_url"),
        captured_at=datetime.now(UTC),
        parser_version=VERSION,
        extra={"is_professional": user.get("is_professional_account")},
    )


def _count(user: dict, edge: str) -> int | None:
    node = user.get(edge)
    return node.get("count") if isinstance(node, dict) else None
