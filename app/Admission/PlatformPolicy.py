# app/Admission/PlatformPolicy.py
"""The admission gate: may this platform be captured right now?

This is layer L1 in the architecture - it runs *before* a queue row is claimed,
before an address is leased, before an identity is acquired. Checking later
would mean the check costs money to perform, which defeats the purpose of
having it.

Precedence, highest first:

    1. env      the 3am kill switch. No database, no deploy
    2. runtime  the operational control plane - database or Redis   [DESIGNED]
    3. config   static defaults in config/platforms.py

First store with an opinion wins. Only `config` answers for everything.
"""

from dataclasses import dataclass

from app.Admission.Providers.base_provider import PolicyStore, StateRecord
from app.Admission.Providers.config_provider import ConfigPolicyStore
from app.Admission.Providers.env_provider import EnvPolicyStore
from app.Core.Logger import logger
from app.Domain.enums import (
    CAPTURE_ALLOWED_STATES,
    REPLAY_ALLOWED_STATES,
    PlatformState,
)

CAPTURE = "capture"
REPLAY = "replay"


@dataclass(frozen=True, slots=True)
class AdmissionDecision:
    """Why a platform was admitted or refused, in a form worth logging."""

    admitted: bool
    platform: str
    intent: str
    state: PlatformState
    source: str
    reason: str | None = None

    @property
    def disposition(self) -> str:
        """What the queue should do with work for this platform.

        The distinction is the reason PlatformState has four values rather than
        a boolean. Requeueing work for a platform disabled on legal advice is
        wrong; dropping work for a platform paused during a parser fix is also
        wrong. They are different situations and they get different answers.
        """
        if self.admitted:
            return "proceed"
        if self.state is PlatformState.DISABLED:
            return "hold"  # a person decides; never silently retried
        return "requeue"  # PAUSED / REPLAY_ONLY - resumes when re-enabled

    def __str__(self) -> str:
        verb = "admitted" if self.admitted else "refused"
        why = f" ({self.reason})" if self.reason else ""
        return f"{self.platform} {verb} for {self.intent}: {self.state.value} via {self.source}{why}"


class PlatformPolicy:
    def __init__(self, stores: list[PolicyStore] | None = None) -> None:
        # Order is precedence. Runtime store slots between env and config once
        # Postgres exists.
        self._stores = stores if stores is not None else [EnvPolicyStore(), ConfigPolicyStore()]

    def resolve(self, platform: str) -> tuple[StateRecord, str]:
        slug = platform.lower()
        for store in self._stores:
            record = store.get(slug)
            if record is not None:
                return record, store.name

        return (
            StateRecord(state=PlatformState.DISABLED, reason="no store had an opinion", actor="policy"),
            "fallback",
        )

    def _decide(self, platform: str, intent: str) -> AdmissionDecision:
        record, source = self.resolve(platform)
        allowed = CAPTURE_ALLOWED_STATES if intent == CAPTURE else REPLAY_ALLOWED_STATES

        return AdmissionDecision(
            admitted=record.state in allowed,
            platform=platform.lower(),
            intent=intent,
            state=record.state,
            source=source,
            reason=record.reason,
        )

    def admit(self, platform: str, intent: str = CAPTURE) -> AdmissionDecision:
        """A real admission decision. Refusals are logged - work was requested."""
        decision = self._decide(platform, intent)
        if not decision.admitted:
            logger.info("Admission refused - %s", decision)
        return decision

    def is_enabled(self, platform: str) -> bool:
        return self.admit(platform, CAPTURE).admitted

    def snapshot(self, intent: str = CAPTURE) -> dict[str, AdmissionDecision]:
        """Effective state of every platform any store knows about.

        Introspection, not admission - so it does not log. Nobody asked for work
        here, and a status command that emits a refusal line per platform buries
        its own output.
        """
        slugs: set[str] = set()
        for store in self._stores:
            slugs.update(store.all())
        return {slug: self._decide(slug, intent) for slug in sorted(slugs)}


_policy: PlatformPolicy | None = None


def get_policy() -> PlatformPolicy:
    global _policy
    if _policy is None:
        _policy = PlatformPolicy()
    return _policy


def reset_policy() -> None:
    """Drop the cached policy. Tests, and re-reading env after a change."""
    global _policy
    _policy = None
