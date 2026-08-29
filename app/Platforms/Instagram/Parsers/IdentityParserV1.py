# app/Platforms/Instagram/Parsers/IdentityParserV1.py
"""Parser for the cheap identity endpoint (users/{id}/info/).

Returns an AccountRef, not an AccountSnapshot, and deliberately so: the payload
carries no follower count, biography or category, so anything that looked like a
snapshot built from it would be a snapshot full of nulls. Writing those to the
history table would be worse than not fetching at all — downstream consumers
cannot distinguish "zero followers" from "we did not ask".

Its job is resolution and liveness: has this id changed handle, and does it still
exist. At ~0.5 KB on the wire against ~86 KB for a full profile, that answer is
close to free.
"""

import orjson

from app.Domain.entities import AccountRef
from app.Domain.enums import Platform

VERSION = "v1"


class IdentityParseError(ValueError):
    pass


def parse(body: bytes) -> AccountRef:
    try:
        payload = orjson.loads(body)
    except orjson.JSONDecodeError as exc:
        raise IdentityParseError(f"Body is not JSON: {exc}") from exc

    user = payload.get("user") or payload.get("data", {}).get("user")
    if not user:
        raise IdentityParseError("Missing user — payload shape changed or account is gone")

    account_id = user.get("pk") or user.get("id")
    username = user.get("username")
    if not account_id or not username:
        raise IdentityParseError("Identity payload lacks pk/username")

    return AccountRef(
        platform=Platform.INSTAGRAM,
        handle=str(username).lower(),
        platform_account_id=str(account_id),
    )
