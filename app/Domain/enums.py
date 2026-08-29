# app/Domain/enums.py
from enum import StrEnum


class Platform(StrEnum):
    INSTAGRAM = "instagram"
    TIKTOK = "tiktok"
    YOUTUBE = "youtube"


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
    """

    OK = "ok"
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
