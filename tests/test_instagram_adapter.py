# tests/test_instagram_adapter.py
"""Pure-path tests. No network, no proxies, no fixtures beyond bytes.

This is the payoff of keeping resolve/build/classify/parse free of I/O: the
logic most likely to break when Instagram changes is also the cheapest to test.
"""

import orjson
import pytest

from app.Domain.enums import FetchOutcome, Platform
from app.Egress.SessionPool import SessionPool
from app.Egress.TokenBucket import TokenBucket
from app.Platforms.Instagram.InstagramAdapter import InstagramAdapter
from app.Platforms.registry import find, resolve_any

adapter = InstagramAdapter()


# --- identity resolution -------------------------------------------------


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        ("nasa", "nasa"),
        ("@nasa", "nasa"),
        ("NASA", "nasa"),
        ("  nasa  ", "nasa"),
        ("https://www.instagram.com/nasa/", "nasa"),
        ("https://instagram.com/nasa", "nasa"),
        ("instagram.com/nasa/?hl=en", "nasa"),
        ("www.instagram.com/nasa", "nasa"),
    ],
)
def test_resolves_handle_forms(given: str, expected: str) -> None:
    assert adapter.resolve(given).handle == expected


def test_resolves_numeric_id() -> None:
    ref = adapter.resolve("528817151")
    assert ref.platform_account_id == "528817151"
    assert ref.handle is None


@pytest.mark.parametrize(
    "given",
    ["", "   ", "https://www.instagram.com/p/Cxyz123/", "https://www.instagram.com/reel/abc/", "bad handle!"],
)
def test_rejects_non_profiles(given: str) -> None:
    with pytest.raises(ValueError):
        adapter.resolve(given)


def test_cache_key_prefers_stable_id() -> None:
    assert adapter.resolve("528817151").cache_key() == "instagram:528817151"
    assert adapter.resolve("nasa").cache_key() == "instagram:nasa"


# --- registry dispatch ---------------------------------------------------


def test_find_routes_bare_url_without_platform() -> None:
    assert isinstance(find("https://www.instagram.com/nasa/"), InstagramAdapter)


def test_resolve_any_infers_platform_from_url() -> None:
    _, ref = resolve_any("https://www.instagram.com/nasa/")
    assert ref.platform is Platform.INSTAGRAM and ref.handle == "nasa"


def test_resolve_any_requires_platform_for_bare_handle() -> None:
    with pytest.raises(ValueError, match="Cannot infer platform"):
        resolve_any("nasa")


# --- outcome classification ----------------------------------------------

_OK_BODY = orjson.dumps(
    {
        "data": {
            "user": {
                "id": "528817151",
                "username": "nasa",
                "full_name": "NASA",
                "biography": "Exploring the universe.",
                "is_verified": True,
                "is_private": False,
                "is_business_account": False,
                "category_name": "Science",
                "external_url": "https://nasa.gov",
                "profile_pic_url_hd": "https://cdn/pic.jpg",
                "edge_followed_by": {"count": 100_400_000},
                "edge_follow": {"count": 79},
                "edge_owner_to_timeline_media": {"count": 4_312},
            }
        }
    }
)


@pytest.mark.parametrize(
    ("status", "body", "expected"),
    [
        (200, _OK_BODY, FetchOutcome.OK),
        # The failure that matters: a healthy status line over a throttled body.
        (200, b"", FetchOutcome.RATE_LIMITED),
        (200, orjson.dumps({"status": "fail"}), FetchOutcome.RATE_LIMITED),
        (200, orjson.dumps({"message": "Please wait a few minutes before you try again."}), FetchOutcome.RATE_LIMITED),
        (200, orjson.dumps({"checkpoint_url": "/challenge/"}), FetchOutcome.CHALLENGE),
        (200, orjson.dumps({"require_login": True}), FetchOutcome.CHALLENGE),
        (200, b"<html>login</html>", FetchOutcome.BLOCKED),
        (403, orjson.dumps({"checkpoint_url": "/challenge/"}), FetchOutcome.CHALLENGE),
        (403, orjson.dumps({"message": "forbidden"}), FetchOutcome.BLOCKED),
        (404, b"", FetchOutcome.NOT_FOUND),
        (429, b"", FetchOutcome.RATE_LIMITED),
        (503, b"", FetchOutcome.TRANSPORT_ERROR),
    ],
)
def test_classify(status: int, body: bytes, expected: FetchOutcome) -> None:
    assert adapter.classify(status, body) is expected


def test_challenge_and_block_are_not_conflated() -> None:
    """A checkpoint burns the identity; a 403 burns the IP. Different recovery."""
    challenge = adapter.classify(403, orjson.dumps({"checkpoint_url": "/challenge/"}))
    blocked = adapter.classify(403, orjson.dumps({"message": "forbidden"}))
    assert challenge is not blocked


# --- parsing -------------------------------------------------------------


def test_parse_extracts_snapshot() -> None:
    ref = adapter.resolve("nasa")
    snap = adapter.parse(_OK_BODY, ref)

    assert snap.platform_account_id == "528817151"
    assert snap.handle == "nasa"
    assert snap.followers == 100_400_000
    assert snap.following == 79
    assert snap.posts_count == 4_312
    assert snap.is_verified is True
    assert snap.category == "Science"
    assert snap.parser_version == "v1"
    assert snap.captured_at is not None


def test_parse_rejects_shape_change_loudly() -> None:
    """A silent None here would poison 30M rows before anyone noticed."""
    with pytest.raises(ValueError):
        adapter.parse(orjson.dumps({"data": {}}), adapter.resolve("nasa"))


# --- session pool --------------------------------------------------------


