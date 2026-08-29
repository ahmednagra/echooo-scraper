# scripts/platforms.py
"""Show the effective capture state of every platform, and where it came from.

    PYTHONPATH=. python scripts/platforms.py
    PYTHONPATH=. python scripts/platforms.py --json

Read-only, deliberately. Until the runtime store exists there is nothing this
could write to that a restart would not discard, and a control that silently
fails to persist is worse than no control. It prints the command to run instead.
"""

import argparse
import json
import os

from app.Admission.PlatformPolicy import REPLAY, get_policy
from app.Admission.Providers.env_provider import DISABLED_VAR, STATE_VAR
from app.Domain.enums import PlatformState

_MARK = {
    PlatformState.ENABLED: "capturing",
    PlatformState.PAUSED: "paused",
    PlatformState.REPLAY_ONLY: "replay only",
    PlatformState.DISABLED: "off",
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    args = parser.parse_args()

    policy = get_policy()
    snapshot = policy.snapshot()
    replay_snapshot = policy.snapshot(REPLAY)

    if args.json:
        print(
            json.dumps(
                {
                    slug: {
                        "state": d.state.value,
                        "capture": d.admitted,
                        "replay": replay_snapshot[slug].admitted,
                        "source": d.source,
                        "reason": d.reason,
                        "disposition": d.disposition,
                    }
                    for slug, d in snapshot.items()
                },
                indent=2,
            )
        )
        return

    width = max((len(s) for s in snapshot), default=8)
    print(f"\n{'PLATFORM'.ljust(width)}  {'STATE':<12} {'CAPTURE':<8} {'REPLAY':<7} {'SOURCE':<8} WHY")
    print("-" * (width + 52))

    for slug, d in snapshot.items():
        replay = "yes" if replay_snapshot[slug].admitted else "no"
        print(
            f"{slug.ljust(width)}  {_MARK[d.state]:<12} "
            f"{('yes' if d.admitted else 'no'):<8} {replay:<7} {d.source:<8} {d.reason or ''}"
        )

    live = [s for s, d in snapshot.items() if d.admitted]
    print(f"\n{len(live)} of {len(snapshot)} platform(s) capturing" + (f": {', '.join(live)}" if live else ""))

    active = [v for v in (os.getenv(DISABLED_VAR), os.getenv(STATE_VAR)) if v]
    if active:
        print(f"Environment overrides in effect: {' | '.join(active)}")

    print(
        f"\nTo stop a platform now:   export {DISABLED_VAR}=<slug>[,<slug>]"
        f"\nFor a specific state:     export {STATE_VAR}=<slug>={{{','.join(s.value for s in PlatformState)}}}"
        "\nThen restart the workers. Environment outranks config and the runtime store.\n"
    )


if __name__ == "__main__":
    main()
