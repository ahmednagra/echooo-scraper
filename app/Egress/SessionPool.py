# app/Egress/SessionPool.py
"""Network identities, kept deliberately separate from network egress.

Both mature references split these concerns the same way, and independently:
Crawlee ships SessionPool alongside a distinct ProxyConfiguration, and
TikTok-Api maintains a pool of sessions each carrying its own cookies, tokens
and proxy, with is_valid health tracking and _recover_sessions() recovery.

The reason is that an identity (cookie jar, ms_token/csrf, header profile)
outlives any single IP, and one IP serves many identities over time. Conflating
them means a single challenge burns a healthy IP, and a single IP block burns a
warm cookie jar.

Sticky binding: while a session is healthy it keeps its egress_id. The cookies
were issued to that IP, and rotating the IP underneath a live cookie jar is
itself a detection signal.
"""

import secrets
import time
from dataclasses import dataclass, field

import orjson

from app.Core.Logger import logger
from app.Domain.enums import EJECT_SESSION_OUTCOMES, FetchOutcome

MAX_CONSECUTIVE_FAILURES = 3


@dataclass
class Session:
    """One network identity."""

    session_id: str
    platform: str
    impersonate: str | None = None
    cookies: dict[str, str] = field(default_factory=dict)
    headers: dict[str, str] = field(default_factory=dict)
    tokens: dict[str, str] = field(default_factory=dict)
    egress_id: str | None = None
    is_valid: bool = True
    consecutive_failures: int = 0
    uses: int = 0
    created_at: float = field(default_factory=time.time)
    last_used_at: float = 0.0

    def record(self, outcome: FetchOutcome) -> None:
        self.uses += 1
        self.last_used_at = time.time()

        if outcome is FetchOutcome.OK:
            self.consecutive_failures = 0
            return

        if outcome in EJECT_SESSION_OUTCOMES:
            self.is_valid = False
            return

        self.consecutive_failures += 1
        if self.consecutive_failures >= MAX_CONSECUTIVE_FAILURES:
            self.is_valid = False

    def to_dict(self) -> dict:
        return {
            "session_id": self.session_id,
            "platform": self.platform,
            "impersonate": self.impersonate,
            "cookies": self.cookies,
            "headers": self.headers,
            "tokens": self.tokens,
            "egress_id": self.egress_id,
            "uses": self.uses,
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Session":
        return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})


class SessionPool:
    """Fixed-size pool of identities per platform, with recovery.

    Sized rather than unbounded on purpose: a fresh identity per request is as
    anomalous as a single identity for a million, and warming a session has a
    cost you want to amortise.
    """

    def __init__(self, size: int = 8) -> None:
        self._size = size
        self._sessions: dict[str, list[Session]] = {}
        self._cursor: dict[str, int] = {}

    def _sessions_for(self, platform: str, impersonate: str | None) -> list[Session]:
        if platform not in self._sessions:
            self._sessions[platform] = [self._new(platform, impersonate) for _ in range(self._size)]
            self._cursor[platform] = 0
        return self._sessions[platform]

    def _new(self, platform: str, impersonate: str | None) -> Session:
        return Session(session_id=f"{platform}:{secrets.token_hex(6)}", platform=platform, impersonate=impersonate)

    def acquire(self, platform: str, impersonate: str | None = None) -> Session:
        """Round-robin over healthy sessions, recovering the pool if all are dead."""
        sessions = self._sessions_for(platform, impersonate)

        for _ in range(len(sessions)):
            index = self._cursor[platform] % len(sessions)
            self._cursor[platform] = index + 1
            candidate = sessions[index]
            if candidate.is_valid:
                return candidate

        self.recover(platform, impersonate)
        return self._sessions[platform][0]

    def release(self, session: Session, outcome: FetchOutcome) -> None:
        session.record(outcome)
        if not session.is_valid:
            logger.warning(
                "Session %s retired after %s (uses=%d, failures=%d)",
                session.session_id,
                outcome.value,
                session.uses,
                session.consecutive_failures,
            )

    def recover(self, platform: str, impersonate: str | None = None) -> None:
        """Replace every retired identity. Mirrors TikTok-Api's _recover_sessions()."""
        sessions = self._sessions.get(platform)
        if not sessions:
            return

        replaced = 0
        for index, session in enumerate(sessions):
            if not session.is_valid:
                sessions[index] = self._new(platform, impersonate or session.impersonate)
                replaced += 1

        if replaced:
            logger.info("Recovered %d/%d sessions for %s", replaced, len(sessions), platform)

    def healthy_count(self, platform: str) -> int:
        return sum(1 for s in self._sessions.get(platform, []) if s.is_valid)

    def platforms(self) -> list[str]:
        return sorted(self._sessions)

    def dump(self) -> bytes:
        """Persist warm identities across restarts, as instagrapi does with settings."""
        return orjson.dumps(
            {platform: [s.to_dict() for s in sessions if s.is_valid] for platform, sessions in self._sessions.items()}
        )

    def load(self, blob: bytes) -> None:
        data = orjson.loads(blob)
        for platform, raw_sessions in data.items():
            self._sessions[platform] = [Session.from_dict(raw) for raw in raw_sessions]
            self._cursor.setdefault(platform, 0)
        logger.info("Loaded sessions for %d platform(s)", len(data))
