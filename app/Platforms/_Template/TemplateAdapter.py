# app/Platforms/_Template/TemplateAdapter.py
"""Reference adapter. Copy this file, then work through the TODOs in order.

Five methods, all pure. The kernel does the fetching, the leasing, the budgeting
and the saving — so you cannot get retries, budgets or save-before-parse wrong,
because you are never handed anything that could.

Checklist before calling a platform done — docs/ADDING_A_PLATFORM.md has the
full version:

    [ ] identity handles url, handle, @handle, mixed case, numeric id
    [ ] content URLs (a post, not a profile) are REJECTED
    [ ] both endpoint modes wired, if the platform has a cheap one
    [ ] classify() reads the BODY, not just the status code
    [ ] CHALLENGE is distinguished from BLOCKED
    [ ] parser raises on shape change
    [ ] fixtures committed; tests run with no network
    [ ] wire bytes per capture measured and recorded in docs/MEASUREMENTS.md
"""

import re
from typing import ClassVar

import orjson

from app.Domain.entities import AccountRef, AccountSnapshot, FetchRequest
from app.Domain.enums import FetchOutcome, Platform
from app.Platforms._Template import TemplateEndpoints, TemplateFingerprint, TemplateIdentity
from app.Platforms._Template.Parsers import ProfileParserV1
from app.Platforms.base import PlatformAdapter


class TemplateAdapter(PlatformAdapter):
    # These four drive routing. Set them first — registry.find() matches a bare
    # URL against `pattern` with no import at all.
    category: ClassVar[str] = "template"
    subcategory: ClassVar[str] = "profile"
    pattern: ClassVar[re.Pattern[str]] = re.compile(r"(?:https?://)?(?:www\.)?example\.com/", re.IGNORECASE)
    root: ClassVar[str] = "https://www.example.com"
    platform: ClassVar[Platform] = Platform.TEMPLATE

    def resolve(self, identifier: str) -> AccountRef:
        return TemplateIdentity.resolve(identifier)

    def build_request(self, ref: AccountRef, mode: str = "profile") -> FetchRequest:
        """Pure. No I/O, no session state — that belongs in sign()."""
        if mode == "identity" and ref.platform_account_id:
            url = TemplateEndpoints.identity_by_id(ref.platform_account_id)
        elif ref.handle:
            url = TemplateEndpoints.web_profile(ref.handle)
        elif ref.platform_account_id:
            url = TemplateEndpoints.identity_by_id(ref.platform_account_id)
        else:
            raise ValueError("AccountRef carries neither handle nor platform_account_id")

        return FetchRequest(
            ref=ref,
            url=url,
            headers=TemplateFingerprint.headers(),
            impersonate=TemplateFingerprint.IMPERSONATE_TARGET,
            parser=mode,
        )

    def classify(self, status_code: int, body: bytes) -> FetchOutcome:
        """A 200 is NOT success. This is the method to get right.

        Platforms serve empty or login-walled payloads with a healthy status line
        under throttle. Latency stays flat while the success rate collapses,
        which is why a latency-based throttle cannot see it. Read the body.
        """
        if status_code == 404:
            return FetchOutcome.NOT_FOUND
        if status_code == 429:
            return FetchOutcome.RATE_LIMITED
        if status_code >= 500:
            return FetchOutcome.TRANSPORT_ERROR

        if status_code in (401, 403):
            # TODO: split these. A checkpoint burns the IDENTITY (rotate the
            # session, keep the IP); a plain refusal burns the ADDRESS (eject
            # it, keep the session). Collapsing them throws away good IPs and
            # retries forever against a dead cookie jar.
            if self._is_challenge(body):
                return FetchOutcome.CHALLENGE
            return FetchOutcome.BLOCKED

        if status_code != 200:
            return FetchOutcome.TRANSPORT_ERROR
        if not body:
            return FetchOutcome.RATE_LIMITED

        try:
            payload = orjson.loads(body)
        except orjson.JSONDecodeError:
            return FetchOutcome.BLOCKED

        if self._is_challenge(body):
            return FetchOutcome.CHALLENGE
        # TODO: match EVERY envelope this platform uses. Checking only one is
        # how healthy responses get classified NOT_FOUND — a real defect found
        # in the Instagram adapter on 30 Aug 2026.
        if payload.get("user") or payload.get("data", {}).get("user"):
            return FetchOutcome.OK
        return FetchOutcome.NOT_FOUND

    @staticmethod
    def _is_challenge(body: bytes) -> bool:
        """TODO: the platform's checkpoint markers."""
        return any(marker in body for marker in (b"checkpoint", b"challenge", b"captcha"))

    def parse(self, body: bytes, ref: AccountRef) -> AccountSnapshot:
        return ProfileParserV1.parse(body, ref)
