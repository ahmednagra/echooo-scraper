# app/Ports/transport.py
"""Transport: the only thing in the system allowed to open a connection."""

from collections.abc import Sequence
from typing import Protocol, runtime_checkable

from app.Domain.entities import FetchResult


@runtime_checkable
class TransportPort(Protocol):
    """Drives requests. Implemented by AsyncioFetchClient and CrawleeFetchClient."""

    name: str

    async def fetch_many(self, platform: str, identifiers: Sequence[str]) -> list[FetchResult]: ...

    async def aclose(self) -> None: ...
