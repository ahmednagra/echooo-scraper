# app/Egress/TokenBucket.py
import asyncio
import time
from dataclasses import dataclass


@dataclass
class TokenBucket:
    """Per-IP request budget.

    This replaces Scrapy's AutoThrottle deliberately. AutoThrottle reacts to
    latency, but Instagram's defence is a fast 200 with an empty body — latency
    stays flat while the success rate collapses. Budget on requests, not timing.
    """

    capacity: int
    refill_per_second: float
    _tokens: float = 0.0
    _last: float = 0.0

    def __post_init__(self) -> None:
        self._tokens = float(self.capacity)
        self._last = time.monotonic()

    def _refill(self) -> None:
        now = time.monotonic()
        self._tokens = min(self.capacity, self._tokens + (now - self._last) * self.refill_per_second)
        self._last = now

    def try_take(self) -> bool:
        self._refill()
        if self._tokens >= 1.0:
            self._tokens -= 1.0
            return True
        return False

    async def take(self) -> None:
        while not self.try_take():
            await asyncio.sleep(max(0.05, 1.0 / self.refill_per_second))

    @classmethod
    def per_hour(cls, requests_per_hour: int, burst: int) -> "TokenBucket":
        return cls(capacity=burst, refill_per_second=requests_per_hour / 3600.0)
