# app/Core/RawStore/base_provider.py
from abc import ABC, abstractmethod


class RawStoreProvider(ABC):
    """Immutable store for raw responses, written before any parsing happens.

    This is the seam that makes fetch and parse independent. A parser break
    becomes a replay over stored blobs instead of a re-scrape.
    """

    name: str

    @abstractmethod
    async def write(self, key: str, body: bytes) -> str: ...

    @abstractmethod
    async def read(self, key: str) -> bytes: ...
