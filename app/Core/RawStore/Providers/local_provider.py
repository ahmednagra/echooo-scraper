# app/Core/RawStore/Providers/local_provider.py
import asyncio
from pathlib import Path

from app.Core.RawStore.base_provider import RawStoreProvider


class LocalRawStoreProvider(RawStoreProvider):
    """Filesystem-backed. Development and tests only — GCS is the production peer."""

    name = "local"

    def __init__(self, root: str) -> None:
        self._root = Path(root)

    async def write(self, key: str, body: bytes) -> str:
        def _write() -> str:
            path = self._root / key
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(body)
            return key

        return await asyncio.to_thread(_write)

    async def read(self, key: str) -> bytes:
        return await asyncio.to_thread((self._root / key).read_bytes)
