# app/Platforms/Instagram/InstagramAdapter.py
import re
from typing import ClassVar

import orjson

from app.Domain.entities import AccountRef, AccountSnapshot, FetchRequest
from app.Domain.enums import FetchOutcome, Platform
from app.Egress.SessionPool import Session
from app.Platforms.base import PlatformAdapter
from app.Platforms.Instagram import InstagramEndpoints, InstagramFingerprint, InstagramIdentity
from app.Platforms.Instagram.Parsers import IdentityParserV1, ProfileParserV1

#: Phrases Instagram returns in a 200 body while throttling. Status code alone
#: never reveals these, which is the whole reason classify() exists.
_THROTTLE_MESSAGES = frozenset(
    {
        "please wait a few minutes before you try again.",
        "rate limited",
        "sorry, there was a problem with your request.",
    }
)


class InstagramAdapter(PlatformAdapter):
    category: ClassVar[str] = "instagram"
    subcategory: ClassVar[str] = "profile"
    pattern: ClassVar[re.Pattern[str]] = re.compile(r"(?:https?://)?(?:www\.)?instagram\.com/", re.IGNORECASE)
    root: ClassVar[str] = "https://www.instagram.com"
    platform: ClassVar[Platform] = Platform.INSTAGRAM

    def resolve(self, identifier: str) -> AccountRef:
        return InstagramIdentity.resolve(identifier)

    def build_request(self, ref: AccountRef, mode: str = "profile") -> FetchRequest:
        """Two modes, and the cost gap between them is the whole point.

        Measured wire bytes (gzip, which is what a proxy bills):

            profile   web_profile_info      ~86 KB   full metrics + recent posts
            identity  users/{id}/info/      ~0.5 KB  id, username, avatar only

        172x apart. The identity endpoint carries no follower count, bio or
        category, so it can never back a snapshot — but it answers "does this
        handle still point at this account" for almost nothing, which is exactly
        what resolution and dormant-account liveness checks need. Spending 86 KB
        to learn that a dormant account has not moved is the single most
        avoidable cost in the system.
        """
        if mode == "identity":
            if not ref.platform_account_id:
                raise ValueError("identity mode requires platform_account_id")
            url = InstagramEndpoints.web_user_info_by_id(ref.platform_account_id)
        elif ref.handle:
            url = InstagramEndpoints.web_profile_info(ref.handle)
        else:
            raise ValueError("profile mode requires a handle")

        return FetchRequest(
            ref=ref,
            url=url,
            headers=InstagramFingerprint.headers(),
            impersonate=InstagramFingerprint.IMPERSONATE_TARGET,
            parser=mode,
        )

    def sign(self, request: FetchRequest, session: Session) -> FetchRequest:
        """Attach the identity's cookies and mirror csrftoken into x-csrftoken.

        Instagram cross-checks the header against the cookie; sending one without
        the other is a cheap tell.
        """
        signed = super().sign(request, session)

        csrf = session.cookies.get("csrftoken")
        if not csrf:
            return signed

        headers = dict(signed.headers)
        headers["x-csrftoken"] = csrf
        return FetchRequest(
            ref=signed.ref,
            url=signed.url,
            headers=headers,
            impersonate=signed.impersonate,
            parser=signed.parser,
        )

    def absorb(self, session: Session, response_headers: dict[str, str], body: bytes) -> None:
        """Carry csrftoken and mid forward so the identity warms rather than resets."""
        raw = response_headers.get("set-cookie") or response_headers.get("Set-Cookie")
        if not raw:
            return

        for name in ("csrftoken", "mid", "ig_did"):
            match = re.search(rf"{name}=([^;,\s]+)", raw)
            if match:
                session.cookies[name] = match.group(1)

    def classify(self, status_code: int, body: bytes) -> FetchOutcome:
        if status_code == 404:
            return FetchOutcome.NOT_FOUND
        if status_code == 429:
            return FetchOutcome.RATE_LIMITED
        if status_code in (401, 403):
            # Distinguishable only from the body: a checkpoint burns the identity,
            # a plain 403 burns the IP.
            return self._classify_body(body, default=FetchOutcome.BLOCKED)
        if status_code >= 500 or status_code != 200:
            return FetchOutcome.TRANSPORT_ERROR

        # A 200 is not success. Under throttle Instagram returns an empty or
        # login-walled payload with a perfectly healthy status line, and latency
        # stays flat — which is why request budgets beat latency-based throttling.
        if not body:
            return FetchOutcome.RATE_LIMITED
        return self._classify_body(body, default=FetchOutcome.NOT_FOUND)

    def _classify_body(self, body: bytes, *, default: FetchOutcome) -> FetchOutcome:
        try:
            payload = orjson.loads(body)
        except orjson.JSONDecodeError:
            return FetchOutcome.BLOCKED

        # Two envelopes in play: web_profile_info nests under data.user, while
        # users/{id}/info/ returns a bare user. Matching only the first silently
        # classified every healthy identity response as NOT_FOUND.
        if payload.get("data", {}).get("user") or payload.get("user"):
            return FetchOutcome.OK

        if payload.get("checkpoint_url") or payload.get("challenge") or payload.get("require_login"):
            return FetchOutcome.CHALLENGE

        message = str(payload.get("message", "")).lower()
        if message in _THROTTLE_MESSAGES or "wait a few minutes" in message:
            return FetchOutcome.RATE_LIMITED

        if payload.get("status") == "fail":
            return FetchOutcome.RATE_LIMITED

        return default

    def parse(self, body: bytes, ref: AccountRef) -> AccountSnapshot:
        return ProfileParserV1.parse(body, ref)

    def parse_identity(self, body: bytes) -> AccountRef:
        """Resolution path. Feeds handle-history, never the snapshot table."""
        return IdentityParserV1.parse(body)
