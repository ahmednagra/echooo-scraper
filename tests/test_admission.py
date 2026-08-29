# tests/test_admission.py
"""Admission gate: which platforms may be captured, and what happens to refused work."""

import pytest

from app.Admission.PlatformPolicy import CAPTURE, REPLAY, PlatformPolicy, reset_policy
from app.Admission.Providers.base_provider import PolicyStore, StateRecord
from app.Admission.Providers.config_provider import ConfigPolicyStore
from app.Admission.Providers.env_provider import DISABLED_VAR, STATE_VAR, EnvPolicyStore
from app.Domain.enums import PlatformState


class FakeStore(PolicyStore):
    def __init__(self, name: str, records: dict[str, StateRecord]) -> None:
        self.name = name
        self._records = records

    def get(self, platform: str) -> StateRecord | None:
        return self._records.get(platform.lower())

    def all(self) -> dict[str, StateRecord]:
        return dict(self._records)


def _policy(*layers: dict[str, PlatformState]) -> PlatformPolicy:
    return PlatformPolicy(
        stores=[
            FakeStore(f"s{i}", {k: StateRecord(state=v, reason=f"from s{i}") for k, v in layer.items()})
            for i, layer in enumerate(layers)
        ]
    )


# --- precedence ----------------------------------------------------------


def test_first_store_with_an_opinion_wins() -> None:
    policy = _policy({"instagram": PlatformState.DISABLED}, {"instagram": PlatformState.ENABLED})
    assert policy.admit("instagram").admitted is False


def test_lower_store_answers_when_higher_is_silent() -> None:
    policy = _policy({}, {"instagram": PlatformState.ENABLED})
    decision = policy.admit("instagram")
    assert decision.admitted is True
    assert decision.source == "s1"


def test_unknown_platform_is_refused_not_allowed() -> None:
    """An unknown platform is one nobody budgeted for. Defaulting it on is how
    unbudgeted spend starts, so the fallback must refuse."""
    decision = _policy({}).admit("mystery")
    assert decision.admitted is False
    assert decision.state is PlatformState.DISABLED
    assert decision.source == "fallback"


# --- states --------------------------------------------------------------


@pytest.mark.parametrize(
    ("state", "capture", "replay"),
    [
        (PlatformState.ENABLED, True, True),
        (PlatformState.PAUSED, False, True),
        (PlatformState.REPLAY_ONLY, False, True),
        (PlatformState.DISABLED, False, False),
    ],
)
def test_intent_is_honoured_per_state(state: PlatformState, capture: bool, replay: bool) -> None:
    policy = _policy({"instagram": state})
    assert policy.admit("instagram", CAPTURE).admitted is capture
    assert policy.admit("instagram", REPLAY).admitted is replay


def test_paused_still_allows_replay() -> None:
    """A platform is usually paused *because* its parser broke, and replay is
    how that gets fixed. Blocking replay while paused would block the repair."""
    assert _policy({"instagram": PlatformState.PAUSED}).admit("instagram", REPLAY).admitted is True


def test_disabled_blocks_replay_too() -> None:
    """DISABLED is the compliance state. It must stop reprocessing, not just fetching."""
    assert _policy({"instagram": PlatformState.DISABLED}).admit("instagram", REPLAY).admitted is False


# --- queue disposition ---------------------------------------------------


def test_paused_work_is_requeued_not_dropped() -> None:
    assert _policy({"instagram": PlatformState.PAUSED}).admit("instagram").disposition == "requeue"


def test_disabled_work_is_held_for_a_human() -> None:
    """Requeueing work for a platform stopped on legal advice is wrong; so is
    dropping it. It waits for a person."""
    assert _policy({"instagram": PlatformState.DISABLED}).admit("instagram").disposition == "hold"


def test_admitted_work_proceeds() -> None:
    assert _policy({"instagram": PlatformState.ENABLED}).admit("instagram").disposition == "proceed"


# --- environment kill switch ---------------------------------------------


def test_disabled_list_stops_a_platform(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(DISABLED_VAR, "tiktok, youtube")
    store = EnvPolicyStore()
    assert store.get("tiktok").state is PlatformState.DISABLED
    assert store.get("youtube").state is PlatformState.DISABLED
    assert store.get("instagram") is None


def test_state_var_sets_a_precise_state(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(STATE_VAR, "instagram=replay_only")
    assert EnvPolicyStore().get("instagram").state is PlatformState.REPLAY_ONLY


def test_precise_form_wins_over_the_blunt_one(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(DISABLED_VAR, "instagram")
    monkeypatch.setenv(STATE_VAR, "instagram=paused")
    assert EnvPolicyStore().get("instagram").state is PlatformState.PAUSED


def test_a_typo_fails_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    """An unparseable override means someone was trying to stop something.
    Refusing is the safe reading; failing open would ignore the attempt."""
    monkeypatch.setenv(STATE_VAR, "instagram=enabledd")
    assert EnvPolicyStore().get("instagram").state is PlatformState.DISABLED


def test_env_outranks_config(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(DISABLED_VAR, "instagram")
    reset_policy()
    policy = PlatformPolicy(stores=[EnvPolicyStore(), ConfigPolicyStore()])
    decision = policy.admit("instagram")
    assert decision.admitted is False
    assert decision.source == "env"
    reset_policy()


def test_env_is_empty_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(DISABLED_VAR, raising=False)
    monkeypatch.delenv(STATE_VAR, raising=False)
    assert EnvPolicyStore().all() == {}


# --- shipped configuration ----------------------------------------------


def test_only_instagram_ships_enabled() -> None:
    """The two unbuilt adapters must not be capturable. A platform with no
    adapter that is nonetheless admitted would fail deep in the fetch loop
    after spending an address, instead of being refused for free."""
    policy = PlatformPolicy(stores=[ConfigPolicyStore()])
    assert policy.is_enabled("instagram") is True
    assert policy.is_enabled("tiktok") is False
    assert policy.is_enabled("youtube") is False


def test_snapshot_covers_every_configured_platform() -> None:
    snapshot = PlatformPolicy(stores=[ConfigPolicyStore()]).snapshot()
    assert {"instagram", "tiktok", "youtube"} <= set(snapshot)
    assert all(d.reason for d in snapshot.values())


def test_decision_renders_readably() -> None:
    text = str(_policy({"tiktok": PlatformState.PAUSED}).admit("tiktok"))
    assert "tiktok" in text and "refused" in text and "paused" in text
