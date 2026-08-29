# app/Core/RawStore/rawstore_keys.py
import hashlib
from datetime import UTC, datetime

from app.Domain.entities import AccountRef


def build(ref: AccountRef, parser: str, *, captured_at: datetime | None = None) -> str:
    """Deterministic, date-partitioned key.

    Date prefix first so lifecycle rules and reparse-by-day scans stay cheap;
    hashed identity so an arbitrarily long handle can never blow the key limit.
    """
    stamp = captured_at or datetime.now(UTC)
    digest = hashlib.sha256(ref.cache_key().encode()).hexdigest()[:16]
    return f"{ref.platform.value}/{parser}/{stamp:%Y/%m/%d}/{digest}-{stamp:%H%M%S%f}.json"
