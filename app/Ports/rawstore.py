# app/Ports/rawstore.py
"""Raw store: immutable bytes, written before anything parses them."""

from typing import Protocol, runtime_checkable


@runtime_checkable
class RawStorePort(Protocol):
    """The seam that makes a parser defect a re-parse instead of a re-scrape."""

    name: str

    async def write(self, key: str, body: bytes) -> str: ...

    async def read(self, key: str) -> bytes: ...
