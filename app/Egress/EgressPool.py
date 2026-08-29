# app/Egress/EgressPool.py
from app.Core.Logger import logger
from app.Domain.enums import EJECT_EGRESS_OUTCOMES, FetchOutcome
from app.Egress.Providers.base_provider import EgressLease, EgressProvider
from app.Egress.Providers.direct_provider import DirectProvider
from config.platforms import PLATFORM_CONFIG
from config.settings import settings

_PROVIDERS: dict[str, type[EgressProvider]] = {
    "direct": DirectProvider,
}


class EgressPool:
    """Front door to every network identity, and the only place cost is counted.

    Cost-per-successful-record lives here rather than in the fetch loop because a
    rising failure rate is invisible on a request counter — it only shows up when
    you divide spend by successes.
    """

    def __init__(self) -> None:
        self._providers: dict[str, EgressProvider] = {}
        self._bytes: int = 0
        self._successes: int = 0
        self._failures: int = 0

    def _provider_for(self, platform: str) -> EgressProvider:
        cfg = PLATFORM_CONFIG.get(platform, {})
        name = str(cfg.get("egress_provider", settings.EGRESS_PROVIDER))
        if name not in _PROVIDERS:
            logger.warning("Egress provider %r unavailable, falling back to direct", name)
            name = "direct"
        if name not in self._providers:
            self._providers[name] = _PROVIDERS[name]()
        return self._providers[name]

    async def acquire(self, platform: str) -> EgressLease:
        return await self._provider_for(platform).acquire(platform)

    async def release(self, platform: str, lease: EgressLease, outcome: FetchOutcome, bytes_in: int) -> None:
        self._bytes += bytes_in
        if outcome is FetchOutcome.OK:
            self._successes += 1
        else:
            self._failures += 1

        healthy = outcome not in EJECT_EGRESS_OUTCOMES
        if not healthy:
            logger.warning("Ejecting egress %s after %s", lease.egress_id, outcome.value)
        await self._provider_for(platform).release(lease, healthy=healthy)

    def stats(self) -> dict[str, float | int]:
        attempts = self._successes + self._failures
        return {
            "attempts": attempts,
            "successes": self._successes,
            "failures": self._failures,
            "success_rate": round(self._successes / attempts, 4) if attempts else 0.0,
            "bytes": self._bytes,
            "bytes_per_success": round(self._bytes / self._successes, 1) if self._successes else 0.0,
        }
