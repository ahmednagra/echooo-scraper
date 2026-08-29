# app/Egress/Providers/base_provider.py
from abc import ABC, abstractmethod
from dataclasses import dataclass

from app.Egress.TokenBucket import TokenBucket


@dataclass
class EgressLease:
    """One acquired network identity: an id, an optional proxy URL, its budget."""

    egress_id: str
    proxy_url: str | None
    bucket: TokenBucket


class EgressProvider(ABC):
    """Source of network identities.

    Implementations: direct (no proxy), residential (bought), modem_farm
    (self-hosted 4G). Kept behind one interface so the fetch layer never knows
    or cares which is in play.
    """

    name: str

    @abstractmethod
    async def acquire(self, platform: str) -> EgressLease: ...

    @abstractmethod
    async def release(self, lease: EgressLease, *, healthy: bool) -> None: ...
