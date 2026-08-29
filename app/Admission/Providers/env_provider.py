# app/Admission/Providers/env_provider.py
"""Environment kill switch. Highest precedence, deliberately.

This is the 3am control: no database, no deploy, no code change. Set the
variable, restart the workers, the platform stops. It outranks every other
source precisely because the situations that need it are the ones where the
normal control plane is part of the problem.

    ECHOOO_DISABLED_PLATFORMS=tiktok,youtube
        The simple form. Anything listed is DISABLED. Typeable under pressure,
        which is the whole point.

    ECHOOO_PLATFORM_STATE=instagram=replay_only,tiktok=paused
        The precise form, when the blunt one is wrong.

Both may be set; the precise form wins for platforms named in both.
"""

import os

from app.Admission.Providers.base_provider import PolicyStore, StateRecord
from app.Core.Logger import logger
from app.Domain.enums import PlatformState

DISABLED_VAR = "ECHOOO_DISABLED_PLATFORMS"
STATE_VAR = "ECHOOO_PLATFORM_STATE"


class EnvPolicyStore(PolicyStore):
    name = "env"

    def __init__(self) -> None:
        self._records = self._read()

    def _read(self) -> dict[str, StateRecord]:
        records: dict[str, StateRecord] = {}

        for slug in _split(os.getenv(DISABLED_VAR, "")):
            records[slug] = StateRecord(
                state=PlatformState.DISABLED,
                reason=f"listed in {DISABLED_VAR}",
                actor="env",
            )

        for item in _split(os.getenv(STATE_VAR, "")):
            slug, _, raw = item.partition("=")
            slug = slug.strip().lower()
            if not slug:
                continue
            try:
                state = PlatformState(raw.strip().lower())
            except ValueError:
                # Never fail open on a typo. An unparseable override means someone
                # was trying to stop something; refusing is the safe reading.
                logger.error(
                    "%s: %r is not a valid state for %r - treating as disabled. Valid: %s",
                    STATE_VAR,
                    raw,
                    slug,
                    ", ".join(s.value for s in PlatformState),
                )
                state = PlatformState.DISABLED
            records[slug] = StateRecord(state=state, reason=f"set via {STATE_VAR}", actor="env")

        if records:
            logger.warning(
                "Environment overrides active: %s",
                ", ".join(f"{k}={v.state.value}" for k, v in sorted(records.items())),
            )
        return records

    def get(self, platform: str) -> StateRecord | None:
        return self._records.get(platform.lower())

    def all(self) -> dict[str, StateRecord]:
        return dict(self._records)


def _split(raw: str) -> list[str]:
    return [part.strip() for part in raw.replace(";", ",").split(",") if part.strip()]
