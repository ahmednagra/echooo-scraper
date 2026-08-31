# tests/test_ports_and_routing.py
"""The kernel boundary, the routing table, and the field qualifiers."""

import re

import pytest

from app.Admission.Providers.config_provider import ConfigPolicyStore
from app.Core.RawStore.Providers.local_provider import LocalRawStoreProvider
from app.Domain.enums import FetchOutcome, Platform
from app.Domain.field import (
    Comparability,
    Field,
    FieldState,
    Precision,
    absent,
    ambiguous_views,
    failed,
    observed,
    withheld,
)
from app.Domain.routing import (
    DEFAULT_MAX_ATTEMPTS,
    Destination,
    ReasonCode,
    every_outcome_is_routed,
    route,
)
from app.Fetch.AsyncioFetchClient import AsyncioFetchClient
from app.Platforms.Instagram.InstagramAdapter import InstagramAdapter
from app.Ports import PlatformPort, PolicyPort, Ports, RawStorePort, TransportPort

# --- ports ---------------------------------------------------------------


def test_real_implementations_satisfy_their_protocols() -> None:
    """Structural, not nominal — none of these inherit from a Port."""
    assert isinstance(InstagramAdapter(), PlatformPort)
    assert isinstance(AsyncioFetchClient(), TransportPort)
    assert isinstance(LocalRawStoreProvider("."), RawStorePort)
    assert isinstance(ConfigPolicyStore(), PolicyPort)


def test_ports_is_one_object_with_every_field_optional() -> None:
    """The whole point: a test names only what it exercises, and adding port #7
    never touches an existing call site."""
    assert Ports().transport is None
    bundle = Ports(transport=AsyncioFetchClient())
    assert bundle.transport is not None
    assert bundle.rawstore is None


def test_missing_port_fails_with_a_useful_message() -> None:
    """Not an AttributeError three frames deep in a fetch loop."""
    with pytest.raises(ValueError, match="rawstore"):
        Ports().require("rawstore")


def test_supplied_port_is_returned() -> None:
    client = AsyncioFetchClient()
    assert Ports(transport=client).require("transport") is client


# --- routing: rule 1, every ending is a real ending -----------------------


def test_every_outcome_has_a_destination() -> None:
    """A box with arrows in and none out is a hole, not a design."""
    assert every_outcome_is_routed()
    for outcome in FetchOutcome:
        assert route(outcome).destination in set(Destination)


def test_an_unmapped_outcome_goes_to_a_human_never_to_done() -> None:
    class Rogue:
        value = "rogue"

    routing = route(Rogue())  # type: ignore[arg-type]
    assert routing.destination is Destination.NEEDS_DECISION
    assert routing.reason is ReasonCode.UNCLASSIFIED


@pytest.mark.parametrize(
    ("outcome", "destination"),
    [
        (FetchOutcome.OK, Destination.DONE),
        (FetchOutcome.NOT_FOUND, Destination.DONE),
        (FetchOutcome.GONE, Destination.DONE),
        (FetchOutcome.RATE_LIMITED, Destination.RETRY),
        (FetchOutcome.CHALLENGE, Destination.RETRY),
        (FetchOutcome.BLOCKED, Destination.RETRY),
        (FetchOutcome.TRANSPORT_ERROR, Destination.RETRY),
        (FetchOutcome.PARSE_ERROR, Destination.QUARANTINE),
    ],
)
def test_routing_table(outcome: FetchOutcome, destination: Destination) -> None:
    assert route(outcome).destination is destination


def test_a_deleted_account_is_a_success_not_a_retry() -> None:
    routing = route(FetchOutcome.NOT_FOUND)
    assert routing.destination is Destination.DONE
    assert routing.retryable is False


def test_parse_error_is_held_not_lost() -> None:
    """The bytes are already saved, so this is the cheap failure — fix the
    parser and replay at zero network cost."""
    assert route(FetchOutcome.PARSE_ERROR).destination is Destination.QUARANTINE


def test_exhausted_retries_become_dead_letter() -> None:
    assert route(FetchOutcome.BLOCKED, attempts=1).destination is Destination.RETRY
    assert route(FetchOutcome.BLOCKED, attempts=DEFAULT_MAX_ATTEMPTS).destination is Destination.DEAD_LETTER
    assert route(FetchOutcome.BLOCKED, attempts=DEFAULT_MAX_ATTEMPTS).reason is ReasonCode.RETRY_EXHAUSTED


def test_terminal_outcomes_never_exhaust() -> None:
    """Attempts must not turn a correct answer into a dead letter."""
    assert route(FetchOutcome.OK, attempts=99).destination is Destination.DONE
    assert route(FetchOutcome.NOT_FOUND, attempts=99).destination is Destination.DONE