def test_challenge_retires_session_immediately() -> None:
    pool = SessionPool(size=2)
    session = pool.acquire("instagram")
    pool.release(session, FetchOutcome.CHALLENGE)
    assert session.is_valid is False


def test_rate_limit_tolerates_until_threshold() -> None:
    pool = SessionPool(size=1)
    session = pool.acquire("instagram")
    for _ in range(2):
        pool.release(session, FetchOutcome.RATE_LIMITED)
    assert session.is_valid is True
    pool.release(session, FetchOutcome.RATE_LIMITED)
    assert session.is_valid is False


def test_success_resets_failure_streak() -> None:
    pool = SessionPool(size=1)
    session = pool.acquire("instagram")
    pool.release(session, FetchOutcome.RATE_LIMITED)
    pool.release(session, FetchOutcome.OK)
    assert session.consecutive_failures == 0


def test_pool_recovers_when_all_sessions_dead() -> None:
    pool = SessionPool(size=3)
    for _ in range(3):
        pool.release(pool.acquire("instagram"), FetchOutcome.CHALLENGE)
    assert pool.healthy_count("instagram") == 0

    revived = pool.acquire("instagram")
    assert revived.is_valid is True
    assert pool.healthy_count("instagram") == 3


def test_pool_round_robins_across_identities() -> None:
    pool = SessionPool(size=3)
    seen = {pool.acquire("instagram").session_id for _ in range(3)}
    assert len(seen) == 3


def test_sessions_survive_a_restart() -> None:
    pool = SessionPool(size=2)
    session = pool.acquire("instagram")
    session.cookies["csrftoken"] = "abc123"

    restored = SessionPool(size=2)
    restored.load(pool.dump())
    assert restored.acquire("instagram").cookies["csrftoken"] == "abc123"


# --- request signing -----------------------------------------------------


def test_sign_mirrors_csrf_cookie_into_header() -> None:
    pool = SessionPool(size=1)
    session = pool.acquire("instagram")
    session.cookies["csrftoken"] = "tok123"

    signed = adapter.sign(adapter.build_request(adapter.resolve("nasa")), session)
    assert signed.headers["x-csrftoken"] == "tok123"
    assert "csrftoken=tok123" in signed.headers["cookie"]


def test_sign_is_a_noop_for_a_cold_session() -> None:
    request = adapter.build_request(adapter.resolve("nasa"))
    assert adapter.sign(request, SessionPool(size=1).acquire("instagram")) is request


def test_absorb_warms_session_from_set_cookie() -> None:
    pool = SessionPool(size=1)
    session = pool.acquire("instagram")
    adapter.absorb(session, {"set-cookie": "csrftoken=fromresp; Path=/; mid=XYZ;"}, b"")
    assert session.cookies["csrftoken"] == "fromresp"
    assert session.cookies["mid"] == "XYZ"


# --- rate budget ---------------------------------------------------------


def test_token_bucket_caps_burst() -> None:
    bucket = TokenBucket.per_hour(requests_per_hour=60, burst=5)
    assert sum(bucket.try_take() for _ in range(10)) == 5


def test_token_bucket_refills_over_time() -> None:
    """Drives the clock directly rather than sleeping.

    An earlier version slept 10ms against a 1000/s refill. On Windows
    time.monotonic() has ~15.6ms resolution, so the elapsed time could read as
    zero and no token was minted. It passed by luck rather than by logic.
    """
    bucket = TokenBucket(capacity=2, refill_per_second=10.0)
    assert bucket.try_take() and bucket.try_take()
    assert not bucket.try_take()

    bucket._last -= 1.0  # one second of credit at 10/s
    assert bucket.try_take()


def test_token_bucket_never_exceeds_capacity() -> None:
    bucket = TokenBucket(capacity=3, refill_per_second=10.0)
    bucket._last -= 3600.0  # an hour of credit
    assert sum(bucket.try_take() for _ in range(10)) == 3


# --- dual endpoint modes -------------------------------------------------

_IDENTITY_BODY = orjson.dumps(
    {"user": {"pk": "528817151", "id": "528817151", "username": "NASA", "profile_pic_url": "https://cdn/p.jpg"}}
)


def test_identity_envelope_is_not_misread_as_missing() -> None:
    """users/{id}/info/ returns a bare user, web_profile_info nests under data.

    Matching only the nested shape classified every healthy identity response as
    NOT_FOUND, and the status line was 200 the whole time.
    """
    assert adapter.classify(200, _IDENTITY_BODY) is FetchOutcome.OK


def test_parse_identity_returns_ref_not_snapshot() -> None:
    ref = adapter.parse_identity(_IDENTITY_BODY)
    assert ref.platform_account_id == "528817151"
    assert ref.handle == "nasa"


def test_identity_parse_rejects_partial_payload() -> None:
    with pytest.raises(ValueError):
        adapter.parse_identity(orjson.dumps({"user": {"pk": "1"}}))


def test_profile_mode_targets_the_metrics_endpoint() -> None:
    request = adapter.build_request(adapter.resolve("nasa"), mode="profile")
    assert "web_profile_info" in request.url
    assert request.parser == "profile"


def test_identity_mode_targets_the_cheap_endpoint() -> None:
    request = adapter.build_request(adapter.resolve("528817151"), mode="identity")
    assert request.url.endswith("/528817151/info/")
    assert request.parser == "identity"


def test_identity_mode_requires_a_numeric_id() -> None:
    with pytest.raises(ValueError, match="requires platform_account_id"):
        adapter.build_request(adapter.resolve("nasa"), mode="identity")


def test_profile_mode_requires_a_handle() -> None:
    with pytest.raises(ValueError, match="requires a handle"):
        adapter.build_request(adapter.resolve("528817151"), mode="profile")
