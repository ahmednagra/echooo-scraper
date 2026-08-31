# app/Ports/egress.py
"""Egress: where network addresses come from, and what they cost."""

from typing import Protocol, runtime_checkable

from app.Domain.enums import FetchOutcome


@runtime_checkable
class EgressPort(Protocol):
    """Leases addresses and accounts for their spend.

    Deliberately separate from SessionPort. An address outlives any single
    identity and one address serves many identities; conflating them means a
    challenge burns a healthy IP and a block burns a warm cookie jar.
    """

    async def acquire(self, platform: str) -> object: ...

    async def release(self, platform: str, lease: object, outcome: FetchOutcome, bytes_in: int) -> None: ...

    def stats(self) -> dict[str, float | int]: ...