# --- routing: refusals are not failures ----------------------------------


def test_paused_platform_requeues() -> None:
    routing = route(FetchOutcome.REFUSED, platform_state="paused")
    assert routing.destination is Destination.RETRY
    assert routing.reason is ReasonCode.PLATFORM_PAUSED


def test_disabled_platform_waits_for_a_person() -> None:
    """Requeueing work for a platform stopped on legal advice is wrong. So is
    dropping it."""
    routing = route(FetchOutcome.REFUSED, platform_state="disabled")
    assert routing.destination is Destination.NEEDS_DECISION
    assert routing.reason is ReasonCode.PLATFORM_DISABLED


def test_a_refusal_spends_no_budget() -> None:
    """Otherwise a paused platform drags down the success rate that sizes the
    address fleet, and we buy addresses to fix a phantom."""
    assert route(FetchOutcome.REFUSED, platform_state="paused").spends_budget is False
    assert route(FetchOutcome.REFUSED, platform_state="disabled").spends_budget is False
    assert route(FetchOutcome.BLOCKED).spends_budget is True


# --- field qualifiers ----------------------------------------------------


def test_three_kinds_of_missing_are_distinguishable() -> None:
    """Without this they all collapse into None and every downstream average is
    quietly wrong."""
    assert absent().state is FieldState.ABSENT
    assert withheld().state is FieldState.WITHHELD
    assert failed().state is FieldState.FAILED
    assert len({absent().state, withheld().state, failed().state}) == 3


def test_a_real_zero_is_not_a_missing_value() -> None:
    zero = observed(0)
    assert zero.value == 0
    assert zero.is_usable is True
    assert failed().is_usable is False


def test_only_seen_values_are_usable() -> None:
    assert observed(100).is_usable is True
    assert Field(value=5, state=FieldState.CALCULATED).is_usable is True
    assert absent().is_usable is False
    assert withheld().is_usable is False


def test_rounded_counts_are_flagged() -> None:
    assert observed(1_200_000, precision=Precision.ROUNDED).precision is Precision.ROUNDED


def test_views_carry_their_ambiguity() -> None:
    """Instagram publishes two numbers for one clip that differ ~4x. A client
    cross-checking against their own dashboard must be told, not surprised."""
    field = ambiguous_views(98_431_045)
    assert field.comparability is Comparability.INCOMPARABLE
    assert field.value == 98_431_045
    assert "4x" in (field.note or "")


def test_serialisation_carries_the_qualifiers() -> None:
    payload = observed(500, provenance="instagram/profile/2026/08/30/abc.json").to_dict()
    assert payload["value"] == 500
    assert payload["state"] == "observed"
    assert payload["precision"] == "exact"
    assert payload["comparability"] == "platform_only"
    assert payload["provenance"].endswith("abc.json")


def test_absent_omits_provenance_rather_than_faking_it() -> None:
    assert "provenance" not in absent("platform does not publish this").to_dict()


# --- platform scaffolds --------------------------------------------------


@pytest.mark.parametrize(
    ("module", "cls", "platform", "url"),
    [
        ("app.Platforms.Tiktok.TiktokAdapter", "TiktokAdapter", Platform.TIKTOK, "https://www.tiktok.com/@mrbeast"),
        (
            "app.Platforms.Youtube.YoutubeAdapter",
            "YoutubeAdapter",
            Platform.YOUTUBE,
            "https://www.youtube.com/@MrBeast",
        ),
    ],
)
def test_generated_scaffold_is_wired_to_its_own_platform(module: str, cls: str, platform: Platform, url: str) -> None:
    """The generator once left Platform.TEMPLATE in place, which would have
    tagged every record from a new adapter with the wrong platform."""
    import importlib

    adapter = getattr(importlib.import_module(module), cls)()
    assert adapter.platform is platform
    assert adapter.category == platform.value
    assert adapter.pattern.match(url)
    assert isinstance(adapter, PlatformPort)


def test_scaffolds_are_not_routable_until_they_work() -> None:
    """A registered platform with a stub adapter would fail deep in the fetch
    loop after spending an address, instead of being refused for free."""
    from app.Platforms.registry import supported_platforms

    assert supported_platforms() == ["instagram"]


def test_template_is_never_capturable() -> None:
    policy = ConfigPolicyStore()
    assert policy.get("template").state.value == "disabled"


def test_template_pattern_is_not_a_real_domain() -> None:
    """If the template's placeholder ever matched a live host, a copy-paste
    mistake would point real traffic at it."""
    from app.Platforms._Template.TemplateAdapter import TemplateAdapter

    assert re.search(r"example\\?\.com", TemplateAdapter.pattern.pattern)
