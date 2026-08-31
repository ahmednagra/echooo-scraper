# app/Ports/policy.py
"""Policy: may this platform be captured at all, and who says so."""

from typing import Protocol, runtime_checkable


@runtime_checkable
class PolicyPort(Protocol):
    """A source of platform state. Consulted in precedence order.

    Returns None for platforms it holds no opinion about, so the first store
    with an answer wins. Only the lowest-precedence store answers for everything.
    """

    name: str

    def get(self, platform: str) -> object | None: ...

    def all(self) -> dict[str, object]: ...
