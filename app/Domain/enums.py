# app/Domain/enums.py
from enum import StrEnum


class Platform(StrEnum):
    #: Not a real platform. The scaffold under app/Platforms/_Template/ needs a
    #: member to typecheck against; it is never registered and never capturable.
    TEMPLATE = "template"

    INSTAGRAM = "instagram"
    TIKTOK = "tiktok"
    YOUTUBE = "youtube"


class PlatformState(StrEnum):
    """Operational state of one platform. Four states, each with a real trigger.

    Binary on/off is not enough. The three ways a platform stops being scraped
    in practice need different handling of the work already queued:

      ENABLED      normal operation
      PAUSED       platform broke, we are fixing it. Queued work STAYS queued
                   and resumes when re-enabled. Nothing is lost
      REPLAY_ONLY  no network at all, but stored bytes can still be re-parsed.
                   This is the state to sit in while fixing a parser, because
                   replay is safe and live traffic is not
      DISABLED     off under policy - compliance, legal, or cost. Queued work
                   is held for a human rather than retried or dropped
    """

    ENABLED = "enabled"
    PAUSED = "paused"
    REPLAY_ONLY = "replay_only"
    DISABLED = "disabled"


#: States in which a live network capture may proceed.
CAPTURE_ALLOWED_STATES = frozenset({PlatformState.ENABLED})

#: States in which replaying stored bytes through a parser is still allowed.
#: PAUSED is included deliberately: a paused platform is usually paused *because*
#: its parser is broken, and replay is how that gets fixed.
REPLAY_ALLOWED_STATES = frozenset({PlatformState.ENABLED, PlatformState.PAUSED, PlatformState.REPLAY_ONLY})


class FetchOutcome(StrEnum):
    """Classification drives retry policy, health scoring and cost accounting.

    The three-way split between RATE_LIMITED, CHALLENGE and BLOCKED is the lesson
    every mature scraper converges on, and each demands a different recovery:

      RATE_LIMITED  back off; both the IP and the identity are still good
      CHALLENGE     the *identity* is burned (checkpoint/captcha); rotate the
                    session, keep the IP  -- instagrapi dedicates challenge.py to this
      BLOCKED       the *IP* is burned; eject it, keep the session

    Collapsing CHALLENGE into BLOCKED throws away good IPs; collapsing it into
    RATE_LIMITED retries forever against a dead cookie jar.

    REFUSED is different in kind from all of these: it means the admission gate
    declined before anything was spent. No address was leased, no identity used,
    no byte transferred. It must never penalise a session or an address, and
    retrying it in-loop is pointless - the platform's state will not change
    within one attempt loop.
    """

    OK = "ok"
    REFUSED = "refused"
    RATE_LIMITED = "rate_limited"
    CHALLENGE = "challenge"
    BLOCKED = "blocked"
    NOT_FOUND = "not_found"
    GONE = "gone"
    TRANSPORT_ERROR = "transport_error"
    PARSE_ERROR = "parse_error"


RETRYABLE_OUTCOMES = frozenset(
    {FetchOutcome.RATE_LIMITED, FetchOutcome.CHALLENGE, FetchOutcome.BLOCKED, FetchOutcome.TRANSPORT_ERROR}
)

#: Burn the network identity (cookies, tokens), keep the IP.
EJECT_SESSION_OUTCOMES = frozenset({FetchOutcome.CHALLENGE})

#: Burn the IP, keep the identity.
EJECT_EGRESS_OUTCOMES = frozenset({FetchOutcome.BLOCKED})

#: Terminal for this account — never retry, and do not penalise IP or session.
TERMINAL_OUTCOMES = frozenset({FetchOutcome.OK, FetchOutcome.NOT_FOUND, FetchOutcome.GONE})

#: Nothing was spent reaching this outcome, so nothing may be charged or blamed
#: for it. Keeps a paused platform from silently poisoning pool health metrics.
NO_SPEND_OUTCOMES = frozenset({FetchOutcome.REFUSED})
