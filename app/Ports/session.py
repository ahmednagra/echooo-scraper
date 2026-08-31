# app/Ports/session.py
"""Sessions: network identities — cookies, tokens, header profile."""

from typing import Protocol, runtime_checkable


@runtime_checkable
class SessionPort(Protocol):
    """Hands out identities and tracks their health.

    Crawlee ships SessionPool alongside a distinct ProxyConfiguration, and
    TikTok-Api keeps per-session cookies with is_valid health separate from
    proxy rotation. Two mature codebases, same boundary, reached independently.
    """

    def acquire(self, platform: str) -> object: ...

    def report(self, session: object, *, ok: bool, challenged: bool = False) -> None: ...

    def healthy(self) -> dict[str, int]: ...
