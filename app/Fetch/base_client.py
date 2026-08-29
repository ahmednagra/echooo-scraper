# app/Fetch/base_client.py
from abc import ABC, abstractmethod
from collections.abc import Sequence

from app.Domain.entities import AccountRef, FetchResult


class FetchClient(ABC):
    """Runtime-agnostic fetch contract.

    Both implementations drive the identical PlatformAdapter, write to the identical
    rawstore and return the identical FetchResult — so the runtime choice stays
    reversible rather than becoming load-bearing.
    """

    name: str

    @abstractmethod
    async def fetch_many(self, platform: str, identifiers: Sequence[str]) -> list[FetchResult]: ...

    @abstractmethod
    async def aclose(self) -> None: ...


async def persist_and_classify(
    adapter,
    ref: AccountRef,
    request,
    status_code: int,
    body: bytes,
    egress_id: str,
    elapsed_ms: int,
) -> FetchResult:
    """Shared post-fetch path: classify, then persist raw BEFORE parsing.

    Order matters. Writing raw first means a parser that throws still leaves the
    bytes recoverable; parsing first and discarding on failure loses them.
    """
    from app.Core.RawStore import rawstore_keys
    from app.Core.RawStore.rawstore_factory import get_rawstore
    from app.Domain.enums import FetchOutcome

    outcome = adapter.classify(status_code, body)

    raw_key: str | None = None
    if outcome is FetchOutcome.OK:
        raw_key = await get_rawstore().write(rawstore_keys.build(ref, request.parser), body)

    return FetchResult(
        request=request,
        outcome=outcome,
        status_code=status_code,
        body=body,
        egress_id=egress_id,
        elapsed_ms=elapsed_ms,
        raw_key=raw_key,
    )
