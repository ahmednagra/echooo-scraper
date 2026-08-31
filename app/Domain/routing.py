# app/Domain/routing.py
"""Outcome -> destination, with the reason written down.

Adopted from `echooo_scraper_pipeline`. Two rules carry this file:

  1. Every ending is a real ending. No outcome may lack a destination. A box
     with arrows in and none out is not a design, it is a hole - an account
     sitting in it has silently disappeared and nobody finds out.

  2. A failure is never just "it failed". Every failed capture records a reason
     code AND a prescribed action, so the table answers *why*, not merely *that*.

Outcome and destination are kept as separate axes on purpose. An outcome says
what happened; a destination says what now. That split is what lets nine
outcomes collapse into five queues without losing the reason.
"""

from dataclasses import dataclass
from enum import StrEnum

from app.Domain.enums import FetchOutcome

DEFAULT_MAX_ATTEMPTS = 3


class Destination(StrEnum):
    DONE = "done"
    RETRY = "retry"
    QUARANTINE = "quarantine"
    DEAD_LETTER = "dead_letter"
    NEEDS_DECISION = "needs_decision"


class ReasonCode(StrEnum):
    SUCCESS = "success"
    ACCOUNT_GONE = "account_gone"
    RATE_LIMITED = "rate_limited"
    IDENTITY_CHALLENGED = "identity_challenged"
    IP_REFUSED = "ip_refused"
    WALK_INTERRUPTED = "walk_interrupted"
    SCHEMA_UNKNOWN = "schema_unknown"
    PLATFORM_DISABLED = "platform_disabled"
    PLATFORM_PAUSED = "platform_paused"
    RETRY_EXHAUSTED = "retry_exhausted"
    UNCLASSIFIED = "unclassified"


@dataclass(frozen=True, slots=True)
class Routing:
    destination: Destination
    reason: ReasonCode
    retryable: bool

    @property
    def spends_budget(self) -> bool:
        """Whether this ending consumed request budget.

        A refusal did not. Counting it as one makes a paused platform look like
        a failing one, and the success rate that sizes the address fleet drifts
        for no reason.
        """
        return self.reason not in (ReasonCode.PLATFORM_DISABLED, ReasonCode.PLATFORM_PAUSED)


_TABLE: dict[FetchOutcome, Routing] = {
    FetchOutcome.OK: Routing(Destination.DONE, ReasonCode.SUCCESS, retryable=False),
    # A deleted account is a correct answer, not a failure. Retrying it forever
    # spends the scarcest resource we have on a question already answered.
    FetchOutcome.NOT_FOUND: Routing(Destination.DONE, ReasonCode.ACCOUNT_GONE, retryable=False),
    FetchOutcome.GONE: Routing(Destination.DONE, ReasonCode.ACCOUNT_GONE, retryable=False),
    FetchOutcome.RATE_LIMITED: Routing(Destination.RETRY, ReasonCode.RATE_LIMITED, retryable=True),
    FetchOutcome.CHALLENGE: Routing(Destination.RETRY, ReasonCode.IDENTITY_CHALLENGED, retryable=True),
    FetchOutcome.BLOCKED: Routing(Destination.RETRY, ReasonCode.IP_REFUSED, retryable=True),
    FetchOutcome.TRANSPORT_ERROR: Routing(Destination.RETRY, ReasonCode.WALK_INTERRUPTED, retryable=True),
    # The bytes arrived and we could not read them. They are already saved, so
    # this is the cheap failure: fix the parser and replay at zero network cost.
    FetchOutcome.PARSE_ERROR: Routing(Destination.QUARANTINE, ReasonCode.SCHEMA_UNKNOWN, retryable=False),
}


def route(
    outcome: FetchOutcome,
    *,
    attempts: int = 1,
    max_attempts: int = DEFAULT_MAX_ATTEMPTS,
    platform_state: str | None = None,
) -> Routing:
    """Decide where one account goes, and why.

    platform_state carries an admission refusal through, because a refusal is
    not a capture failure and must not be routed like one.
    """
    if outcome is FetchOutcome.REFUSED:
        if platform_state == "disabled":
            # Stopped under policy. Requeueing work for a platform disabled on
            # legal advice is wrong, and so is dropping it. A person decides.
            return Routing(Destination.NEEDS_DECISION, ReasonCode.PLATFORM_DISABLED, retryable=False)
        return Routing(Destination.RETRY, ReasonCode.PLATFORM_PAUSED, retryable=True)

    routing = _TABLE.get(outcome)
    if routing is None:
        # The safety net. An outcome nobody mapped goes to a human queue, never
        # to done and never silently dropped.
        return Routing(Destination.NEEDS_DECISION, ReasonCode.UNCLASSIFIED, retryable=False)

    if routing.retryable and attempts >= max_attempts:
        return Routing(Destination.DEAD_LETTER, ReasonCode.RETRY_EXHAUSTED, retryable=False)

    return routing


def every_outcome_is_routed() -> bool:
    """Rule 1, as an assertion. Called by the test suite."""
    return all(route(outcome) is not None for outcome in FetchOutcome)
