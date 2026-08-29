# app/Admission/Providers/config_provider.py
"""Static defaults from config/platforms.py. Lowest precedence.

This is the only store allowed to answer for every platform, because something
has to be the floor. A platform absent from PLATFORM_CONFIG entirely is treated
as DISABLED rather than ENABLED - an unknown platform is one nobody has set a
budget for, and defaulting it on is how unbudgeted spend starts.
"""

from app.Admission.Providers.base_provider import PolicyStore, StateRecord
from app.Core.Logger import logger
from app.Domain.enums import PlatformState
from config.platforms import PLATFORM_CONFIG


class ConfigPolicyStore(PolicyStore):
    name = "config"

    def get(self, platform: str) -> StateRecord | None:
        cfg = PLATFORM_CONFIG.get(platform.lower())
        if cfg is None:
            return StateRecord(
                state=PlatformState.DISABLED,
                reason="no entry in config/platforms.py",
                actor="config",
            )

        raw = str(cfg.get("state", PlatformState.ENABLED.value)).lower()
        try:
            state = PlatformState(raw)
        except ValueError:
            logger.error("config/platforms.py: %r has invalid state %r - treating as disabled", platform, raw)
            state = PlatformState.DISABLED

        return StateRecord(state=state, reason="static default", actor="config")

    def all(self) -> dict[str, StateRecord]:
        out: dict[str, StateRecord] = {}
        for slug in PLATFORM_CONFIG:
            record = self.get(slug)
            if record is not None:
                out[slug] = record
        return out
