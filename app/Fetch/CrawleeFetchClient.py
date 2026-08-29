# app/Fetch/CrawleeFetchClient.py
"""Crawlee-Python runtime, driving the identical PlatformAdapter.

What Crawlee brings that we would otherwise hand-write: SessionPool (identity
rotation with cookie jars), ProxyConfiguration, an autoscaling pool driven by
system metrics, and a deduplicating RequestQueue.

What it costs: Crawlee owns the request lifecycle, so our rawstore write happens
inside its handler rather than around it, and its Dataset abstraction sits unused
because our results go to Postgres. The import is deferred so the extra stays
optional.
"""

import time
from collections.abc import Sequence
from datetime import timedelta

from app.Core.Logger import logger
from app.Domain.entities import FetchResult
from app.Fetch.base_client import FetchClient, persist_and_classify
from app.Platforms.registry import get_adapter
from config.settings import settings


class CrawleeFetchClient(FetchClient):
    name = "crawlee"

    def __init__(self, concurrency: int | None = None) -> None:
        self._concurrency = concurrency or settings.FETCH_CONCURRENCY

    async def fetch_many(self, platform: str, identifiers: Sequence[str]) -> list[FetchResult]:
        try:
            from crawlee import ConcurrencySettings, Request
            from crawlee.crawlers import HttpCrawler, HttpCrawlingContext
        except ImportError as exc:
            raise RuntimeError("Crawlee not installed. pip install 'echooo-scraper[crawlee]'") from exc

        adapter = get_adapter(platform)
        results: list[FetchResult] = []
        started_at: dict[str, float] = {}

        crawler = HttpCrawler(
            concurrency_settings=ConcurrencySettings(
                max_concurrency=self._concurrency,
                desired_concurrency=self._concurrency,
            ),
            request_handler_timeout=timedelta(seconds=settings.FETCH_TIMEOUT_SECONDS),
            # Retries stay ours: Crawlee judges success on status code, and cannot
            # see Instagram's 200-with-empty-body throttle.
            max_request_retries=0,
        )

        @crawler.router.default_handler
        async def handle(context: HttpCrawlingContext) -> None:
            ref = context.request.user_data["ref"]
            request = context.request.user_data["fetch_request"]
            body = await context.http_response.read()
            elapsed_ms = int((time.perf_counter() - started_at.get(context.request.url, time.perf_counter())) * 1000)

            results.append(
                await persist_and_classify(
                    adapter,
                    ref,
                    request,
                    context.http_response.status_code,
                    body,
                    "crawlee:session",
                    elapsed_ms,
                )
            )

        requests = []
        for identifier in identifiers:
            try:
                ref = adapter.resolve(identifier)
            except ValueError as exc:
                logger.warning("Skipping unresolvable %r: %s", identifier, exc)
                continue
            fetch_request = adapter.build_request(ref)
            started_at[fetch_request.url] = time.perf_counter()
            requests.append(
                Request.from_url(
                    fetch_request.url,
                    headers=fetch_request.headers,
                    user_data={"ref": ref, "fetch_request": fetch_request},
                )
            )

        await crawler.run(requests)
        return results

    async def aclose(self) -> None:
        return None
