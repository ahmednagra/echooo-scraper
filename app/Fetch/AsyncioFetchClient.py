# app/Fetch/AsyncioFetchClient.py
"""Plain asyncio + curl_cffi. The single choke point every request passes through.

Hub-and-spoke, as TikTok-Api enforces it: adapters never issue HTTP. They resolve,
build, sign, classify and parse; this client owns the socket. That boundary is
what lets the same adapter run under a different runtime, under test with no
network, or over stored bytes during a reparse.

Retry policy is ours rather than the HTTP layer's, because the failures that
matter here are invisible to it — Instagram throttles with a 200.
"""

import asyncio
import os
import time
from collections.abc import Sequence

from curl_cffi.requests import AsyncSession

from app.Admission.PlatformPolicy import CAPTURE, AdmissionDecision, get_policy
from app.Core.Logger import logger
from app.Domain.entities import AccountRef, FetchRequest, FetchResult
from app.Domain.enums import RETRYABLE_OUTCOMES, FetchOutcome, Platform
from app.Egress.EgressPool import EgressPool
from app.Egress.SessionPool import SessionPool
from app.Fetch.base_client import FetchClient, persist_and_classify
from app.Platforms.registry import get_adapter
from config.platforms import PLATFORM_CONFIG
from config.settings import settings

MAX_ATTEMPTS = 3


class AsyncioFetchClient(FetchClient):
    name = "asyncio"

    def __init__(self, concurrency: int | None = None) -> None:
        self._sem = asyncio.Semaphore(concurrency or settings.FETCH_CONCURRENCY)
        self._egress = EgressPool()
        self._sessions = SessionPool()
        self._session: AsyncSession | None = None

    async def _get_transport(self) -> AsyncSession:
        if self._session is None:
            self._session = AsyncSession(timeout=settings.FETCH_TIMEOUT_SECONDS)
        return self._session

    async def fetch_many(self, platform: str, identifiers: Sequence[str]) -> list[FetchResult]:
        # Admission first, before a single address is leased or identity acquired.
        # Checking any later would mean the check itself costs money.
        decision = get_policy().admit(platform, CAPTURE)
        if not decision.admitted:
            return [self._refused(platform, ident, decision) for ident in identifiers]

        if self._offline():
            logger.warning("ECHOOO_OFFLINE is set — refusing %d live request(s)", len(identifiers))
            return [self._refused(platform, ident, decision) for ident in identifiers]

        adapter = get_adapter(platform)
        results = await asyncio.gather(
            *(self._fetch_one(adapter, platform, ident) for ident in identifiers),
            return_exceptions=True,
        )

        out: list[FetchResult] = []
        for identifier, result in zip(identifiers, results, strict=True):
            if isinstance(result, BaseException):
                logger.error("Fetch raised for %s/%s: %s", platform, identifier, result)
                continue
            out.append(result)
        return out

    async def _fetch_one(self, adapter, platform: str, identifier: str) -> FetchResult:
        ref = adapter.resolve(identifier)
        request = adapter.build_request(ref)
        impersonate = PLATFORM_CONFIG.get(platform, {}).get("impersonate")

        last: FetchResult | None = None
        for attempt in range(1, MAX_ATTEMPTS + 1):
            async with self._sem:
                last = await self._attempt(adapter, platform, ref, request, str(impersonate) if impersonate else None)

            if last.outcome not in RETRYABLE_OUTCOMES:
                return last

            if attempt < MAX_ATTEMPTS:
                # A retryable outcome already retired the offending session or IP,
                # so the next attempt naturally draws a different one.
                backoff = min(2**attempt, 8)
                logger.debug("Retry %d/%d for %s after %s", attempt, MAX_ATTEMPTS, identifier, last.outcome.value)
                await asyncio.sleep(backoff)

        return last  # type: ignore[return-value]

    async def _attempt(self, adapter, platform: str, ref, request, impersonate: str | None) -> FetchResult:
        session = self._sessions.acquire(platform, impersonate)
        lease = await self._egress.acquire(platform)

        # Sticky binding: cookies were issued to an IP, so keep them together while
        # the identity is healthy. Rotating one under the other is itself a signal.
        if session.egress_id is None:
            session.egress_id = lease.egress_id

        signed = adapter.sign(request, session)
        transport = await self._get_transport()
        started = time.perf_counter()

        try:
            response = await transport.get(
                signed.url,
                headers=signed.headers,
                impersonate=signed.impersonate,
                proxy=lease.proxy_url,
            )
            status_code, body = response.status_code, response.content
            response_headers = dict(response.headers)
        except Exception as exc:
            logger.warning("Transport error for %s: %s", signed.url, exc)
            self._sessions.release(session, FetchOutcome.TRANSPORT_ERROR)
            await self._egress.release(platform, lease, FetchOutcome.TRANSPORT_ERROR, 0)
            return FetchResult(request=signed, outcome=FetchOutcome.TRANSPORT_ERROR, egress_id=lease.egress_id)

        elapsed_ms = int((time.perf_counter() - started) * 1000)
        result = await persist_and_classify(adapter, ref, signed, status_code, body, lease.egress_id, elapsed_ms)

        if result.outcome is FetchOutcome.OK:
            adapter.absorb(session, response_headers, body)

        self._sessions.release(session, result.outcome)
        await self._egress.release(platform, lease, result.outcome, result.bytes_in)
        return result

    @staticmethod
    def _offline() -> bool:
        """Hard refusal to open a connection, independent of any test fixture.

        The suite is offline because nothing calls out. This makes it so nothing
        *can* — the difference between "the tests passed" and "the tests could
        not have cheated". CI sets ECHOOO_OFFLINE=1.
        """
        return os.getenv("ECHOOO_OFFLINE", "").strip().lower() in ("1", "true", "yes")

    def _refused(self, platform: str, identifier: str, decision: AdmissionDecision) -> FetchResult:
        """A refusal that spends nothing and blames nothing.

        No session, no address, no bytes - so egress_id stays None and the pools
        never see it. A paused platform must not drag down the success rate that
        sizes the address fleet.
        """
        return FetchResult(
            request=FetchRequest(
                ref=AccountRef(platform=Platform(platform), handle=identifier),
                url="",
                headers={},
            ),
            outcome=FetchOutcome.REFUSED,
            egress_id=None,
        )

    def stats(self) -> dict[str, object]:
        return {
            "egress": self._egress.stats(),
            "healthy_sessions": {p: self._sessions.healthy_count(p) for p in self._sessions.platforms()},
        }

    async def aclose(self) -> None:
        if self._session is not None:
            await self._session.close()
            self._session = None
