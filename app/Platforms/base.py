# app/Platforms/base.py
"""Adapter contract, shaped by the conventions that survived in production.

Attribute naming follows gallery-dl's extractor system (category / subcategory /
pattern / root), which routes 300+ sites off class-level metadata. snscrape
reaches the same conclusion from the other direction: its unit of work is
platform x mode (twitter-user vs twitter-search), not platform alone.

The method split keeps every pure step pure:

    resolve()        identifier -> canonical ref     no I/O
    build_request()  ref -> request                  no I/O, no session state
    sign()           request + session -> request    session state applied here
    classify()       response -> outcome             no I/O
    parse()          bytes -> snapshot               no network, ever

build_request() stays session-free so it can be unit-tested with no fixtures,
while sign() gives platforms that need per-identity material (TikTok's ms_token
and X-Bogus, Instagram's csrf and doc_id) a place to put it. TikTok-Api enforces
the same boundary from the other side: entity classes never issue HTTP, every
request funnels through one orchestrator.
"""

import re
from abc import ABC, abstractmethod
from typing import ClassVar

from app.Domain.entities import AccountRef, AccountSnapshot, FetchRequest
from app.Domain.enums import FetchOutcome, Platform
from app.Egress.SessionPool import Session


class PlatformAdapter(ABC):
    #: Site identifier, e.g. "instagram".
    category: ClassVar[str]

    #: Unit of work within the site, e.g. "profile", "posts", "search".
    subcategory: ClassVar[str] = "profile"

    #: Matches URLs this adapter owns. Enables dispatch from a bare URL.
    pattern: ClassVar[re.Pattern[str]]

    #: Site root, used for referer/origin headers.
    root: ClassVar[str]

    platform: ClassVar[Platform]

    @abstractmethod
    def resolve(self, identifier: str) -> AccountRef:
        """Normalise a handle, URL or numeric id into a canonical AccountRef."""

    @abstractmethod
    def build_request(self, ref: AccountRef, mode: str = "profile") -> FetchRequest:
        """Pure. No I/O, no session state — see sign().

        mode selects the unit of work, gallery-dl's subcategory by another name.
        Platforms commonly expose a cheap identity endpoint alongside an
        expensive full one, and the gap between them is worth exploiting rather
        than hiding behind a single call.
        """

    def sign(self, request: FetchRequest, session: Session) -> FetchRequest:
        """Apply per-identity material: cookies, csrf, ms_token, signatures.

        Default merges the session's cookies and headers. Platforms needing
        computed signatures override this.
        """
        if not session.cookies and not session.headers:
            return request

        headers = dict(request.headers)
        headers.update(session.headers)
        if session.cookies:
            headers["cookie"] = "; ".join(f"{k}={v}" for k, v in session.cookies.items())

        return FetchRequest(
            ref=request.ref,
            url=request.url,
            headers=headers,
            impersonate=request.impersonate,
            parser=request.parser,
        )

    def absorb(self, session: Session, response_headers: dict[str, str], body: bytes) -> None:
        """Fold state a response hands back into the session (set-cookie, tokens).

        No-op by default. Overriding it is how an identity warms up over its life
        rather than starting cold on every request.
        """
        return None

    @abstractmethod
    def classify(self, status_code: int, body: bytes) -> FetchOutcome:
        """Map a raw response to an outcome.

        Platforms lie about status codes. Instagram serves 200 with an empty or
        login-walled payload under throttle, which is why Crawlee's built-in
        retry (status-code based) cannot be trusted for this and we classify here.
        """

    @abstractmethod
    def parse(self, body: bytes, ref: AccountRef) -> AccountSnapshot:
        """Pure. Runs against a rawstore blob with no network access."""
