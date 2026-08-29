# app/Fetch/fetch_factory.py
"""Runtime selection, deferred so the unused runtime's dependency stays optional.

Keeping this behind a factory is what makes the asyncio-vs-Crawlee decision
reversible: both implement FetchClient, so nothing upstream of here knows which
one is running.
"""

from app.Fetch.base_client import FetchClient
from config.settings import settings


def get_fetch_client(runtime: str | None = None) -> FetchClient:
    name = (runtime or settings.FETCH_RUNTIME).lower()

    if name == "asyncio":
        from app.Fetch.AsyncioFetchClient import AsyncioFetchClient

        return AsyncioFetchClient()

    if name == "crawlee":
        from app.Fetch.CrawleeFetchClient import CrawleeFetchClient

        return CrawleeFetchClient()

    raise ValueError(f"Unknown fetch runtime: {name!r}. Expected 'asyncio' or 'crawlee'.")
