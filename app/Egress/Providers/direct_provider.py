# app/Egress/Providers/direct_provider.py
from app.Egress.Providers.base_provider import EgressLease, EgressProvider
from app.Egress.TokenBucket import TokenBucket
from config.platforms import PLATFORM_CONFIG


class DirectProvider(EgressProvider):
    """No proxy — the host's own IP.

    Correct for quota-bound official APIs (YouTube Data API) and for local
    development. Never correct for Instagram at volume.
    """

    name = "direct"

    def __init__(self) -> None:
        self._buckets: dict[str, TokenBucket] = {}

    async def acquire(self, platform: str) -> EgressLease:
        if platform not in self._buckets:
            cfg = PLATFORM_CONFIG.get(platform, {})
            self._buckets[platform] = TokenBucket.per_hour(
                requests_per_hour=int(cfg.get("requests_per_ip_per_hour", 60)),
                burst=int(cfg.get("burst", 5)),
            )
        bucket = self._buckets[platform]
        await bucket.take()
        return EgressLease(egress_id="direct:local", proxy_url=None, bucket=bucket)

    async def release(self, lease: EgressLease, *, healthy: bool) -> None:
        return None
